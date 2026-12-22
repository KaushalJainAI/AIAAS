"""
Provider access for the chat, agent and extraction runtimes.

Everything that talks to an LLM goes through `complete()` / `stream()` here:
credential resolution, the platform-key fallback, context clamping and the
provider-handler lookup all live in one place so a new call site cannot forget
one of them. The provider registry does the actual HTTP.

This module used to be `chat/turn/llm.py`; it moved into the `llm` app with
the rest of the provider layer. Callers import it as `llm.access` (or alias it
as `llm`) — the funnel is the same either way.

The wire format is OpenAI-shaped chat messages, which every handler in
`llm.handlers.llm_nodes` extends verbatim into its request. That is what makes
real tool-call threading possible: an assistant message carrying `tool_calls`
and the matching `tool` results pass straight through.
"""
from __future__ import annotations

import json
import re
import logging
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Iterable

from . import budget, chatgpt_plan, credits, effort as effort_levels, free_tier, opencode_free
from .citations import merge_sources
from .providers import PROVIDER_LABELS, SUPPORTED_PROVIDERS
from .usage import DEFAULT_CONVENTION, EMPTY_USAGE, TokenUsage
from .usage import normalize as normalize_usage
from . import platform_budget
from credentials.resolution import (
    KEYLESS_PROVIDERS,
    platform_api_key as _platform_api_key,
    resolve_credential_id as _resolve_credential,
)
from workflow_backend.thresholds import (
    MAX_LLM_INPUT_TOKENS,
    MAX_SINGLE_MESSAGE_TOKENS,
)

logger = logging.getLogger(__name__)


# ── Provider wiring ──────────────────────────────────────────────────────────

#: Provider slug → node_type in the handler registry. Identity for every current
#: provider; kept as an explicit map because the two namespaces are free to
#: diverge and an implicit passthrough would fail as a 500 rather than a 400.
PROVIDER_NODE_TYPES: dict[str, str] = {
    slug: slug for slug in SUPPORTED_PROVIDERS
}

#: Credential resolution — the slug map, the platform-key fallback and the
#: keyless-provider set all live in `credentials.resolution` now, because the
#: imagine app needs the same answers and a second copy drifted on whether an
#: unverified credential counts as usable.
_KEYLESS_PROVIDERS = KEYLESS_PROVIDERS

#: Providers whose handler must not get `thinking=True`. See `_build_request`.
_THINKING_OFF_PROVIDERS: frozenset[str] = frozenset({"ollama"})


class LLMUnavailable(RuntimeError):
    """No usable route to the requested provider — missing handler or credential.

    Raised rather than returned as a pseudo-answer. The previous code returned
    `{"content": "Error: ..."}`, which every caller then had to recognise by
    string-matching the content it was about to show the user; one that forgot
    displayed "Error: No verified credentials for openai" as the assistant's
    reply.
    """


class LLMUserActionable(LLMUnavailable):
    """
    A provider failure the user can fix, and therefore must be *told* about.

    Separated from every other provider failure because these must never be
    dressed up as the assistant thinking or the assistant answering. Nothing
    about waiting or retrying helps: the turn is told to stop and say so, with
    a message that names what to change.
    """


class LLMAccountError(LLMUserActionable):
    """
    The account cannot pay for this call — no key, a rejected key, or no credit.

    Kept as its own branch because callers answer it differently from the other
    actionable failures: `agent_execute` maps it to 402, where a model that no
    longer exists is a 400.
    """


class LLMNoCredential(LLMAccountError):
    """Nothing configured to authenticate with."""


class LLMAccessDenied(LLMAccountError):
    """The provider rejected the key — revoked, wrong, or lacking access."""


class LLMQuotaExhausted(LLMAccountError):
    """Out of credits or over the plan's quota."""


class LLMFreeTierExhausted(LLMUserActionable):
    """A free (`:free`) model's daily request limit is used up (`llm/free_tier.py`).

    Not an account error: nothing is owed. The user picks a paid model or
    waits for 00:00 UTC, and either way it must be said, not retried.
    """


class LLMModelUnavailable(LLMUserActionable):
    """The model is gone — retired, renamed, or not offered to this key.

    Not an account error: nothing is owed and no key is wrong. The model id is
    simply no longer one the provider serves, which the user fixes by picking
    another. Providers announce it as a 410 with an end-of-life date, or as a
    404 `model_not_found`.
    """


#: Phrases providers use for a spent balance. Checked alongside the status code
#: because 429 is shared between "slow down" (retryable, not the user's problem)
#: and "you are out of credit" (permanent until they top up), and only the body
#: separates them. OpenRouter says "insufficient credits"; OpenAI says
#: "insufficient_quota" / "billing"; NVIDIA says "credits".
_QUOTA_PHRASES = (
    "insufficient_quota",
    "insufficient credits",
    "insufficient balance",
    "exceeded your current quota",
    "quota exceeded",
    "billing",
    "payment required",
    "add credits",
    "out of credits",
    "credit balance",
)

_AUTH_PHRASES = (
    "invalid api key",
    "incorrect api key",
    "invalid_api_key",
    "unauthorized",
    "authentication",
    "no auth credentials",
)

#: How providers say "that model is not a thing any more". Models are retired
#: on a schedule, so a saved agent, a pinned default or a bookmarked session
#: goes stale on a date nobody was watching for — and the failure arrives as a
#: 410 mid-turn rather than as anything the user did.
_RETIRED_MODEL_PHRASES = (
    "end of life",
    "end-of-life",
    "no longer available",
    "no longer supported",
    "has been deprecated",
    "is deprecated",
    "model_not_found",
    "model not found",
    "unknown model",
    "does not exist",
    "is not a valid model",
)

