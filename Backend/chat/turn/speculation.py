"""
Speculative dispatch: start a read while the model is still writing its reply.

Orchestrator latency plan, Phase 8 Problem B. `_run_model` used to collect the
whole streamed reply before `tools_node` ran anything, so when a model asked for
three searches none started until the third had finished streaming. Now a call
is started the moment its arguments are complete, and `tools_node` takes the
finished result instead of dispatching it again.

The safety rules, all of which hold before anything starts:

* **Only calls nothing would gate.** A built-in tool declared `effect="read"`
  and `parallel=True`, not `sensitive`, not in the run's pause-on-sight set
  (which already folds in the per-tool ask/allow map and a mid-run mode
  switch), and for which the run's own approval policy answers "no approval"
  (`unattended_policy` gates credentialed reads, so a schedule reading a
  mailbox is never started early). MCP tools never qualify: their names are a
  third party's claim. Questions, tools that spend money, and the browser
  (one shared session other calls see) never qualify either.
* **Both reach doors.** The tool must be in the list offered on this pass, and
  it runs through the run's own dispatcher (`AgentToolbox.dispatch` for an
  agent, `execute_chat_tool` for chat), which checks grants and scopes again.
* **Approval is not bypassed and nothing runs twice.** A reply that turns out
  to hold any call that does not qualify cancels every early start, so a batch
  with a gated call is dispatched exactly as before, after its approvals are
  settled. `tools_node` uses an early result only for a call whose name and
  arguments match it exactly, and cancels the rest. An interrupt in the settle
  pass cancels them too, and the resumed node dispatches normally.
* **Never detached.** The tasks belong to the turn: claimed in `tools_node`,
  cancelled there, or cancelled when the turn ends (`discard`). A read still
  running when the turn closes would write into state nobody saves — the
  reason Phase 3 refused to detach the companion image search.

Evals (`record_intents`) and the last pass (`tool_choice="none"`) never
speculate. `SPECULATIVE_TOOL_DISPATCH=0` turns it off.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

#: Where the confirmed early starts wait between `agent_node` and `tools_node`
#: (`TurnContext.memo`, which is per turn and never checkpointed).
MEMO_KEY = "speculation:ahead"

#: Declared reads that still never start early. `decide` and `deep_research`
#: spend model calls, and a cancelled one may still be billed; `browse_page`
#: drives the run's one remote browser session, which later calls see.
NEVER = frozenset({"decide", "deep_research", "browse_page"})

#: (output, status, duration_ms), what `_dispatch_one` returns.
Outcome = tuple[str, str, int]


def args_key(arguments: Any) -> str:
    try:
        return json.dumps(arguments or {}, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(arguments)


def qualifies_by_declaration(name: str, offered: frozenset[str]) -> bool:
    """The static half of the rule: offered this pass, a declared parallel read,
    not sensitive, not a question, not on `NEVER`. The run's gates are checked
    separately (`Speculator._gated`)."""
    if name not in offered or name in NEVER:
        return False
    from chat.tools.ask import QUESTION_TOOLS
    from chat.tools.registry import get
    from chat.turn.reviewer import SPENDY_TOOLS

    if name in QUESTION_TOOLS or name in SPENDY_TOOLS:
        return False
    entry = get(name)
    if entry is None:  # MCP, or anything else minted at runtime
        return False
    return (entry.effect == "read" and entry.parallel and not entry.sensitive
            and entry.requires != "browser")


@dataclass
class _Early:
    name: str
    key: str
    task: "asyncio.Task[Outcome | None]"
    started: float


@dataclass
class Speculator:
    """Watches one streamed reply and starts the calls that qualify."""

    offered: frozenset[str]
    #: Names that pause on sight for this run (`agent._approval_rules`).
    sensitive: frozenset[str]
    #: The run's approval policy: True means the call would pause.
    policy: Callable[[str, dict, dict], Awaitable[bool]]
    #: Runs one call through the run's dispatcher: `(name, arguments, call_id)`.
    run: Callable[[str, dict, str], Awaitable[Outcome]]
    #: The context the policy is consulted with (the batch's tool context),
    #: built on first use.
    context: Callable[[], dict[str, Any]]
    early: list[_Early] = field(default_factory=list)
    #: Stream indexes already looked at, started or not.
    _seen: set[int] = field(default_factory=set)
    #: Set once the reply holds a call that does not qualify.
    stopped: bool = False

    def observe(self, partial: list[tuple[int, str | None, str, str]]) -> None:
        """Look at the calls streamed so far; start each that is complete."""
        if self.stopped:
            return
        for position, (index, call_id, name, raw) in enumerate(partial):
            if index in self._seen:
                continue
            later_began = position + 1 < len(partial)
            arguments = _closed_object(raw)
            if arguments is None and not later_began:
                continue          # still being written
            self._seen.add(index)
            name = (name or "").strip()
            if arguments is None:
                arguments = _closed_object(raw or "{}")
            if arguments is None or not qualifies_by_declaration(name, self.offered) \
                    or name in self.sensitive:
                self.stop("%s does not qualify" % (name or "an unnamed call"))
                return
            self.early.append(_Early(
                name=name, key=args_key(arguments),
                task=asyncio.create_task(
                    self._start(name, arguments, call_id or f"call_{position}")),
                started=time.monotonic(),
            ))

    async def _start(self, name: str, arguments: dict, call_id: str) -> Outcome | None:
        """The run's own policy, then the call. None means "not started"."""
        try:
            if await self._gated(name, arguments, call_id):
                return None
        except Exception:  # noqa: BLE001 — unsure is not a yes
            logger.debug("[Speculation] policy raised for %s", name, exc_info=True)
            return None
        return await self.run(name, arguments, call_id)

    async def _gated(self, name: str, arguments: dict, call_id: str) -> bool:
        return name in self.sensitive or bool(await self.policy(
            name, arguments, {**self.context(), "call_id": call_id}))

    def stop(self, why: str) -> None:
        if not self.stopped:
            logger.debug("[Speculation] stopped: %s", why)
        self.stopped = True
        cancel(self.early)
        self.early = []

    def confirm(self, calls: list[Any]) -> list[_Early]:
        """The early starts the finished reply confirms, in a form `tools_node`
        can claim; everything else is cancelled. All or nothing: a reply with any
        call that was not started early is dispatched exactly as before."""
        if self.stopped or not calls or len(calls) != len(self.early):
            self.stop("the reply's calls differ from what was started")
            return []
        wanted = sorted((c.name, args_key(c.arguments)) for c in calls)
        have = sorted((e.name, e.key) for e in self.early)
        if wanted != have:
            self.stop("the reply's calls differ from what was started")
            return []
        confirmed, self.early = self.early, []
        return confirmed


def _closed_object(raw: str) -> dict | None:
    """The arguments as a dict once they parse as a whole JSON object."""
    text = (raw or "").strip()
    if not text.endswith("}"):
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def cancel(early: list[_Early]) -> None:
    for item in early:
        if not item.task.done():
            item.task.cancel()


def stash(memo: dict[str, Any], early: list[_Early]) -> None:
    discard(memo)
    if early:
        memo[MEMO_KEY] = early


def take(memo: dict[str, Any]) -> list[_Early]:
    return memo.pop(MEMO_KEY, None) or []


def discard(memo: dict[str, Any]) -> None:
    """Cancel whatever is still waiting to be claimed. Called when a turn ends."""
    cancel(take(memo))


def claim(early: list[_Early], name: str, arguments: dict) -> _Early | None:
    """Remove and return the early start matching this call exactly, or None."""
    key = args_key(arguments)
    for i, item in enumerate(early):
        if item.name == name and item.key == key:
            return early.pop(i)
    return None


def covers(early: list[_Early], calls: list[Any]) -> bool:
    """Whether every call of the batch was started early, one each."""
    if len(early) != len(calls):
        return False
    return sorted((e.name, e.key) for e in early) == sorted(
        (c.name, args_key(c.arguments)) for c in calls)
