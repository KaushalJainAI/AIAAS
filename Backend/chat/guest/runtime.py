"""
Guest-mode helpers for anonymous AI chat.

The guest pipeline is intentionally narrow:
  - One shared Django user (settings.GUEST_USER_EMAIL) owns every guest
    ChatSession so existing FK constraints stay intact.
  - One provider — OpenRouter — and only its free models, as held in the
    AIModel registry (`is_free` rows). A guest picks among them; no single
    model is pinned for everyone, and a paid model can never be named here,
    because the call runs on the platform key and an anonymous visitor must
    not be able to spend it. `GUEST_PREFERRED_MODEL` is only the pre-selected
    pick when a guest (or an old client that sends no model) has not chosen:
    the free-models router, i.e. the generally-available option, because
    OpenRouter routes it to whichever free model can serve the request
    instead of betting on one model's capacity or lifespan.
  - The key is the platform OpenRouter key, resolved through the same
    `credentials.resolution.platform_api_key` funnel every other platform-paid
    call uses, bypassing the per-user credential vault.
  - Streaming uses the same SSE format the frontend already handles for the
    authenticated send_message_stream view.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from workflow_backend.httpclient import shared_client
from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model

from llm.handlers.llm_base import ChatChunkParser, iter_sse_chunks

logger = logging.getLogger(__name__)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# What a visitor sees when something unexpected goes wrong. The exception text
# goes to the server log only (E3): it can name hosts, paths or values.
GUEST_FAILURE_MESSAGE = (
    "Something went wrong on our side while answering. Please try again in a moment."
)

# The whole of guest mode's model policy: OpenRouter, free models only (the
# registry's `is_free` rows for that provider — see `guest_free_models`).
#
# `GUEST_PREFERRED_MODEL` is the pick offered when a guest has not chosen one
# (and what an old session row falls back to): OpenRouter's free-models
# router. It is the generally-available choice because the router is served
# by whichever free model currently has capacity, so it neither dies with one
# model's retirement (the failure that took the previous single-model pin,
# NVIDIA NIM's Nemotron, down with a 410) nor queues behind one model's
# rate limit. It is a preference, not a pin: any other free model above may
# be picked instead, per session and per request.
GUEST_PROVIDER = "openrouter"
GUEST_PREFERRED_MODEL = "openrouter/free"

# Whitelist of tools a guest is allowed to invoke from the agentic loop.
GUEST_ALLOWED_TOOLS: frozenset[str] = frozenset({
    "search_web",
    "web_search",
    "execute_code",
    "run_code",
    "python",
})

_guest_user_cache: dict[str, object] = {}


def _estimate_tokens(text: str) -> int:
    """Rough char/3 heuristic — matches the budget the user specified."""
    if not text:
        return 0
    return max(1, len(text) // 3)


def fits_token_budget(prompt_text: str, max_output_tokens: int) -> bool:
    """Return True if prompt + max output fits within GUEST_CHAT_MAX_TOKENS."""
    budget = getattr(settings, "GUEST_CHAT_MAX_TOKENS", 200_000)
    return _estimate_tokens(prompt_text) + max(0, int(max_output_tokens)) <= budget


def guest_free_models():
    """The models a guest may pick: active, free OpenRouter chat rows.

    "Free" is the registry's `is_free` flag — the same one the authenticated
    picker reads — so the guest list and the picker's Free badges can never
    disagree about which models cost nothing. The preferred router sorts
    first: it is the generally-available pick, and listing it first is what
    makes it the pre-selection both here and in the UI.
    """
    from llm.models import AIModel

    rows = list(
        AIModel.objects.filter(
            provider__slug=GUEST_PROVIDER,
            provider__is_active=True,
            is_active=True,
            is_free=True,
            supports_text_generation=True,
        ).exclude(
            supports_embedding_generation=True,
            supports_image_generation=True,
            supports_video_generation=True,
            supports_audio_generation=True,
        ).order_by("name")
    )
    rows.sort(key=lambda m: (m.value != GUEST_PREFERRED_MODEL, m.name.lower()))
    return rows


def guest_free_model_values() -> list[str]:
    return [m.value for m in guest_free_models()]


def is_guest_free_model(value: str | None) -> bool:
    """Whether `value` is a model guest chat may run on the platform key.

    An empty registry (seed not run yet) still allows the preferred router
    id, which is a real free OpenRouter id whether or not a row holds it —
    guest chat should not be dark on a fresh install for want of a re-seed.
    """
    value = (value or "").strip()
    if not value:
        return False
    values = guest_free_model_values()
    return value in values if values else value == GUEST_PREFERRED_MODEL


def resolve_guest_model(requested: str | None = None, fallback: str | None = None) -> str | None:
    """The model one guest turn runs on, or None when it may not run.

    - a model the guest named: honoured only if it is a guest-free model —
      naming a paid one is refused (None), never silently swapped, because
      the spend would otherwise happen under a name nobody agreed to;
    - no model named: the session's own model if it is still guest-free
      (continuity for an ongoing conversation, and for old clients that send
      no model at all), else the preferred router, else the first free
      model, else the preferred id on an unseeded registry.
    """
    requested = (requested or "").strip()
    if requested:
        return requested if is_guest_free_model(requested) else None
    fallback = (fallback or "").strip()
    if fallback and is_guest_free_model(fallback):
        return fallback
    values = guest_free_model_values()
    return values[0] if values else GUEST_PREFERRED_MODEL


@sync_to_async
def get_guest_user():
    """Get-or-create the shared guest user. Cached per-process."""
    cached = _guest_user_cache.get("user")
    if cached is not None:
        return cached

    User = get_user_model()
    email = getattr(settings, "GUEST_USER_EMAIL", "guest@aiaas.local")

    defaults = {"is_active": False}
    # Username field varies by project; handle both common cases.
    username_field = getattr(User, "USERNAME_FIELD", "username")
    lookup = {username_field: email} if username_field != "email" else {"email": email}
    if username_field != "email":
        defaults["email"] = email

    user, created = User.objects.get_or_create(defaults=defaults, **lookup)
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
        logger.info("Created guest chat user: %s", email)

    _guest_user_cache["user"] = user
    return user


def get_guest_user_sync():
    """Synchronous variant for use in management commands."""
    cached = _guest_user_cache.get("user")
    if cached is not None:
        return cached

    User = get_user_model()
    email = getattr(settings, "GUEST_USER_EMAIL", "guest@aiaas.local")

    username_field = getattr(User, "USERNAME_FIELD", "username")
    lookup = {username_field: email} if username_field != "email" else {"email": email}
    defaults = {"is_active": False}
    if username_field != "email":
        defaults["email"] = email

    user, created = User.objects.get_or_create(defaults=defaults, **lookup)
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    _guest_user_cache["user"] = user
    return user


async def stream_guest_chat(
    messages: list[dict],
    *,
    model: str,
    temperature: float = 0.6,
    max_tokens: int = 4096,
) -> AsyncIterator[dict]:
    """
    Stream a chat completion from OpenRouter on one guest-free `model`.

    The caller resolves `model` through `resolve_guest_model` — this function
    trusts that, and never re-checks the registry from async code. What it
    does guarantee is the spend shape: the platform OpenRouter key, the one
    model named, nothing else (no fallbacks list that could quietly land on
    a paid variant, no tools).

    Yields dicts of shape:
      {"type": "content", "content": str}
      {"type": "thinking", "content": str}
      {"type": "error", "message": str}
      {"type": "done"}

    Mirrors the SSE-emitting structure the OpenAI-compatible handlers use, but
    takes its key from the platform environment instead of the credential
    vault — a guest has no vault to take one from.
    """
    from credentials.resolution import platform_api_key

    api_key = platform_api_key(GUEST_PROVIDER)
    if not api_key:
        yield {
            "type": "error",
            "message": "Guest chat is not configured on this server.",
        }
        return

    payload = {
        "model": model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "stream": True,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with shared_client().stream(
            "POST", f"{OPENROUTER_BASE_URL}/chat/completions",
            headers=headers, json=payload, timeout=120,
        ) as response:
            if response.status_code == 429:
                # Wording matters: the frontend recognises this sentence and
                # replaces it with the log-in/upgrade prompt, so it must say
                # why logging in helps (higher limits) rather than only
                # "try again shortly" — with < $10 of credits bought, the
                # free tier's daily cap is account-wide across every free
                # model, so switching models does not reset it.
                yield {"type": "error", "message": "Rate limit exceeded on the free models. Log in for higher limits."}
                return
            if response.status_code >= 500:
                from llm.access import explain_provider_failure

                body = (await response.aread()).decode("utf-8", "replace")[:2000]
                yield {"type": "error", "message": explain_provider_failure(
                    response.status_code, body)}
                return
            if response.status_code != 200:
                from llm.access import humanize_provider_body

                body = (await response.aread()).decode("utf-8", "replace")[:300]
                if response.status_code == 410:
                    # The guest's chosen free model reached end of life.
                    # They can pick another free one; the body is logged for
                    # the operator either way, because a retired row is a
                    # registry problem, not a visitor problem.
                    logger.error(
                        "Guest chat model %s is retired: %s",
                        model,
                        humanize_provider_body(body),
                    )
                    yield {
                        "type": "error",
                        "message": (
                            "That free model is no longer available. Pick "
                            "another free model, or log in to use any model."
                        ),
                    }
                    return
                from llm.access import explain_provider_failure

                logger.warning("Guest chat provider error %s: %s",
                               response.status_code, humanize_provider_body(body))
                yield {"type": "error", "message": explain_provider_failure(
                    response.status_code, body)}
                return

            # The provider quirks — `data:` framing, reasoning keys, tags
            # torn across chunks — are the shared parser's job. This used to
            # be a private copy of NvidiaNode's loop, which is precisely the
            # duplication that let the two drift apart.
            parser = ChatChunkParser(emit_tool_calls=False)
            async for chunk in iter_sse_chunks(response):
                for event in parser.feed(chunk):
                    if event["type"] in ("content", "thinking"):
                        yield event
        for event in parser.flush():
            yield event

        yield {"type": "done"}
    except httpx.TimeoutException:
        yield {"type": "error", "message": "The request timed out."}
    except Exception:  # noqa: BLE001
        logger.exception("Guest chat stream failed")
        yield {"type": "error", "message": GUEST_FAILURE_MESSAGE}