#: Keys providers put the readable sentence under. `detail` is RFC 7807
#: (NVIDIA); `message` is OpenAI's `{"error": {"message": ...}}`; `title` is the
#: RFC 7807 short form, kept last because it is a label ("Gone") not a sentence.
_DETAIL_KEYS = ("detail", "message", "error_description", "title")


def _pluck_detail(payload: Any) -> str:
    """The human sentence inside a decoded provider error payload."""
    if isinstance(payload, str):
        return payload.strip()
    if not isinstance(payload, dict):
        return ""
    # Nested first: OpenAI wraps the useful sentence one level down, and the
    # outer object's own `message` is usually the generic one.
    if (nested := payload.get("error")) is not None:
        if detail := _pluck_detail(nested):
            return detail
    for key in _DETAIL_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def humanize_provider_body(text: str) -> str:
    """Reduce a provider's error payload to the sentence a person can read.

    Providers answer with JSON — `{"type": "about:blank", "title": "Gone",
    "status": 410, "detail": "The model ... is no longer available."}` — and
    the whole blob was being shown to the user verbatim behind a warning
    triangle, in the position where the assistant's answer goes. Only the
    `detail` was ever worth reading; the rest is protocol noise that makes the
    message look like a crash report.

    Returns the input unchanged when there is no JSON in it, or none that
    carries a sentence, so nothing is ever lost by calling this.
    """
    raw = (text or "").strip()
    start = raw.find("{")
    if start == -1:
        return raw
    try:
        payload = json.loads(raw[start:])
    except ValueError:
        return raw
    detail = _pluck_detail(payload)
    if not detail:
        return raw
    # Whatever came before the JSON is the caller's own framing — "NVIDIA API
    # error:" — and is worth keeping in front of the sentence.
    prefix = raw[:start].strip()
    return f"{prefix} {detail}".strip() if prefix else detail


def _provider_texts(body: str) -> list[str]:
    """Every sentence in a provider error, nested ones included.

    OpenRouter wraps the real reason twice: `{"error": {"message": "Provider
    returned error", "metadata": {"raw": "{\"error\": {\"message\": \"The
    backend is temporarily overloaded\"}}"}}}`. The outer sentence says
    nothing, so the raw one is decoded and read too.
    """
    out: list[str] = []

    def walk(node: Any, depth: int = 0) -> None:
        if depth > 6:
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)
        elif isinstance(node, str):
            text = node.strip()
            if text.startswith("{"):
                try:
                    walk(json.loads(text), depth + 1)
                    return
                except ValueError:
                    pass
            if text:
                out.append(text)

    raw = (body or "").strip()
    start = raw.find("{")
    if start != -1:
        try:
            walk(json.loads(raw[start:]))
        except ValueError:
            pass
    out.append(raw)
    return out


def _status_in(body: str) -> int | None:
    """A status code the body states (`"code": 503`, `error code: 504`)."""
    # The digits must be followed by a non-digit (or the end) so "5040 ms"
    # is not read as a 504.
    match = re.search(r'(?:"code"\s*:\s*|error code:?\s*|\()([1-5]\d\d)(?!\d)', body or "")
    return int(match.group(1)) if match else None


def _retry_after(body: str) -> int | None:
    match = re.search(r'retry[_ -]after(?:_seconds)?"?\s*[:=]\s*"?(\d+)', body or "", re.I)
    return int(match.group(1)) if match else None


_OVERFLOW_PHRASES = (
    "context length", "context_length", "maximum context", "context window",
    "too many tokens", "prompt is too long", "input is too long",
    "reduce the length", "context_length_exceeded",
)


def is_context_overflow(status: int | None, body: str) -> bool:
    """Whether a provider failure means "this request is longer than I accept".

    The one provider failure we can repair ourselves: the turn is retried once
    with the transcript compacted to fit (`chat/turn/agent.py`).
    """
    text = " ".join(_provider_texts(body)).lower() or (body or "").lower()
    return status == 413 or any(p in text for p in _OVERFLOW_PHRASES)


#: "maximum context length is 131072 tokens", "context length of 128000",
#: "prompt is too long: 210000 tokens > 200000 maximum".
_LIMIT_PATTERNS = (
    # Requires "context"/"input", never bare "max ... tokens": an error that
    # also mentions `max_tokens 4096` must not be read as a 4k window.
    re.compile(r"maximum (?:context|input)(?: length| window)?[^0-9]{0,30}?(\d[\d,_]{3,})", re.I),
    re.compile(r"context (?:length|window)[^0-9]{0,30}?(\d[\d,_]{3,})", re.I),
    re.compile(r">\s*(\d[\d,_]{3,})\s*(?:maximum|max)", re.I),
)


def window_from_error(body: str) -> int | None:
    """The context limit a provider named in its refusal, if it named one."""
    for text in _provider_texts(body) or [body or ""]:
        for pattern in _LIMIT_PATTERNS:
            if match := pattern.search(text):
                value = int(re.sub(r"[,_]", "", match.group(1)))
                if 1_000 <= value <= 10_000_000:
                    return value
    return None


