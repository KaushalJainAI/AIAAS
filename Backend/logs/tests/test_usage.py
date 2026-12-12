"""O6 / usage tables: model usage and spend by model and by day, from the three
places calls are recorded (chat answers, agent model calls, the media ledger)."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from agents.models import SubAgent
from chat.models import ChatMessage, ChatSession
from logs import queries
from logs.models import AgentTurn, CostEntry, ExecutionLog

URL = '/api/logs/usage/'


class UsageSummaryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='usage', password='pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Usage agent')
        self.session = ChatSession.objects.create(user=self.user, title='chat')

    def _reply(self, model, *, usd, billed=True, failed=False, ago=None, tin=100, tout=50):
        msg = ChatMessage.objects.create(
            session=self.session, role='assistant', content='answer',
            model_id=model, input_tokens=tin, output_tokens=tout,
            cost_usd=Decimal(str(usd)),
            cost_source='billed' if billed else 'estimated',
            metadata={'failed': True} if failed else {},
        )
        if ago is not None:
            ChatMessage.objects.filter(pk=msg.pk).update(
                created_at=timezone.now() - ago)
        return msg

    def _run(self, *, status='completed'):
        return ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status=status,
            caller='api', tokens_used=0)

    def _turn(self, run, index, model, *, usd, tin=200, tout=10):
        return AgentTurn.objects.create(
            execution=run, index=index, model_id=model, input_tokens=tin,
            output_tokens=tout, tokens=tin + tout, cost_usd=Decimal(str(usd)),
            cost_source='billed')

    def _media(self, kind, model, *, inr, usd=None, failed=False, estimated=False):
        return CostEntry.objects.create(
            user=self.user, kind=kind, amount_inr=inr, source='t',
            model=model, amount_usd=None if usd is None else Decimal(str(usd)),
            failed=failed, estimated=estimated, units=1, unit=kind)

    def _model(self, summary, name):
        return next(row for row in summary['by_model'] if row['model'] == name)

    def test_calls_tokens_and_cost_are_summed_per_model_across_sources(self):
        self._reply('model-a', usd='0.010000')
        self._turn(self._run(), 1, 'model-a', usd='0.020000')
        summary = queries.usage_summary(self.user, days=30)
        row = self._model(summary, 'model-a')
        self.assertEqual(row['calls'], 2)
        self.assertEqual(row['input_tokens'], 300)
        self.assertEqual(row['output_tokens'], 60)
        self.assertEqual(Decimal(row['cost_usd']), Decimal('0.03'))
        self.assertEqual(row['cost_source'], 'billed')

    def test_media_counts_outputs_and_failures_separately(self):
        self._media('image', 'img-1', inr=4, usd='0.04')
        self._media('image', 'img-1', inr=4, usd='0.04')
        self._media('video', 'vid-1', inr=40, usd='0.4', failed=True)
        self._media('audio', 'aud-1', inr=5, usd='0.05')
        summary = queries.usage_summary(self.user, days=30)
        img = self._model(summary, 'img-1')
        self.assertEqual((img['images'], img['videos'], img['audio']), (2, 0, 0))
        self.assertEqual(Decimal(img['cost_inr']), Decimal('8.00'))
        vid = self._model(summary, 'vid-1')
        self.assertEqual((vid['videos'], vid['failed_attempts']), (0, 1))
        self.assertEqual(Decimal(vid['failed_cost_inr']), Decimal('40.00'))
        self.assertEqual(Decimal(vid['failed_cost_usd']), Decimal('0.4'))

    def test_failed_chat_replies_and_failed_runs_are_failed_attempts(self):
        self._reply('model-b', usd='0.005000', failed=True)
        failed_run = self._run(status='failed')
        self._turn(failed_run, 1, 'model-b', usd='0.007000')
        self._turn(self._run(), 1, 'model-b', usd='0.001000')
        row = self._model(queries.usage_summary(self.user, days=30), 'model-b')
        self.assertEqual(row['calls'], 3)
        self.assertEqual(row['failed_attempts'], 2)
        self.assertEqual(Decimal(row['failed_cost_usd']), Decimal('0.012'))

    def test_a_call_older_than_the_window_is_left_out(self):
        self._reply('model-old', usd='0.01', ago=timedelta(days=40))
        self.assertEqual(
            queries.usage_summary(self.user, days=30)['totals']['calls'], 0)
        self.assertEqual(
            queries.usage_summary(self.user, days=60)['totals']['calls'], 1)

    def test_by_day_rows_add_up_to_the_totals(self):
        self._reply('model-a', usd='0.01', ago=timedelta(days=2))
        self._reply('model-a', usd='0.02')
        self._media('image', 'img-1', inr=4, usd='0.04', failed=False)
        summary = queries.usage_summary(self.user, days=30)
        self.assertGreaterEqual(len(summary['by_day']), 2)
        self.assertEqual(sum(d['calls'] for d in summary['by_day']),
                         summary['totals']['calls'])
        self.assertEqual(sum(d['images'] for d in summary['by_day']),
                         summary['totals']['images'])
        newest_first = [d['date'] for d in summary['by_day']]
        self.assertEqual(newest_first, sorted(newest_first, reverse=True))

    def test_the_model_table_is_capped_and_says_so(self):
        for model in ('m-1', 'm-2', 'm-3'):
            self._reply(model, usd='0.01')
        with mock.patch('logs.queries.USAGE_MODEL_ROWS', 2):
            summary = queries.usage_summary(self.user, days=30)
        self.assertEqual(len(summary['by_model']), 2)
        self.assertTrue(summary['by_model_truncated'])

    def test_another_users_calls_are_not_in_the_table(self):
        other = User.objects.create_user(username='other', password='pw')
        ChatMessage.objects.create(
            session=ChatSession.objects.create(user=other, title='x'),
            role='assistant', content='y', model_id='model-a',
            cost_usd=Decimal('1'), cost_source='billed')
        self.assertEqual(
            queries.usage_summary(self.user, days=30)['totals']['calls'], 0)


class UsageEndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='usage-api', password='pw')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_returns_the_documented_shape(self):
        response = self.client.get(URL, {'days': 7})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['period_days'], 7)
        for key in ('totals', 'by_model', 'by_model_truncated', 'by_day'):
            self.assertIn(key, body)
        self.assertEqual(body['totals']['cost_source'], 'unpriced')

    def test_the_window_defaults_to_thirty_days(self):
        self.assertEqual(self.client.get(URL).json()['period_days'], 30)

    def test_a_bad_window_is_a_400_not_a_500(self):
        self.assertEqual(self.client.get(URL, {'days': 'soon'}).status_code, 400)

    def test_requires_a_signed_in_user(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(URL).status_code, (401, 403))
