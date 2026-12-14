"""
The OpenCode free-models provider, through the real funnel (`llm.recorded`).

Recordings: `opencode_free_stream` (success shapes from OpenCode's published
OpenAPI document, cross-checked live 2026-12-13 — see its `note` for why the
delta stream itself is from-docs) and `opencode_free_limit` (the real
`FreeUsageLimitError` failure captured off a local server that day). Nothing
above the network is patched; the handler's session/event translation is the
code under test.
"""
from __future__ import annotations

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from llm import access
from llm.access import LLMQuotaExhausted, LLMUnavailable, StreamAccumulator
from llm.models import AIModel, AIProvider
from llm.recorded import replay

User = get_user_model()

WEATHER_TOOL = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "The weather in a city.",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                       "required": ["city"]},
    },
}]

SETTINGS = dict(
    OPENCODE_FREE_ENABLED=True,
    OPENCODE_SERVER_URL="http://opencode:4096",
    OPENCODE_SERVER_PASSWORD="test-sidecar-password",
    OPENCODE_FREE_WORKSPACE="/workspace",
    OPENCODE_FREE_DAILY_PER_USER=50,
)


def _stream(**kwargs) -> StreamAccumulator:
    async def collect():
        accumulator = StreamAccumulator()
        async for chunk in access.stream(**kwargs):
            accumulator.add(chunk)
        return accumulator

    return async_to_sync(collect)()


@override_settings(**SETTINGS)
class OpencodeFreeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ocfree-user", password="pw")

    def _kwargs(self, **over):
        kwargs = dict(provider="opencode", model="muse-ember-1.1-free",
                      prompt="Say hello.", system_message="You are a test.",
                      user_id=self.user.id)
        kwargs.update(over)
        return kwargs

    def test_streamed_answer_with_reasoning_and_usage(self):
        with replay("opencode_free_stream") as tape:
            result = _stream(**self._kwargs())
        self.assertIsNone(result.error)
        self.assertEqual(result.content, "Hello there.")
        self.assertEqual(result.thinking, "Greeting the user.")
        # Exclusive spelling: input excludes cache, as step.ended reports it.
        self.assertEqual(result.usage.input, 10)
        self.assertEqual(result.usage.cached_read, 2)
        self.assertEqual(result.usage.output, 5)
        self.assertEqual(result.usage.reasoning, 3)
        self.assertEqual(result.usage.total, 17)

        create = tape.requests[0].json
        self.assertEqual(create["model"], {"id": "muse-ember-1.1-free", "providerID": "opencode"})
        self.assertEqual(create["location"], {"directory": "/workspace"})
        self.assertEqual(create["permissions"],
                         [{"action": "*", "resource": "*", "effect": "deny"}])
        self.assertIn("Say hello.", tape.requests[2].json["text"])
        self.assertIn("[system]\nYou are a test.", tape.requests[2].json["text"])

    def test_complete_collects_the_same_stream(self):
        with replay("opencode_free_stream"):
            completion = async_to_sync(access.complete)(**self._kwargs())
        self.assertEqual(completion.content, "Hello there.")
        self.assertEqual(completion.tokens, 17)
        self.assertEqual(completion.tool_calls, ())

    def test_tools_are_ignored_not_offered(self):
        # v1 is completion-only: a turn that offers tools (every chat turn
        # does) still answers in text, and no tool schema reaches the session.
        with replay("opencode_free_stream") as tape:
            result = _stream(**self._kwargs(tools=WEATHER_TOOL))
        self.assertIsNone(result.error)
        self.assertEqual(result.content, "Hello there.")
        self.assertNotIn("get_weather", tape.requests[2].json["text"])

    def test_free_limit_refusal_is_a_quota_error_with_the_wait_in_it(self):
        with replay("opencode_free_limit"):
            with self.assertRaisesRegex(LLMQuotaExhausted, "shared limit"):
                async_to_sync(access.complete)(**self._kwargs())

    def test_free_limit_stream_error_classifies_as_quota(self):
        cache.clear()  # the cap counts this user fresh in this test
        with replay("opencode_free_limit"):
            result = _stream(**self._kwargs())
        self.assertIsNotNone(result.error)
        self.assertIsInstance(
            result.actionable_error("opencode", "muse-ember-1.1-free"), LLMQuotaExhausted)

    @override_settings(OPENCODE_FREE_ENABLED=False)
    def test_disabled_provider_does_not_exist(self):
        with self.assertRaisesRegex(LLMUnavailable, "not available on this server"):
            async_to_sync(access.complete)(**self._kwargs())

    @override_settings(OPENCODE_FREE_DAILY_PER_USER=1)
    def test_daily_cap_stops_the_second_request_before_any_http(self):
        with replay("opencode_free_stream"):
            async_to_sync(access.complete)(**self._kwargs())
        # No tape here: a second HTTP attempt would leave the process and fail
        # differently. The cap refuses first, in words.
        with self.assertRaisesRegex(LLMQuotaExhausted, "free usage limit in this app"):
            async_to_sync(access.complete)(**self._kwargs())


@override_settings(**SETTINGS)
class OpencodeFreePickerTests(TestCase):
    """The picker mirrors the funnel: off means absent, on means listed."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ocpicker", password="pw")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        provider, _ = AIProvider.objects.update_or_create(
            slug="opencode", defaults={"name": "OpenCode (free models)", "is_active": True})
        AIModel.objects.update_or_create(
            value="muse-ember-1.1-free",
            defaults={"provider": provider, "name": "Muse Ember 1.1 Free",
                      "is_active": True, "is_free": True, "supports_image_input": True})

    def _slugs(self):
        response = self.client.get("/api/llm/models/")
        self.assertEqual(response.status_code, 200)
        return response, [p["slug"] for p in response.json()["providers"]]

    def test_listed_when_enabled(self):
        response, slugs = self._slugs()
        self.assertIn("opencode", slugs)
        block = next(p for p in response.json()["providers"] if p["slug"] == "opencode")
        self.assertTrue(block["available"])  # keyless: the server is the identity
        self.assertEqual([m["value"] for m in block["models"]], ["muse-ember-1.1-free"])

    @override_settings(OPENCODE_FREE_ENABLED=False)
    def test_omitted_when_disabled(self):
        _, slugs = self._slugs()
        self.assertNotIn("opencode", slugs)
