"""
Chat turns that outlive the HTTP request that started them.

A streamed turn used to be owned by its response: `SSEBridge` cancelled the
work the moment the response generator closed, so a browser reload mid-answer
killed the turn. The user's message had already been committed and the reply
never was, leaving a question with no answer and no way to resume.

A run is therefore held here, keyed by chat session id, owning its own task and
a buffer of every frame it has emitted. An HTTP response is only a *view* of a
run: attaching replays the buffer and then follows live, detaching leaves the
task alone. Only `stop()` — an explicit user action — cancels the work.

This is deliberately the same shape as the client-side registry in
`better-n8n-frontend/src/lib/chatRuns.ts`. The two together are what make a
turn survive both a route change (client keeps reading) and a reload (server
keeps working, client re-attaches).

Scope: the registry is per-process, like the agent's `MemorySaver` checkpointer
in `agent.py`. Production runs a single ASGI process, so that is the whole
application. Under multiple workers a re-attach would have to land on the
worker holding the run; moving the buffer to Redis is the upgrade path.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

from asgiref.sync import sync_to_async

from workflow_backend.background import spawn

from . import steering
from .events import Event, EventSink

logger = logging.getLogger(__name__)

#: How long a finished run stays attachable for a client that comes back. It
#: only has to cover the gap between a transcript load and the attach that
#: follows it — past that the answer is in the database and is read from there.
RETAIN_FINISHED_SECONDS = 300

RunStatus = str  # "running" | "done" | "error" | "stopped"

#: Pushed to every listener queue when a run reaches a terminal state.
_SENTINEL = None


@dataclass
class ChatRun:
    """One in-flight (or recently finished) turn for a chat session."""

    key: str
    user_id: int
    status: RunStatus = "running"
    error: str | None = None
    started_at: float = field(default_factory=time.monotonic)
    frames: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)
    task: asyncio.Task | None = None
    listeners: set[asyncio.Queue] = field(default_factory=set)
    gc_handle: asyncio.TimerHandle | None = None

    async def sink(self, event: Event, payload: dict[str, Any]) -> None:
        """`EventSink` implementation handed to the agent. Must not raise."""
        self._append(event, payload)

    def _append(self, event: Event, payload: dict[str, Any]) -> None:
        """Record a frame and push it to live listeners. Synchronous on purpose:
        `finish` uses it and must not yield between closing the run and
        draining its mailbox."""
        index = len(self.frames)
        self.frames.append((event, payload))
        for queue in self.listeners:
            queue.put_nowait((index, event, payload))

    async def emit(self, event: Event, **payload: Any) -> None:
        """Emit from the caller, ordered with the agent's own events."""
        await self.sink(event, payload)


_runs: dict[str, ChatRun] = {}


def get(key: str) -> ChatRun | None:
    return _runs.get(key)


def active_keys(user_id: int) -> list[str]:
    """Session ids this user has a turn running for, newest last."""
    return [
        run.key
        for run in sorted(_runs.values(), key=lambda r: r.started_at)
        if run.status == "running" and run.user_id == user_id
    ]


def start(
    key: str,
    user_id: int,
    work: Callable[[EventSink], Awaitable[None]],
) -> ChatRun:
    """
    Begin a turn for `key` and return its run.

    A key already running is returned untouched. Two concurrent turns on one
    session would interleave their frames into a single transcript, so the
    caller attaches to the live one rather than starting a rival.
    """
    existing = _runs.get(key)
    if existing is not None and existing.status == "running":
        return existing

    if existing is not None and existing.gc_handle is not None:
        existing.gc_handle.cancel()

    # A steer can only be posted to a running turn and `finish` drains what is
    # left, so anything still queued here was meant for a turn that is over
    # (one whose process died before finishing). Delivering it into this turn
    # is the bug `finish` exists to prevent, so it is dropped.
    if stale := steering.drain_messages(key):
        logger.warning("[Run] Dropped %d stale steer(s) for session %s", len(stale), key)

    run = ChatRun(key=key, user_id=user_id)
    _runs[key] = run
    # `spawn`, not `ensure_future`: the turn outlives the response that
    # started it, so it must not inherit the request's thread-sensitive
    # executor — that is torn down when the response finishes, and every ORM
    # call after that would raise `CurrentThreadExecutor already quit`.
    run.task = spawn(_drive(run, work), name=f"chat-run:{key}")
    return run


#: Shown when a turn fails for a reason nobody anticipated — a bug on our side.
UNEXPECTED_FAILURE = (
    "Something went wrong on our side while answering, so this turn stopped. "
    "It has been logged. Send your message again; if it keeps happening, "
    "start a new chat."
)


