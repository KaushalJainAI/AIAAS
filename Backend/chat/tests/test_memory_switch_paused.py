"""
C18: memory cannot be switched on or off while a turn waits for an approval.
Memory picks the checkpoint thread a resume reads, so a switch under an open
pause orphaned the approval. The switch is refused with the reason; once the
pause is answered, the switch goes through.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession

User = get_user_model()


class MemorySwitchWhilePausedTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('pauser', 'p@example.com', 'pw')
        self.session = ChatSession.objects.create(user=self.user, title='t', memory_enabled=True)
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.url = f'/api/chat/sessions/{self.session.id}/'

    def _pause(self):
        ChatMessage.objects.create(
            session=self.session, role='assistant', content='Please approve the deploy.',
            metadata={'awaiting_approval': True, 'paused_thread_id': str(self.session.id)})

    def test_switching_memory_off_while_paused_is_refused_with_the_reason(self):
        self._pause()
        resp = self.client.patch(self.url, {'memory_enabled': False}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('waiting for your approval', str(resp.json()))
        self.session.refresh_from_db()
        self.assertTrue(self.session.memory_enabled)

    def test_switching_memory_on_while_paused_is_refused_too(self):
        self.session.memory_enabled = False
        self.session.save(update_fields=['memory_enabled'])
        self._pause()
        resp = self.client.patch(self.url, {'memory_enabled': True}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.session.refresh_from_db()
        self.assertFalse(self.session.memory_enabled)

    def test_switching_memory_is_allowed_when_nothing_is_paused(self):
        resp = self.client.patch(self.url, {'memory_enabled': False}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.session.refresh_from_db()
        self.assertFalse(self.session.memory_enabled)

    def test_a_pause_that_was_answered_no_longer_blocks_the_switch(self):
        self._pause()
        ChatMessage.objects.create(session=self.session, role='assistant', content='Deployed.')
        resp = self.client.patch(self.url, {'memory_enabled': False}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
