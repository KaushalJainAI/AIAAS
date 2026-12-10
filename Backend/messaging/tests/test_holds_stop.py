"""
A held send re-checks, at delivery, whether it is still wanted (H-181).

A hold waits 20 s so a watching person can cancel it. If in that window they
stop the run or chat turn that queued it, or pause everything, the send must
not happen. The check runs when the timer fires, and a stop that happened
after the send went out changes nothing.
"""
from __future__ import annotations

from datetime import timedelta
from unittest import mock

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from chat.turn import runs as chat_runs
from core.models import UserProfile
from logs.models import ExecutionLog
from messaging import holds
from messaging.models import PendingSend
from workflow_backend.testclock import freeze_for

User = get_user_model()
SLACK_SEND = 'chat.tools.messaging.slack.send'


class HeldSendStopTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('stopper', 'stop@example.com', 'pw')
        self.slack = mock.AsyncMock(return_value='ts-1')

    def hold(self, *, chat_session_id='', execution_id=''):
        return PendingSend.objects.create(
            user=self.user, tool='message_send',
            payload={'channel': 'slack', 'to': '#team-ops', 'body': 'Deploy at 5?',
                     'draft_id': None},
            label='Slack to #team-ops',
            send_at=timezone.now() - timedelta(seconds=1),
            status='held', chat_session_id=chat_session_id, execution_id=execution_id)

    def deliver(self, row):
        with mock.patch(SLACK_SEND, new=self.slack):
            return async_to_sync(holds.deliver)(row.id)

    def assert_cancelled_not_sent(self, outcome, row, reason):
        self.assertEqual(outcome, 'cancelled')
        self.slack.assert_not_awaited()
        row.refresh_from_db()
        self.assertEqual(row.status, 'cancelled')
        self.assertIn(reason, row.error)


class PausedAccountTests(HeldSendStopTests):
    def test_a_hold_is_cancelled_when_the_account_is_paused_since_it_was_queued(self):
        UserProfile.objects.update_or_create(
            user=self.user, defaults={'paused_until': timezone.now() + timedelta(hours=1)})
        row = self.hold()
        self.assert_cancelled_not_sent(self.deliver(row), row, 'paused')

    def test_an_expired_pause_does_not_cancel(self):
        UserProfile.objects.update_or_create(
            user=self.user, defaults={'paused_until': timezone.now() - timedelta(minutes=1)})
        row = self.hold()
        self.assertEqual(self.deliver(row), 'sent')

    def test_a_pause_on_another_account_does_not_cancel(self):
        other = User.objects.create_user('someone', 'other@example.com', 'pw')
        UserProfile.objects.update_or_create(
            user=other, defaults={'paused_until': timezone.now() + timedelta(hours=1)})
        row = self.hold()
        self.assertEqual(self.deliver(row), 'sent')


class StoppedRunTests(HeldSendStopTests):
    def make_run(self, status):
        return ExecutionLog.objects.create(
            user=self.user, status=status, trigger_type='manual', caller='api',
            started_at=timezone.now())

    def test_a_hold_from_a_cancelled_run_is_cancelled(self):
        log = self.make_run('cancelled')
        row = self.hold(execution_id=str(log.execution_id))
        self.assert_cancelled_not_sent(self.deliver(row), row, 'run')

    def test_a_hold_from_a_run_that_finished_normally_still_sends(self):
        log = self.make_run('completed')
        row = self.hold(execution_id=str(log.execution_id))
        self.assertEqual(self.deliver(row), 'sent')

    def test_a_run_id_that_is_not_a_uuid_does_not_break_delivery(self):
        row = self.hold(execution_id='not-a-uuid')
        self.assertEqual(self.deliver(row), 'sent')