def explain_provider_failure(
    status: int | None, body: str, *, model: str = "", provider: str = "",
) -> str:
    """The sentence a person sees when a model call fails. Never the raw body.

    Raw provider text reached the user as the assistant's answer: "error code:
    504", "Provider returned error", a whole HTML error page. None of it says
    what happened or what to do, and it reads as our crash. Each case here
    says both, in the order they are checked — the most specific first.
    Credential, credit and retired-model failures never get here; they are
    `classify_provider_error`'s, and raise instead of being shown as an answer.
    """
    if provider == chatgpt_plan.PROVIDER and (sentence := chatgpt_plan.explain(status, body)):
        return sentence
    if provider == opencode_free.PROVIDER and (sentence := opencode_free.explain(status, body)):
        return sentence
    texts = _provider_texts(body)
    text = " ".join(texts).lower()
    status = status or _status_in(body)
    label = PROVIDER_LABELS.get(provider, provider).split(" (")[0] if provider else "the provider"
    who = f"The model {model}" if model else "The model"
    again = "Send your message again"

    if status == 429 or any(p in text for p in ("rate limit", "rate-limit", "too many requests", "rate_limit")):
        wait = _retry_after(body)
        when = f"about {wait} seconds" if wait and wait < 600 else "a minute"
        return (f"{who} is getting more requests than {label} allows right now "
                f"(rate limited). Wait {when} and send your message again, "
                "or pick a different model.")
    if is_context_overflow(status, body):
        return (f"This conversation is now longer than {model or 'this model'} can read "
                "at once. Start a new chat, or pick a model with a larger context "
                "window, and ask again.")
    if any(p in text for p in ("support tool", "tool use", "tools are not supported",
                               "does not support tools", "function calling")):
        return (f"{who} cannot use tools on {label}, and this chat needs them "
                "(search, files, agents). Pick a different model.")
    if status == 404 or any(p in text for p in ("no endpoints found", "not a valid model",
                                                "model not found", "model_not_found",
                                                "does not exist")):
        return (f"{who} is not being served by {label} right now. Pick a different "
                "model and send your message again.")
    if any(p in text for p in ("content_filter", "content filter", "flagged",
                               "moderation", "safety system", "violat")):
        return (f"{label[:1].upper() + label[1:]} declined to answer this request "
                "under its own content rules. Rephrasing the request, or picking a "
                "different model, usually helps.")
    if status == 503 or any(p in text for p in ("overloaded", "capacity", "temporarily unavailable",
                                                "service unavailable")):
        return (f"{who} is overloaded at its provider right now, so this turn stopped "
                f"before an answer. Nothing was wrong with your question. {again} in "
                "a minute, or pick a different model.")
    if status in (504, 524, 408) or any(p in text for p in ("timed out", "timeout",
                                                            "took too long", "gateway time")):
        code = f" (HTTP {status})" if status else ""
        return (f"{who} did not reply in time at its provider{code}, so this turn "
                f"stopped before an answer. Nothing was wrong with your question. "
                f"{again}, or pick a faster model if it keeps happening.")
    if any(p in text for p in ("connecterror", "connection", "name resolution",
                               "remoteprotocolerror", "network", "unreachable")):
        return (f"We could not reach {label} (a network problem between our server and "
                f"theirs). Nothing was wrong with your question. {again} in a moment.")
    if status is not None and 500 <= status <= 599 or "provider returned error" in text:
        code = f" (HTTP {status})" if status else ""
        return (f"{label[:1].upper() + label[1:]} had a problem on its side{code}, so "
                f"this turn stopped before an answer. {again}; if it keeps happening, "
                "pick a different model.")

    # Unrecognised: keep the provider's own sentence when it is one — a short
    # line of prose, never markup or a stack of JSON — since it may be the only
    # clue there is.
    detail = humanize_provider_body(body)
    if detail and len(detail) <= 200 and "<" not in detail and "{" not in detail:
        return f"{label[:1].upper() + label[1:]} could not answer: {detail}. {again}, or pick a different model."
    return (f"{label[:1].upper() + label[1:]} returned an error it did not explain. "
            f"{again}; if it keeps happening, pick a different model.")


def classify_provider_error(
    status: int | None, body: str, provider: str, model: str = "",
) -> LLMUserActionable | None:
    """
    Map a provider failure onto something the user can fix, or `None`.

    `None` means "some other failure" — a timeout, a bad request, a provider
    outage — which the caller handles as before. Only the cases the user can
    act on are named here: their credentials, their balance, or the model they
    picked.
    """
    # The ChatGPT plan has refusals of its own, and "check your API key" is
    # the wrong sentence for all of them: there is no key, only a sign-in and
    # a plan. Asked first so its wording wins; None falls through.
    if provider == chatgpt_plan.PROVIDER and (
        problem := chatgpt_plan.classify(status, body)
    ) is not None:
        return problem
    # The free bucket has its own refusal ahead of the generic 429 handling
    # below (which deliberately returns None for a clearing rate limit): a
    # daily free-tier ceiling does not clear in a minute, and the sentence
    # must say when it resets.
    if provider == opencode_free.PROVIDER and (
        problem := opencode_free.classify(status, body)
    ) is not None:
        return problem
    text = (body or "").lower()
    # "OpenRouter (400+ models)" is a picker label; an error message wants
    # just the name.
    label = PROVIDER_LABELS.get(provider, provider).split(" (")[0]

    if status == 402 or any(phrase in text for phrase in _QUOTA_PHRASES):
        # Deliberately not "your account": the key may be the platform's
        # shared one, in which case the user has nothing to top up and adding
        # their own is the fix. The wording covers both.
        return LLMQuotaExhausted(
            f"{label} refused the request — out of credit. Add or top up a "
            f"{label} key in Credentials, or pick a model from another provider, "
            f"then send the message again."
        )

    if status in (401, 403) or any(phrase in text for phrase in _AUTH_PHRASES):
        return LLMAccessDenied(
            f"{label} rejected the API key. Check the credential in Credentials — "
            f"it may have been revoked, may not cover this model, or may need "
            f"to be Verified again."
        )

    if status == 410 or any(phrase in text for phrase in _RETIRED_MODEL_PHRASES):
        # The user picked this model, or inherited it from a default set months
        # ago; either way the fix is to pick another one, and saying so beats
        # showing them a 410 payload. The provider's own sentence carries the
        # end-of-life date, so it is kept — after ours, not instead of it.
        named = f"“{model}”" if model else "That model"
        detail = humanize_provider_body(body)
        message = (
            f"{named} is no longer available on {label}. Pick a different "
            f"model and send your message again."
        )
        return LLMModelUnavailable(f"{message} ({detail})" if detail else message)

    if status == 429:
        # Not an account error: a rate limit clears on its own.
        return None

    return None


