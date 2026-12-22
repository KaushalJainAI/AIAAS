"""
The OpenCode free-models handler: a session on our own `opencode serve`, as chunks.

The free chat models are served only to OpenCode itself, so this handler is a
long-lived friend, not a guess at their HTTP API: it creates a session on the
install's own OpenCode server (the `opencode` sidecar), posts one prompt, and
translates the server's realtime event stream into the chunks
`llm/access.py` already folds. Wire shapes were pinned against a real local
server on 2026-12-13 (see `Backend/docs/OPENCODE_FREE_PROVIDER_PLAN.md`):
events arrive as SSE `data:` lines holding one JSON object whose `type` names
the event (`session.text.delta`, `session.step.ended`, …) and whose `data`
carries `sessionID`; a session is created at a `location` with a permission
ruleset layered over its agent's.

Two deliberate limits, both from the module docstring in `llm/opencode_free.py`:

  * **Tools are not offered.** The ruleset denies the agent every tool
    (`{"action": "*", "effect": "deny"}`), and config tools are ignored rather
    than refused: a chat turn always offers tools, so refusing would make the
    provider unusable in the picker. The turn simply answers in text. If the
    server nevertheless asks permission (a ruleset the agent outranks), the
    handler replies *reject* — this provider never approves a tool on a
    person's behalf.
  * **Usage comes from `session.step.ended` only.** Its `tokens` are summed
    per step and reported under the *exclusive* convention (input excludes
    cache, in the `TokenUsage.Info` shape the server sends). `session.usage.
    updated` is cumulative and is deliberately not also folded, or every step
    would be counted twice.

`execute` collects `stream_execute` — the plan handler does the same, because
the server has no non-streaming mode worth a second code path.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from decimal import Decimal, InvalidOperation
from typing import Any, AsyncIterator, TYPE_CHECKING

import httpx

from llm import opencode_free
from workflow_backend.httpclient import shared_client

from .base import BaseNodeHandler, NodeExecutionResult
from .openai_compatible import encode_image_attachments
from .responses_api import _text_of

if TYPE_CHECKING:
    from llm.context import ExecutionContext

logger = logging.getLogger(__name__)

#: The event types this handler consumes. Repeated `types` params, not one
#: comma-joined string — the server's schema is a string *or* an array, and a
#: comma-joined value silently subscribes to nothing (spike, 2026-12-13).
EVENT_TYPES = (
    "session.execution.started",
    "session.execution.succeeded",
    "session.execution.failed",
    "session.execution.interrupted",
    "session.idle",
    "session.text.delta",
    "session.reasoning.delta",
    "session.step.ended",
    "session.step.failed",
    "session.tool.called",
    "permission.asked",
)

DENY_ALL = [{"action": "*", "resource": "*", "effect": "deny"}]


def _flatten(config: dict[str, Any]) -> str:
    """Chat-shaped config as one prompt transcript for a fresh session.

    A session is created per call, so the whole conversation rides in the
    prompt. Mid-history `system` notes (the clock, a trim notice) keep their
    place in the transcript, labelled, rather than being folded into the
    opening system block — the same reason the Responses handler never folds
    them into `instructions`.
    """
    parts: list[str] = []
    if system := config.get("system_message"):
        parts.append(f"[system]\n{system}")
    for entry in config.get("history") or []:
        if not isinstance(entry, dict):
            continue
        role = entry.get("role") or "user"
        text = _text_of(entry.get("content"))
        if role == "tool":
            parts.append(f"[tool result]\n{text}")
            continue
        if text:
            parts.append(f"[{role}]\n{text}")
        for call in entry.get("tool_calls") or []:
            function = call.get("function") or {}
            name = function.get("name") or call.get("name") or "?"
            parts.append(f"[{role} called tool {name} with {function.get('arguments') or call.get('arguments') or {}}]")
    parts.append(f"[user]\n{config.get('prompt') or ''}")
    return "\n\n".join(parts)


def _prompt_and_files(config: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Flattened prompt plus session-prompt `files` from the attachments.

    Images (and raw documents) ride as `data:` URLs, which the prompt API
    accepts as a file attachment `uri`. Anything the shared encoder cannot
    place is dropped with its usual log line, never silently by us.
    """
    encoded = encode_image_attachments(
        config.get("attachments") or [], provider="opencode",
        prompt=_flatten(config),
    )
    if isinstance(encoded, str):
        return encoded, []
    texts: list[str] = []
    files: list[dict[str, Any]] = []
    for part in encoded:
        kind = part.get("type")
        if kind == "text":
            texts.append(part.get("text") or "")
        elif kind == "image_url":
            url = (part.get("image_url") or {}).get("url")
            if url:
                files.append({"uri": url})
        elif kind == "file":
            block = part.get("file") or {}
            if block.get("file_data"):
                files.append({"uri": block["file_data"], "name": block.get("filename") or ""})
    return "\n".join(texts), files


