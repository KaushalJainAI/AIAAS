"""
The per-user daily budget on the platform's own key (`llm/platform_budget.py`).

Pinned: a platform-key call is counted at what it cost; a call that would pass
the day's limit is refused before anything is sent; a failed call keeps its
reservation; free models and the user's own key draw on nothing; and the
limit holds when many calls race for the last paise. The safety checks and
the moderation refusal are in core/tests/test_moderation.py.
"""
from __future__ import annotations

import os
import threading
from datetime import timedelta
from decimal import Decimal
from unittest import mock, skipIf

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext

from chat.turn import session_notes
from chat.models import ChatSession
from core.models import UserProfile
from llm import access, platform_budget
from llm.models import AIModel, AIProvider, PlatformSpendDay
from llm.testing import provider_error, scripted_model, text, usage
from workflow_backend.thresholds import PLATFORM_SPEND_DAILY_RUPEES, _optional_int_env

PAID = "t/paid-model"
FREE = "t/free-model"

#: Fixed limits for these tests, whatever the environment sets.
LIMITS = {'free': 20, 'pro': 200, 'enterprise': None}


def _full(user, day=None, rupees=20):
    """Fill today's row to the free limit."""
    return PlatformSpendDay.objects.create(
        user=user, day=day or platform_budget.today(), spent_paise=rupees * 100,
    )


class ArithmeticTests(TestCase):
    def test_paise_round_up_so_nothing_is_free(self):
        self.assertEqual(platform_budget.to_paise(Decimal("0.001")), 1)
        self.assertEqual(platform_budget.to_paise(Decimal("1.5")), 150)
        self.assertEqual(platform_budget.to_paise(0), 0)
        self.assertEqual(platform_budget.to_paise(None), 0)

    def test_tokens_price_at_the_blended_rate(self):
        self.assertEqual(platform_budget.rupees_for_tokens(1_000_000), Decimal("85"))
        self.assertEqual(platform_budget.rupees_for_tokens(0), Decimal("0"))

    def test_a_blank_env_value_means_no_limit_and_a_typo_keeps_the_default(self):
        with mock.patch.dict(os.environ, {"X_LIMIT": "  "}):
            self.assertIsNone(_optional_int_env("X_LIMIT", 5))
        with mock.patch.dict(os.environ, {"X_LIMIT": "0"}):
            self.assertEqual(_optional_int_env("X_LIMIT", 5), 0)
        with mock.patch.dict(os.environ, {"X_LIMIT": "twenty"}):
            self.assertEqual(_optional_int_env("X_LIMIT", 5), 5)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("X_LIMIT", None)
            self.assertEqual(_optional_int_env("X_LIMIT", 5), 5)


class TierLimitTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="tier-user", password="pw")
        self.profile = UserProfile.objects.create(user=self.user)
        self.patch = mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, LIMITS)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_each_tier_reads_its_own_limit_in_paise(self):
        self.assertEqual(platform_budget.limit_paise(self.user.id), 2_000)
        UserProfile.objects.filter(pk=self.profile.pk).update(tier="pro")
        self.assertEqual(platform_budget.limit_paise(self.user.id), 20_000)
        UserProfile.objects.filter(pk=self.profile.pk).update(tier="enterprise")
        self.assertIsNone(platform_budget.limit_paise(self.user.id))

    def test_an_account_with_no_profile_gets_the_free_limit(self):
        self.profile.delete()
        self.assertEqual(platform_budget.limit_paise(self.user.id), 2_000)


class ReserveAndRecordTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="reserve-user", password="pw")
        UserProfile.objects.create(user=self.user)
        self.patch = mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, LIMITS)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def spent(self) -> int:
        return platform_budget.spent_today_paise(self.user.id)

    def test_a_reservation_is_counted_and_returned_as_a_hold(self):
        hold = platform_budget.reserve(self.user.id, Decimal("0.50"))
        self.assertIsNotNone(hold)
        self.assertEqual(hold.paise, 50)
        self.assertEqual(self.spent(), 50)

    def test_a_reservation_past_the_limit_is_refused_and_adds_nothing(self):
        with mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, {"free": 1}):
            self.assertIsNotNone(platform_budget.reserve(self.user.id, Decimal("0.60")))
            self.assertIsNone(platform_budget.reserve(self.user.id, Decimal("0.60")))
        self.assertEqual(self.spent(), 60)

    def test_a_single_call_larger_than_the_whole_budget_is_refused(self):
        self.assertIsNone(platform_budget.reserve(self.user.id, Decimal("25")))
        self.assertEqual(self.spent(), 0)

    def test_settling_moves_the_row_to_the_actual_cost(self):
        hold = platform_budget.reserve(self.user.id, Decimal("0.50"))
        platform_budget.record(self.user.id, Decimal("0.20"), hold)
        self.assertEqual(self.spent(), 20)

    def test_settling_below_zero_never_goes_negative(self):
        hold = platform_budget.reserve(self.user.id, Decimal("0.10"))
        PlatformSpendDay.objects.filter(user=self.user).update(spent_paise=0)
        platform_budget.record(self.user.id, Decimal("0"), hold)
        self.assertEqual(self.spent(), 0)

    def test_a_record_without_a_hold_adds_to_today(self):
        platform_budget.record(self.user.id, Decimal("0.30"))
        self.assertEqual(self.spent(), 30)

    def test_no_usage_keeps_the_reservation(self):
        hold = platform_budget.reserve(self.user.id, Decimal("0.40"))
        platform_budget.settle(self.user.id, PAID, hold, None)
        self.assertEqual(self.spent(), 40)

    def test_an_unlimited_tier_is_still_counted(self):
        UserProfile.objects.filter(user=self.user).update(tier="enterprise")
        with mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, {"enterprise": None}):
            self.assertIsNotNone(platform_budget.reserve(self.user.id, Decimal("1000")))
        self.assertEqual(self.spent(), 100_000)

    def test_each_day_has_its_own_budget(self):
        yesterday = platform_budget.today() - timedelta(days=1)
        _full(self.user, day=yesterday)
        self.assertIsNotNone(platform_budget.reserve(self.user.id, Decimal("1")))

    def test_a_database_error_allows_the_call_uncounted(self):
        with mock.patch.object(platform_budget, "limit_paise", side_effect=RuntimeError("db")):
            hold = platform_budget.reserve(self.user.id, Decimal("5"))
        self.assertIsNotNone(hold)
        self.assertEqual(hold.paise, 0)


class AtomicityShapeTests(TestCase):
    """The check and the add are one statement: no read happens before the write.

    This is the property the race test below proves on a real concurrent
    database. The SQLite test database cannot run that race (its shared cache
    refuses concurrent writers), so the shape is pinned here instead.
    """

    def test_a_reservation_is_one_conditional_update(self):
        user = get_user_model().objects.create_user(username="shape-user", password="pw")
        UserProfile.objects.create(user=user)
        with mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, {"free": 1}), \
                CaptureQueriesContext(connection) as ctx:
            self.assertIsNotNone(platform_budget.reserve(user.id, Decimal("0.10")))
        statements = [q["sql"] for q in ctx.captured_queries]
        updates = [q for q in statements if q.lstrip().upper().startswith("UPDATE")
                   and "llm_platformspendday" in q]
        self.assertEqual(len(updates), 1)
        self.assertIn('"spent_paise" <=', updates[0])
        # Nothing reads the row between the limit check and the add.
        reads_of_row = [q for q in statements if q.lstrip().upper().startswith("SELECT")
                        and "llm_platformspendday" in q and "spent_paise" in q]
        self.assertEqual(reads_of_row, [])


@skipIf(connection.vendor == "sqlite",
        "SQLite's shared in-memory test cache refuses concurrent writers; run on PostgreSQL")
class ConcurrencyTests(TransactionTestCase):
    """Many calls race for the last of one day's paise; the database decides.

    Threads need their own connections, so this is a TransactionTestCase: the
    account is committed, not rolled back.
    """

    def test_racing_reservations_never_pass_the_limit(self):
        user = get_user_model().objects.create_user(username="race-user", password="pw")
        UserProfile.objects.create(user=user)
        contenders = 40
        results: list[bool] = []
        lock = threading.Lock()
        start = threading.Barrier(contenders)

        def reserve_once():
            try:
                start.wait()
                hold = platform_budget.reserve(user.id, Decimal("0.10"))
                with lock:
                    results.append(hold is not None)
            finally:
                connection.close()

        with mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, {"free": 1}):
            threads = [threading.Thread(target=reserve_once) for _ in range(contenders)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        # 1 rupee is 100 paise; each call reserves 10. Exactly ten may win.
        self.assertEqual(sum(results), 10)
        self.assertEqual(platform_budget.spent_today_paise(user.id), 100)


class _FunnelBase(TestCase):
    def setUp(self):
        cache.clear()
        provider, _ = AIProvider.objects.update_or_create(
            slug="openrouter", defaults={"name": "OpenRouter", "is_active": True},
        )
        for value, free in ((PAID, False), (FREE, True)):
            AIModel.objects.update_or_create(
                value=value,
                defaults={"provider": provider, "name": value, "is_active": True, "is_free": free},
            )
        self.user = get_user_model().objects.create_user(username="funnel-user", password="pw")
        UserProfile.objects.create(user=self.user, credits_remaining=1_000)
        self.patch = mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, LIMITS)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def spent(self) -> int:
        return platform_budget.spent_today_paise(self.user.id)

    def call(self, fn, model=PAID, **extra):
        kwargs = dict(provider="openrouter", model=model, prompt="hi",
                      system_message="", user_id=self.user.id, **extra)

        async def go():
            if fn == "complete":
                return await access.complete(**kwargs)
            out = None
            async for _ in access.stream(**kwargs):
                pass
            return out

        return async_to_sync(go)()


