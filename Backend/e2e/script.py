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
COST_TURN_SECONDS = 4.0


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


def _last_tool_result(request: ScriptedRequest) -> tuple[str, str] | None:
    """(tool name, result text) when the last real message is a tool result."""
    convo = _conversation(request)
    if not convo or convo[-1].get("role") != "tool":
        return None
    call_id = convo[-1].get("tool_call_id")
    for message in reversed(convo):
        for call in message.get("tool_calls") or []:
            if call.get("id") == call_id:
                return call.get("function", {}).get("name", ""), _content(convo[-1])
    return "", _content(convo[-1])


def _intent(request: ScriptedRequest) -> str | None:
    said = request.last_user_text().lower()
    for phrase, intent in PHRASES.items():
        if phrase in said:
            return intent
    return None


def _agent_id(result: str, name: str) -> int | None:
    """The id of the agent called `name` in a `search_agents` result."""
    start, end = result.find("{"), result.rfind("}")
    if start != -1 and end > start:
        try:
            body = json.loads(result[start:end + 1])
            for agent in body.get("agents", []):
                if str(agent.get("name", "")).lower() == name.lower():
                    return int(agent["id"])
        except (ValueError, TypeError, KeyError):
            pass
    match = re.search(r'"id":\s*(\d+),\s*"name":\s*"' + re.escape(name) + '"', result)
    return int(match.group(1)) if match else None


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
    convo = [m for m in messages if m.get("role") != "system"]
    after_tool = bool(convo) and convo[-1].get("role") == "tool"
    if "[e2e:slow]" in system:
        return SLOW_WORKER_SECONDS
    if "[e2e:messenger]" in system and after_tool:
        return BUSY_AFTER_SEND_SECONDS
    if "[e2e:" not in system and after_tool:
        call_id = convo[-1].get("tool_call_id")
        for message in convo:
            for call in message.get("tool_calls") or []:
                if call.get("id") == call_id and \
                        call.get("function", {}).get("name") == "get_current_time":
                    return COST_TURN_SECONDS
    return 0.0