# ── Token budgeting ──────────────────────────────────────────────────────────

#: The arithmetic itself lives in `llm.budget`, because `chat.turn.curation`
#: needs the identical numbers and the identical notion of a segment. Re-exported
#: here so the long-standing `from llm.access import estimate_tokens` imports —
#: and the reading of this module as *the* funnel — both still hold.
estimate_tokens = budget.estimate_tokens
truncate_middle = budget.truncate_middle


_TRIM_NOTICE = (
    "[CONTEXT NOTICE: {n} earlier message(s) were trimmed from this window to fit "
    "the model's limit. They are still stored. If something referred to is not "
    "visible above, retrieve it (recall_context in an agent run, "
    "search_conversation_history in chat) rather than saying you do not remember.]"
)


def clamp_input(
    prompt: str,
    system_message: str,
    history: list[dict] | None,
    max_total_tokens: int = MAX_LLM_INPUT_TOKENS,
    *,
    reserved_tokens: int = 0,
) -> tuple[str, str, list[dict]]:
    """
    Final guard on the assembled request.

    Every other budget is computed per-section and in isolation: the history
    payload has one, tool output another, attachments a third. A turn that
    brushes all of them can still total past what the model accepts, and the
    failure mode is a hard 400 *after* the user waited through the tool calls.
    This runs on the assembled request, the first point the real total is known.

    Sacrificial order is deliberate. Old history goes first because it is the
    only recoverable part — it stays in the DB, and `search_conversation_history`
    or `recall_context` can fetch it back. The system message and the current
    prompt go last, because dropping either changes what the model was asked to
    do.

    History is dropped a *segment* at a time — an assistant tool-call turn and
    the `tool` results answering it leave together. Popping one message at a
    time, which is what this used to do, routinely left a `tool` entry whose
    `tool_call_id` no longer appeared anywhere in the request; providers answer
    that with a 400, so a long agent run did not degrade gracefully, it failed
    outright at the moment its transcript grew past the budget.
    """
    history = [dict(entry) for entry in (history or [])]

    # 1. No single message may monopolise the budget.
    system_message = truncate_middle(system_message, MAX_SINGLE_MESSAGE_TOKENS)
    prompt = truncate_middle(prompt, MAX_SINGLE_MESSAGE_TOKENS)
    for entry in history:
        content = entry.get("content") or ""
        if isinstance(content, str) and estimate_tokens(content) > MAX_SINGLE_MESSAGE_TOKENS:
            entry["content"] = truncate_middle(content, MAX_SINGLE_MESSAGE_TOKENS)

    # `reserved_tokens` is what rides outside the messages — the tool
    # definitions — and is spent before any history is.
    fixed_tokens = (
        estimate_tokens(system_message) + estimate_tokens(prompt) + reserved_tokens
    )

    # 2. Drop history oldest-first, whole segments at a time, until it fits.
    segments = budget.split_segments(history)
    dropped = 0
    while segments and fixed_tokens + budget.history_tokens(
        budget.flatten(segments)
    ) > max_total_tokens:
        dropped += len(segments.pop(0).entries)
    history = budget.flatten(segments)

    if dropped:
        logger.info(
            "[Context] Dropped %d oldest history message(s) to fit %d tokens; "
            "they remain reachable via the retrieval tools.",
            dropped, max_total_tokens,
        )
        # Without this the model cannot distinguish "never happened" from
        # "trimmed", and answers confidently from an incomplete record instead
        # of reaching for the retrieval tool.
        history.insert(0, {"role": "system", "content": _TRIM_NOTICE.format(n=dropped)})

    # 3. Still over with no history left: the prompt itself is the problem.
    if fixed_tokens > max_total_tokens:
        room = max_total_tokens - estimate_tokens(system_message)
        prompt = truncate_middle(prompt, max(room, 1000))
        logger.warning("[Context] Prompt exceeded the input budget on its own; trimmed.")

    return prompt, system_message, history


# ── Results ──────────────────────────────────────────────────────────────────

