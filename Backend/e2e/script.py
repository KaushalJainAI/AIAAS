"""
What the model says in a flow test: one responder, decided by the request.

The e2e server cannot hold a list of steps the way a unit test does, because it
does not know which flow will run next, or how many times. So it installs one
`always(respond)` step (`llm/testing.py`), and `respond` reads the request the
way a model would and picks the reply:

* **Side calls** are told apart by their system prompt: the scanned-page reader
  (`inference/ocr.py::OCR_SYSTEM`) answers with the invoice text below, the
  follow-up questions call answers with three questions, the context fold
  answers with a short summary.
* **Worker runs** (an agent's own model calls) are told apart by a marker in
  the agent's prompt, `[e2e:<role>]`, which the seed writes (`e2e/seed.py`).
* **Chat turns** are decided by the person's last message, matched on the
  phrases the flows type (`PHRASES`), and by which tool result came back last.

Everything above the wire is real: the funnel, the handler, the SSE parser, the
tool loop, approvals, holds and pricing. Only the provider is played.

Some replies are slow on purpose (`delay_for`): a worker that holds the only
run slot, a worker still busy after its send was queued (so Stop can be
pressed while the send waits), and the second pass of the cost turn (so the
live cost can be seen while the turn runs).
"""
from __future__ import annotations

import json
import re
from typing import Any

from llm.testing import ScriptedRequest, Usage, reasoning, text, tool_call

#: Token counts a chat answer reports, large enough that its cost shows as a
#: number rather than "<$0.01" rounding to nothing on a priced model.
CHAT_USAGE = Usage(prompt_tokens=12_000, completion_tokens=800)

#: What the scanned invoice "says". The flow checks the answer quotes it, which
#: proves the page was read and its words reached the chat model.
INVOICE_TEXT = "INVOICE 4471 | Acme Supplies | TOTAL DUE 1,250.00 | Due 2026-12-31"

GREETING = "Hello from the scripted model. This answer came over the real stream."
MEMORY_FACT = "Prefers tea over coffee."
SEND_BODY = "The launch moved to Friday."

#: The phrases a flow types, lowercased, and what each one starts.
PHRASES = {
    "say hello": "greet",
    "ask the researcher": "delegate:Researcher",
    "ask the messenger": "delegate:Messenger",
    "remember that i prefer tea": "remember",
    "what time is it": "clock",
    "what does the invoice say": "invoice",
}

#: Seconds a slow reply waits (see `delay_for`).
SLOW_WORKER_SECONDS = 10.0
BUSY_AFTER_SEND_SECONDS = 30.0
COST_TURN_SECONDS = 8.0


# ── reading a request ────────────────────────────────────────────────────────

