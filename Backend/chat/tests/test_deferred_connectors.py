"""
On-demand connector tools in chat (orchestrator latency plan, Phase 7).

With `CHAT_DEFERRED_CONNECTOR_TOOLS` on, a connected account's tools are neither
offered nor accepted until the conversation loads them with `load_tools`, and
the connections are named in the per-turn context update instead. Off (the
default), nothing changes. Loading never widens reach: only a live connection
loads, and what it loads is per conversation.
"""
from __future__ import annotations

import json
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chat.tools import connections, execute_chat_tool, get_available_tools
from mcp_integration.tests.test_native_connectors import connect_google, names
from workflow_backend import thresholds


def _offered(user_id, session="s1", memo=None):
    return names(async_to_sync(get_available_tools)(
        user_id, session_key=session, mcp_memo=memo))


class DeferredConnectorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="deferred", password="x")
        connect_google(self.user)
        on = patch.object(thresholds, "CHAT_DEFERRED_CONNECTOR_TOOLS", True)
        on.start()
        self.addCleanup(on.stop)

    def _load(self, *wanted, session="s1"):
        out = async_to_sync(execute_chat_tool)(
            "load_tools", {"names": list(wanted)},
            {"user_id": self.user.id, "session_id": session})
        return json.loads(out)

    def test_off_by_default_changes_nothing(self):
        with patch.object(thresholds, "CHAT_DEFERRED_CONNECTOR_TOOLS", False):
            offered = _offered(self.user.id)
            block = async_to_sync(connections.context_block)(self.user.id, "s1")
        self.assertIn("gmail_search_threads", offered)
        self.assertNotIn("load_tools", offered)
        self.assertEqual(block, "")

    def test_connector_tools_wait_and_the_connections_are_named(self):
        offered = _offered(self.user.id)
        self.assertNotIn("gmail_search_threads", offered)
        self.assertIn("load_tools", offered)
        self.assertIn("get_current_time", offered, "built-ins are untouched")
        block = async_to_sync(connections.context_block)(self.user.id, "s1")
        self.assertIn("### CONNECTIONS ###", block)
        self.assertIn("gmail", block)

    def test_an_unloaded_connection_is_refused_at_dispatch(self):
        with patch("chat.tools.google.client._send") as send:
            out = async_to_sync(execute_chat_tool)(
                "gmail_list_labels", {}, {"user_id": self.user.id, "session_id": "s1"})
        self.assertIn("load_tools", out)
        send.assert_not_called()

    def test_loading_offers_its_tools_for_this_conversation_only(self):
        result = self._load("gmail")
        self.assertIn("gmail_search_threads", result["loaded"]["gmail"])
        self.assertNotIn("gmail_send_message", result["loaded"]["gmail"],
                         "chat still holds reads only")
        self.assertIn("gmail_search_threads", _offered(self.user.id))
        self.assertNotIn("calendar_list_events", _offered(self.user.id),
                         "only what was asked for")
        self.assertNotIn("gmail_search_threads", _offered(self.user.id, session="s2"))
        block = async_to_sync(connections.context_block)(self.user.id, "s1")
        self.assertNotIn("gmail (", block)

    def test_a_connection_that_is_not_live_cannot_be_loaded(self):
        result = self._load("slack", "gmail")
        self.assertEqual(result["unknown"], ["slack"])
        self.assertIn("gmail", result["available"])
        self.assertNotIn("slack", async_to_sync(connections.loaded)("s1"))

    def test_an_oversized_request_is_refused_not_cut(self):
        out = async_to_sync(execute_chat_tool)(
            "load_tools", {"names": [f"c{i}" for i in range(connections.MAX_NAMES + 1)]},
            {"user_id": self.user.id, "session_id": "s1"})
        self.assertTrue(out.startswith("Error"))

    def test_no_session_means_no_deferral(self):
        offered = names(async_to_sync(get_available_tools)(self.user.id))
        self.assertIn("gmail_search_threads", offered)
        self.assertNotIn("load_tools", offered)

    def test_mcp_listing_is_started_beside_the_first_pass_not_before_it(self):
        memo: dict = {}

        from mcp_integration.tool_provider import encode_tool_name

        tool_name = encode_tool_name(7, "list_things")

        async def listing(user_id):
            return [{"type": "function", "function": {"name": tool_name}}]

        with patch("chat.tools._read_mcp_descriptors", listing):
            async def first_then_load():
                first = await get_available_tools(self.user.id, session_key="s1", mcp_memo=memo)
                started = "mcp_descriptors:warming" in memo
                await connections._mark_loaded("s1", [connections.mcp_name(7)])
                later = await get_available_tools(self.user.id, session_key="s1", mcp_memo=memo)
                return names(first), started, names(later)

            first, started, later = async_to_sync(first_then_load)()
        self.assertTrue(started)
        self.assertNotIn(tool_name, first)
        self.assertIn(tool_name, later)