@dataclass(frozen=True, slots=True)
class ToolCall:
    """One tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class Completion:
    """A finished non-streaming model response."""

    content: str = ""
    thinking: str = ""
    #: Calls the model wants us to run. Never includes calls a handler already
    #: ran itself — see `executed_tools`.
    tool_calls: tuple[ToolCall, ...] = ()
    #: Tools a provider handler executed inside its own loop (OpenAINode does
    #: this) reported as `{"tool", "args", "result"}`. They are already done; we
    #: surface them only so the UI trace is not silently missing steps. Never
    #: re-execute these.
    executed_tools: tuple[dict[str, Any], ...] = ()
    #: What this call consumed, broken into the buckets cost is computed from.
    #: `tokens` below is its total, kept as a field so every existing reader
    #: (`state["total_tokens"]`, `AgentTurn.tokens`, `ChatSession`) is
    #: unaffected by the breakdown arriving underneath it.
    usage: TokenUsage = EMPTY_USAGE
    tokens: int = 0
    media_url: str | None = None
    #: Set when the provider failed and `content` is only a sentence *about*
    #: that failure. Chat shows the sentence; an agent run must record a failed
    #: run instead of a completed one whose answer is the error.
    error: str = ""
    #: The provider refused the request as longer than the model accepts — the
    #: one failure the turn repairs itself, by compacting and retrying once.
    overflow: bool = False
    #: Sources the provider itself cited — Perplexity's `citations` array,
    #: OpenAI/Gemini annotations, Anthropic's citation blocks. Normalised by
    #: `llm.citations` to `{url, title, …}`. Empty for providers that cite
    #: nothing, which is most of them.
    citations: tuple[dict[str, Any], ...] = ()


@dataclass(slots=True)
class _Request:
    """Everything a handler needs for one call, resolved and validated."""

    node_type: str
    config: dict[str, Any]


def cache_key_for(conversation: Any) -> str | None:
    """The opaque key that names one conversation to a provider's prompt cache.

    A hash, never the id itself: the key leaves for a third party on every
    call, and a session id is ours. Stable for the conversation's life, so
    every call in it (every pass, every turn) carries the same key and the
    provider can keep it on the upstream that already holds its prefix.
    None for no conversation, which sends no key at all.
    """
    if conversation in (None, ""):
        return None
    import hashlib

    digest = hashlib.sha256(f"aiaas-prompt-cache:{conversation}".encode()).hexdigest()
    return f"c-{digest[:32]}"


async def _build_request(
    *,
    provider: str,
    model: str,
    prompt: str,
    system_message: str,
    user_id: int,
    temperature: float,
    max_tokens: int,
    effort: str | None,
    tools: list[dict] | None,
    history: list[dict] | None,
    attachments: list | None,
    tool_choice: str | None = None,
    cache_key: str | None = None,
) -> _Request:
    """Resolve routing + credentials and assemble the handler config."""
    from .handlers.registry import get_registry

    node_type = PROVIDER_NODE_TYPES.get(provider)
    if node_type is None or not get_registry().has_handler(node_type):
        raise LLMUnavailable(f"Provider '{provider}' is not available.")
    if provider == chatgpt_plan.PROVIDER and not chatgpt_plan.enabled():
        # Switched off on this install (it is, wherever the app is hosted for
        # other people): the provider does not exist here, whatever a stored
        # session or agent still names.
        raise LLMUnavailable(chatgpt_plan.DISABLED_MESSAGE)
    if provider == opencode_free.PROVIDER and not opencode_free.enabled():
        # Same rule, same reason: the free bucket belongs to the install that
        # runs the OpenCode server, so a hosted install that has not turned
        # it on does not offer it at all.
        raise LLMUnavailable(opencode_free.DISABLED_MESSAGE)

    # Applied here rather than at each call site because this is the one funnel
    # every chat LLM call goes through. Clamping per call site would mean
    # remembering it in nine places, and the one that got forgotten would be the
    # one that 400s in production.
    #
    # The budget comes from the model rather than from a flat constant: 96k was
    # applied identically to a 200k model and an 8k one, so for the small ones
    # the guard passed and the provider rejected the request anyway. It is the
    # model's own window (see `budget.input_budget_for`), lowered by anything a
    # provider has refused past, and by `LLM_INPUT_TOKEN_CEILING` when set.
    #
    # Read from cache, never queried here: this function is on every model call,
    # and an await added inside it is a suspension point in the request path.
    # `preflight` fills the cache once per turn.
    prompt, system_message, history = clamp_input(
        prompt, system_message, history,
        budget.cached_input_budget(model, reserve_output=max_tokens),
        reserved_tokens=budget.tools_tokens(tools),
    )

    credential_id: str | None = None
    api_key_override: str | None = None
    if provider not in _KEYLESS_PROVIDERS:
        credential_id = await _resolve_credential(provider, user_id)
        if credential_id is None:
            api_key_override = _platform_api_key(provider)
            if api_key_override is None:
                raise LLMNoCredential(
                    f"No verified {PROVIDER_LABELS.get(provider, provider).split(' (')[0]}"
                    f" credential. Add one in Credentials, then Verify it — "
                    f"an unverified key is not used — or pick a model from a"
                    f" provider you have set up."
                )

    # Resolved here rather than at the call sites for the same reason the
    # clamp is: this is the one funnel, and a level that reached a handler
    # unresolved would be a level the model may not offer. `cached_support`
    # reads what `preflight` primed and never queries — see `effort.py`.
    offered, model_default = effort_levels.cached_support(model)
    resolved_effort = effort_levels.resolve(
        effort, offered=offered, default=model_default,
    )

    config: dict[str, Any] = {
        "prompt": prompt,
        "model": model,
        "system_message": system_message,
        "temperature": temperature,
        "max_tokens": max_tokens,
        # None means "send no effort field", which is what a model with no
        # effort control needs. Handlers must treat absent and None alike.
        "effort": resolved_effort,
        "credential": credential_id,
        "api_key_override": api_key_override,
        "history": history or [],
        "attachments": attachments or [],
        # Captures the model's reasoning into `Completion.thinking` (and strips
        # `<think>` tags out of the content) instead of dropping it. Ollama is
        # the exception: its handler turns this flag into a JSON-output request
        # for models that do not reason natively, which changes the answer.
        "thinking": provider not in _THINKING_OFF_PROVIDERS,
    }
    if tools:
        config["tools"] = tools
        # "none" keeps the tool list (and so the cached request prefix)
        # identical on a pass that must answer rather than call a tool.
        if tool_choice:
            config["tool_choice"] = tool_choice
    if cache_key:
        # Sent only by handlers that declare a field for it
        # (`OpenAICompatibleLLMNode.cache_key_field`); the rest ignore it.
        config["cache_key"] = cache_key

    return _Request(node_type=node_type, config=config)


async def preflight(*, provider: str, model: str, user_id: int) -> None:
    """
    Check the call can be paid for *before* the turn starts working.

    `_build_request` already raises on an unroutable provider or a missing
    credential, but it does so several seconds in — after the user message is
    persisted, the history loaded and a "thinking" status pushed to the client.
    The user watches the assistant appear to work and then get an apology.

    Called at the top of a turn, this raises the same typed error while there is
    still nothing on screen, so the client shows the problem immediately.
    Nothing here calls the provider: it is a routing and credential lookup only,
    so it costs one query and cannot itself fail the turn.
    """
    from .handlers.registry import get_registry

    node_type = PROVIDER_NODE_TYPES.get(provider)
    if node_type is None or not get_registry().has_handler(node_type):
        raise LLMUnavailable(f"Provider '{provider}' is not available.")
    if provider == chatgpt_plan.PROVIDER and not chatgpt_plan.enabled():
        # Switched off on this install (it is, wherever the app is hosted for
        # other people): the provider does not exist here, whatever a stored
        # session or agent still names.
        raise LLMUnavailable(chatgpt_plan.DISABLED_MESSAGE)
    if provider == opencode_free.PROVIDER:
        if not opencode_free.enabled():
            raise LLMUnavailable(opencode_free.DISABLED_MESSAGE)
        # Fail before looking busy: a sidecar that is down (or answering 401
        # because nobody configured its password) refuses the turn here,
        # before a user message is persisted or a status frame sent.
        if not await opencode_free.healthy():
            raise LLMUnavailable(opencode_free.DOWN_MESSAGE)
        if opencode_free.daily_cap() and (
            await opencode_free.daily_used(user_id) >= opencode_free.daily_cap()
        ):
            raise LLMQuotaExhausted(opencode_free.daily_cap_message())
        await budget.prime(model)
        await effort_levels.prime(model)
        return

    # Also where the model's context window is fetched and cached, so
    # `_build_request` can size the request without a query of its own. Here
    # because this already runs once per turn, before any work, and its whole
    # job is answering what has to be known before the first token. Failing to
    # learn the window is not a reason to refuse the turn — `prime` swallows its
    # own errors and the request falls back to the flat ceiling.
    await budget.prime(model)
    # Same contract, same reason: `_build_request` resolves the effort
    # level synchronously from this cache, and a cold cache simply means no
    # effort field — the behaviour every call had before the knob existed.
    await effort_levels.prime(model)

    if provider in _KEYLESS_PROVIDERS:
        return

    if await _resolve_credential(provider, user_id) is not None:
        return
    if _platform_api_key(provider) is not None:
        # The platform pays for this call, so it is metered — refused here,
        # while nothing is on screen, rather than after a turn has started.
        if not await credits.has_credit(user_id=user_id, model=model):
            raise LLMQuotaExhausted(
                "You have used all your credits. Pick a free model, or add your "
                f"own {PROVIDER_LABELS.get(provider, provider).split(' (')[0]} "
                "key in Credentials to keep going."
            )
        # The same call also draws on the day's platform-spend budget
        # (`llm/platform_budget.py`). Free models draw on nothing.
        if (not await credits.is_free_model(model)
                and not await platform_budget.ahas_room(user_id)):
            raise LLMQuotaExhausted(platform_budget.SPEND_EXHAUSTED_MESSAGE)
        return

    label = PROVIDER_LABELS.get(provider, provider).split(" (")[0]
    raise LLMNoCredential(
        f"No verified {label} credential. Add one in Credentials, then Verify it — "
        f"an unverified key is not used — or pick a model "
        f"from a provider you have set up."
    )


#: Who pays for a call. `own_key`: the user's credential, so the provider bills
#: them. `platform`: the platform's key, so the platform pays the provider and
#: the user is charged credits. `free`: the platform's key on a free model,
#: which costs nobody credits. `local`: a keyless provider on the user's own
#: hardware. `''`: could not tell.
PAYERS = ('own_key', 'platform', 'free', 'local')


async def payer(*, provider: str, model: str, user_id: int) -> str:
    """Whose money a call to `provider`/`model` spends, for display.

    Answers the question `preflight` answers, in the same order, so the label
    on a cost can never disagree with the key the call actually used: a
    user's own credential wins over the platform's, exactly as
    `_build_request` resolves it. Never raises — this labels a figure that
    already exists, and a lookup failing must not cost the turn anything.
    """
    try:
        if provider == opencode_free.PROVIDER:
            # Not the user's hardware and not money: the install's own server
            # spending its shared free bucket. The cost label says free.
            return 'free'
        if provider in _KEYLESS_PROVIDERS:
            return 'local'
        if await _resolve_credential(provider, user_id) is not None:
            return 'own_key'
        if _platform_api_key(provider) is not None:
            return 'free' if await credits.is_free_model(model) else 'platform'
    except Exception:  # noqa: BLE001
        logger.warning('[Access] Could not tell who pays for %s/%s', provider,
                       model, exc_info=True)
    return ''


def _estimate_spend_rupees(config: dict[str, Any]) -> Decimal:
    """What a platform-key call may cost at most, reserved before it is sent.

    Characters are counted at three to a token, every attachment is given a
    flat allowance rather than its bytes, and the output is the whole `max_tokens`
    cap. The reservation is settled to the real usage afterwards, so this only
    has to be an honest upper-ish figure, not a price.
    """
    chars = len(config.get("prompt") or "") + len(config.get("system_message") or "")
    tokens = 0
    for message in config.get("history") or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    chars += len(part.get("text") or "")
                else:
                    tokens += 1_500  # a picture: a flat allowance, not its bytes
    tokens += chars // 3
    tokens += 1_500 * len(config.get("attachments") or [])
    tokens += budget.tools_tokens(config.get("tools"))
    tokens += int(config.get("max_tokens") or 0)
    return platform_budget.rupees_for_tokens(tokens)


async def _platform_hold(*, user_id: int, model: str,
                         config: dict[str, Any]) -> platform_budget.Hold | None:
    """Reserve a platform-key call against the day's budget, or refuse it.

    Called only for a call made on the platform's key. A free model returns None
    and draws on nothing, so there is nothing to settle either. A refused call
    raises `LLMQuotaExhausted` before anything is sent.
    """
    if await credits.is_free_model(model):
        return None
    hold = await platform_budget.areserve(user_id, _estimate_spend_rupees(config))
    if hold is None:
        raise LLMQuotaExhausted(platform_budget.SPEND_EXHAUSTED_MESSAGE)
    return hold


def _execution_context(user_id: int):
    from llm.context import ExecutionContext

    return ExecutionContext(user_id=user_id)


def _parse_arguments(raw: Any) -> dict[str, Any]:
    """Coerce a tool-call `arguments` payload into a dict."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("[LLM] Unparseable tool arguments: %.200s", raw)
        return {}
    return parsed if isinstance(parsed, dict) else {}


