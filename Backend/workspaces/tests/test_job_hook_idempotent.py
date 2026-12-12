"""
T9: the workspace `job.finished` hook is idempotent. A second delivery for a
job that already finished changes nothing and wakes no waiter again.
"""
from unittest.mock import AsyncMock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from agents.models import SubAgent, Trigger
from workspaces.models import Workspace, WorkspaceJob


class JobHookIdempotentTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', password='x')
        self.ws = Workspace.objects.create(user=self.owner, secret='s' * 40)
        self.job = WorkspaceJob.objects.create(
            workspace=self.ws, user=self.owner, name='build', cmd='make')
        mine = SubAgent.objects.create(user=self.owner, name='Mine')
        self.waiting = Trigger.objects.create(
            subagent=mine, mode='event',
            config={'event': 'job.finished', 'job_id': self.job.id})

    def _post(self, **body):
        return APIClient().post(f'/api/workspaces/hooks/{self.ws.secret}/',
                                {'job_id': self.job.id, **body}, format='json')

    @patch('agents.scheduler.launch', new_callable=AsyncMock, return_value='fired')
    def test_a_retried_delivery_does_not_rewrite_or_relaunch(self, launch):
        self.assertEqual(self._post(exit_code=0).status_code, 200)
        self.job.refresh_from_db()
        first_ended = self.job.ended_at

        # The same delivery again, as a retry would send it, with a different result.
        self.assertEqual(self._post(exit_code=1, ok=False).status_code, 200)

        self.assertEqual(launch.await_count, 1)
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, 'done')
        self.assertEqual(self.job.exit_code, 0)
        self.assertEqual(self.job.ended_at, first_ended)
