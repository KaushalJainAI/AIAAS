"""
On-demand connector tools for chat (orchestrator latency plan, Phase 7).

Chat used to send the schema of every tool of every connected account on every
call: with four Google connectors on, about a fifth of a one-line question's
12k-token prompt (production, 2026-09-18). With `CHAT_DEFERRED_CONNECTOR_TOOLS`
on, chat is shown the connections by name instead (a line in the per-turn
context update, never the system prompt, which must stay session-stable), and
calls `load_tools` for the ones it needs. From the next step on, their tools are
offered for the rest of the conversation.

The trade, stated: a turn that uses a connector pays one more model round trip;
a turn that does not (most of them) sends a smaller request. And loading changes
the tool list, which is part of the cached prefix, once per connection per
conversation; the list is then stable again because what is loaded is kept per
session (Redis, `LOADED_TTL`), not per turn. That is why it is off by default:
once prompt caching works, a stable full list may be cheaper than a smaller one
that moves. Turn it on only after measuring both (`[Latency] prompt=` and
`cached=` on fresh sessions, and an eval that uses connectors).

Both doors: what is not loaded is not offered (`get_available_tools`) and not
accepted (`execute_chat_tool` answers "load it first"). Loading never widens
reach: only a connection already live for this user (switched on, account
connected) can be loaded, and every check a connector tool met before still
runs when it is called. Agents are untouched; their connectors are a choice
made in the builder.

Warming: while nothing from an MCP server is loaded, the MCP listing (a
Redis/database read; listing never starts a connector) is started in the
background on the first pass instead of in front of it, and a later pass that
needs it takes the finished result.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict

from .registry import tool

logger = logging.getLogger(__name__)

#: How long a conversation keeps what it loaded: a day, like the archives a
#: conversation reads back. A lapsed entry costs one more `load_tools`.
LOADED_TTL = 24 * 3600
#: Most connections one call may load. Over it the call is refused, not cut.
MAX_NAMES = 10
#: Prefix of an MCP server's connection name (`mcp-<server id>`).
MCP_PREFIX = "mcp-"


def deferral_enabled() -> bool:
    from workflow_backend import thresholds

    return bool(thresholds.CHAT_DEFERRED_CONNECTOR_TOOLS)


def deferring(session_key: str | None) -> bool:
    """Whether this caller's connector tools wait for `load_tools`. Only a
    conversation can keep what it loaded, so no session means no deferral."""
    return bool(session_key) and deferral_enabled()


def _key(session_key: str) -> str:
    return f"chat:connections-loaded:{session_key}"


async def loaded(session_key: str | None) -> frozenset[str]:
    """The connection names this conversation has loaded."""
    if not session_key:
        return frozenset()
    from django.core.cache import cache

    try:
        value = await cache.aget(_key(session_key))
    except Exception:  # noqa: BLE001 — a cache outage costs a reload, not the turn
        logger.warning("[Connections] could not read loaded set", exc_info=True)
        return frozenset()
    return frozenset(value or ())


async def _mark_loaded(session_key: str, names: list[str]) -> None:
    from django.core.cache import cache

    current = set(await loaded(session_key)) | set(names)
    await cache.aset(_key(session_key), sorted(current), LOADED_TTL)


def mcp_name(server_id: int) -> str:
    return f"{MCP_PREFIX}{server_id}"


def connection_of(func_name: str) -> str | None:
    """The connection a tool belongs to, or None for a tool of no connection."""
    from .registry import connector_of

    if (slug := connector_of(func_name)) is not None:
        return slug
    try:
        from mcp_integration.tool_provider import decode_tool_name
    except Exception:  # noqa: BLE001
        return None
    decoded = decode_tool_name(func_name)
    return mcp_name(decoded[0]) if decoded is not None else None


async def live(user_id: int | None, memo: Dict[str, Any] | None = None) -> dict[str, str]:
    """`name -> label` for every connection live for this user: native cards by
    their slug, MCP servers as `mcp-<id>`. A failure answers "none"."""
    if not user_id:
        return {}
    from asgiref.sync import sync_to_async

    from . import live_connectors

    found: dict[str, str] = {}
    try:
        native = await live_connectors(user_id, memo)
        from mcp_integration.models import MCPServer

        names = dict(await sync_to_async(
            lambda: list(MCPServer.objects.filter(id__in=list(native.values()))
                         .values_list("id", "name")))())
        for slug, server_id in sorted(native.items()):
            found[slug] = names.get(server_id) or slug
    except Exception:  # noqa: BLE001
        logger.warning("[Connections] native connections unreadable", exc_info=True)
    try:
        from mcp_integration.client import get_servers_for_user
        from mcp_integration.models import MCPServer

        for server in await get_servers_for_user(user_id):
            if server.type == "native" or getattr(server, "kind", "mcp") in MCPServer.NON_MCP_KINDS:
                continue
            found[mcp_name(server.id)] = server.name
    except Exception:  # noqa: BLE001
        logger.warning("[Connections] MCP connections unreadable", exc_info=True)
    return found


async def context_block(user_id: int | None, session_key: str | None) -> str:
    """The per-turn line naming the connections not loaded yet, or ''."""
    if not deferring(session_key):
        return ""
    available = await live(user_id)
    done = await loaded(session_key)
    waiting = [(n, label) for n, label in available.items() if n not in done]
    if not waiting:
        return ""
    listed = ", ".join(f"{name} ({label})" if label != name else name
                       for name, label in waiting)
    return (
        "### CONNECTIONS ###\n"
        f"- Connected, tools not loaded yet: {listed}.\n"
        "- To use one, call `load_tools` with its name first (several at once if "
        "you need several). Its tools are offered from your next step on, for the "
        "rest of this conversation."
    )


async def refusal_for(func_name: str, context: Dict[str, Any]) -> str | None:
    """The accept door: an error when `func_name` belongs to a connection this
    conversation has not loaded, else None."""
    session_key = context.get("session_id")
    if not deferring(session_key):
        return None
    name = connection_of(func_name)
    if name is None or name in await loaded(session_key):
        return None
    return (
        f"Error: '{func_name}' belongs to the '{name}' connection, which is not "
        f"loaded in this conversation. Call load_tools with names=['{name}'] "
        f"first, then call the tool again."
    )


@tool({
    "type": "function",
    "function": {
        "name": "load_tools",
        "description": (
            "Load the tools of connected accounts listed under CONNECTIONS (for "
            "example Gmail or Google Drive), so you can use them from your next "
            "step on. Pass the names exactly as listed."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": MAX_NAMES,
                    "description": "Connection names from the CONNECTIONS list.",
                },
            },
            "required": ["names"],
            "additionalProperties": False,
        },
    },
}, requires="deferred", parallel=True, effect="read")
async def load_tools(args: Dict, context: Dict) -> str:
    names = args.get("names")
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        return "Error: names must be a non-empty list of connection names."
    if len(names) > MAX_NAMES:
        return f"Error: at most {MAX_NAMES} connections per call; ask for fewer."
    session_key = context.get("session_id")
    if not deferring(session_key):
        return json.dumps({"loaded": {}, "note": "Every connected tool is already offered."})

    user_id = context.get("user_id")
    available = await live(user_id)
    wanted = [n.strip() for n in names]
    known = [n for n in wanted if n in available]
    unknown = [n for n in wanted if n not in available]
    if known:
        await _mark_loaded(session_key, known)

    from . import _mcp_name_reads, chat_orchestrator_allowed, disabled_tools_for
    from .registry import connector_tool_names

    disabled = await disabled_tools_for(user_id)
    listing: dict[str, list[str]] = {}
    for name in known:
        if name.startswith(MCP_PREFIX):
            try:
                from mcp_integration.tool_provider import MCPToolProvider

                descriptors = await MCPToolProvider.get_openai_tool_descriptors(
                    user_id, server_ids=[int(name[len(MCP_PREFIX):])])
            except Exception:  # noqa: BLE001
                descriptors = []
            listing[name] = sorted(
                d["function"]["name"] for d in descriptors
                if _mcp_name_reads(d.get("function", {}).get("name", "")))
        else:
            listing[name] = sorted(
                t for t in connector_tool_names(name)
                if t not in disabled and chat_orchestrator_allowed(t))
    result: dict[str, Any] = {"loaded": listing}
    if unknown:
        result["unknown"] = unknown
        result["available"] = sorted(available)
    result["note"] = "Loaded tools are offered from your next step on."
    return json.dumps(result)