class StoppedChatTurnTests(HeldSendStopTests):
    def turn(self, key, status):
        run = chat_runs.ChatRun(key=key, user_id=self.user.id)
        run.status = status
        return run

    def test_a_hold_from_a_stopped_chat_turn_is_cancelled(self):
        row = self.hold(chat_session_id='sess-stop')
        with mock.patch.dict(chat_runs._runs, {'sess-stop': self.turn('sess-stop', 'stopped')}):
            outcome = self.deliver(row)
        self.assert_cancelled_not_sent(outcome, row, 'chat turn')

    def test_a_hold_from_a_turn_still_running_sends(self):
        row = self.hold(chat_session_id='sess-run')
        with mock.patch.dict(chat_runs._runs, {'sess-run': self.turn('sess-run', 'running')}):
            self.assertEqual(self.deliver(row), 'sent')

    def test_a_turn_that_ended_normally_and_was_forgotten_still_sends(self):
        # Most turns finish before their hold fires; their absence is not a stop.
        row = self.hold(chat_session_id='sess-gone')
        self.assertEqual(self.deliver(row), 'sent')

    def test_a_stopped_turn_of_another_user_does_not_cancel(self):
        row = self.hold(chat_session_id='sess-other')
        run = chat_runs.ChatRun(key='sess-other', user_id=self.user.id + 999)
        run.status = 'stopped'
        with mock.patch.dict(chat_runs._runs, {'sess-other': run}):
            self.assertEqual(self.deliver(row), 'sent')


class StopIsKeptOnTheChatTests(HeldSendStopTests):
    """A stop is written on the conversation, so nothing in the run registry can
    lose it: not a new turn on the same session key (the registry entry is
    replaced), not the registry forgetting a finished run, not a restart.
    Driven through the real stop route."""

    def setUp(self):
        super().setUp()
        from rest_framework_simplejwt.tokens import AccessToken

        from chat.models import ChatSession

        chat_runs.clear()
        self.addCleanup(chat_runs.clear)
        self.clock = freeze_for(self)
        self.session = ChatSession.objects.create(user=self.user, title='ops')
        self.key = str(self.session.id)
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}

    def park(self, status='running'):
        """A registered turn on this chat with no task behind it."""
        run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
        run.status = status
        chat_runs._runs[self.key] = run
        return run

    def stop(self):
        self.park()
        response = self.client.post(
            f'/api/chat/sessions/{self.key}/message/stop/', **self.auth)
        self.assertEqual(response.status_code, 200)

    def test_a_new_turn_on_the_same_session_key_does_not_hide_the_stop(self):
        row = self.hold(chat_session_id=self.key)
        self.clock.advance(seconds=2)
        self.stop()
        self.clock.advance(seconds=2)
        self.park('running')  # the person sent again: the next turn replaced the entry
        self.assert_cancelled_not_sent(self.deliver(row), row, 'chat turn')

    def test_the_stop_survives_the_registry_forgetting_the_turn(self):
        # A restart, or the 300 s collection: the registry no longer has the turn.
        row = self.hold(chat_session_id=self.key)
        self.clock.advance(seconds=2)
        self.stop()
        chat_runs.clear()
        self.assert_cancelled_not_sent(self.deliver(row), row, 'chat turn')

    def test_a_hold_queued_after_the_stop_still_sends(self):
        self.stop()
        self.clock.advance(seconds=2)
        self.park('running')
        row = self.hold(chat_session_id=self.key)
        self.assertEqual(self.deliver(row), 'sent')

    def test_a_workers_hold_is_cancelled_when_the_chat_that_started_it_is_stopped(self):
        # A worker's hold names its own thread and run, not the chat; the run
        # records the chat it worked for (`ExecutionLog.chat_session`).
        log = ExecutionLog.objects.create(
            user=self.user, status='running', trigger_type='api', caller='orchestrator',
            started_at=timezone.now(), chat_session=self.session)
        row = self.hold(chat_session_id='agent-7-worker',
                        execution_id=str(log.execution_id))
        self.clock.advance(seconds=2)
        self.stop()
        self.assert_cancelled_not_sent(self.deliver(row), row, 'chat turn')

    def test_a_stop_does_not_reach_another_users_hold(self):
        other = User.objects.create_user('neighbour', 'n@example.com', 'pw')
        row = PendingSend.objects.create(
            user=other, tool='message_send',
            payload={'channel': 'slack', 'to': '#x', 'body': 'hi', 'draft_id': None},
            label='Slack to #x', send_at=timezone.now() - timedelta(seconds=1),
            status='held', chat_session_id=self.key)
        self.clock.advance(seconds=2)
        self.stop()
        with mock.patch(SLACK_SEND, new=self.slack):
            self.assertEqual(async_to_sync(holds.deliver)(row.id), 'sent')


