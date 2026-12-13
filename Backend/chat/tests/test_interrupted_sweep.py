"""C4 (gap register): a chat turn cut by a deploy leaves an interrupted
marker instead of a user message with no answer and no explanation."""
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from chat.models import ChatMessage, ChatSession
from chat.turn.runs import sweep_interrupted_turns


class InterruptedTurnSweepC4Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='c4user', password='pw')

    def _session_with_user_message(self, age_seconds):
        session = ChatSession.objects.create(user=self.user)
        msg = ChatMessage.objects.create(
            session=session, role='user', content='hello?')
        ChatMessage.objects.filter(pk=msg.pk).update(
            created_at=timezone.now() - timedelta(seconds=age_seconds))
        return session

    def test_c4_an_old_unanswered_turn_gets_an_interrupted_marker(self):
        session = self._session_with_user_message(3600)
        result = async_to_sync(sweep_interrupted_turns)()
        self.assertEqual(result['marked'], 1)
        marker = ChatMessage.objects.get(session=session, role='assistant')
        self.assertTrue(marker.metadata['interrupted'])
        self.assertTrue(marker.is_record)
        self.assertIn('interrupted', marker.content)

    def test_c4_a_recent_unanswered_turn_is_left_alone(self):
        session = self._session_with_user_message(10)
        result = async_to_sync(sweep_interrupted_turns)()
        self.assertEqual(result['marked'], 0)
        self.assertFalse(
            ChatMessage.objects.filter(
                session=session, role='assistant').exists())

    def test_c4_the_marker_is_written_once(self):
        self._session_with_user_message(3600)
        async_to_sync(sweep_interrupted_turns)()
        again = async_to_sync(sweep_interrupted_turns)()
        self.assertEqual(again['marked'], 0)
