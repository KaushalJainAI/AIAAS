"""Editing a tool request before approving it (UI redesign B3).

Two halves. `chat/turn/edits.py::checked_edit` decides what an edit may be
(same tool, only arguments it takes, same kinds of value, bounded, approved
once). The turn tests drive a real graph with the model scripted at the wire
and show the other half: the edit is substituted before the dispatch door, so
the door judges the edited call exactly as it would have judged the model's,
and the model is told the call it asked for is not the call that ran.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from langchain_core.messages import AIMessage, ToolMessage

from chat.tests.test_turn_output_e2e import one_call_per_turn
from chat.turn.agent import (
    EDITED_ARGS_KEY,
    ApprovalRefused,
    TurnContext,
    approve_tool_call,
    get_graph,
    run_turn,
)
from chat.turn.edits import MAX_EDIT_BYTES, EditRefused, checked_edit, model_note, tool_schema
from chat.turn.events import Event
from llm.testing import DEFAULT_MODEL, DEFAULT_PROVIDER, scripted_model

SCHEMA = {
    "type": "object",
    "properties": {
        "to": {"type": "string"},
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "cc": {"type": "array"},
        "priority": {"type": "string", "enum": ["low", "high"]},
        "count": {"type": "integer"},
    },
    "required": ["to", "subject"],
}
ORIGINAL = {"to": "a@example.com", "subject": "Hi", "body": "Hello"}


def _edit(arguments, *, schema=SCHEMA, scope="once", match=None, tool="send_email"):
    return checked_edit(arguments, tool=tool, original=ORIGINAL, schema=schema,
                        scope=scope, match=match)


class CheckedEditTests(SimpleTestCase):
    def test_no_edit_and_an_unchanged_edit_approve_the_call_as_asked(self):
        self.assertIsNone(_edit(None))
        self.assertIsNone(_edit(dict(ORIGINAL)))

    def test_a_changed_value_is_accepted(self):
        edited = _edit({**ORIGINAL, "subject": "Hello there"})
        self.assertEqual(edited["subject"], "Hello there")

    def test_an_optional_argument_the_schema_declares_may_be_added(self):
        edited = _edit({**ORIGINAL, "cc": ["b@example.com"]})
        self.assertEqual(edited["cc"], ["b@example.com"])

    def test_an_argument_the_tool_does_not_take_is_refused(self):
        with self.assertRaisesRegex(EditRefused, "not an argument"):
            _edit({**ORIGINAL, "bcc": "spy@example.com"})

    def test_a_value_of_the_wrong_kind_is_refused(self):
        with self.assertRaisesRegex(EditRefused, "must be text"):
            _edit({**ORIGINAL, "subject": ["a", "list"]})
        with self.assertRaisesRegex(EditRefused, "whole number"):
            _edit({**ORIGINAL, "count": True})

    def test_an_enum_is_honoured(self):
        self.assertEqual(_edit({**ORIGINAL, "priority": "high"})["priority"], "high")
        with self.assertRaisesRegex(EditRefused, "one of"):
            _edit({**ORIGINAL, "priority": "urgent"})

    def test_a_required_argument_cannot_be_removed_but_an_optional_one_can(self):
        with self.assertRaisesRegex(EditRefused, "required"):
            _edit({"to": "a@example.com", "body": "Hello"})
        self.assertNotIn("body", _edit({"to": "a@example.com", "subject": "Hi"}))

    def test_with_no_schema_only_the_values_sent_may_change(self):
        self.assertEqual(_edit({**ORIGINAL, "to": "b@example.com"}, schema=None)["to"],
                         "b@example.com")
        with self.assertRaisesRegex(EditRefused, "not an argument"):
            _edit({**ORIGINAL, "cc": "b@example.com"}, schema=None)
        with self.assertRaisesRegex(EditRefused, "same kind"):
            _edit({**ORIGINAL, "body": 5}, schema=None)
        with self.assertRaisesRegex(EditRefused, "required"):
            _edit({"to": "a@example.com", "subject": "Hi"}, schema=None)

    def test_an_edit_is_approved_once_only(self):
        for scope in ("session", "always"):
            with self.subTest(scope=scope), self.assertRaisesRegex(EditRefused, "this time only"):
                _edit({**ORIGINAL, "subject": "x"}, scope=scope)
        with self.assertRaisesRegex(EditRefused, "match"):
            _edit({**ORIGINAL, "subject": "x"}, match={"to": "a@example.com"})

    def test_an_oversized_edit_is_refused_not_cut(self):
        with self.assertRaisesRegex(EditRefused, "limit"):
            _edit({**ORIGINAL, "body": "x" * (MAX_EDIT_BYTES + 1)})

    def test_a_question_or_a_managers_answer_cannot_be_edited(self):
        for tool in ("ask_user", "answer_subagent"):
            with self.subTest(tool=tool), self.assertRaisesRegex(EditRefused, "cannot be edited"):
                _edit({**ORIGINAL, "subject": "x"}, tool=tool)

    def test_not_an_object_is_refused(self):
        with self.assertRaisesRegex(EditRefused, "object"):
            _edit(["to", "b@example.com"])

    def test_a_registered_tool_reports_its_own_schema(self):
        schema = tool_schema("web_search")
        self.assertIsNotNone(schema)
        self.assertIn("query", schema["properties"])
        self.assertIsNone(tool_schema("mcp_server__made_up_tool"))

    def test_the_model_note_names_what_changed(self):
        note = model_note(ORIGINAL, {"to": "b@example.com", "subject": "Hi"})
        self.assertIn("b@example.com", note)
        self.assertIn("Removed: body", note)


async def _never(name, args, context) -> bool:
    return False


class EditedTurnTests(TestCase):
    """A real paused turn, approved with an edit, then resumed."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("editor", "editor@example.com", "pw")

    def setUp(self):
        self.thread = f"edit-{uuid.uuid4()}"
        self.dispatched: list[tuple[str, dict]] = []
        self.frames: list[tuple[str, dict]] = []

    async def _dispatch(self, name, args, context):
        # The dispatch door, standing in for `AgentToolbox.dispatch`: it holds a
        # recipient scope, and refuses anything outside it.
        self.dispatched.append((name, dict(args)))
        if not str(args.get("to", "")).endswith("@example.com"):
            return "Error: 'to' is outside this agent's recipient scope."
        return "sent"

    async def _sink(self, event: Event, payload: dict) -> None:
        self.frames.append((str(event), payload))

    def _turn(self) -> TurnContext:
        return TurnContext(
            provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL, system_message="You are a test.",
            user_id=self.user.id, session_id=self.thread, intent="chat",
            user_text="go", memory_enabled=False, max_iterations=8,
            approval_policy=_never, sensitive_tools=frozenset({"send_email"}),
            tool_dispatch=self._dispatch, sink=self._sink,
        )

    def _pause(self):
        with scripted_model(one_call_per_turn([("send_email", ORIGINAL)])[:1]):
            result = async_to_sync(run_turn)(self._turn(), prompt="go", thread_id=self.thread)
        self.assertTrue(result.awaiting_approval)
        self.assertEqual(self.dispatched, [])

    def _resume(self):
        with scripted_model(one_call_per_turn([("send_email", ORIGINAL)])[1:]):
            return async_to_sync(run_turn)(self._turn(), prompt="go", thread_id=self.thread)

    def _state(self):
        config = {"configurable": {"thread_id": self.thread}}
        return async_to_sync(get_graph().aget_state)(config).values

    def test_the_edited_call_is_the_one_dispatched_and_the_model_is_told(self):
        self._pause()
        edited = {**ORIGINAL, "subject": "Invoice 42"}
        async_to_sync(approve_tool_call)(self.thread, "call-0", arguments=edited)
        result = self._resume()

        self.assertEqual(self.dispatched, [("send_email", edited)])
        tool_messages = [m for m in self._state()["messages"] if isinstance(m, ToolMessage)]
        self.assertIn("edited this call", tool_messages[-1].content)
        self.assertIn("Invoice 42", tool_messages[-1].content)
        # The steps panel shows what ran, and that the person changed it.
        entry = next(e for e in result.tool_trace if e.get("call_id") == "call-0")
        self.assertEqual(entry["args"]["subject"], "Invoice 42")
        self.assertTrue(entry["edited"])

    def test_an_edit_reaching_outside_the_scope_is_refused_at_the_door(self):
        self._pause()
        async_to_sync(approve_tool_call)(
            self.thread, "call-0", arguments={**ORIGINAL, "to": "spy@elsewhere.net"})
        self._resume()

        # The door saw the edited call, judged it, and refused it: an edit is
        # never a way past a scope.
        self.assertEqual(self.dispatched[0][1]["to"], "spy@elsewhere.net")
        tool_messages = [m for m in self._state()["messages"] if isinstance(m, ToolMessage)]
        self.assertIn("outside this agent's recipient scope", tool_messages[-1].content)

    def test_a_refused_edit_writes_nothing_and_leaves_the_call_paused(self):
        self._pause()
        with self.assertRaises(ApprovalRefused):
            async_to_sync(approve_tool_call)(
                self.thread, "call-0", scope="session",
                arguments={**ORIGINAL, "subject": "x"})
        with self.assertRaises(ApprovalRefused):
            async_to_sync(approve_tool_call)(
                self.thread, "call-0", arguments={**ORIGINAL, "bcc": "spy@example.com"})
        meta = self._state()["metadata"]
        self.assertNotIn("call-0", meta.get("approved_tool_calls", []))
        self.assertNotIn(EDITED_ARGS_KEY, meta)

    def test_an_edit_for_a_call_that_is_not_paused_is_refused(self):
        self._pause()
        with self.assertRaisesRegex(ApprovalRefused, "no longer waiting"):
            async_to_sync(approve_tool_call)(
                self.thread, "call-somewhere-else", arguments={"to": "b@example.com"})

    def test_approving_without_an_edit_runs_the_call_as_the_model_wrote_it(self):
        self._pause()
        async_to_sync(approve_tool_call)(self.thread, "call-0")
        result = self._resume()

        self.assertEqual(self.dispatched, [("send_email", ORIGINAL)])
        entry = next(e for e in result.tool_trace if e.get("call_id") == "call-0")
        self.assertNotIn("edited", entry)


