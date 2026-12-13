"""T2 (gap register): e-sign sends carry a callback URL + per-request
secret, and unanswered sent requests expire instead of circulating
for ever."""
from datetime import timedelta
from unittest.mock import AsyncMock, Mock, patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from esign.models import SignatureRequest
from esign.provider import callback_url_for, expire_stale, send


class CallbackT2Tests(TestCase):
    @override_settings(ESIGN_CALLBACK_BASE_URL='https://sign.example.test/')
    def test_t2_callback_url_names_the_request_hook(self):
        self.assertEqual(
            callback_url_for('s3cr3t'),
            'https://sign.example.test/api/esign/hooks/s3cr3t/')

    @override_settings(ESIGN_CALLBACK_BASE_URL='')
    def test_t2_no_base_means_no_callback(self):
        self.assertEqual(callback_url_for('s3cr3t'), '')

    @override_settings(ESIGN_ENGINE='documenso',
                       ESIGN_REMOTE_URL='https://provider.test/send')
    def test_t2_send_posts_callback_and_secret(self):
        client = Mock()
        resp = Mock(status_code=200)
        resp.json.return_value = {'request_id': 'req-1'}
        client.post = AsyncMock(return_value=resp)
        with patch('workflow_backend.httpclient.shared_client',
                   return_value=client):
            request_id = async_to_sync(send)(
                filename='offer.pdf', data=b'%PDF', signers=[{'name': 'A'}],
                callback_url='https://cb.test/api/esign/hooks/s3cr3t/',
                webhook_secret='s3cr3t')
        self.assertEqual(request_id, 'req-1')
        form = client.post.await_args.kwargs['data']
        self.assertEqual(form['callback_url'],
                         'https://cb.test/api/esign/hooks/s3cr3t/')
        self.assertEqual(form['webhook_secret'], 's3cr3t')


class ExpiryT2Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='t2u', password='pw')

    def _row(self, status, age_days):
        row = SignatureRequest.objects.create(
            user=self.user, path='/offer.pdf', signers=[], status=status)
        SignatureRequest.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - timedelta(days=age_days))
        return row

    def test_t2_an_old_unanswered_request_expires(self):
        row = self._row('sent', 45)
        self.assertEqual(expire_stale(days=30), 1)
        row.refresh_from_db()
        self.assertEqual(row.status, 'expired')

    def test_t2_a_recent_sent_request_stays(self):
        row = self._row('sent', 2)
        self.assertEqual(expire_stale(days=30), 0)
        row.refresh_from_db()
        self.assertEqual(row.status, 'sent')

    def test_t2_a_completed_request_is_never_expired(self):
        row = self._row('completed', 90)
        self.assertEqual(expire_stale(days=30), 0)
        row.refresh_from_db()
        self.assertEqual(row.status, 'completed')
