"""Deleting a chat stops what is running in it first (C10).

The live turn and every run the chat started are stopped the way Stop stops
them, their pending approvals are withdrawn, and only then is the chat
deleted. `GET /api/chat/sessions/<id>/live/` tells the web and mobile apps how
many things the delete will stop, so the confirm can warn the person first.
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
from chat.views import stop_chat_work
from logs.models import ExecutionLog

User = get_user_model()


class DeleteChatStopsWorkTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('deleter', 'deleter@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Worker')
        self.session = ChatSession.objects.create(user=self.user, title='ops')
        self.key = str(self.session.id)
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}
        chat_runs.clear()
        self.addCleanup(chat_runs.clear)

    def _delegated(self, status='paused', **fields):
        return ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status=status,
            trigger_type='api', caller='orchestrator', started_at=timezone.now(),
            chat_session=self.session, input_data={'thread_id': 'thread-del'}, **fields)

    def test_live_reports_the_delegated_runs_still_going(self):
        self._delegated('paused')
        self._delegated('running')
        self._delegated('completed')

        response = self.client.get(f'/api/chat/sessions/{self.key}/live/', **self.auth)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'live_runs': 2})

    def test_live_counts_the_live_turn(self):
        chat_runs._runs[self.key] = chat_runs.ChatRun(key=self.key, user_id=self.user.id)

        response = self.client.get(f'/api/chat/sessions/{self.key}/live/', **self.auth)

        self.assertEqual(response.json(), {'live_runs': 1})

    def test_live_is_zero_for_a_quiet_chat_and_404_for_a_foreign_one(self):
        response = self.client.get(f'/api/chat/sessions/{self.key}/live/', **self.auth)
        self.assertEqual(response.json(), {'live_runs': 0})

        other = User.objects.create_user('nosy', 'nosy@example.com', 'pw')
        foreign = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(other)}'}
        self.assertEqual(
            self.client.get(f'/api/chat/sessions/{self.key}/live/', **foreign).status_code, 404)

    def test_delete_cancels_a_paused_delegated_run_and_withdraws_its_approval(self):
        log = self._delegated('paused')
        HITLRequest.objects.create(execution=log, user=self.user, node_id='c1',
                                   status='pending')

        response = self.client.delete(f'/api/chat/sessions/{self.key}/', **self.auth)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(ChatSession.objects.filter(id=self.session.id).exists())
        log.refresh_from_db()
        self.assertEqual(log.status, 'cancelled')
        self.assertFalse(HITLRequest.objects.filter(execution=log, status='pending').exists())

    def test_delete_with_a_live_turn_and_run_stops_both(self):
        """A live turn (a task in this loop) and a delegated worker (another task,
        named as the runtime names them) are both cancelled before the delete."""
        worker_log = self._delegated('running')
        seen = {}

        async def scenario():
            async def turn():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    seen['turn'] = True
                    raise

            async def worker():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    seen['worker'] = True
                    raise

            loop = asyncio.get_running_loop()
            turn_task = loop.create_task(turn())
            run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
            run.task = turn_task
            chat_runs._runs[self.key] = run
            worker_task = loop.create_task(
                worker(), name=f'agent-run:{worker_log.execution_id}')
            await asyncio.sleep(0)

            session = await sync_to_async(ChatSession.objects.get)(id=self.session.id)
            user = await sync_to_async(User.objects.get)(id=self.user.id)
            await stop_chat_work(session, user)
            await asyncio.sleep(0)
            return run, turn_task, worker_task

        run, turn_task, worker_task = async_to_sync(scenario)()

        self.assertTrue(turn_task.cancelled())
        self.assertTrue(worker_task.cancelled())
        self.assertEqual(run.status, 'stopped')
        self.assertTrue(seen.get('turn') and seen.get('worker'))

    def test_a_chat_with_no_work_deletes_normally(self):
        response = self.client.delete(f'/api/chat/sessions/{self.key}/', **self.auth)
        self.assertEqual(response.status_code, 204)
