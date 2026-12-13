"""R2: a public webhook cannot start runs as fast as someone can call it.

The receiver is unauthenticated and every accepted call spends the owner's
credits. DRF's anonymous throttle keys on the caller's address, so a caller
with many addresses (or a leaked secret posted from a botnet) was bounded by
nothing. These tests pin the per-trigger bounds: a rate per hour, a cap on
runs in flight, and a declared body that is too large refused unread.
"""
from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from agents.models import SubAgent, Trigger


class WebhookThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='floodowner', password='pw')
        self.agent = SubAgent.objects.create(
            user=self.user, name='Hooked', prompt='Handle the event.',
            allow_unattended=True, llm_provider='nvidia', llm_model='m',
        )
        self.trigger = Trigger.objects.create(
            subagent=self.agent, mode='webhook', goal='Handle the event.',
        )
        self.url = reverse('orchestrator:webhook_receive', args=[self.trigger.secret])
        self.started: list[str] = []

    def _post(self, **extra):
        async def fake_start(agent, goal, **kwargs):
            self.started.append(goal)
            return f'exec-{len(self.started)}'

        with patch('agents.agent.runtime.start_agent_run', fake_start):
            return self.client.post(self.url, 'event', content_type='text/plain', **extra)

    @override_settings(WEBHOOK_RUNS_PER_HOUR=3, WEBHOOK_MAX_LIVE_RUNS=100)
    def test_r2_webhook_is_throttled(self):
        codes = [self._post().status_code for _ in range(5)]

        self.assertEqual(codes, [202, 202, 202, 429, 429])
        self.assertEqual(len(self.started), 3)
        self.trigger.refresh_from_db()
        # The owner can see why firings stopped; a throttled call is not a
        # broken trigger, so it does not count toward switching it off.
        self.assertEqual(self.trigger.last_outcome, 'throttled')
        self.assertEqual(self.trigger.consecutive_failures, 0)
        self.assertTrue(self.trigger.enabled)

    @override_settings(WEBHOOK_RUNS_PER_HOUR=100, WEBHOOK_MAX_LIVE_RUNS=2)
    def test_r2_webhook_runs_in_flight_are_capped(self):
        from logs.models import ExecutionLog

        for _ in range(2):
            ExecutionLog.objects.create(
                subagent=self.agent, user=self.user, status='running',
                trigger_type='webhook', caller='trigger', started_at=timezone.now(),
            )

        response = self._post()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.started, [])

    @override_settings(WEBHOOK_RUNS_PER_HOUR=100, WEBHOOK_MAX_LIVE_RUNS=2)
    def test_r2_finished_runs_do_not_count_toward_the_cap(self):
        from logs.models import ExecutionLog

        for _ in range(3):
            ExecutionLog.objects.create(
                subagent=self.agent, user=self.user, status='completed',
                trigger_type='webhook', caller='trigger', started_at=timezone.now(),
            )

        self.assertEqual(self._post().status_code, 202)

    def test_r2_a_declared_oversized_body_is_refused_unread(self):
        from agents.views.triggers import MAX_WEBHOOK_BODY_BYTES

        response = self._post(CONTENT_LENGTH=str(MAX_WEBHOOK_BODY_BYTES + 1))

        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.started, [])

    @override_settings(WEBHOOK_RUNS_PER_HOUR=0, WEBHOOK_MAX_LIVE_RUNS=0)
    def test_r2_zero_bounds_disable_the_throttle(self):
        self.assertEqual(self._post().status_code, 202)

    @override_settings(WEBHOOK_RUNS_PER_HOUR=1, WEBHOOK_MAX_LIVE_RUNS=100)
    def test_r2_a_wrong_secret_is_still_404_not_429(self):
        """The bound is per trigger: a probe of unknown secrets learns nothing."""
        self._post()
        with patch('agents.agent.runtime.start_agent_run'):
            for _ in range(3):
                response = self.client.post('/api/orchestrator/hooks/deadbeef/', {},
                                            format='json')
                self.assertEqual(response.status_code, 404)
