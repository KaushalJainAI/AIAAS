"""
The OpenAI-protocol providers, declared rather than implemented.

Each class below used to be 300–650 lines of hand-written HTTP in
`llm_nodes.py`. The protocol now lives once in `openai_compatible.py`; what
remains here is the part that genuinely differs between providers — where the
endpoint is, what the models are called, and the handful of real behavioural
deviations, each of which is an explicit override rather than an accident of
copy-paste.

Ollama is the one supported provider that does not belong here: it posts to
`/api/chat` and streams bare JSON rather than `choices[].delta`, so forcing it
onto this base would mean overriding every method the base defines — which is
the signal that a shared base is the wrong tool. It stays in `llm_nodes.py`.

The supported set itself is `llm.providers.SUPPORTED_PROVIDERS`; models from
providers no longer listed here are reached through OpenRouter.
"""
from __future__ import annotations

import logging

from .openai_compatible import OpenAICompatibleLLMNode

logger = logging.getLogger(__name__)


class OpenAINode(OpenAICompatibleLLMNode):
    """OpenAI GPT models."""

    node_type = "openai"
    name = "OpenAI"
    description = "Generate text using OpenAI GPT models"

    provider_slug = "openai"
    api_label = "OpenAI"
    base_url = "https://api.openai.com/v1"
    # The last-resort id for a call that names no model. Was `gpt-5.6-luna`,
    # retired 2026-09-28 — so this default pointed at a model the seed had
    # deactivated, and a call reaching here without a model id would have
    # failed on a 404 from OpenAI rather than on anything of ours. `gpt-6-luna`
    # is the same tier at half the price ($0.10/$0.50 vs $0.20/$1.20) and the
    # same 1.05M context.
    default_model = "gpt-6-luna"
    image_endpoint = "https://api.openai.com/v1/images/generations"
    #: OpenAI routes requests by a prefix hash combined with this key, so one
    #: conversation's calls land on the machine that already holds its prefix.
    cache_key_field = "prompt_cache_key"



# Anthropic's prompt cache: a cache read costs about a tenth of fresh input, but
# only a prefix that is identical up to a breakpoint can be read back. Our
# system prompt is session-stable (H-079: per-turn facts ride a trailing system
# message instead), so the prefix is worth caching. The trailing context message
# is volatile, so the moving breakpoint goes on the last settled message before
# it, and the next turn reads everything up to that point from cache. Two of
# Anthropic's four breakpoints are used: the system prompt (the tool definitions
# come before it in Anthropic's cache order, so they are covered too) and the
# last non-system message. OpenAI and DeepSeek cache automatically and need no
# marks, so only `anthropic/` models get them.
_EPHEMERAL = {"type": "ephemeral"}


def _marked(message: dict) -> dict | None:
    """A copy of `message` carrying a cache breakpoint, or None if its content
    has no text to put the mark on (a list with no text part, or a non-text
    shape)."""
    content = message.get("content")
    if isinstance(content, str):
        part = {"type": "text", "text": content, "cache_control": dict(_EPHEMERAL)}
        return {**message, "content": [part]}
    if isinstance(content, list):
        for i in range(len(content) - 1, -1, -1):
            part = content[i]
            if isinstance(part, dict) and part.get("type") == "text":
                parts = list(content)
                parts[i] = {**part, "cache_control": dict(_EPHEMERAL)}
                return {**message, "content": parts}
    return None


def _with_cache_breakpoints(messages: list[dict]) -> list[dict]:
    """Return `messages` with Anthropic cache breakpoints on at most two messages.

    (a) the first `system` message; (b) the last non-system message with
    content, walking backwards past a trailing volatile system message and past
    assistant turns with no content. The caller's list and dicts are never
    mutated: changed messages are replaced by copies.

    (b) never has role `system`, so it can never be the same message as (a).
    """
    out = list(messages)
    system_at = next(
        (i for i, m in enumerate(out) if m.get("role") == "system"), None,
    )
    if system_at is not None:
        marked = _marked(out[system_at])
        if marked is not None:
            out[system_at] = marked
    for i in range(len(out) - 1, -1, -1):
        message = out[i]
        if message.get("role") == "system" or not message.get("content"):
            continue
        marked = _marked(message)
        if marked is not None:
            out[i] = marked
            break
    return out


