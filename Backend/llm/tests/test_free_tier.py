"""
Free (`:free`) model calls stay inside OpenRouter's per-key limits.

OpenRouter allows 20 requests a minute and 1,000 a day (at the owner's tier)
on `:free` ids, and answers 429 past either. These pin `llm/free_tier.py`: the
21st call in a minute waits for a slot rather than being sent, the day cap
refuses at once, keys are counted apart, paid ids are untouched, and the
funnel in `llm/access.py` applies it to every call. Time is moved by hand:
nothing here waits a real minute.
"""
from __future__ import annotations

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings

from llm import access, free_tier
from llm.free_tier import FreeTierExhausted, Pacer
from llm.models import AIModel, AIProvider
from llm.testing import scripted_model, text

FREE = "t/model:free"
PAID = "t/model"


class FakeTime:
    """A monotonic clock that only moves when the pacer sleeps."""

    def __init__(self):
        self.now = 1_000.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _pacer(per_minute=20, per_day=0, day=lambda: "2026-12-13"):
    fake = FakeTime()
    return Pacer(per_minute=per_minute, per_day=per_day, now=fake.clock, sleep=fake.sleep,
                 day=day), fake


class MinuteWindowTests(SimpleTestCase):
    def test_twenty_calls_in_a_minute_go_straight_through(self):
        pacer, fake = _pacer()
        for _ in range(20):
            async_to_sync(pacer.pace)("platform")
        self.assertEqual(fake.slept, [])

    def test_the_twenty_first_waits_until_the_oldest_leaves_the_window(self):
        pacer, fake = _pacer()
        for _ in range(20):
            async_to_sync(pacer.pace)("platform")
            fake.now += 1          # one call a second
        async_to_sync(pacer.pace)("platform")
        self.assertEqual(len(fake.slept), 1)
        # The first call was at t=1000 and it is now t=1020: 40 s to go.
        self.assertAlmostEqual(fake.slept[0], 40.05, places=2)

    def test_never_more_than_twenty_in_any_sixty_seconds(self):
        pacer, fake = _pacer()
        sent = []
        for _ in range(65):
            async_to_sync(pacer.pace)("platform")
            sent.append(fake.now)
        for i, at in enumerate(sent):
            inside = [t for t in sent if at <= t < at + free_tier.WINDOW_SECONDS]
            self.assertLessEqual(len(inside), 20, f'window starting at call {i}')

    def test_keys_are_counted_apart(self):
        pacer, fake = _pacer()
        for _ in range(20):
            async_to_sync(pacer.pace)("cred:1")
        async_to_sync(pacer.pace)("cred:2")
        async_to_sync(pacer.pace)("platform")
        self.assertEqual(fake.slept, [])

    def test_zero_turns_the_minute_cap_off(self):
        pacer, fake = _pacer(per_minute=0)
        for _ in range(100):
            async_to_sync(pacer.pace)("platform")
        self.assertEqual(fake.slept, [])


class DayCapTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_past_the_day_cap_it_refuses_at_once(self):
        pacer, fake = _pacer(per_minute=0, per_day=3)
        for _ in range(3):
            async_to_sync(pacer.pace)("platform")
        with self.assertRaises(FreeTierExhausted) as caught:
            async_to_sync(pacer.pace)("platform")
        self.assertIn("00:00 UTC", str(caught.exception))
        self.assertEqual(fake.slept, [], "a day cap is refused, not waited out")

    def test_a_new_utc_day_starts_a_new_count(self):
        today = ["2026-12-13"]
        pacer, _ = _pacer(per_minute=0, per_day=1, day=lambda: today[0])
        async_to_sync(pacer.pace)("platform")
        with self.assertRaises(FreeTierExhausted):
            async_to_sync(pacer.pace)("platform")
        today[0] = "2026-12-14"
        async_to_sync(pacer.pace)("platform")

    def test_the_count_lives_in_the_cache_so_a_new_pacer_continues_it(self):
        first, _ = _pacer(per_minute=0, per_day=2)
        async_to_sync(first.pace)("platform")
        async_to_sync(first.pace)("platform")
        restarted, _ = _pacer(per_minute=0, per_day=2)
        with self.assertRaises(FreeTierExhausted):
            async_to_sync(restarted.pace)("platform")

    def test_keys_have_their_own_day(self):
        pacer, _ = _pacer(per_minute=0, per_day=1)
        async_to_sync(pacer.pace)("cred:1")
        async_to_sync(pacer.pace)("cred:2")


class FunnelTests(TestCase):
    """Through the real `complete()`: the refused call never reaches the provider."""

    def setUp(self):
        cache.clear()
        free_tier._pacer = None
        self.addCleanup(setattr, free_tier, "_pacer", None)
        provider, _ = AIProvider.objects.update_or_create(
            slug="openrouter", defaults={"name": "OpenRouter", "is_active": True})
        for value, free in ((FREE, True), (PAID, False)):
            AIModel.objects.update_or_create(
                value=value,
                defaults={"provider": provider, "name": value, "is_active": True, "is_free": free})
        self.user = get_user_model().objects.create_user("free-tier-user", password="x")

    def _call(self, model):
        async def go():
            await access.complete(provider="openrouter", model=model, prompt="hi",
                                  system_message="", user_id=self.user.id)
        async_to_sync(go)()

    @override_settings(OPENROUTER_FREE_REQUESTS_PER_DAY=1, OPENROUTER_FREE_REQUESTS_PER_MINUTE=0)
    def test_a_free_call_past_the_day_cap_is_refused_before_it_is_sent(self):
        with scripted_model(text("one"), text("two"), model=FREE) as model:
            self._call(FREE)
            with self.assertRaises(access.LLMFreeTierExhausted):
                self._call(FREE)
        self.assertEqual(len(model.requests), 1)

    def test_the_refusal_is_something_the_user_is_told(self):
        self.assertTrue(issubclass(access.LLMFreeTierExhausted, access.LLMUserActionable))
        self.assertFalse(issubclass(access.LLMFreeTierExhausted, access.LLMAccountError))

    @override_settings(OPENROUTER_FREE_REQUESTS_PER_DAY=1, OPENROUTER_FREE_REQUESTS_PER_MINUTE=0)
    def test_paid_ids_are_not_counted(self):
        with scripted_model(text("one"), text("two"), text("three"), model=PAID) as model:
            for _ in range(3):
                self._call(PAID)
        self.assertEqual(len(model.requests), 3)

    def test_only_openrouter_free_ids_are_paced(self):
        self.assertTrue(free_tier.is_free("openrouter", "meta/muse-ember-1.1:free"))
        self.assertFalse(free_tier.is_free("openrouter", "meta/muse-ember"))
        self.assertFalse(free_tier.is_free("openrouter", "openrouter/free"))
        self.assertFalse(free_tier.is_free("nvidia", "x:free"))
