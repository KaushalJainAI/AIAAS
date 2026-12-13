"""C7 and C12: Stop stops the turn's workers; a conversation's live runs are capped."""
from __future__ import annotations

from datetime import timedelta

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from agents.models import SubAgent
from chat.models import ChatMessage, ChatSession
from chat.turn import runs as chat_runs
from logs.models import ExecutionLog

User = get_user_model()


class StopStopsWorkersTests(TestCase):
    def setUp(self):
        from rest_framework_simplejwt.tokens import AccessToken

        chat_runs.clear()
        self.addCleanup(chat_runs.clear)
        self.user = User.objects.create_user('stopw', 'stopw@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='W', prompt='p')
        self.session = ChatSession.objects.create(user=self.user, title='t')
        self.key = str(self.session.id)
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}

    def _log(self, started_at, status='paused'):
        return ExecutionLog.objects.create(
            subagent=self.agent, user=self.user, status=status, caller='chat',
            chat_session=self.session, started_at=started_at,
            input_data={'goal': 'g', 'thread_id': ''})

    def test_c7_stop_stops_the_turns_detached_workers(self):
        earlier = self._log(timezone.now() - timedelta(hours=1))
        message = ChatMessage.objects.create(session=self.session, role='user', content='go')
        worker = self._log(timezone.now() + timedelta(seconds=1))
        run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
        run.frames.append((chat_runs.Event.STATUS, {'user_message_id': message.id}))
        chat_runs._runs[self.key] = run

        response = self.client.post(f'/api/chat/sessions/{self.key}/message/stop/', **self.auth)

        self.assertEqual(response.status_code, 200)
        worker.refresh_from_db()
        earlier.refresh_from_db()
        self.assertEqual(worker.status, 'cancelled')
        # Merged semantics (parent reconciliation): sprint follow-up 2's
        # chat-wide sweep (_stop_delegated_runs) also runs on Stop, so an
        # earlier turn's live run on this chat stops too — superseding this
        # test's original turn-scoped expectation (left alone).
        self.assertEqual(earlier.status, 'cancelled')


class ConversationCapTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('capw', 'capw@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='W', prompt='p')
        self.session = ChatSession.objects.create(user=self.user, title='t')

    @override_settings(CHAT_MAX_LIVE_RUNS=2)
    def test_c12_a_conversation_at_its_cap_starts_no_more_runs(self):
        from agents.agent.runtime import AgentRunRefused, check_conversation_runs

        for _ in range(2):
            ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                        status='running', chat_session=self.session,
                                        started_at=timezone.now())
        with self.assertRaises(AgentRunRefused):
            async_to_sync(check_conversation_runs)(self.user, str(self.session.id))

    @override_settings(CHAT_MAX_LIVE_RUNS=2)
    def test_c12_finished_runs_and_other_chats_do_not_count(self):
        from agents.agent.runtime import check_conversation_runs

        ExecutionLog.objects.create(subagent=self.agent, user=self.user, status='completed',
                                    chat_session=self.session, started_at=timezone.now())
        async_to_sync(check_conversation_runs)(self.user, str(self.session.id))
        async_to_sync(check_conversation_runs)(self.user, '')