def to_tool_calls(raw_calls: Iterable[dict]) -> tuple[ToolCall, ...]:
    """Normalise OpenAI-format `tool_calls` into `ToolCall` records."""
    calls: list[ToolCall] = []
    for index, raw in enumerate(raw_calls):
        function = raw.get("function") or {}
        name = (function.get("name") or "").strip()
        if not name:
            continue  # a delta fragment that never resolved to a real call
        calls.append(ToolCall(
            id=raw.get("id") or f"call_{index}",
            name=name,
            arguments=_parse_arguments(function.get("arguments")),
        ))
    return tuple(calls)


# ── Public API ───────────────────────────────────────────────────────────────

async def _pace_free_tier(provider: str, model: str, request: _Request) -> None:
    """Keep a `:free` call inside OpenRouter's per-key limits (`llm/free_tier.py`).

    After `_build_request` because the key is only known once credentials are
    resolved, and before the handler so a refused call costs nothing.
    """
    if not free_tier.is_free(provider, model):
        return
    try:
        await free_tier.pace(
            provider=provider, model=model,
            credential_id=request.config.get("credential"),
        )
    except free_tier.FreeTierExhausted as exc:
        raise LLMFreeTierExhausted(str(exc)) from exc


async def complete(
    *,
    provider: str,
    model: str,
    prompt: str,
    system_message: str,
    user_id: int,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    #: How hard to think, from `llm.effort.LADDER`. None lets the model's own
    #: `default_effort` decide, and a level the model does not offer is snapped
    #: to its nearest rung rather than refused.
    effort: str | None = None,
    tools: list[dict] | None = None,
    history: list[dict] | None = None,
    attachments: list | None = None,
    #: "none": offer the tools but forbid calling one (see `_build_request`).
    tool_choice: str | None = None,
    #: Names the conversation to the provider's prompt cache (`cache_key_for`).
    cache_key: str | None = None,
) -> Completion:
    """
    Run one non-streaming completion.

    Raises `LLMUnavailable` when the provider cannot be reached at all. Provider
    errors mid-call surface as a `RuntimeError` so the caller decides what the
    user sees.
    """
    from .handlers.registry import get_registry

    request = await _build_request(
        provider=provider, model=model, prompt=prompt,
        system_message=system_message, user_id=user_id, temperature=temperature,
        max_tokens=max_tokens, effort=effort, tools=tools, history=history,
        attachments=attachments, tool_choice=tool_choice, cache_key=cache_key,
    )
    await _pace_free_tier(provider, model, request)
    # Reserved before the call, settled to its usage after it. A call that
    # raises keeps its reservation: the provider may have billed it.
    hold = None
    if request.config.get("api_key_override"):
        hold = await _platform_hold(user_id=user_id, model=model, config=request.config)
    handler = get_registry().get_handler(request.node_type)
    result = await handler.execute({}, request.config, _execution_context(user_id))

    if not result.success:
        actionable = classify_provider_error(
            getattr(result, "status_code", None), result.error or "", provider,
            model,
        )
        if actionable is not None:
            raise actionable
        raise RuntimeError(explain_provider_failure(
            getattr(result, "status_code", None), result.error or "",
            model=model, provider=provider,
        ))

    data = result.data
    usage = normalize_usage(
        data.get("usage") or {},
        data.get("usage_convention") or DEFAULT_CONVENTION,
    )
    raw_calls = data.get("tool_calls") or []
    # Two shapes share this key. Handlers that only *report* what the model
    # asked for use OpenAI's `{"function": {...}}`; OpenAINode runs its own tool
    # loop and reports `{"tool", "args", "result"}` for calls it already made.
    # Splitting them here is what stops the agent re-running work that is done.
    pending = [c for c in raw_calls if "function" in c]
    executed = [c for c in raw_calls if "function" not in c and "tool" in c]

    if request.config.get("api_key_override"):
        await credits.charge(user_id=user_id, model=model, tokens=usage.total)
    if hold is not None:
        await platform_budget.asettle(user_id, model, hold, usage)

    return Completion(
        content=data.get("content") or "",
        thinking=data.get("thinking") or "",
        tool_calls=to_tool_calls(pending),
        executed_tools=tuple(executed),
        usage=usage,
        tokens=usage.total,
        citations=tuple(merge_sources((), data.get("citations") or ())),
        media_url=data.get("media_url"),
    )


