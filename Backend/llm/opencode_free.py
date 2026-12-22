"""
The OpenCode free-models provider: what "enabled" means, and what its refusals mean.

Free chat models on OpenCode Console are served only to the OpenCode client
itself ("Free-tier chat models require OpenCode; use paid models or Go from
other clients" — the Zen docs). So this platform does not call their inference
endpoint directly and does not imitate the client's requests. It runs one real
OpenCode server (`opencode serve`, the `opencode` sidecar in compose) and
drives it over its session API; `llm/handlers/opencode_server.py` is the wire.

What that buys and what it bounds, stated once here:

  * **One server is one free bucket.** Upstream meters free models per egress
    address per day. There is no pooling, no account rotation and no egress
    rotation in this integration — when the bucket is empty the turn says so
    (`FreeUsageLimitError` → `LLMQuotaExhausted`) and waits for the reset.
  * **Enablement is an install choice**, like the ChatGPT plan: on in
    `settings/local.py` (you are running the app yourself), off in
    `settings/deployment.py`. Off means absent — the picker omits the provider
    and the funnel refuses it — never a greyed-out row. A hosted install that
    turns it on is sharing one person's free bucket across its users; the
    per-user daily cap below (`daily_used`) is what keeps one account from
    draining it, and the deployment default stays off.
  * **Completion-only in v1.** A session prompt has no way to hand this
    platform's tools to the model, and the session's own tools are denied by
    the ruleset the handler sets. So a turn on this provider answers in text
    and never dispatches a tool; the picker description says so.
"""
from __future__ import annotations

import logging
import math
import re
import time
from datetime import timedelta
from typing import Any

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)

PROVIDER = 'opencode'
#: Model ids sent to the server are the catalogue values; rows seeded by
#: `populate_models.py` are bare upstream ids. The prefix strip exists for
#: rows written by the pre-2026-10 Zen provider, whose values were prefixed.
MODEL_PREFIX = 'opencode/'

DISABLED_MESSAGE = (
    "Free OpenCode models are not available on this server. Pick a model from "
    "another provider."
)
DOWN_MESSAGE = (
    "The OpenCode free-models server is not reachable from this app, so this "
    "turn did not start. Nothing was wrong with your question — send it again "
    "once the server is back, or pick a different model."
)


def enabled() -> bool:
    return bool(getattr(settings, 'OPENCODE_FREE_ENABLED', False))


def server_url() -> str:
    return (getattr(settings, 'OPENCODE_SERVER_URL', '') or '').rstrip('/')


def server_password() -> str:
    return getattr(settings, 'OPENCODE_SERVER_PASSWORD', '') or ''


def workspace_dir() -> str:
    """The directory *inside the OpenCode server* sessions are created in.

    It is the server's filesystem, not ours, so it is a setting of the
    deployment (the sidecar's empty workspace volume), not a path here.
    """
    return getattr(settings, 'OPENCODE_FREE_WORKSPACE', '') or '/workspace'


def daily_cap() -> int:
    """Free-model requests one account may start per day. 0 = unlimited."""
    try:
        return max(0, int(getattr(settings, 'OPENCODE_FREE_DAILY_PER_USER', 50)))
    except (TypeError, ValueError):
        return 50


def turn_timeout() -> float:
    try:
        return max(10.0, float(getattr(settings, 'OPENCODE_FREE_TIMEOUT_S', 600)))
    except (TypeError, ValueError):
        return 600.0


def wire_model(value: str) -> str:
    return (value or '').removeprefix(MODEL_PREFIX)


def auth():
    """Basic auth for our own server, or None when it has no password set.

    `opencode serve` generates a password and prints it to its log when
    `OPENCODE_SERVER_PASSWORD` is unset (verified against a local instance,
    2026-12-13) — a password nobody configured is a password the backend
    cannot know, so an unconfigured sidecar answers 401 and the handler
    surfaces that as the server being unreachable, in words.
    """
    if password := server_password():
        import httpx
        return httpx.BasicAuth(username='opencode', password=password)
    return None


# ── Health ───────────────────────────────────────────────────────────────────