async def _drive(run: ChatRun, work: Callable[[EventSink], Awaitable[None]]) -> None:
    """Run the turn, translating its outcome into the run's terminal state."""
    try:
        await work(run.sink)
    except asyncio.CancelledError:
        # `stop()` owns the terminal state for a cancelled run: it still has to
        # persist whatever was streamed before finishing the run off.
        raise
    except Exception as exc:  # noqa: BLE001 — the frame is the error report
        # The exception text is ours (a stack's last line, an ORM message) and
        # means nothing to the person waiting; it stays in the log and on
        # `run.error`, and the browser gets what happened and what to do.
        logger.exception("[Run] Turn failed for session %s", run.key)
        await run.emit(Event.ERROR, message=UNEXPECTED_FAILURE)
        finish(run, "error", str(exc))
    else:
        finish(run, "done")


def finish(run: ChatRun, status: RunStatus, error: str | None = None) -> None:
    """Mark a run terminal, release its listeners, and schedule collection."""
    if run.status != "running":
        return
    run.status = status
    run.error = error
    # Steers are read on the tools -> agent edge, so one sent while the model
    # was writing its final answer is never read. Hand it back rather than
    # leave it queued for the next turn. The status flips first and nothing
    # here awaits, so the steer endpoint (which checks `status == "running"`)
    # cannot slip a message in between the drain and the close; a later steer
    # gets a 404 and the client keeps the text.
    if leftovers := steering.drain_messages(run.key):
        logger.info("[Run] Returning %d unread steer(s) for session %s", len(leftovers), run.key)
        run._append(Event.STEERS_RETURNED, {"messages": leftovers})
        # Detached and async: this runs on the event loop, where the sync
        # `record_signal` raised SynchronousOnlyOperation on every returned
        # steer (production log, 2026-09-28). Telemetry never blocks `finish`.
        from logs.signals_api import arecord_signal

        signal = arecord_signal(run.user_id, 'steers_returned', session_id=run.key,
                                count=len(leftovers))
        try:
            spawn(signal, name=f"steers-returned:{run.key}")
        except Exception:  # noqa: BLE001 — no running loop (sync callers)
            signal.close()
    for queue in run.listeners:
        queue.put_nowait(_SENTINEL)
    _arm_gc(run)


def _arm_gc(run: ChatRun) -> None:
    """(Re)schedule dropping a finished run once nothing is attached to it."""
    if run.status == "running":
        return
    if run.gc_handle is not None:
        run.gc_handle.cancel()

    def collect() -> None:
        # Something is still reading it; it will be collected when the last
        # listener leaves and re-arms the timer.
        if run.listeners:
            _arm_gc(run)
            return
        if _runs.get(run.key) is run:
            del _runs[run.key]

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # pragma: no cover — no loop in some sync test paths
        _runs.pop(run.key, None)
        return
    run.gc_handle = loop.call_later(RETAIN_FINISHED_SECONDS, collect)


#: Yielded by `subscribe(..., idle_after=...)` when the run has been silent
#: that long. Not a frame: it is never buffered and has no index.
IDLE: tuple[None, dict[str, Any]] = (None, {})


async def subscribe(
    run: ChatRun, from_index: int = 0, *, idle_after: float | None = None,
) -> AsyncIterator[tuple[Event | None, dict[str, Any]]]:
    """
    Replay this run's frames from `from_index`, then follow it live.

    The listener is registered *before* the buffer is snapshotted, so a frame
    emitted during the handover is queued rather than lost; frames already
    covered by the replay are then skipped by index. Leaving this iterator
    detaches the reader and never touches the work.

    With `idle_after`, `IDLE` is yielded whenever that many seconds pass with
    no frame, so a transport can keep its connection alive through a long tool
    call. A run emits nothing while it waits on a delegated agent, and a proxy
    drops a response that has been silent for its read timeout — the work
    carried on and the reader was told, in effect, that it had ended.
    """
    queue: asyncio.Queue = asyncio.Queue()
    run.listeners.add(queue)
    try:
        mark = len(run.frames)
        for index in range(max(from_index, 0), mark):
            yield run.frames[index]

        if run.status != "running":
            return

        while True:
            if idle_after is None:
                item = await queue.get()
            else:
                try:
                    item = await asyncio.wait_for(queue.get(), idle_after)
                except asyncio.TimeoutError:
                    yield IDLE
                    continue
            if item is _SENTINEL:
                return
            index, event, payload = item
            if index < mark:
                continue  # already covered by the replay above
            yield event, payload
    finally:
        run.listeners.discard(queue)
        _arm_gc(run)


