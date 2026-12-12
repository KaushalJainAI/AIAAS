"""
T5: a provider's retry or replay of one inbound message is stored once. Slack
sends the same `event_id` on every retry, so the second delivery is
acknowledged (200, so Slack stops retrying) without a second row or a second
notification.
"""
import hashlib
import hmac
import json
import time

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from messaging.models import InboundMessage, MessagingAccount

User = get_user_model()


@override_settings(SLACK_SIGNING_SECRET='shh')
class SlackRetryDedupeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('retrier', 'r@example.com', 'pw')
        self.account = MessagingAccount.objects.create(
            user=self.user, channel='slack', label='team', verified=True)
        self.url = reverse('messaging:message_hook', args=['slack', self.account.secret])

    def _post(self, event_id: str, text: str = 'the deploy broke', retry: int | None = None):
        body = json.dumps({
            'type': 'event_callback', 'event_id': event_id,
            'event': {'type': 'message', 'user': 'U1', 'text': text, 'ts': '1'},
        }).encode()
        ts = str(int(time.time()))
        sig = 'v0=' + hmac.new(b'shh', f'v0:{ts}:'.encode() + body, hashlib.sha256).hexdigest()
        extra = {'HTTP_X_SLACK_RETRY_NUM': str(retry)} if retry is not None else {}
        return self.client.post(
            self.url, data=body, content_type='application/json',
            HTTP_X_SLACK_REQUEST_TIMESTAMP=ts, HTTP_X_SLACK_SIGNATURE=sig, **extra)

    def test_a_retry_of_the_same_event_is_stored_once(self):
        first = self._post('Ev1')
        retry = self._post('Ev1', retry=1)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(InboundMessage.objects.filter(account=self.account).count(), 1)

    def test_a_different_event_is_stored_separately(self):
        self._post('Ev1')
        self._post('Ev2', text='another message')
        self.assertEqual(InboundMessage.objects.filter(account=self.account).count(), 2)

    def test_the_provider_id_is_kept_on_the_row(self):
        self._post('Ev9')
        row = InboundMessage.objects.get(account=self.account)
        self.assertEqual(row.provider_id, 'Ev9')
