"""
Stopping a chat stops the work it delegated (sprint follow-up 2).

`stop_message_stream` cancelled the chat turn and the workers' held sends,
but a delegated run — detached, in its own task — kept running and spending
after the person pressed Stop. The stop now also stops the chat's delegated
runs, through the same door the Run view's stop uses (`cancel_agent_run`,
with the detached-worker fallback `run_cancel` applies).
"""
from __future__ import annotations

import asyncio

from asgiref.sync import async_to_sync, sync_to_async
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from agents.models import HITLRequest, SubAgent
from chat.models import ChatSession
from chat.turn import runs as chat_runs
from chat.views import _stop_delegated_runs
from logs.models import ExecutionLog

User = get_user_model()


class StopStopsDelegatedRunsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('stopper2', 'stop2@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Worker')
        self.session = ChatSession.objects.create(user=self.user, title='ops')
        self.key = str(self.session.id)
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}
        chat_runs.clear()
        self.addCleanup(chat_runs.clear)

    def run_row(self, *, status='paused', user=None, session=None, **fields):
        return ExecutionLog.objects.create(
            user=user or self.user, subagent=self.agent, status=status,
            trigger_type='api', caller='orchestrator', started_at=timezone.now(),
            chat_session=self.session if session is None else session, **fields)

    def stop_chat(self):
        run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
        run.status = 'running'
        chat_runs._runs[self.key] = run
        return self.client.post(
            f'/api/chat/sessions/{self.key}/message/stop/', **self.auth)

    def test_stopping_the_chat_cancels_its_paused_delegated_run(self):
        log = self.run_row(status='paused',
                           input_data={'goal': 'g', 'thread_id': 'thread-1'})
        HITLRequest.objects.create(
            execution=log, user=self.user, node_id='call-1', status='pending')

        response = self.stop_chat()

        self.assertEqual(response.status_code, 200)
        log.refresh_from_db()
        self.assertEqual(log.status, 'cancelled')
        self.assertFalse(
            HITLRequest.objects.filter(execution=log, status='pending').exists())

    def test_stopping_the_chat_leaves_finished_and_foreign_runs_alone(self):
        done = self.run_row(status='completed')
        other_user = User.objects.create_user('other2', 'other2@example.com', 'pw')
        foreign = self.run_row(status='paused', user=other_user)
        other_session = ChatSession.objects.create(user=self.user, title='elsewhere')
        elsewhere = self.run_row(status='paused', session=other_session)

        self.assertEqual(self.stop_chat().status_code, 200)

        for log, status in ((done, 'completed'), (foreign, 'paused'),
                            (elsewhere, 'paused')):
            log.refresh_from_db()
            self.assertEqual(log.status, status)

    def test_a_live_delegated_task_is_cancelled_by_name(self):
        """The helper, driven in the loop the task lives in: a running worker
        is cancelled and its own handler closes the log, as on the Run view."""
        from agents.agent.runtime import _close_log

        log = self.run_row(status='running')

        async def scenario():
            async def fake_worker():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    await _close_log(log, status='cancelled', result={},
                                     tokens=0, error='Run cancelled.')
                    raise

            task = asyncio.get_running_loop().create_task(
                fake_worker(), name=f'agent-run:{log.execution_id}')
            await asyncio.sleep(0)
            fresh_session = await sync_to_async(
                ChatSession.objects.get)(id=self.session.id)
            fresh_user = await sync_to_async(
                User.objects.get)(id=self.user.id)
            await _stop_delegated_runs(fresh_session, fresh_user)
            return task.cancelled()

        self.assertTrue(async_to_sync(scenario)())
        log.refresh_from_db()
        self.assertEqual(log.status, 'cancelled')

    def test_no_delegated_runs_is_not_an_error(self):
        async_to_sync(_stop_delegated_runs)(self.session, self.user)