async def stop(key: str, user_id: int) -> ChatRun | None:
    """
    Cancel a running turn and hand the run back for finalisation.

    The run is left in `running` so the caller can still persist the partial
    answer and emit a closing frame to whoever is attached; it calls
    `finish(run, "stopped")` when that is done.
    """
    run = _runs.get(key)
    if run is None or run.status != "running" or run.user_id != user_id:
        return None

    if run.task is not None:
        run.task.cancel()
        # Awaiting here (rather than in the cancelled task itself) is what lets
        # the caller persist afterwards without its own await being cancelled.
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await run.task
    return run


def turn_user_message_id(run: ChatRun) -> int | None:
    """The id of the person's message this turn saved, or None before that."""
    for event, payload in run.frames:
        if event == Event.STATUS and payload.get("user_message_id") is not None:
            return payload["user_message_id"]
    return None


def last_plan(run: ChatRun) -> list[dict[str, Any]]:
    """The plan as the run last streamed it, or [] when it never had one."""
    for event, payload in reversed(run.frames):
        if event == Event.TODOS_UPDATE:
            todos = payload.get("todos")
            return list(todos) if isinstance(todos, list) else []
    return []


def partial_answer(run: ChatRun) -> str:
    """
    The answer text streamed so far, as the client currently has it.

    `CONTENT_RESET` retracts everything before it — that text was a preamble to
    a tool call, not part of the answer — so it resets the accumulator exactly
    as the client's live buffer does.
    """
    chunks: list[str] = []
    for event, payload in run.frames:
        if event == Event.CONTENT_RESET:
            chunks.clear()
        elif event == Event.CONTENT_CHUNK:
            chunks.append(payload.get("content", ""))
    return "".join(chunks).strip()


#: How long a session's last message may be an unanswered user message
#: before the sweep assumes its turn died with the process (C4).
INTERRUPTED_AFTER_SECONDS = 600

INTERRUPTED_TEXT = (
    'This reply was interrupted before it finished — the server stopped '
    'while it was being written. Send your message again to continue.')


@sync_to_async
def _interrupted_candidates(cutoff) -> list:
    """(session_id, user_id) pairs whose latest message is an old user
    message with no live run in this process."""
    from chat.models import ChatMessage

    latest_user = (ChatMessage.objects
                   .filter(role='user', created_at__lt=cutoff)
                   .order_by('-created_at')[:200])
    found = []
    seen_sessions = set()
    for message in latest_user:
        if message.session_id in seen_sessions:
            continue
        seen_sessions.add(message.session_id)
        live = _runs.get(str(message.session_id))
        if live is not None and live.status == 'running':
            continue
        is_latest = not (ChatMessage.objects
                         .filter(session_id=message.session_id,
                                 created_at__gt=message.created_at)
                         .exists())
        if is_latest:
            found.append((message.session_id, message.session.user_id))
    return found


async def sweep_interrupted_turns(now=None, *,
                                  stale_after_seconds: int =
                                  INTERRUPTED_AFTER_SECONDS,
                                  limit: int = 20) -> dict:
    """Mark chats whose turn was cut by a deploy as interrupted (C4).

    A chat run lives only in this process's registry (`_runs`), so a
    deploy mid-turn left the user's message with no answer and no marker.
    Past the staleness window, with no live run here, persist the failed
    reply record the stop path writes — the transcript then says what
    happened instead of trailing off. A session still running in this
    process is never touched, however long its turn takes.
    """
    from datetime import timedelta

    from django.utils import timezone

    from chat.models import ChatMessage, ChatSession

    now = now or timezone.now()
    cutoff = now - timedelta(seconds=stale_after_seconds)
    candidates = await _interrupted_candidates(cutoff)
    marked = 0
    for session_id, _user_id in candidates[:limit]:
        live = _runs.get(str(session_id))
        if live is not None and live.status == 'running':
            continue
        session = await ChatSession.objects.select_related('user').filter(
            pk=session_id).afirst()
        if session is None:
            continue
        # Recheck at write time: an answer may have landed since the scan.
        last = await ChatMessage.objects.filter(
            session=session).alast()
        if last is None or last.role != 'user':
            continue
        from .pipeline import persist_interrupted_answer

        await persist_interrupted_answer(
            session, session.user, '', failure=INTERRUPTED_TEXT)
        marked += 1
    return {'marked': marked}


def clear() -> None:
    """Drop every run. For tests — production never empties the registry."""
    for run in _runs.values():
        if run.gc_handle is not None:
            run.gc_handle.cancel()
        if run.task is not None and not run.task.done():
            run.task.cancel()
    _runs.clear()
