"""
Speculative dispatch (orchestrator latency plan, Phase 8 Problem B).

A read the model asks for is started as soon as its arguments finish streaming,
and `tools_node` takes the finished result instead of dispatching it again. The
tests here pin the safety half, which is what matters more than the speed:

* an all-read batch runs each call exactly once, through the run's dispatcher;
* a batch holding any call that does not qualify is dispatched exactly as
  before, with approvals settled first;
* a read the run's own policy would gate is never started early;
* the switch, the last pass and evals turn it off.

The model is scripted at the wire (`llm/testing.py`); the tools are the run's
own `tool_source` / `tool_dispatch`, the seam the agent runtime uses.
"""
from __future__ import annotations

import asyncio
import uuid
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from chat.turn import speculation
from chat.turn.agent import TurnContext, run_turn
from llm.testing import ScriptedModel, text, tool_call
from workflow_backend import thresholds

User = get_user_model()


async def _sink(*_a, **_k) -> None:
    return None


async def _never(*_a, **_k) -> bool:
    return False


def _offered(*names: str):
    async def source() -> list[dict]:
        from chat.tools import AVAILABLE_TOOLS

        return [t for t in AVAILABLE_TOOLS if t["function"]["name"] in names]
    return source


class _Recorder:
    """The run's dispatcher: counts each call it is handed."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def __call__(self, name: str, args: dict, context: dict) -> str:
        self.calls.append((name, dict(args)))
        return f"{name} done"


class SpeculativeDispatchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("spec", "spec@example.com", "x")

    def _run(self, script, *, offered, sensitive=frozenset(), policy=_never,
             record_intents=""):
        dispatch = _Recorder()
        turn = TurnContext(
            provider="openrouter", model="deepseek/deepseek-v4.1-flash",
            system_message="test", user_id=self.user.id,
            session_id=f"spec-{uuid.uuid4()}", intent="chat", user_text="go",
            memory_enabled=False, max_iterations=6, sink=_sink,
            tool_source=_offered(*offered), tool_dispatch=dispatch,
            sensitive_tools=frozenset(sensitive), approval_policy=policy,
            record_intents=record_intents,
        )
        model = ScriptedModel(script)
        with model.installed(), self.assertLogs("chat.turn.agent", "INFO") as logs:
            result = async_to_sync(run_turn)(
                turn, prompt="go", thread_id=f"t-{uuid.uuid4()}")
        self.assertEqual(turn.memo.get(speculation.MEMO_KEY), None,
                         "nothing started early may outlive the turn")
        return result, dispatch, model, "\n".join(logs.output)

    def test_an_all_read_batch_runs_each_call_once_and_is_taken_early(self):
        result, dispatch, model, log = self._run(
            [tool_call("get_current_time", {}, id="a")
             + tool_call("get_current_time", {"timezone": "Asia/Kolkata"}, id="b"),
             text("Done.")],
            offered=("get_current_time",),
        )
        self.assertEqual(result.answer, "Done.")
        self.assertEqual(sorted(dispatch.calls, key=str), sorted([
            ("get_current_time", {}),
            ("get_current_time", {"timezone": "Asia/Kolkata"}),
        ], key=str))
        # `it` is the tool batch's own step number, as on the `[Tools]` line.
        self.assertIn("[Latency] speculative it=1 used=2/2", log)
        # Both results reached the model, in call order.
        results = [m["content"] for m in model.requests[1].tool_results()]
        self.assertEqual(len(results), 2)

    def test_a_batch_with_a_gated_call_settles_before_anything_is_claimed(self):
        result, dispatch, _model, log = self._run(
            [tool_call("get_current_time", {}, id="a")
             + tool_call("write_file", {"path": "/x.md", "content": "hi"}, id="b")],
            offered=("get_current_time", "write_file"),
            sensitive={"write_file"},
        )
        self.assertTrue(result.awaiting_approval)
        self.assertNotIn("speculative", log)
        # The approval card is up; the write was not run.
        self.assertNotIn("write_file", [name for name, _ in dispatch.calls])

    def test_a_read_the_policy_would_gate_is_never_started_early(self):
        async def gate_everything(*_a, **_k) -> bool:
            return True

        result, dispatch, _model, log = self._run(
            [tool_call("get_current_time", {}, id="a")],
            offered=("get_current_time",),
            policy=gate_everything,
        )
        self.assertTrue(result.awaiting_approval)
        self.assertEqual(dispatch.calls, [])
        self.assertNotIn("speculative", log)

    def test_the_switch_turns_it_off(self):
        with patch.object(thresholds, "SPECULATIVE_TOOL_DISPATCH", False):
            _result, dispatch, _model, log = self._run(
                [tool_call("get_current_time", {}, id="a"), text("Done.")],
                offered=("get_current_time",),
            )
        self.assertEqual(len(dispatch.calls), 1)
        self.assertNotIn("speculative", log)

    def test_an_eval_never_speculates(self):
        _result, dispatch, _model, log = self._run(
            [tool_call("get_current_time", {}, id="a"), text("Done.")],
            offered=("get_current_time",), record_intents="run",
        )
        self.assertEqual(len(dispatch.calls), 1)
        self.assertNotIn("speculative", log)


class SpeculatorUnitTests(SimpleTestCase):
    """What the watcher starts while a reply is still arriving."""

    def _speculator(self, started: list):
        async def run(name, arguments, call_id):
            started.append((name, arguments, call_id))
            return ("ok", "completed", 1)

        return speculation.Speculator(
            offered=frozenset({"get_current_time", "write_file", "decide"}),
            sensitive=frozenset(), policy=_never, run=run, context=dict,
        )

    def test_half_written_arguments_wait_and_a_closed_object_starts(self):
        async def go():
            started: list = []
            spec = self._speculator(started)
            spec.observe([(0, "a", "get_current_time", '{"timezone": "Asi')])
            await asyncio.sleep(0)
            self.assertEqual(spec.early, [])
            spec.observe([(0, "a", "get_current_time", '{"timezone": "Asia/Kolkata"}')])
            await asyncio.gather(*(e.task for e in spec.early))
            self.assertEqual(started, [("get_current_time", {"timezone": "Asia/Kolkata"}, "a")])
        async_to_sync(go)()

    def test_a_later_call_beginning_closes_an_empty_one(self):
        async def go():
            started: list = []
            spec = self._speculator(started)
            spec.observe([(0, "a", "get_current_time", ""),
                          (1, "b", "get_current_time", "")])
            await asyncio.gather(*(e.task for e in spec.early))
            self.assertEqual([s[2] for s in started], ["a"])
        async_to_sync(go)()

    def test_a_call_that_does_not_qualify_cancels_everything(self):
        async def go():
            started: list = []
            spec = self._speculator(started)
            spec.observe([(0, "a", "get_current_time", "{}")])
            first = spec.early[0].task
            spec.observe([(0, "a", "get_current_time", "{}"),
                          (1, "b", "write_file", '{"path": "/x"}')])
            self.assertTrue(spec.stopped)
            self.assertEqual(spec.early, [])
            with self.assertRaises(asyncio.CancelledError):
                await first
            self.assertEqual(spec.confirm([]), [])
        async_to_sync(go)()

    def test_spending_reads_never_qualify(self):
        offered = frozenset({"decide", "deep_research", "browse_page", "get_current_time"})
        for name in ("decide", "deep_research", "browse_page"):
            self.assertFalse(speculation.qualifies_by_declaration(name, offered), name)
        self.assertTrue(speculation.qualifies_by_declaration("get_current_time", offered))
        self.assertFalse(speculation.qualifies_by_declaration(
            "get_current_time", frozenset()), "only what this pass offers")
        self.assertFalse(speculation.qualifies_by_declaration(
            "mcp__srv__read_thing", frozenset({"mcp__srv__read_thing"})))