async def stream(
    *,
    provider: str,
    model: str,
    prompt: str,
    system_message: str,
    user_id: int,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    #: How hard to think, from `llm.effort.LADDER`. None lets the model's own
    #: `default_effort` decide, and a level the model does not offer is snapped
    #: to its nearest rung rather than refused.
    effort: str | None = None,
    tools: list[dict] | None = None,
    history: list[dict] | None = None,
    attachments: list | None = None,
    #: "none": offer the tools but forbid calling one (see `_build_request`).
    tool_choice: str | None = None,
    #: Names the conversation to the provider's prompt cache (`cache_key_for`).
    cache_key: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Yield raw provider chunks: `{"type": "content"|"thinking"|"tool_calls"|
    "metadata"|"error", ...}`.

    Use `StreamAccumulator` to fold these into a `Completion`.
    """
    from .handlers.registry import get_registry

    request = await _build_request(
        provider=provider, model=model, prompt=prompt,
        system_message=system_message, user_id=user_id, temperature=temperature,
        max_tokens=max_tokens, effort=effort, tools=tools, history=history,
        attachments=attachments, tool_choice=tool_choice, cache_key=cache_key,
    )
    await _pace_free_tier(provider, model, request)
    handler = get_registry().get_handler(request.node_type)
    metered = bool(request.config.get("api_key_override"))
    hold = await _platform_hold(user_id=user_id, model=model, config=request.config) if metered else None
    usage = EMPTY_USAGE
    try:
        async for chunk in handler.stream_execute({}, request.config, _execution_context(user_id)):
            if metered and chunk.get("type") == "metadata" and chunk.get("usage"):
                usage += normalize_usage(
                    chunk["usage"], chunk.get("usage_convention") or DEFAULT_CONVENTION,
                )
            yield chunk
    finally:
        # Settled even when the consumer stops early or the stream fails: whatever
        # usage the provider reported is what the call cost. None reported keeps
        # the reservation, so a failed call that was billed still counts.
        if hold is not None:
            await platform_budget.asettle(
                user_id, model, hold, None if usage.is_empty else usage,
            )
    # Charged once the stream is exhausted. A consumer that stops early never
    # reaches this line — providers report usage in the final frame, so there
    # would usually be nothing to charge anyway.
    if metered:
        await credits.charge(user_id=user_id, model=model, tokens=usage.total)


@dataclass(slots=True)
class StreamAccumulator:
    """
    Folds provider stream chunks into a `Completion`.

    Tool-call deltas arrive fragmented and indexed — name in one chunk, argument
    JSON split across several more — so they are reassembled by index before
    being parsed.
    """

    content: str = ""
    thinking: str = ""
    #: Folded field-wise across every metadata frame. A provider may send usage
    #: once at the end (the common case) or incrementally; `TokenUsage.__add__`
    #: makes both correct without the accumulator knowing which it is getting.
    usage: TokenUsage = EMPTY_USAGE
    error: str | None = None
    #: HTTP status behind `error`, when the provider gave one.
    error_status: int | None = None
    #: Sources the provider cited, deduped across frames. Providers send these
    #: once at the end (Perplexity) or one annotation at a time (Responses), so
    #: folding is `merge_sources` rather than an append per frame.
    citations: list[dict[str, Any]] = field(default_factory=list)
    _partial_calls: dict[int, dict[str, Any]] = field(default_factory=dict)

    def add(self, chunk: dict[str, Any]) -> str:
        """Fold one chunk in. Returns its chunk type."""
        kind = chunk.get("type", "")

        match kind:
            case "content":
                self.content += chunk.get("content") or ""
            case "thinking":
                self.thinking += chunk.get("content") or ""
            case "tool_calls":
                self._add_tool_call_deltas(chunk.get("tool_calls") or [])
            case "metadata":
                if raw_usage := chunk.get("usage"):
                    # The convention travels on the frame: by here the handler
                    # that knows it is long out of scope, and reading an
                    # inclusive payload as exclusive double-counts every cached
                    # token without erroring. See `llm/usage.py`.
                    self.usage += normalize_usage(
                        raw_usage,
                        chunk.get("usage_convention") or DEFAULT_CONVENTION,
                    )
            case "error":
                self.error = chunk.get("message") or "Unknown provider error"
                self.error_status = chunk.get("status")
            case "citations":
                self.citations = merge_sources(
                    self.citations, chunk.get("citations") or ()
                )

        return kind

    def actionable_error(
        self, provider: str, model: str = "",
    ) -> LLMUserActionable | None:
        """The user-fixable problem behind this stream's error, if it was one.

        Named for what it selects rather than for billing: a retired model is
        as much the user's to fix as an empty balance, and both have to be
        raised rather than rendered as the assistant's reply.
        """
        if not self.error:
            return None
        return classify_provider_error(self.error_status, self.error, provider, model)

    def _add_tool_call_deltas(self, deltas: Iterable[dict]) -> None:
        for delta in deltas:
            index = delta.get("index", 0)
            slot = self._partial_calls.setdefault(
                index, {"id": None, "function": {"name": "", "arguments": ""}}
            )
            if delta_id := delta.get("id"):
                slot["id"] = delta_id
            function = delta.get("function") or {}
            slot["function"]["name"] += function.get("name") or ""
            slot["function"]["arguments"] += function.get("arguments") or ""

    @property
    def tokens(self) -> int:
        """Total tokens folded so far.

        Kept as a read-only view over `usage` rather than a second counter, so
        the breakdown and the total can never disagree — which is precisely
        how `credits_used` and `tokens_used` came to say different things.
        """
        return self.usage.total

    def partial_calls(self) -> list[tuple[int, str | None, str, str]]:
        """The tool calls streamed so far, as `(index, id, name, raw arguments)`
        in index order. A call is still being written until a higher index has
        begun or its arguments close as a JSON object; the caller decides which
        (`chat/turn/speculation.py`)."""
        return [
            (index, slot["id"], slot["function"]["name"], slot["function"]["arguments"])
            for index, slot in sorted(self._partial_calls.items())
        ]

    @property
    def has_tool_calls(self) -> bool:
        return any(
            slot["function"]["name"].strip() for slot in self._partial_calls.values()
        )

    def finish(self) -> Completion:
        ordered = [self._partial_calls[i] for i in sorted(self._partial_calls)]
        return Completion(
            content=self.content,
            thinking=self.thinking,
            tool_calls=to_tool_calls(ordered),
            usage=self.usage,
            tokens=self.usage.total,
            citations=tuple(self.citations),
        )