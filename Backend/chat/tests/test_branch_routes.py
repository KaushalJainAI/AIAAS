"""Phase 3, routes: a branch send is checked before anything runs.

A stale `path_version` is 409 `path_changed` on both send routes (plan D9).
A malformed branch, or one sent with an approval, is 400. A send reports the
path version it left, so the web app can branch again without a reload.
"""
import re
from unittest.mock import patch

import json

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import AsyncClient, TransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from chat.models import ChatMessage, ChatSession
from chat.turn import runs
from llm.testing import ScriptedModel, always, text

User = get_user_model()
PLAIN = '/api/chat/sessions/{}/message/'
STREAM = '/api/chat/sessions/{}/message/stream/'


async def _no_follow_ups(*_a, **_k):
    return []


async def _consume(resp) -> bytes:
    if not getattr(resp, 'streaming', False):
        return resp.content
    chunks = resp.streaming_content
    if hasattr(chunks, '__aiter__'):
        return b''.join([chunk async for chunk in chunks])
    return b''.join(chunks)


class BranchRouteTests(TransactionTestCase):
    # A transaction, not a TestCase: a stream's turn runs on its own
    # connection, and inside a TestCase's open transaction SQLite locks.
    def setUp(self):
        self.user = User.objects.create_user('branchroute', 'r@example.com', 'pw')
        self.session = ChatSession.objects.create(user=self.user, title='t')
        self.key = str(self.session.id)
        self.auth = f'Bearer {AccessToken.for_user(self.user)}'
        self.question = ChatMessage.objects.create(
            session=self.session, role='user', content='Q')
        ChatMessage.objects.create(
            session=self.session, role='assistant', content='A',
            parent_id=self.question.id)
        self.scripted = ScriptedModel([always(lambda request: text('Fresh answer.'))])
        p = patch('chat.turn.agent.suggest_follow_ups', _no_follow_ups)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(runs._runs.pop, self.key, None)

    def _post(self, url, body):
        # One event loop for the request and the reading of its stream, as
        # chat/tests/test_chat.py does: a turn started by the stream lives
        # on that loop.
        async def go():
            resp = await AsyncClient().post(
                url, data=json.dumps(body), content_type='application/json',
                headers={'Authorization': self.auth})
            if getattr(resp, 'streaming', False):
                resp.body_text = (await _consume(resp)).decode()
            return resp

        with self.scripted.installed():
            return async_to_sync(go)()

    def _message_count(self):
        return ChatMessage.objects.filter(session=self.session).count()

    def _branch(self, path_version, kind='retry', message_id=None):
        return {"content": "again", "branch": {
            "message_id": self.question.id if message_id is None else message_id,
            "kind": kind, "path_version": path_version}}

    def test_a_stale_branch_is_409_path_changed_on_both_routes(self):
        for url in (PLAIN, STREAM):
            with self.subTest(route=url):
                resp = self._post(url.format(self.key), self._branch(7))
                self.assertEqual(resp.status_code, 409)
                self.assertEqual(resp.json()['code'], 'path_changed')
                self.assertTrue(resp.json()['error'])
        self.assertEqual(self._message_count(), 2)
        self.assertEqual(runs._runs.get(self.key), None)

    def test_a_malformed_branch_is_400_on_both_routes(self):
        bad = [
            {"content": "x", "branch": {"message_id": "not-a-number", "kind": "retry", "path_version": 0}},
            {"content": "x", "branch": {"message_id": self.question.id, "kind": "sideways", "path_version": 0}},
            {"content": "x", "branch": "edit"},
        ]
        for url in (PLAIN, STREAM):
            for body in bad:
                with self.subTest(route=url, body=body):
                    resp = self._post(url.format(self.key), body)
                    self.assertEqual(resp.status_code, 400)
                    self.assertIn('error', resp.json())
        self.assertEqual(self._message_count(), 2)

    def test_a_branch_sent_with_an_approval_is_400_on_both_routes(self):
        body = {"content": "", "approve_tool_call": "call_1",
                "branch": {"message_id": self.question.id, "kind": "edit",
                           "path_version": 0}}
        for url in (PLAIN, STREAM):
            with self.subTest(route=url):
                resp = self._post(url.format(self.key), body)
                self.assertEqual(resp.status_code, 400)
        self.assertEqual(self._message_count(), 2)

    def test_a_send_reports_the_path_version_it_left(self):
        resp = self._post(PLAIN.format(self.key), {"content": "from tab one"})
        self.assertEqual(resp.status_code, 200)
        self.session.refresh_from_db()
        self.assertEqual(resp.json()['path_version'], self.session.path_version)
        self.assertEqual(self.session.path_version, 1)

    def test_the_stream_reports_the_path_version_it_left(self):
        resp = self._post(STREAM.format(self.key), {"content": "from tab one"})
        self.assertEqual(resp.status_code, 200)
        match = re.search(r'"path_version": (\d+)', resp.body_text)
        self.assertIsNotNone(match, resp.body_text[-400:])
        self.assertEqual(int(match.group(1)), 1)

    def test_a_send_in_another_tab_makes_an_older_branch_stale(self):
        seen = self.session.path_version
        self._post(PLAIN.format(self.key), {"content": "from tab one"})
        resp = self._post(PLAIN.format(self.key), self._branch(seen))
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()['code'], 'path_changed')
