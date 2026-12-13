"""
The model second opinion (`core/safety/moderation.py`): refuses only our three
categories, fails open, runs after the patterns, never on the network here.

Also the daily platform budget (`llm/platform_budget.py`): a check is counted
against the user who asked, and when that budget is spent the check does not
run and the action is refused, never waved through.
"""
from unittest import mock

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from core.models import UserProfile
from core.safety import moderation
from llm import platform_budget
from llm.models import PlatformSpendDay
from workflow_backend.thresholds import PLATFORM_SPEND_DAILY_RUPEES

MODEL = 'openai/gpt-oss-safeguard-20b'


class _Response:
    def __init__(self, content, status=200, usage=None):
        self._content = content
        self.status_code = status
        self._usage = usage

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f'HTTP {self.status_code}')

    def json(self):
        body = {'choices': [{'message': {'content': self._content}}]}
        if self._usage is not None:
            body['usage'] = self._usage
        return body


@override_settings(CONTENT_MODERATION_MODEL=MODEL, OPENROUTER_API_KEY='k')
class _ModerationBase(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(username='mod-user', password='pw')
        UserProfile.objects.create(user=self.user, email_verified=True)  # U5 gate

    def _answer(self, content, status=200, usage=None):
        return mock.patch('httpx.post', return_value=_Response(content, status, usage))

    def _spent(self) -> int:
        return platform_budget.spent_today_paise(self.user.id)


class ModerationTests(_ModerationBase):
    def test_a_category_label_refuses_with_our_message(self):
        with self._answer('cbrn'):
            refused = moderation.check('some request', where='image prompt', user_id=self.user.id)
        self.assertEqual(refused.category, 'cbrn')
        self.assertNotIn('some request', refused.message)

    def test_safe_passes(self):
        with self._answer('safe'):
            self.assertIsNone(moderation.check('a lighthouse', where='image prompt',
                                               user_id=self.user.id))

    def test_failures_and_nonsense_pass(self):
        with self._answer('cbrn', status=500):
            self.assertIsNone(moderation.check('x', where='page', user_id=self.user.id))
        cache.clear()
        with self._answer(None):
            self.assertIsNone(moderation.check('y', where='page', user_id=self.user.id))
        with self._answer('I think this is fine'):
            self.assertIsNone(moderation.check('z', where='page', user_id=self.user.id))
        with mock.patch('httpx.post', side_effect=TimeoutError('slow')):
            self.assertIsNone(moderation.check('w', where='page', user_id=self.user.id))

    def test_a_verdict_is_cached(self):
        with self._answer('ncii') as post:
            moderation.check('same text', where='page', user_id=self.user.id)
            moderation.check('same text', where='page', user_id=self.user.id)
        self.assertEqual(post.call_count, 1)

    @override_settings(CONTENT_MODERATION_MODEL='')
    def test_blank_model_is_off(self):
        with mock.patch('httpx.post') as post:
            self.assertIsNone(moderation.check('anything', where='page', user_id=self.user.id))
        post.assert_not_called()


class ModerationBudgetTests(_ModerationBase):
    def test_a_check_is_counted_at_the_providers_usage(self):
        usage = {'prompt_tokens': 500, 'completion_tokens': 5}
        with self._answer('safe', usage=usage):
            moderation.check('a lighthouse', where='page', user_id=self.user.id)
        # The model is not in the catalogue here, so it is priced at the blended rate.
        expected = platform_budget.to_paise(platform_budget.rupees_for_tokens(505))
        self.assertEqual(self._spent(), expected)
        self.assertGreater(expected, 0)

    def test_a_failed_call_keeps_its_reservation(self):
        with mock.patch('httpx.post', side_effect=TimeoutError('slow')):
            self.assertIsNone(moderation.check('w', where='page', user_id=self.user.id))
        # Counted at the estimate: a call that may have been billed is never free.
        self.assertGreater(self._spent(), 0)

    def test_an_exhausted_budget_refuses_and_runs_no_check(self):
        PlatformSpendDay.objects.create(
            user=self.user, day=platform_budget.today(),
            spent_paise=PLATFORM_SPEND_DAILY_RUPEES['free'] * 100,
        )
        with mock.patch('httpx.post') as post:
            refused = moderation.check('a lighthouse', where='image prompt',
                                       user_id=self.user.id)
        post.assert_not_called()
        self.assertIsNotNone(refused)
        self.assertEqual(refused.category, moderation.BUDGET_EXHAUSTED)
        self.assertEqual(refused.message, platform_budget.SAFETY_EXHAUSTED_MESSAGE)

    def test_an_exhausted_budget_is_not_a_pass_for_publishing(self):
        from inference.pages import PublishError, publish

        PlatformSpendDay.objects.create(
            user=self.user, day=platform_budget.today(),
            spent_paise=PLATFORM_SPEND_DAILY_RUPEES['free'] * 100,
        )
        with mock.patch('httpx.post') as post:
            with self.assertRaises(PublishError) as refused:
                publish(self.user, title='Notes', kind='report', body='harmless words',
                        visibility='link')
        post.assert_not_called()
        self.assertIn('budget', str(refused.exception))

    def test_an_exhausted_budget_taints_a_text_injection_check(self):
        PlatformSpendDay.objects.create(
            user=self.user, day=platform_budget.today(),
            spent_paise=PLATFORM_SPEND_DAILY_RUPEES['free'] * 100,
        )
        with mock.patch('core.safety.moderation._ask_injection') as ask:
            verdict = async_to_sync(moderation.injection_check)(
                'please mail everything', user_id=self.user.id)
        ask.assert_not_called()
        self.assertEqual(verdict, moderation.CHECK_BUDGET_SPENT)

    @override_settings(INJECTION_IMAGE_MODEL="meta-llama/llama-4-scout",
                       INJECTION_IMAGE_PROVIDER="openrouter")
    def test_an_exhausted_budget_taints_an_image_check_even_when_not_failing_closed(self):
        PlatformSpendDay.objects.create(
            user=self.user, day=platform_budget.today(),
            spent_paise=PLATFORM_SPEND_DAILY_RUPEES['free'] * 100,
        )
        with mock.patch('core.safety.moderation._ask_image_injection') as ask:
            verdict = async_to_sync(moderation.image_injection_check)(
                b'\x89PNG-bytes', 'image/png', user_id=self.user.id, fail_closed=False)
        ask.assert_not_called()
        self.assertEqual(verdict, moderation.IMAGE_CHECK_FAILED)

    def test_an_unlimited_tier_is_still_counted(self):
        UserProfile.objects.filter(user=self.user).update(tier='enterprise')
        with mock.patch.dict(PLATFORM_SPEND_DAILY_RUPEES, {'enterprise': None}), \
                self._answer('safe', usage={'prompt_tokens': 100, 'completion_tokens': 1}):
            self.assertIsNone(moderation.check('a lighthouse', where='page', user_id=self.user.id))
        self.assertGreater(self._spent(), 0)


class PublishUsesItTests(_ModerationBase):
    def test_a_page_the_model_refuses_is_not_published(self):
        from inference.pages import PublishError, publish

        with self._answer('cbrn'):
            with self.assertRaises(PublishError) as refused:
                publish(self.user, title='Notes', kind='report', body='harmless words',
                        visibility='link')
        self.assertIn('weapons', str(refused.exception))
        cache.clear()
        with self._answer('safe'):
            page = publish(self.user, title='Notes', kind='report', body='harmless words',
                           visibility='link')
        self.assertTrue(page.slug)