async def healthy() -> bool:
    """Whether the sidecar answers `/api/info`. Cheap enough for preflight."""
    if not enabled() or not server_url():
        return False
    from workflow_backend.httpclient import shared_client
    try:
        response = await shared_client().get(
            f"{server_url()}/api/info", auth=auth(), timeout=3.0)
        return response.status_code == 200
    except Exception:  # noqa: BLE001 - a dead sidecar is a state, not a crash
        logger.info('[OpenCodeFree] sidecar health check failed', exc_info=True)
        return False


# ── Per-user daily cap ───────────────────────────────────────────────────────

def _cap_key(user_id: int) -> str:
    return f"opencode-free:daily:{user_id}:{timezone.localdate().isoformat()}"


@sync_to_async
def _count_sync(user_id: int) -> int:
    try:
        return int(cache.get(_cap_key(user_id)) or 0)
    except Exception:  # noqa: BLE001 - a broken cache must not break the turn
        return 0


@sync_to_async
def _bump_sync(user_id: int) -> int:
    """Count one started request and return the new count. Never raises."""
    key = _cap_key(user_id)
    try:
        count = cache.incr(key)
    except (ValueError, Exception):  # noqa: BLE001 - missing key lands here
        now = timezone.localtime()
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            cache.set(key, 1, timeout=max(60, int((midnight - now).total_seconds())))
            count = 1
        except Exception:  # noqa: BLE001
            return 0
    return int(count)


async def daily_used(user_id: int) -> int:
    return await _count_sync(user_id)


async def take_daily_slot(user_id: int) -> bool:
    """Charge one request against the user's daily free allowance.

    Returns False when the allowance is spent. Counted at start, like every
    other reservation in the funnel: a call the provider billed still counts
    even if the turn then failed.
    """
    cap = daily_cap()
    if cap <= 0:
        return True
    used = await _bump_sync(user_id)
    return used <= cap


def daily_cap_message() -> str:
    return (
        "You have reached today's free usage limit in this app "
        f"({daily_cap()} free-model requests a day). It resets at midnight, "
        "or pick a model from another provider and send the message again."
    )


# ── Errors ───────────────────────────────────────────────────────────────────

_FREE_LIMIT_PHRASES = (
    'freeusagelimiterror', 'free usage limit', 'provider.free-limit',
    'free-limit', 'free usage limit reached',
)


def _retry_ms(body: str) -> int:
    match = re.search(r'"retryAfterMs"\s*:\s*(\d+)', body or '')
    if match:
        return int(match.group(1))
    match = re.search(r'(\d+)\s*(?:ms|milliseconds)', body or '')
    return int(match.group(1)) if match else 0


def limit_message(body: str = '') -> str:
    ms = _retry_ms(body)
    if ms:
        return (
            "The free OpenCode models have reached today's shared limit. "
            f"It resets in about {math.ceil(ms / 3_600_000)} hour(s) "
            "(daily at 00:00 UTC). Pick a model from another provider and "
            "send the message again."
        )
    return (
        "The free OpenCode models have reached today's shared limit. It "
        "resets daily at 00:00 UTC. Pick a model from another provider and "
        "send the message again."
    )


def is_free_limit(body: str) -> bool:
    lowered = (body or '').lower()
    return any(phrase in lowered for phrase in _FREE_LIMIT_PHRASES)


def classify(status: int | None, body: str):
    """The free bucket is empty → the user's to fix by picking another model."""
    from .access import LLMQuotaExhausted

    # Our own per-account cap speaks first and in its own words: rewriting it
    # as the *shared* upstream limit would tell the user the bucket is empty
    # when in fact only their share of it is spent.
    if 'free usage limit in this app' in (body or '').lower():
        return LLMQuotaExhausted(body.strip())
    if is_free_limit(body):
        return LLMQuotaExhausted(limit_message(body))
    if 'free_models' in (body or '').lower() and status == 429:
        return LLMQuotaExhausted(limit_message(body))
    return None


def explain(status: int | None, body: str) -> str | None:
    """A sentence for the streamed error path, where nothing raises."""
    if is_free_limit(body):
        return limit_message(body)
    if 'opencode free-models server is not reachable' in (body or '').lower():
        return DOWN_MESSAGE
    return None