class StopDuringQueueingTests(HeldSendStopTests):
    """Sprint follow-up 3: the small race. A send whose database write lands
    just after Stop — the tool began queueing it before the stop, the row
    appeared after — was compared against `created_at` and went out, the
    more so once a new turn replaced the registry entry. The comparison is
    now against when the tool began queueing (`queued_at`), made again at
    delivery, and again after the claim."""

    def setUp(self):
        super().setUp()
        from rest_framework_simplejwt.tokens import AccessToken

        from chat.models import ChatSession

        chat_runs.clear()
        self.addCleanup(chat_runs.clear)
        self.clock = freeze_for(self)
        self.session = ChatSession.objects.create(user=self.user, title='ops')
        self.key = str(self.session.id)
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}

    def stop(self):
        run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
        chat_runs._runs[self.key] = run
        response = self.client.post(
            f'/api/chat/sessions/{self.key}/message/stop/', **self.auth)
        self.assertEqual(response.status_code, 200)

    def test_a_hold_whose_write_landed_after_the_stop_is_cancelled(self):
        began = timezone.now()
        self.clock.advance(seconds=2)
        self.stop()
        self.clock.advance(seconds=1)
        # The row lands now (created_at is after the stop), and a new turn
        # is already running on the same chat.
        row = PendingSend.objects.create(
            user=self.user, tool='message_send',
            payload={'channel': 'slack', 'to': '#team-ops', 'body': 'Deploy?',
                     'draft_id': None},
            label='Slack to #team-ops',
            send_at=timezone.now() - timedelta(seconds=1),
            status='held', chat_session_id=self.key, queued_at=began)
        self.assert_cancelled_not_sent(self.deliver(row), row, 'chat turn')

    def test_a_hold_begun_by_the_next_turn_after_the_stop_still_sends(self):
        self.stop()
        self.clock.advance(seconds=2)
        run = chat_runs.ChatRun(key=self.key, user_id=self.user.id)
        run.status = 'running'
        chat_runs._runs[self.key] = run
        row = PendingSend.objects.create(
            user=self.user, tool='message_send',
            payload={'channel': 'slack', 'to': '#team-ops', 'body': 'Deploy?',
                     'draft_id': None},
            label='Slack to #team-ops',
            send_at=timezone.now() - timedelta(seconds=1),
            status='held', chat_session_id=self.key, queued_at=timezone.now())

        self.assertEqual(self.deliver(row), 'sent')

    def test_a_stop_landing_between_the_check_and_the_claim_cancels(self):
        row = self.hold()
        reasons = ['', 'Not sent: the chat turn that queued it was stopped.']
        with mock.patch.object(holds, '_stop_reason', new=mock.AsyncMock(
                side_effect=reasons)):
            outcome = self.deliver(row)

        self.assertEqual(outcome, 'cancelled')
        self.slack.assert_not_awaited()
        row.refresh_from_db()
        self.assertEqual(row.status, 'cancelled')


class CancelledHoldIsNotSentTwiceTests(HeldSendStopTests):
    def test_a_cancelled_hold_is_skipped_by_a_second_delivery(self):
        UserProfile.objects.update_or_create(
            user=self.user, defaults={'paused_until': timezone.now() + timedelta(hours=1)})
        row = self.hold()
        self.assertEqual(self.deliver(row), 'cancelled')
        self.assertEqual(self.deliver(row), 'skipped')
        self.slack.assert_not_awaited()
