"""What a turn costs while it runs (B12), and part by part once it is saved.

`turn_usage` frames are driven through a real graph with the model scripted at
the wire, so the meter reads the usage the funnel actually accumulated. The
breakdown is pinned at the pipeline boundary, where `cost_usd` is written: the
parts must add up to it.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase

from chat.models import ChatSession
from chat.tests.test_turn_output_e2e import one_call_per_turn
from chat.turn.agent import TurnContext, TurnResult, run_turn
from chat.turn.events import Event
from chat.turn.pipeline import TurnRequest, run_chat_turn
from llm.models import AIModel, AIProvider
from llm.testing import DEFAULT_MODEL, DEFAULT_PROVIDER, scripted_model, text, tool_call, usage
from llm.usage import normalize


def _price_the_test_model() -> None:
    provider, _ = AIProvider.objects.update_or_create(
        slug=DEFAULT_PROVIDER, defaults={"name": "OpenRouter"})
    AIModel.objects.update_or_create(
        provider=provider, value=DEFAULT_MODEL,
        defaults={"name": "Test", "input_price_per_million": Decimal("1.0000"),
                  "output_price_per_million": Decimal("2.0000")},
    )


async def _never(name, args, context) -> bool:
    return False


class LiveTurnCostTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("meter", "meter@example.com", "pw")
        _price_the_test_model()
        self.frames: list[dict] = []

    async def _sink(self, event: Event, payload: dict) -> None:
        if event == Event.TURN_USAGE:
            self.frames.append(payload)

    def _turn(self, *, approval_queue: bool = False) -> TurnContext:
        async def dispatch(name, args, context):
            return "ok"

        return TurnContext(
            provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL, system_message="You are a test.",
            user_id=self.user.id, session_id="meter-thread", intent="chat",
            user_text="go", memory_enabled=False, max_iterations=8,
            approval_policy=_never, tool_dispatch=dispatch, sink=self._sink,
            approval_queue=approval_queue,
        )

    def test_every_model_call_reports_the_whole_turn_so_far(self):
        script = [
            tool_call("web_search", {"query": "x"}, id="call-0"),
            text("all done", usage=usage(400, 100)),
        ]
        with scripted_model(script):
            result = async_to_sync(run_turn)(self._turn(), prompt="go", thread_id="meter-1")

        self.assertEqual(len(self.frames), 2)
        first, last = self.frames
        # Cumulative, never a delta: the last frame is the turn's whole spend.
        self.assertGreater(last["tokens"], first["tokens"])
        self.assertEqual(last["tokens"], result.tokens)
        self.assertEqual(last["cost_source"], "estimated")
        self.assertGreater(Decimal(last["cost_usd"]), Decimal(first["cost_usd"]))

    def test_an_agent_run_is_not_metered_on_the_chat_wire(self):
        with scripted_model(one_call_per_turn([("web_search", {"query": "x"})])):
            async_to_sync(run_turn)(
                self._turn(approval_queue=True), prompt="go", thread_id="meter-2")
        self.assertEqual(self.frames, [])


class CostBreakdownTests(TestCase):
    """`metadata.cost_breakdown` on the saved reply: the parts of `cost_usd`."""

    def setUp(self):
        self.user = User.objects.create_user("parts", "parts@example.com", "pw")
        _price_the_test_model()
        self.session = ChatSession.objects.create(
            user=self.user, title="Parts", llm_provider=DEFAULT_PROVIDER, llm_model=DEFAULT_MODEL)
        self._patch("chat.tools.get_available_tools", self._no_tools)

    def _patch(self, target: str, replacement: Any) -> Any:
        patcher = patch(target, replacement)
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    @staticmethod
    async def _no_tools(*_args, **_kwargs) -> list[dict]:
        return []

    @staticmethod
    async def _sink(*_args, **_kwargs) -> None:
        return None

    def _turn(self, result: TurnResult, follow_up_usage=None):
        async def follow_ups(*_args, usage_sink=None, **_kwargs):
            if usage_sink is not None and follow_up_usage is not None:
                usage_sink.append(follow_up_usage)
            return []

        self._patch("chat.turn.agent.suggest_follow_ups", follow_ups)
        self._patch("chat.turn.agent.run_turn", AsyncMock(return_value=result))
        outcome = async_to_sync(run_chat_turn)(
            session=self.session, user=self.user,
            request=TurnRequest.parse({"content": "hello"}), sink=self._sink,
        )
        return outcome.assistant_message

    def test_the_parts_add_up_to_the_message_cost(self):
        answer = normalize({"prompt_tokens": 1_000_000, "completion_tokens": 0})
        follow = normalize({"prompt_tokens": 0, "completion_tokens": 500_000})
        message = self._turn(
            TurnResult(answer="Done.", usage=answer, tokens=1_000_000,
                       metadata={"tool_costs": [{"tool": "generate_image",
                                                 "cost_usd": "0.040000",
                                                 "cost_source": "billed"}]}),
            follow_up_usage=follow,
        )
        parts = {p["kind"]: p for p in message.metadata["cost_breakdown"]}
        self.assertEqual(set(parts), {"answer", "follow_ups", "tools"})
        # $1/M in, $2/M out.
        self.assertEqual(Decimal(parts["answer"]["cost_usd"]), Decimal("1.000000"))
        self.assertEqual(Decimal(parts["follow_ups"]["cost_usd"]), Decimal("1.000000"))
        self.assertEqual(parts["tools"]["cost_source"], "billed")
        total = sum(Decimal(p["cost_usd"]) for p in parts.values())
        self.assertEqual(total, message.cost_usd)

    def test_a_part_that_cost_nothing_is_left_out(self):
        message = self._turn(TurnResult(
            answer="Done.", usage=normalize({"prompt_tokens": 10, "completion_tokens": 5}),
            tokens=15))
        kinds = [p["kind"] for p in message.metadata["cost_breakdown"]]
        self.assertEqual(kinds, ["answer"])
