"""Admission-wait telemetry: a run waiting for a slot says so.

`AgentRunStream.run_queued` marks the run as waiting (`logs/queued.py`) and
`run_started` / `run_finished` clear it. The run list, the run detail and the
Activity live feed read the mark, because the `workflow_queued` frame usually
goes out before any browser has subscribed to hear it.
"""
from __future__ import annotations

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APITestCase

from agents.agent.stream import AgentRunStream
from agents.models import SubAgent
from logs.models import ExecutionLog
from logs.queued import queued_ids


class _QuietBroadcaster:
    """Records frames instead of sending them."""

    def __init__(self):
        self.frames: list[str] = []

    async def workflow_queued(self, execution_id):
        self.frames.append('workflow_queued')

    async def workflow_started(self, execution_id, workflow_id, workflow_name):
        self.frames.append('workflow_start')

    async def workflow_completed(self, execution_id, output, duration_ms):
        self.frames.append('workflow_complete')

    async def workflow_error(self, execution_id, error):
        self.frames.append('workflow_error')


class QueuedRunTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='queuer', password='pw')
        self.client.force_authenticate(user=self.user)
        self.agent = SubAgent.objects.create(user=self.user, name='Reporter')
        self.log = ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status='running',
            trigger_type='manual', caller='api',
        )
        self.broadcaster = _QuietBroadcaster()
        self.stream = AgentRunStream(self.log, broadcaster=self.broadcaster)

    def _listed(self):
        response = self.client.get(reverse('logs:execution_list'))
        self.assertEqual(response.status_code, 200)
        return response.data['results'][0]

    def _detail(self):
        response = self.client.get(
            reverse('logs:execution_detail', args=[str(self.log.execution_id)]))
        self.assertEqual(response.status_code, 200)
        return response.data

    def _live(self):
        response = self.client.get(reverse('activity:activity_live'))
        self.assertEqual(response.status_code, 200)
        return next(i for i in response.data['items'] if i['kind'] == 'agent_run')

    def test_a_waiting_run_reads_as_queued_everywhere(self):
        async_to_sync(self.stream.run_queued)()

        self.assertEqual(self.broadcaster.frames, ['workflow_queued'])
        self.assertTrue(self._listed()['queued'])
        self.assertTrue(self._detail()['queued'])
        self.assertTrue(self._live()['queued'])

    def test_admission_clears_it(self):
        async_to_sync(self.stream.run_queued)()
        async_to_sync(self.stream.run_started)('send the report')

        self.assertEqual(self.broadcaster.frames, ['workflow_queued', 'workflow_start'])
        self.assertFalse(self._listed()['queued'])
        self.assertFalse(self._detail()['queued'])
        self.assertFalse(self._live()['queued'])

    def test_a_run_that_never_got_a_slot_is_not_left_queued(self):
        async_to_sync(self.stream.run_queued)()
        async_to_sync(self.stream.run_finished)(
            status='failed', answer='at capacity', duration_ms=0)

        self.assertEqual(queued_ids([self.log.execution_id]), set())

    def test_only_a_running_run_can_read_as_queued(self):
        async_to_sync(self.stream.run_queued)()
        ExecutionLog.objects.filter(pk=self.log.pk).update(status='completed')

        self.assertFalse(self._listed()['queued'])
        self.assertFalse(self._detail()['queued'])

    def test_a_run_never_queued_is_not_queued(self):
        self.assertFalse(self._listed()['queued'])
        self.assertFalse(self._detail()['queued'])