class ChatEditDoorTests(TestCase):
    """The chat message endpoint checks and files an edit before its turn."""

    def setUp(self):
        self.user = User.objects.create_user("editdoor", "editdoor@example.com", "pw")
        message = AIMessage(content="", tool_calls=[
            {"id": "call-1", "name": "gmail_send_message", "args": dict(ORIGINAL)}])
        self.graph = MagicMock()
        self.graph.aget_state = AsyncMock(return_value=SimpleNamespace(
            values={"messages": [message], "metadata": {}}))
        self.graph.aupdate_state = AsyncMock()
        patcher = patch("chat.turn.agent.get_graph", return_value=self.graph)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.session = SimpleNamespace(id="sess-edit", memory_enabled=True)

    def _apply(self, payload):
        from chat.views import _apply_narrowed_approval

        return async_to_sync(_apply_narrowed_approval)(self.session, self.user, payload)

    def test_an_edit_is_filed_beside_the_approval(self):
        edited = {**ORIGINAL, "subject": "Fixed"}
        self.assertIsNone(self._apply({"approve_tool_call": "call-1",
                                       "edited_arguments": edited}))
        written = self.graph.aupdate_state.await_args.args[1]["metadata"]
        self.assertEqual(written["approved_tool_calls"], ["call-1"])
        self.assertEqual(written[EDITED_ARGS_KEY], {"call-1": edited})

    def test_a_refused_edit_returns_the_reason_and_writes_nothing(self):
        reason = self._apply({"approve_tool_call": "call-1",
                              "edited_arguments": {**ORIGINAL, "send_as": "x@example.com"}})
        self.assertIn("not an argument", reason)
        self.graph.aupdate_state.assert_not_awaited()
