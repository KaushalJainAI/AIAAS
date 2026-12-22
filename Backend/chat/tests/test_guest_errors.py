"""E3 (2026-12-22): an unexpected error in guest chat reached the anonymous
visitor with its text. The view sent `Server error: {exc}` and the runtime sent
`Request failed: {exc}`. The exception text belongs in the server log only;
the visitor gets one plain sentence.

Two catches, two tests:
- the view's own catch (a fault while the stream runs), with the stream mocked
  to raise;
- the runtime's catch (a transport failure from the model), through the
  scripted model, so nothing leaves the process.
"""
import json
from unittest import mock

import httpx
from django.test import AsyncClient, TransactionTestCase
from rest_framework.test import APIClient

from chat.guest import runtime as guest_mod
from chat.guest.runtime import GUEST_PREFERRED_MODEL, GUEST_PROVIDER
from chat.tests.test_chat import _seed_guest_models
from llm.testing import fail, scripted_model

MARKER = 'internal-host-9f3c:5432 password=hunter2'
GENERIC = 'Something went wrong on our side while answering'


class GuestStreamErrorTests(TransactionTestCase):

    def setUp(self):
        guest_mod._guest_user_cache.clear()
        _seed_guest_models()
        self.async_client = AsyncClient()
        resp = APIClient().post('/api/chat/guest/sessions/', {'title': 'T'}, format='json')
        self.url = f"/api/chat/guest/sessions/{resp.json()['id']}/message/stream/"

    async def _consume(self, resp) -> str:
        chunks = []
        async for chunk in resp.streaming_content:
            chunks.append(chunk if isinstance(chunk, (bytes, bytearray)) else chunk.encode('utf-8'))
        return b''.join(chunks).decode('utf-8')

    def _assert_no_leak(self, body):
        self.assertIn('"type": "error"', body)
        self.assertIn(GENERIC, body)
        self.assertNotIn('hunter2', body)
        self.assertNotIn('internal-host', body)
        self.assertNotIn('Server error:', body)
        self.assertNotIn('Request failed:', body)

    async def test_view_fault_sends_a_plain_sentence_and_logs_the_exception(self):
        async def boom(messages, *, model=None, temperature=0.6, max_tokens=4096):
            raise RuntimeError(MARKER)
            yield  # pragma: no cover - makes this an async generator

        with mock.patch('chat.guest.views.stream_guest_chat', side_effect=boom), \
                self.assertLogs('chat.guest.views', level='ERROR') as logs:
            resp = await self.async_client.post(
                self.url, data=json.dumps({'content': 'hi'}), content_type='application/json')
            body = await self._consume(resp)

        self._assert_no_leak(body)
        self.assertTrue(any(MARKER in line for line in logs.output),
                        'the exception text must still reach the server log')

    async def test_transport_failure_sends_a_plain_sentence_not_the_exception(self):
        request = httpx.Request('POST', 'https://openrouter.ai/api/v1/chat/completions')
        with scripted_model(fail(httpx.ConnectError(MARKER, request=request)),
                            provider=GUEST_PROVIDER, model=GUEST_PREFERRED_MODEL), \
                self.assertLogs('chat.guest.runtime', level='ERROR'):
            resp = await self.async_client.post(
                self.url, data=json.dumps({'content': 'hi'}), content_type='application/json')
            body = await self._consume(resp)

        # Guard: the call really reached the transport, not the "not configured" branch.
        self.assertNotIn('not configured', body)
        self._assert_no_leak(body)