def _usage_of(tokens: dict[str, Any] | None, cost: Any) -> dict[str, Any]:
    """One step's `TokenUsage.Info` (+ cost) in the exclusive spelling."""
    tokens = tokens or {}
    cache = tokens.get("cache") or {}
    return {
        "input_tokens": int(tokens.get("input") or 0),
        "output_tokens": int(tokens.get("output") or 0),
        "cache_read_input_tokens": int(cache.get("read") or 0),
        "cache_creation_input_tokens": int(cache.get("write") or 0),
        "reasoning_tokens": int(tokens.get("reasoning") or 0),
        "cost": cost if isinstance(cost, (int, float)) else 0,
    }


def _error_chunk(error: Any) -> dict[str, Any]:
    """A server error object as an `access` error chunk.

    The message keeps the server's own type/message text (bounded): the
    funnel's classifier keys its free-limit sentence off those phrases, and
    `explain_provider_failure` never shows raw bodies to a person.
    """
    if isinstance(error, dict):
        status = error.get("status")
        body = ""
        response = error.get("response") or {}
        if isinstance(response, dict):
            body = str(response.get("body") or "")
        message = error.get("message") or "OpenCode server error"
        retry = error.get("retryAfterMs")
        retry_text = f"retryAfterMs:{retry}" if isinstance(retry, int) else ""
        detail = " ".join(
            part for part in (str(error.get("type") or ""), str(message), retry_text, body[:500])
            if part
        )
        return {
            "type": "error",
            "message": detail,
            "status": status if isinstance(status, int) else None,
        }
    return {"type": "error", "message": str(error), "status": None}


