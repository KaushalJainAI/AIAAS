"""
The request prefix only ever grows: pass to pass, and turn to turn.

A provider serves a prompt from cache only up to the first byte that differs
from a request it has already seen. Production reported `cached=0` on every call
(2026-09-18), and the first question was whether our own requests moved. These
tests drive real chat turns through the pipeline and the graph, with the model
scripted at the wire (`llm/testing.py`), and compare the requests that actually
left:

* the system prompt and the tool list are byte-identical on every call of a
  conversation;
* each pass of a turn begins with the whole previous request, less only its
  trailing notes and continuation nudge (the first pass's notes are frozen in
  place, so pass two repeats pass one entirely);
* each turn begins with the previous turn's system prompt and replayed
  history, so only the newest exchange is read fresh;
* every call carries one opaque conversation key (`session_id` on
  OpenRouter), which pins the conversation to one upstream cache.
"""
from __future__ import annotations

import json
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase

from chat.models import ChatSession
from chat.turn import agent
from chat.turn.pipeline import TurnRequest, run_chat_turn
from llm.access import cache_key_for
from llm.testing import ScriptedModel, ScriptedRequest, text, tool_call

User = get_user_model()


class _Sink:
    async def __call__(self, event, payload) -> None:
        return None


async def _no_follow_ups(*_a, **_k):
    return []


def _volatile_tail(messages: list[dict]) -> int:
    """How many trailing entries are this pass's own: the closing user prompt
    and the system notes just before it."""
    n = 1
    while n < len(messages) and messages[-1 - n].get("role") == "system":
        n += 1
    return n


def _head(request: ScriptedRequest) -> list[dict]:
    """The system prompt plus the replayed history: everything before the
    first trailing system message (notes, the context update)."""
    messages = request.messages
    for i in range(1, len(messages)):
        if messages[i].get("role") == "system":
            return messages[:i]
    return messages


class PromptPrefixTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="prefix", email="prefix@example.com", password="pw")
        self.session = ChatSession.objects.create(user=self.user, title="P")
        p = patch("chat.turn.agent.suggest_follow_ups", _no_follow_ups)
        p.start()
        self.addCleanup(p.stop)
        # Turn 1 takes two tool passes, turns 2 and 3 one each.
        self.model = ScriptedModel([
            tool_call("get_current_time", {}, id="t1a"),
            tool_call("get_current_time", {"timezone": "UTC"}, id="t1b"),
            text("First answer."),
            tool_call("get_current_time", {}, id="t2a"),
            text("Second answer."),
            tool_call("get_current_time", {}, id="t3a"),
            text("Third answer."),
        ])
        self.turns: list[list[ScriptedRequest]] = []
        for question in ("first question", "second question", "third question"):
            before = len(self.model.requests)
            with self.model.installed():
                async_to_sync(run_chat_turn)(
                    session=self.session, user=self.user,
                    request=TurnRequest.parse({"content": question}), sink=_Sink(),
                )
            self.turns.append(self.model.requests[before:])
        self.requests = self.model.requests

    def test_the_turns_ran_as_scripted(self):
        self.assertEqual([len(t) for t in self.turns], [3, 2, 2])

    def test_system_prompt_and_tools_never_move(self):
        system = self.requests[0].messages[0]
        tools = json.dumps(self.requests[0].tools)
        self.assertEqual(system["role"], "system")
        self.assertTrue(self.requests[0].tools)
        for request in self.requests[1:]:
            self.assertEqual(request.messages[0], system, f"call {request.index}")
            self.assertEqual(json.dumps(request.tools), tools, f"call {request.index}")

    def test_the_second_pass_repeats_the_whole_first_request(self):
        for turn in self.turns:
            first, second = turn[0].messages, turn[1].messages
            self.assertEqual(second[:len(first)], first)

    def test_each_later_pass_repeats_all_but_the_last_ones_tail(self):
        second, third = self.turns[0][1].messages, self.turns[0][2].messages
        settled = second[:len(second) - _volatile_tail(second)]
        self.assertEqual(third[:len(settled)], settled)
        # And the settled part reaches past the first pass's question.
        self.assertTrue(any(m.get("role") == "tool" for m in settled))

    def test_each_turn_begins_with_the_last_turns_replayed_history(self):
        for earlier, later in zip(self.turns, self.turns[1:]):
            head = _head(earlier[0])
            self.assertEqual(_head(later[0])[:len(head)], head)
        # By turn three the shared head holds real conversation, not only
        # the system prompt.
        replayed = _head(self.turns[2][0])
        self.assertEqual(
            [m["role"] for m in replayed],
            ["system", "user", "assistant", "user", "assistant"],
        )

    def test_one_opaque_conversation_key_on_every_call(self):
        keys = {r.body.get("session_id") for r in self.requests}
        self.assertEqual(keys, {cache_key_for(str(self.session.id))})
        self.assertNotIn(str(self.session.id), next(iter(keys)))


class PrefixReportTests(TestCase):
    """The `[Latency]` line's prefix report: whose miss is it?"""

    def _report(self, session, history, *, tools=None, system="S", prompt="q"):
        return agent.prefix_report(
            session, system_message=system, tools=tools or [{"n": 1}],
            history=history, prompt=prompt,
        )

    def test_first_request_has_nothing_to_compare(self):
        self.assertEqual(self._report("r1", []).split()[1], "kept=-")

    def test_a_grown_request_keeps_the_whole_previous_one(self):
        self._report("r2", [{"role": "system", "content": "now"}], prompt="q")
        line = self._report(
            "r2", [{"role": "system", "content": "now"},
                   {"role": "user", "content": "q"},
                   {"role": "tool", "content": "x"}], prompt="go on")
        self.assertEqual(line.split()[1], "kept=2/2")

    def test_a_moved_head_is_named(self):
        self._report("r3", [], system="S")
        line = self._report("r3", [], system="S2")
        self.assertIn("(moved)", line)
        self.assertTrue(line.endswith("kept=0/1"))


class CacheKeyTests(TestCase):
    def test_stable_opaque_and_absent_without_a_conversation(self):
        self.assertEqual(cache_key_for("42"), cache_key_for("42"))
        self.assertNotEqual(cache_key_for("42"), cache_key_for("43"))
        self.assertRegex(cache_key_for("42"), r"^c-[0-9a-f]{32}$")
        self.assertIsNone(cache_key_for(None))
        self.assertIsNone(cache_key_for(""))

    def test_only_providers_that_declare_a_field_send_it(self):
        from llm.handlers.llm_providers import NvidiaNode, OpenAINode, OpenRouterNode

        config = {"cache_key": "c-abc", "max_tokens": 10}
        msgs = [{"role": "user", "content": "hi"}]
        self.assertEqual(OpenRouterNode().chat_payload(
            model="m", messages=msgs, config=config, stream=True)["session_id"], "c-abc")
        self.assertEqual(OpenAINode().chat_payload(
            model="m", messages=msgs, config=config, stream=True)["prompt_cache_key"], "c-abc")
        nim = NvidiaNode().chat_payload(model="m", messages=msgs, config=config, stream=True)
        self.assertNotIn("session_id", nim)
        self.assertNotIn("prompt_cache_key", nim)


class DeepSeekUsageSpellingTests(TestCase):
    def test_native_cache_hit_count_is_read(self):
        from llm.usage import normalize

        usage = normalize({"prompt_tokens": 1000, "completion_tokens": 5,
                           "prompt_cache_hit_tokens": 800,
                           "prompt_cache_miss_tokens": 200})
        self.assertEqual(usage.cached_read, 800)
        self.assertEqual(usage.input, 200)
