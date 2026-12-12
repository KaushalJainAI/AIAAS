"""
C9: a send that arrives while the session's turn is still running (a second tab,
or the window right after Stop) is refused with a reason the composer can show.
It used to attach to the live turn, which reported the send as accepted and
then never stored its text.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from rest_framework_simplejwt.tokens import AccessToken

from chat.models import ChatMessage, ChatSession
from chat.turn import runs

User = get_user_model()


class SendWhileAnsweringTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('chatter', 'c@example.com', 'pw')
        self.session = ChatSession.objects.create(user=self.user, title='t')
        self.key = str(self.session.id)
        # The streaming views read a bearer token, not force_authenticate.
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.user)}')
        self.live = runs.ChatRun(key=self.key, user_id=self.user.id)
        runs._runs[self.key] = self.live

    def tearDown(self):
        runs._runs.pop(self.key, None)

    def test_a_send_during_a_live_turn_is_refused_and_not_dropped_silently(self):
        before = ChatMessage.objects.filter(session=self.session).count()

        resp = self.client.post(
            f'/api/chat/sessions/{self.key}/message/stream/',
            {'message': 'sent from the second tab'}, format='json')

        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()['code'], 'turn_in_progress')
        self.assertIn('still answering', resp.json()['error'])
        # Refused means nothing was stored as if it had been sent.
        self.assertEqual(ChatMessage.objects.filter(session=self.session).count(), before)
        self.assertEqual(self.live.status, 'running')