class OpencodeFreeNode(BaseNodeHandler):
    """Free-tier chat models, served by this install's own OpenCode server."""

    node_type = "opencode"
    name = "OpenCode (free models)"
    description = "Free models through this install's OpenCode server (daily upstream limits apply)"

    # ── the call ─────────────────────────────────────────────────────────────

    async def stream_execute(
        self,
        input_data: dict[str, Any],
        config: dict[str, Any],
        context: 'ExecutionContext',
    ) -> AsyncIterator[dict[str, Any]]:
        if not opencode_free.enabled():
            yield {"type": "error", "message": opencode_free.DISABLED_MESSAGE, "status": 503}
            return
        if not await opencode_free.take_daily_slot(context.user_id):
            yield {"type": "error", "message": opencode_free.daily_cap_message(), "status": 429}
            return

        base = opencode_free.server_url()
        if not base:
            yield {"type": "error", "message": opencode_free.DOWN_MESSAGE, "status": 503}
            return
        auth = opencode_free.auth()
        client = shared_client()
        text, files = _prompt_and_files(config)

        # Create the session. A refusal here (server down, 401 from an
        # unconfigured password) is the turn's failure, said plainly.
        try:
            created = await client.post(
                f"{base}/api/session",
                json={
                    "title": "AIAAS",
                    "model": {
                        "id": opencode_free.wire_model(config.get("model") or ""),
                        "providerID": "opencode",
                    },
                    "location": {"directory": opencode_free.workspace_dir()},
                    "permissions": DENY_ALL,
                },
                auth=auth, timeout=10.0,
            )
        except Exception:  # noqa: BLE001 - unreachable is a state to report
            logger.info('[OpenCodeFree] could not create a session', exc_info=True)
            yield {"type": "error", "message": opencode_free.DOWN_MESSAGE, "status": 503}
            return
        if created.status_code != 200:
            yield {
                "type": "error",
                "message": f"{opencode_free.DOWN_MESSAGE} (HTTP {created.status_code})",
                "status": created.status_code,
            }
            return
        try:
            sid = str(created.json()["data"]["id"])
        except (KeyError, TypeError, ValueError):
            yield {"type": "error", "message": opencode_free.DOWN_MESSAGE, "status": 502}
            return

        # Subscribe *before* prompting: the prompt call returns as soon as the
        # message is queued, and deltas before the subscription would be lost.
        stream_resp = None
        prompt_task: asyncio.Task | None = None
        line_task: asyncio.Task | None = None
        terminal_error: Any = None
        succeeded = False
        try:
            request = client.build_request(
                "GET", f"{base}/api/event",
                params=[("types", t) for t in EVENT_TYPES],
                headers={"Accept": "text/event-stream"},
                timeout=httpx.Timeout(opencode_free.turn_timeout(), connect=5.0),
            )
            # `build_request` takes no auth (that is `send`'s), and the replay
            # kit in tests guards the seam either way.
            stream_resp = await client.send(request, stream=True, auth=auth)
            if stream_resp.status_code != 200:
                yield {
                    "type": "error",
                    "message": f"{opencode_free.DOWN_MESSAGE} (HTTP {stream_resp.status_code})",
                    "status": stream_resp.status_code,
                }
                return

            prompt_body: dict[str, Any] = {"text": text}
            if files:
                prompt_body["files"] = files
            prompt_task = asyncio.create_task(
                client.post(f"{base}/api/session/{sid}/prompt",
                            json=prompt_body, auth=auth, timeout=15.0)
            )

            # One deadline for the whole turn, not one per line: the server's
            # keep-alives would push a per-line timeout forward forever. The
            # prompt is watched beside the stream, because a refused prompt
            # produces no event at all.
            deadline = time.monotonic() + opencode_free.turn_timeout()
            prompt_pending = True
            buffer = ""
            iterator = stream_resp.aiter_lines().__aiter__()
            while True:
                if line_task is None:
                    line_task = asyncio.ensure_future(anext(iterator, None))
                waiting = {line_task, prompt_task} if prompt_pending else {line_task}
                done, _ = await asyncio.wait(
                    waiting, timeout=max(0.0, deadline - time.monotonic()),
                    return_when=asyncio.FIRST_COMPLETED)
                if prompt_pending and prompt_task in done:
                    prompt_pending = False
                    if not self._accepted(prompt_task):
                        break  # `finally` turns the refusal into the error
                if not done or time.monotonic() >= deadline:
                    await self._interrupt(client, base, sid, auth)
                    yield {
                        "type": "error",
                        "message": "The OpenCode free-models server took too long to reply. "
                                   "Send your message again, or pick a different model.",
                        "status": 408,
                    }
                    return
                if line_task not in done:
                    continue
                line, line_task = line_task.result(), None
                if line is None:
                    break
                if line.startswith("data:"):
                    buffer = f"{buffer}\n{line[5:]}".lstrip("\n")
                    continue
                if line or not buffer:
                    continue
                # Blank line: one SSE event is complete.
                chunk, terminal_error, succeeded = await self._dispatch(
                    buffer, sid, client, base, auth, bool(config.get("thinking", True)))
                buffer = ""
                if chunk is not None:
                    yield chunk
                if terminal_error is not None or succeeded:
                    break
        except Exception:  # noqa: BLE001 - surfaced below as the stream's error
            logger.info('[OpenCodeFree] event stream failed', exc_info=True)
            if terminal_error is None and not succeeded:
                terminal_error = {"message": opencode_free.DOWN_MESSAGE, "status": 503}
        finally:
            if line_task is not None:
                line_task.cancel()
                await asyncio.gather(line_task, return_exceptions=True)
            if prompt_task is not None and not prompt_task.done():
                prompt_task.cancel()
                await asyncio.gather(prompt_task, return_exceptions=True)
            elif prompt_task is not None and not prompt_task.cancelled():
                exc = prompt_task.exception() if prompt_task.done() else None
                if exc is not None and terminal_error is None and not succeeded:
                    terminal_error = {"message": opencode_free.DOWN_MESSAGE, "status": 503}
                elif prompt_task.done():
                    sent = prompt_task.result()
                    if sent.status_code != 200 and terminal_error is None and not succeeded:
                        terminal_error = {
                            "message": f"OpenCode server refused the prompt (HTTP {sent.status_code})",
                            "status": sent.status_code,
                        }
            if stream_resp is not None:
                await stream_resp.aclose()
            await self._delete(client, base, sid, auth)

        if terminal_error is not None:
            yield _error_chunk(terminal_error)
        elif not succeeded:
            yield {
                "type": "error",
                "message": "The OpenCode free-models stream ended before the reply finished. "
                           "Send your message again, or pick a different model.",
                "status": 503,
            }

    async def execute(
        self,
        input_data: dict[str, Any],
        config: dict[str, Any],
        context: 'ExecutionContext',
    ) -> NodeExecutionResult:
        content: list[str] = []
        thinking: list[str] = []
        usage = {
            "input_tokens": 0, "output_tokens": 0,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0, "cost": Decimal("0"),
        }
        async for chunk in self.stream_execute(input_data, config, context):
            kind = chunk.get("type")
            if kind == "content":
                content.append(chunk.get("content") or "")
            elif kind == "thinking":
                thinking.append(chunk.get("content") or "")
            elif kind == "metadata" and isinstance(chunk.get("usage"), dict):
                for key in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                            "cache_creation_input_tokens", "reasoning_tokens"):
                    usage[key] += int(chunk["usage"].get(key) or 0)
                try:
                    usage["cost"] += Decimal(str(chunk["usage"].get("cost") or 0))
                except InvalidOperation:
                    pass
            elif kind == "error":
                return NodeExecutionResult(
                    success=False, error=chunk.get("message") or "Unknown provider error",
                    status_code=chunk.get("status"))
        return NodeExecutionResult(success=True, data={
            "content": "".join(content),
            "thinking": "".join(thinking),
            "usage": {**usage, "cost": str(usage["cost"])},
            "usage_convention": "exclusive",
            "tool_calls": [],
        })

    # ── event translation ────────────────────────────────────────────────────

    async def _dispatch(
        self, raw: str, sid: str, client: Any, base: str, auth: Any, thinking: bool,
    ) -> tuple[dict[str, Any] | None, Any, bool]:
        """One SSE data payload → (chunk to yield, terminal error, succeeded)."""
        try:
            event = json.loads(raw)
        except (TypeError, ValueError):
            return None, None, False
        if not isinstance(event, dict):
            return None, None, False
        data = event.get("data") or {}
        if not isinstance(data, dict) or data.get("sessionID") != sid:
            return None, None, False
        kind = event.get("type") or ""

        if kind == "session.text.delta":
            return {"type": "content", "content": data.get("delta") or ""}, None, False
        if kind == "session.reasoning.delta":
            if not thinking:
                return None, None, False
            return {"type": "thinking", "content": data.get("delta") or ""}, None, False
        if kind == "session.step.ended":
            return {
                "type": "metadata",
                "usage": _usage_of(data.get("tokens"), data.get("cost")),
                "usage_convention": "exclusive",
            }, None, False
        if kind == "session.step.failed":
            return None, data.get("error") or {"message": "OpenCode step failed", "status": 502}, False
        if kind == "session.execution.failed":
            return None, data.get("error") or {"message": "OpenCode execution failed", "status": 502}, False
        if kind == "session.execution.interrupted":
            return None, {"message": "OpenCode stopped the reply before it finished", "status": 503}, False
        if kind == "session.execution.succeeded" or kind == "session.idle":
            return None, None, True
        if kind == "permission.asked":
            # Denied by ruleset in the normal case; if the agent outranks the
            # ruleset and asks anyway, the answer from this platform is no.
            request_id = data.get("id")
            if request_id:
                try:
                    await client.post(
                        f"{base}/api/session/{sid}/permission/{request_id}/reply",
                        json={"reply": "reject"}, auth=auth, timeout=5.0)
                except Exception:  # noqa: BLE001 - a refused reply surfaces as the step failing
                    logger.info('[OpenCodeFree] permission reply failed', exc_info=True)
            return None, None, False
        if kind == "session.tool.called":
            # Deny-all ruleset should make this unreachable; log, never surface
            # as a tool call `access` would try to dispatch — we did not run it
            # and cannot vouch for its result.
            logger.info('[OpenCodeFree] tool called inside a denied session: %s',
                        json.dumps(data, default=str)[:300])
            return None, None, False
        return None, None, False

    @staticmethod
    def _accepted(prompt_task: asyncio.Task) -> bool:
        """Whether the finished prompt request was taken by the server."""
        if prompt_task.cancelled() or prompt_task.exception() is not None:
            return False
        return prompt_task.result().status_code == 200

    # ── session housekeeping ─────────────────────────────────────────────────

    @staticmethod
    async def _delete(client: Any, base: str, sid: str, auth: Any) -> None:
        try:
            await client.delete(f"{base}/api/session/{sid}", auth=auth, timeout=5.0)
        except Exception:  # noqa: BLE001 - cleanup must not fail the turn
            logger.info('[OpenCodeFree] session delete failed', exc_info=True)

    @staticmethod
    async def _interrupt(client: Any, base: str, sid: str, auth: Any) -> None:
        try:
            await client.post(f"{base}/api/session/{sid}/interrupt", auth=auth, timeout=5.0)
        except Exception:  # noqa: BLE001
            logger.info('[OpenCodeFree] session interrupt failed', exc_info=True)