def _content(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def _conversation(request: ScriptedRequest) -> list[dict[str, Any]]:
    """The messages without system ones: trailing context notes ride as system."""
    return [m for m in request.messages if m.get("role") != "system"]


def _all_text(request: ScriptedRequest) -> str:
    return "\n".join(_content(m) for m in request.messages)


def _worker_role(request: ScriptedRequest) -> str | None:
    match = re.search(r"\[e2e:([a-z_]+)\]", request.system_text())
    return match.group(1) if match else None


#: The trailing user turn the handlers append when a transcript ends on tool
#: output (`chat/turn/prompts.py` continuation nudges): the tool result is
#: never last on the wire, so a reader must see through this message to the
#: result before it. (Found by running a real turn, 2026-12-10: without this,
#: every second pass fell through to "OK.".)
_CONTINUATIONS = (
    "Continue from the tool results above.",
    "You have reached the tool-call limit for this turn.",
    "This run has reached its time limit.",
    "Your last reply had no text for the user.",
)


def _is_continuation(message: dict[str, Any]) -> bool:
    return (message.get("role") == "user"
            and _content(message).startswith(_CONTINUATIONS))


def _trailing_tool(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The tool-result message a pass is answering, if there is one.

    Walks back over trailing continuation nudges only: a real user message
    after a result means the person spoke again, and the result is stale.
    """
    convo = [m for m in messages if m.get("role") != "system"]
    for message in reversed(convo):
        if _is_continuation(message):
            continue
        return message if message.get("role") == "tool" else None
    return None


def _tool_call_name(messages: list[dict[str, Any]], result: dict[str, Any]) -> str:
    call_id = result.get("tool_call_id")
    for message in reversed(messages):
        for call in message.get("tool_calls") or []:
            if call.get("id") == call_id:
                return call.get("function", {}).get("name", "")
    return ""


def _last_tool_result(request: ScriptedRequest) -> tuple[str, str] | None:
    """(tool name, result text) for the result this pass answers, if any."""
    result = _trailing_tool(request.messages)
    if result is None:
        return None
    return _tool_call_name(request.messages, result), _content(result)


def _intent(request: ScriptedRequest) -> str | None:
    """The flow phrase in the person's messages (not a nudge), newest first.

    Scans past a non-matching user message rather than stopping at it: an
    attachment's extracted text (the scanned invoice) arrives as its own
    user message after the person's "what does the invoice say", and the
    phrase is in the earlier one. The phrases are distinctive enough that
    finding one anywhere in the turn is the intent.
    """
    for message in reversed(_conversation(request)):
        if message.get("role") != "user" or _is_continuation(message):
            continue
        said = _content(message).lower()
        for phrase, intent in PHRASES.items():
            if phrase in said:
                return intent
    return None


def _agent_id(result: str, name: str) -> int | None:
    """The id of the agent called `name` in a `search_agents` result.

    The real summary keys it `agent_id` (`chat/tools/agents.py::
    _agent_summary`); `id` is accepted too so a shape change in either
    direction fails loudly in the flows rather than silently here.
    """
    start, end = result.find("{"), result.rfind("}")
    if start != -1 and end > start:
        try:
            body = json.loads(result[start:end + 1])
            for agent in body.get("agents", []):
                if str(agent.get("name", "")).lower() == name.lower():
                    # Lazy on purpose: `agent.get("agent_id", agent["id"])`
                    # evaluates the default eagerly and raises KeyError on
                    # the real summary (which has no "id" key).
                    agent_id = agent.get("agent_id")
                    if agent_id is None:
                        agent_id = agent.get("id")
                    return int(agent_id) if agent_id is not None else None
        except (ValueError, TypeError, KeyError):
            pass
    # Fallback for a result that is not plain JSON (enveloped or clipped):
    # the id precedes the name in `_agent_summary`, but `updated_at` sits
    # between them, so adjacency must not be assumed.
    named = re.search(r'"name":\s*"' + re.escape(name) + '"', result, re.IGNORECASE)
    if named:
        ids = list(re.finditer(r'"(?:agent_)?id":\s*(\d+)', result[:named.start()]))
        if ids:
            return int(ids[-1].group(1))
    return None


# ── the replies ──────────────────────────────────────────────────────────────

def respond(request: ScriptedRequest):
    """The step for one model call. Never raises: an unknown call gets "OK."."""
    system = request.system_text()
    if system.startswith("You transcribe scanned document pages"):
        return text(INVOICE_TEXT)
    if system.startswith("You generate follow-up questions"):
        return text(json.dumps({"follow_ups": [
            "What time zone is that?", "How long until midnight?", "What day is it tomorrow?",
        ]}))
    if system.startswith("You are writing the running checkpoint"):
        return text("Summary: the run so far.")

    role = _worker_role(request)
    if role is not None:
        return _worker(role, request)
    return _chat(request)


def _worker(role: str, request: ScriptedRequest):
    last = _last_tool_result(request)
    if role == "messenger":
        if last is None:
            return tool_call("message_send", {
                "channel": "slack", "to": "#launch", "body": SEND_BODY,
            })
        return text("The note to #launch is queued.")
    if role == "approver":
        if last is None:
            return tool_call("write_file", {
                "path": "notes/weekly-summary.md",
                "content": "# Weekly summary\n\nAll green.\n",
            })
        return text("Saved the weekly summary.")
    if role == "slow":
        return text("Slow research finished: the slot is free again.")
    if role == "researcher":
        goal = request.last_user_text()
        return text(f"Research done. Goal I worked on: {goal[:200]}")
    return text("Done.")


def _chat(request: ScriptedRequest):
    intent = _intent(request)
    last = _last_tool_result(request)

    if last is not None:
        name, result = last
        if name == "search_agents" and intent and intent.startswith("delegate:"):
            agent_name = intent.split(":", 1)[1]
            agent_id = _agent_id(result, agent_name)
            if agent_id is None:
                return text(f"I could not find an agent called {agent_name}.", usage=CHAT_USAGE)
            goal = ("Find three facts about solar power."
                    if agent_name == "Researcher" else "Tell #launch the launch moved.")
            return tool_call("run_agent", {
                "agent_id": agent_id, "goal": goal, "wait_seconds": 60,
            })
        if name == "run_agent":
            return text(f"The agent finished. It reported: {result[:300]}", usage=CHAT_USAGE)
        if name == "remember_about_user":
            return text("Noted: I will remember that you prefer tea.", usage=CHAT_USAGE)
        if name == "get_current_time":
            return text(
                "It is the time the clock tool just returned. "
                "This answer is long enough to get follow-up questions, so the "
                "turn's cost has more than one part: the answer itself and the "
                "follow-ups. The live meter counted it while the turn ran, and the "
                "breakdown on the reply shows each part.",
                usage=CHAT_USAGE,
            )
        return text("Done.", usage=CHAT_USAGE)

    if intent == "greet":
        return reasoning("A greeting is all that is needed.") + text(GREETING, usage=CHAT_USAGE)
    if intent and intent.startswith("delegate:"):
        return tool_call("search_agents", {"query": intent.split(":", 1)[1]})
    if intent == "remember":
        return tool_call("remember_about_user", {"text": MEMORY_FACT})
    if intent == "clock":
        return tool_call("get_current_time", {})
    if intent == "invoice":
        if "INVOICE 4471" in _all_text(request):
            return text("The invoice (number 4471, from Acme Supplies) asks for "
                        "1,250.00, due on 2026-12-31.", usage=CHAT_USAGE)
        return text("I could not read any text in that file.", usage=CHAT_USAGE)
    return text("OK.", usage=CHAT_USAGE)


def delay_for(body: dict[str, Any]) -> float:
    """Seconds to wait before answering this request (raw JSON body)."""
    messages = body.get("messages") or []
    system = next((_content(m) for m in messages if m.get("role") == "system"), "")
    result = _trailing_tool(messages)
    if "[e2e:slow]" in system:
        return SLOW_WORKER_SECONDS
    if "[e2e:messenger]" in system and result is not None:
        return BUSY_AFTER_SEND_SECONDS
    if "[e2e:" not in system and result is not None:
        if _tool_call_name(messages, result) == "get_current_time":
            return COST_TURN_SECONDS
    return 0.0
