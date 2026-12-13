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
from chat.tools.google import calendar, gmail
from core.safety import outbound
from messaging import holds
from messaging.models import MessagingAccount, PendingSend
from core.tests.verified_users import verified_user

User = get_user_model()

SLACK_SEND = 'chat.tools.messaging.slack.send'
SEND_JSON = 'chat.tools.google.gmail.send_json'
EVAL = {'caller': 'eval'}


class EvalMessageTests(TestCase):
    def setUp(self):
        self.user = verified_user('evaluator', 'e@example.com', 'pw')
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
        self.user = verified_user('mailer', 'm@example.com', 'pw')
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


class EvalCalendarTests(TestCase):
    """Calendar invites are sends (sprint follow-up 1): an eval invite meets
    `EVAL_SEND_ALLOWLIST`, and an invite a person is watching waits in the
    send window like a message does."""

    CREATE = {'summary': 'Offsite', 'start': '2026-12-20', 'end': '2026-12-21',
              'attendees': ['bob@example.com']}

    def setUp(self):
        self.user = verified_user('calendareval', 'caleval@example.com', 'pw')
        self.send_json = mock.AsyncMock(
            return_value={'id': 'e1', 'summary': 'Offsite', 'attendees': []})
        self.get_json = mock.AsyncMock(return_value={
            'id': 'e3', 'attendees': [
                {'email': 'me@example.com', 'self': True},
                {'email': 'bob@example.com'},
            ]})

    def call(self, fn, args, context=None):
        patches = (mock.patch('chat.tools.google.calendar.send_json', new=self.send_json),
                   mock.patch('chat.tools.google.calendar.get_json', new=self.get_json),
                   mock.patch('chat.tools.google.calendar.spawn',
                              new=mock.MagicMock(side_effect=lambda coro, name=None: coro.close())))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return json.loads(async_to_sync(fn)(dict(args), context or {'user_id': self.user.id, **EVAL}))

    def test_an_eval_invite_is_refused_by_default(self):
        out = self.call(calendar.calendar_create_event, self.CREATE)
        self.assertIn('EVAL_SEND_ALLOWLIST', out['error'])
        self.send_json.assert_not_awaited()

    @override_settings(EVAL_SEND_ALLOWLIST=['@example.com'])
    def test_an_allowlisted_invite_goes(self):
        out = self.call(calendar.calendar_create_event, self.CREATE)
        self.assertEqual(out.get('event_id'), 'e1', out)
        self.send_json.assert_awaited_once()

    def test_an_eval_invite_with_updates_off_notifies_nobody_and_goes(self):
        out = self.call(calendar.calendar_create_event,
                        {**self.CREATE, 'send_updates': 'none'})
        self.assertEqual(out.get('event_id'), 'e1', out)

    def test_an_eval_event_with_no_attendees_is_not_a_send(self):
        out = self.call(calendar.calendar_create_event,
                        {k: v for k, v in self.CREATE.items() if k != 'attendees'})
        self.assertEqual(out.get('event_id'), 'e1', out)

    def test_an_eval_cancellation_is_refused_because_its_recipients_are_unnamed(self):
        out = self.call(calendar.calendar_delete_event, {'event_id': 'e1'})
        self.assertIn('name every recipient', out['error'])
        self.send_json.assert_not_awaited()

    @override_settings(EVAL_SEND_ALLOWLIST=['@example.com'])
    def test_an_eval_rsvp_to_allowlisted_people_goes(self):
        out = self.call(calendar.calendar_respond_to_event,
                        {'event_id': 'e3', 'response': 'accepted'})
        self.assertEqual(out.get('response'), 'accepted', out)

    def test_an_eval_rsvp_is_refused_when_others_are_not_allowlisted(self):
        out = self.call(calendar.calendar_respond_to_event,
                        {'event_id': 'e3', 'response': 'accepted'})
        self.assertIn('bob@example.com', out['error'])
        # The event was read, but the RSVP (the PATCH) never went out.
        self.send_json.assert_not_awaited()

    def test_a_watched_invite_waits_in_the_send_window_then_goes(self):
        out = self.call(calendar.calendar_create_event, self.CREATE,
                        {'user_id': self.user.id, 'caller': 'chat', 'session_id': 's1'})
        self.assertTrue(out['queued'])
        self.send_json.assert_not_awaited()
        row = PendingSend.objects.get(tool='calendar_create_event')
        self.assertEqual(row.status, 'held')

        from django.utils import timezone

        PendingSend.objects.filter(pk=row.id).update(
            send_at=timezone.now() - timezone.timedelta(seconds=1))
        self.assertEqual(async_to_sync(holds.deliver)(row.id), 'sent')
        self.send_json.assert_awaited_once()
        row.refresh_from_db()
        self.assertEqual(row.status, 'sent')


class EvalApiCallerTests(TestCase):
    """An eval may read through `call_api` but not write through it: a write
    could reach a real messaging API, and its recipients cannot be checked
    (sprint follow-up 1)."""

    def setUp(self):
        from datasources.models import ApiConnection

        self.user = verified_user('apieval', 'apieval@example.com', 'pw')
        self.conn = ApiConnection.objects.create(
            user=self.user, name='Eval API', base_url='https://93.184.216.34/v1',
            auth={'type': 'none'}, allowed_methods=['GET', 'POST'])
        self.client = mock.MagicMock()
        resp = mock.MagicMock(status_code=200, headers={'content-type': 'application/json'})
        resp.json.return_value = {'ok': True}
        self.client.request = mock.AsyncMock(return_value=resp)
        self.client.get = mock.AsyncMock(return_value=resp)

    def call(self, method):
        with mock.patch('workflow_backend.httpclient.shared_client',
                        return_value=self.client):
            return json.loads(async_to_sync(execute_tool)(
                'call_api',
                {'connection': self.conn.id, 'method': method, 'path': '/zones'},
                {'user_id': self.user.id, **EVAL}))

    def test_an_eval_write_is_refused_and_never_reaches_the_wire(self):
        out = self.call('POST')
        self.assertIn('EVAL_SEND_ALLOWLIST', out['error'])
        self.client.request.assert_not_awaited()

    def test_an_eval_read_still_goes(self):
        out = self.call('GET')
        self.assertEqual(out.get('status'), 200, out)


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