class FunnelTests(_FunnelBase):
    def test_a_platform_key_call_is_counted_at_what_it_cost(self):
        with scripted_model(text("ok", usage=usage(1_500, 0)), model=PAID):
            self.call("complete")
        # The model has no price on record, so 1,500 tokens at the blended rate.
        self.assertEqual(self.spent(), platform_budget.to_paise(
            platform_budget.rupees_for_tokens(1_500)))

    def test_a_streamed_call_is_counted_too(self):
        with scripted_model(text("ok", usage=usage(1_500, 0)), model=PAID):
            self.call("stream")
        self.assertGreater(self.spent(), 0)

    def test_the_users_own_key_draws_on_nothing(self):
        from credentials.models import Credential, CredentialType
        from credentials.resolution import slugs_for

        kind = CredentialType.objects.filter(slug__in=slugs_for("openrouter")).first()
        credential = Credential.objects.create(
            user=self.user, credential_type=kind, name="Mine", is_verified=True, is_active=True)
        credential.set_credential_data({"apiKey": "sk-or-users-own"})
        credential.save()
        cache.clear()
        with scripted_model(text("ok", usage=usage(1_500, 0)), model=PAID):
            self.call("complete")
        self.assertEqual(self.spent(), 0)

    def test_a_free_model_draws_on_nothing(self):
        with scripted_model(text("ok", usage=usage(1_500, 0)), model=FREE):
            self.call("complete", model=FREE)
        self.assertEqual(self.spent(), 0)

    def test_an_exhausted_budget_refuses_before_anything_is_sent(self):
        _full(self.user)
        with scripted_model(text("never sent", usage=usage(10, 1)), model=PAID) as model:
            with self.assertRaises(access.LLMQuotaExhausted) as refused:
                self.call("complete")
        self.assertEqual(refused.exception.args[0], platform_budget.SPEND_EXHAUSTED_MESSAGE)
        self.assertEqual(model.requests, [])

    def test_preflight_refuses_a_turn_that_cannot_be_paid_for(self):
        _full(self.user)
        with scripted_model(model=PAID):
            with self.assertRaises(access.LLMQuotaExhausted):
                async_to_sync(access.preflight)(provider="openrouter", model=PAID,
                                                user_id=self.user.id)

    def test_preflight_still_allows_a_free_model_when_the_budget_is_spent(self):
        _full(self.user)
        with scripted_model(model=FREE):
            async_to_sync(access.preflight)(provider="openrouter", model=FREE,
                                            user_id=self.user.id)

    def test_a_failed_billed_call_keeps_its_reservation(self):
        with scripted_model(provider_error(500, "upstream broke"), model=PAID):
            with self.assertRaises(RuntimeError):
                self.call("complete")
        self.assertGreater(self.spent(), 0)


class ConvenienceCallsDegradeTests(_FunnelBase):
    def test_session_notes_are_skipped_when_the_budget_is_spent(self):
        """The notes file is still written and indexed; only the prose is skipped."""
        from chat.models import ChatMessage

        session = ChatSession.objects.create(user=self.user, title="Budget chat")
        ChatMessage.objects.create(session=session, role="user", content="Plan a launch")
        ChatMessage.objects.create(session=session, role="assistant", content="Here is a plan.")
        _full(self.user)
        with mock.patch.object(session_notes, "_model_choice",
                               return_value=("openrouter", PAID)), \
                scripted_model(text("never sent", usage=usage(10, 1)), model=PAID) as model:
            result = async_to_sync(session_notes.update)(session.id)
        self.assertEqual(model.requests, [])
        self.assertEqual(result["outcome"], "indexed")