class OpenRouterNode(OpenAICompatibleLLMNode):
    """OpenRouter — one key, many upstream models."""

    node_type = "openrouter"
    name = "OpenRouter"
    description = "Access many model providers through a single OpenRouter key"

    provider_slug = "openrouter"
    api_label = "OpenRouter"
    base_url = "https://openrouter.ai/api/v1"
    default_model = "nvidia/nemotron-3.5-lightning:free"
    image_endpoint = "https://openrouter.ai/api/v1/images/generations"
    #: OpenRouter attributes traffic by referer/title for its dashboard and
    #: rate-limit tiers; requests without them are treated as anonymous.
    extra_headers = {
        "HTTP-Referer": "https://aiaas.local",
        "X-Title": "AIAAS Workflow",
    }
    default_temperature = 0.3
    #: Sticky routing (2026-12-09). OpenRouter spreads one model over several
    #: upstream providers, and each keeps its own cache. Without a session id
    #: it pins a conversation to one upstream only after a cache hit, so a
    #: conversation whose first calls landed on different upstreams never got
    #: one: the likeliest reason for `cached=0` on every production call
    #: (2026-09-18; our own prefix was shown stable by
    #: `chat/tests/test_prompt_prefix.py`). With it, the key decides the
    #: upstream from the first request. Not yet confirmed on a live call.
    cache_key_field = "session_id"

    #: Kept as a class attribute because the 404-retry path below and existing
    #: callers both reference it by name.
    #: Was `nvidia/nemotron-3-super-120b-a12b:free`, which OpenRouter dropped
    #: from /v1/models on 2026-11-10. Lightning is the free 1M-context tier in
    #: the same family, so a 404 retry still lands on a model that exists.
    FALLBACK_MODEL = "nvidia/nemotron-3.5-lightning:free"

    def reasoning_payload(self, effort):
        """OpenRouter wraps the level in a `reasoning` object.

        Which is what makes it the one provider that can express the bottom of
        the ladder honestly: `{"enabled": False}` is a real "do not think"
        instruction, where OpenAI's vocabulary has no such rung and the base
        class has to degrade `none` to `minimal`. Worth the override for that
        alone — the routed model is often the same checkpoint either way, and
        the difference is entirely in what we are able to ask for.
        """
        from llm import effort as effort_levels

        level = effort_levels.normalize(effort)
        if level is None:
            return {}
        if level == "none":
            return {"reasoning": {"enabled": False}}
        return {"reasoning": {"effort": level}}

    def chat_payload(self, *, model, messages, config, stream):
        from .openai_compatible import num
        if str(model or "").lower().startswith("anthropic/"):
            messages = _with_cache_breakpoints(messages)
        payload = super().chat_payload(
            model=model, messages=messages, config=config, stream=stream,
        )
        payload["top_p"] = num(config.get("top_p"), 1.0)
        # Asks OpenRouter to return what it actually charged, plus the cache
        # split, in its usage object. Without it the response carries token
        # counts only and every cost downstream is our own estimate against a
        # price table that goes stale the day a model is repriced upstream —
        # while OpenRouter, the party doing the billing, knew the real number
        # all along. `usage.reported_cost_usd` wins over the estimate in
        # `pricing.cost_for_usage` for exactly this reason.
        payload["usage"] = {"include": True}
        return payload


class NvidiaNode(OpenAICompatibleLLMNode):
    """NVIDIA NIM — optimised open models."""

    node_type = "nvidia"
    name = "NVIDIA NIM"
    description = "Generate text using NVIDIA NIM optimized models"

    provider_slug = "nvidia"
    api_label = "NVIDIA"
    base_url = "https://integrate.api.nvidia.com/v1"
    default_model = "nvidia/nemotron-3-super-120b-a12b"
    #: NIM serves text models only.
    image_endpoint = None
    #: NIM copied OpenAI's field name verbatim, so the inherited spelling is
    #: right. Which NIM-hosted models actually honour it is a per-model fact
    #: and lives in the catalogue (`AIModel.effort_levels`), not here: the
    #: endpoint accepts the field, and a row that does not declare a level
    #: never causes one to be sent.
    effort_field = "reasoning_effort"
