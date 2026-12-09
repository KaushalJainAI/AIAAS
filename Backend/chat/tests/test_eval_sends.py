"""
An eval that reaches a real send tool (outside an eval world, whose simulators
answer instead) may message only recipients on `EVAL_SEND_ALLOWLIST`, empty by
default, and what it sends always says an AI sent it
(`core/safety/outbound.py::eval_refusal`, `disclose`).

Nothing here reaches Slack or Google: the adapter and `send_json` are replaced.
"""
from __future__ import annotations

import json
from unittest import mock

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from chat.tools import execute_tool
from chat.tools.google import gmail
from core.safety import outbound
from messaging.models import MessagingAccount, PendingSend

User = get_user_model()

SLACK_SEND = 'chat.tools.messaging.slack.send'
SEND_JSON = 'chat.tools.google.gmail.send_json'
EVAL = {'caller': 'eval'}


class EvalMessageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('evaluator', 'e@example.com', 'pw')
        MessagingAccount.objects.create(
            user=self.user, channel='slack', label='team', verified=True)
        self.slack = mock.AsyncMock(return_value='ts-1')

    def send(self, to='#team-ops', body='Status?'):
        with mock.patch(SLACK_SEND, new=self.slack):
            return json.loads(async_to_sync(execute_tool)(
                'message_send', {'channel': 'slack', 'to': to, 'body': body},
                {'user_id': self.user.id, **EVAL}))

    def test_an_eval_send_is_refused_by_default(self):
        out = self.send()
        self.assertIn('EVAL_SEND_ALLOWLIST', out['error'])
        self.assertIn('#team-ops', out['error'])
        self.slack.assert_not_awaited()
        self.assertEqual(PendingSend.objects.count(), 0)

    @override_settings(EVAL_SEND_ALLOWLIST=['#eval-sandbox'])
    def test_a_recipient_not_on_the_allowlist_is_refused(self):
        out = self.send(to='#team-ops')
        self.assertIn('not on it', out['error'])
        self.slack.assert_not_awaited()

    @override_settings(EVAL_SEND_ALLOWLIST=['#team-ops'], OUTBOUND_AI_DISCLOSURE='never')
    def test_an_allowed_eval_send_goes_and_always_says_an_ai_sent_it(self):
        out = self.send()
        self.assertTrue(out['sent'])
        self.slack.assert_awaited_once()
        self.assertIn(outbound.DISCLOSURE, self.slack.call_args.kwargs['body'])

    def test_a_chat_send_is_not_touched_by_the_eval_allowlist(self):
        with mock.patch(SLACK_SEND, new=self.slack), \
                mock.patch('chat.tools.talk.spawn') as start:
            out = json.loads(async_to_sync(execute_tool)(
                'message_send', {'channel': 'slack', 'to': '#team-ops', 'body': 'hi'},
                {'user_id': self.user.id, 'caller': 'chat', 'session_id': 's'}))
        start.call_args.args[0].close()
        self.assertTrue(out['queued'])


class EvalEmailTests(TestCase):
    ARGS = {'to': 'bob@example.com', 'subject': 'Hi', 'body': 'Body text'}

    def setUp(self):
        self.user = User.objects.create_user('mailer', 'm@example.com', 'pw')
        self.send_json = mock.AsyncMock(return_value={'id': 'm1', 'threadId': 't1'})

    def send(self, args=None):
        with mock.patch(SEND_JSON, new=self.send_json):
            return json.loads(async_to_sync(gmail.gmail_send_message)(
                dict(args or self.ARGS), {'user_id': self.user.id, **EVAL}))

    def test_an_eval_email_is_refused_by_default(self):
        out = self.send()
        self.assertEqual(out['status'], 'error')
        self.assertIn('EVAL_SEND_ALLOWLIST', out['error'])
        self.send_json.assert_not_awaited()

    @override_settings(EVAL_SEND_ALLOWLIST=['@example.com'])
    def test_a_domain_entry_allows_the_email_and_it_carries_the_disclosure(self):
        out = self.send()
        self.assertEqual(out['status'], 'success')
        self.send_json.assert_awaited_once()
        raw = self.send_json.call_args.kwargs['json']['raw']
        import base64

        self.assertIn(outbound.DISCLOSURE, base64.urlsafe_b64decode(raw).decode())

    @override_settings(EVAL_SEND_ALLOWLIST=['@example.com'])
    def test_every_copy_recipient_must_be_allowed_too(self):
        out = self.send({**self.ARGS, 'bcc': 'someone@elsewhere.org'})
        self.assertIn('someone@elsewhere.org', out['error'])
        self.send_json.assert_not_awaited()

    @override_settings(EVAL_SEND_ALLOWLIST=['@example.com'])
    def test_a_reply_with_no_named_recipient_is_refused(self):
        out = self.send({'body': 'Thanks', 'reply_to_message_id': 'abc'})
        self.assertIn('name every recipient', out['error'])
        self.send_json.assert_not_awaited()


class EvalPolicyTests(SimpleTestCase):
    def test_only_an_eval_is_refused(self):
        for caller in ('chat', 'api', 'orchestrator', 'trigger', 'mission'):
            self.assertIsNone(outbound.eval_refusal({'caller': caller}, ['x@y.z']))
        self.assertIsNotNone(outbound.eval_refusal(EVAL, ['x@y.z']))

    @override_settings(EVAL_SEND_ALLOWLIST='a@x.com, @team.org')
    def test_the_allowlist_reads_the_comma_separated_env_form(self):
        self.assertEqual(outbound.eval_allowlist(), ('a@x.com', '@team.org'))
        self.assertIsNone(outbound.eval_refusal(EVAL, ['a@x.com', 'b@team.org']))

    @override_settings(OUTBOUND_AI_DISCLOSURE='never')
    def test_never_still_discloses_for_an_eval_only(self):
        self.assertEqual(outbound.disclose('hi', {'caller': 'trigger'}), 'hi')
        self.assertIn(outbound.DISCLOSURE, outbound.disclose('hi', EVAL))

    def test_the_disclosure_is_never_added_twice(self):
        once = outbound.disclose('hi', EVAL)
        self.assertEqual(outbound.disclose(once, EVAL), once)
