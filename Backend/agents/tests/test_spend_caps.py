"""
The spend cap as a value, and what a run does when it reaches it.

Pinned here: `null` is unlimited and `0` is a cap of nothing (A4); an attended
run that reaches its cap pauses and asks to raise it, and a person's answer
changes the agent's cap or stops the run (`agents/agent/spend_cap.py`,
`chat/turn/agent.py::_spend_gate`); an unattended run is refused and its owner
is told where to raise it. Calls into the turn engine go through the real
graph functions with the model never reached, so no model is faked.
"""
from __future__ import annotations

import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from agents.agent.runtime import AgentRunRefused, check_guardrails, spend_cap_of
from agents.agent.spend_cap import SUGGESTED, SpendCapRefused, decide, parse_cap
from agents.config import AgentSerializer
from agents.models import HITLRequest, SubAgent
from agents.spend import SpendCapHit, make_hit, run_rupees, suggested_cap
from logs.models import ExecutionLog
from workflow_backend.thresholds import RUPEES_PER_MILLION_TOKENS

User = get_user_model()


def _tokens_for(rupees: int) -> int:
    return rupees * 1_000_000 // RUPEES_PER_MILLION_TOKENS


class CapValueTests(TestCase):
    def test_null_is_unlimited_and_zero_is_a_real_cap(self):
        unlimited = SubAgent(guardrails={'spendCapRupees': None})
        nothing = SubAgent(guardrails={'spendCapRupees': 0})
        self.assertIsNone(spend_cap_of(unlimited))
        self.assertEqual(spend_cap_of(nothing), 0)

    def test_the_serializer_takes_null_and_refuses_a_negative_cap(self):
        field = AgentSerializer().fields['spendCapRupees']
        self.assertIsNone(field.run_validation(None))
        self.assertEqual(field.run_validation(0), 0)
        with self.assertRaises(ValidationError):
            field.run_validation(-1)

    def test_parse_cap_reads_a_number_or_unlimited(self):
        self.assertIsNone(parse_cap('unlimited'))
        self.assertIsNone(parse_cap(None))
        self.assertIsNone(parse_cap(''))
        self.assertEqual(parse_cap('750'), 750)
        self.assertEqual(parse_cap(0), 0)
        for bad in ('abc', -5, True, 1.5):
            with self.assertRaises(SpendCapRefused):
                parse_cap(bad)

    def test_a_suggested_cap_doubles_and_always_clears_the_spend(self):
        self.assertEqual(suggested_cap(300, 120), 600)
        self.assertEqual(suggested_cap(300, 900), 1000)  # spend + 100 wins
        self.assertEqual(suggested_cap(0, 0), 100)


class ZeroCapTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='zero', password='pw')
        self.agent = SubAgent.objects.create(
            user=self.user, name='Zero', guardrails={'spendCapRupees': 0},
        )

    def test_a_zero_cap_refuses_an_unattended_run_and_tells_the_owner(self):
        from notifications.models import Notification

        with self.assertRaises(AgentRunRefused):
            async_to_sync(check_guardrails)(self.agent, self.user, caller='trigger')
        self.assertTrue(Notification.objects.filter(
            user=self.user, type='workflow_failed').exists())

    def test_a_zero_cap_lets_a_watched_run_start_so_it_can_pause(self):
        async_to_sync(check_guardrails)(self.agent, self.user, caller='api')  # no raise

    def test_unlimited_never_refuses(self):
        self.agent.guardrails = {'spendCapRupees': None}
        ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                    status='completed', tokens_used=_tokens_for(9999))
        async_to_sync(check_guardrails)(self.agent, self.user, caller='trigger')  # no raise


class LegacyCapMigrationTests(TestCase):
    def test_zero_and_missing_caps_become_unlimited_and_real_caps_stay(self):
        module = importlib.import_module(
            'agents.migrations.0030_spend_cap_zero_is_unlimited_to_null')
        zero = SubAgent.objects.create(user=User.objects.create_user('m1', 'm1@x.io', 'pw'),
                                       name='Zero', guardrails={'spendCapRupees': 0})
        missing = SubAgent.objects.create(user=User.objects.create_user('m2', 'm2@x.io', 'pw'),
                                          name='Missing', guardrails={'autonomy': 'ask'})
        real = SubAgent.objects.create(user=User.objects.create_user('m3', 'm3@x.io', 'pw'),
                                       name='Real', guardrails={'spendCapRupees': 300})

        module.forwards(django_apps, None)

        zero.refresh_from_db(); missing.refresh_from_db(); real.refresh_from_db()
        self.assertIsNone(zero.guardrails['spendCapRupees'])
        self.assertIsNone(missing.guardrails['spendCapRupees'])
        self.assertEqual(missing.guardrails['autonomy'], 'ask')
        self.assertEqual(real.guardrails['spendCapRupees'], 300)


class PauseOrStopTests(TestCase):
    """`_spend_gate` in isolation: the decision before a model call."""

    def setUp(self):
        self.events = []

        async def sink(event, payload):
            self.events.append((event, payload))

        self.sink = sink

    def _turn(self, *, pausable: bool, hit):
        class Guard:
            def __init__(self):
                self.pausable = pausable

            async def check(self):
                return hit

        return SimpleNamespace(spend_guard=Guard(), sink=self.sink, session_id='thread-x')

    def _state(self, **meta):
        return {'messages': [], 'metadata': dict(meta)}

    def test_under_the_cap_the_model_is_called(self):
        from chat.turn.agent import _spend_gate

        turn = self._turn(pausable=True, hit=None)
        self.assertIsNone(async_to_sync(_spend_gate)(turn, self._state(), 0))

    def test_an_unwatched_run_stops_with_the_cap_sentence(self):
        from chat.turn.agent import SPEND_STOP_KEY, _spend_gate

        hit = make_hit(spent=120, cap=100)
        out = async_to_sync(_spend_gate)(self._turn(pausable=False, hit=hit),
                                         self._state(), 0)
        self.assertEqual(out['provider_error'], hit.stop)
        self.assertEqual(out['metadata'][SPEND_STOP_KEY], hit.stop)
        self.assertEqual(self.events, [])

    def test_a_refused_pause_stops_the_run(self):
        from chat.turn.agent import SPEND_STOP_KEY, _spend_gate

        hit = make_hit(spent=120, cap=100)
        state = self._state(rejected_tool_calls={'spend-cap:0': 'no'})
        out = async_to_sync(_spend_gate)(self._turn(pausable=True, hit=hit), state, 0)
        self.assertIn(SPEND_STOP_KEY, out['metadata'])

    def test_a_watched_run_asks_and_pauses(self):
        from chat.turn import agent as turn_agent

        hit = make_hit(spent=120, cap=100)

        class Paused(Exception):
            pass

        def fake_interrupt(message):
            raise Paused(message)

        with patch.object(turn_agent, 'interrupt', side_effect=fake_interrupt):
            with self.assertRaises(Paused):
                async_to_sync(turn_agent._spend_gate)(
                    self._turn(pausable=True, hit=hit), self._state(), 0)
        event, payload = self.events[0]
        self.assertEqual(payload['kind'], 'spend_cap')
        self.assertEqual(payload['call_id'], 'spend-cap:0')
        self.assertEqual(payload['detail']['sentence'], hit.ask)
        self.assertIn('Raise the cap to ₹220', hit.ask)  # max(200, 120 + 100)


class RunSpendGuardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='guard', password='pw')
        self.agent = SubAgent.objects.create(user=self.user, name='G')

    def test_a_live_run_counts_its_ledger_rows_and_nothing_is_double_counted(self):
        from agents.spend import AgentSpendGuard, rupees_for
        from logs.models import CostEntry

        closed = ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                             status='completed',
                                             tokens_used=_tokens_for(60))
        live = ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                           status='running')
        CostEntry.objects.create(user=self.user, kind='sms', amount_inr=50,
                                 execution=live, source='message_send:c1')
        guard = AgentSpendGuard(agent=self.agent, user=self.user, cap=100,
                                execution_pk=live.pk, pausable=True)
        hit = async_to_sync(guard.check)()
        self.assertIsNotNone(hit)
        self.assertEqual(hit.spent, rupees_for(closed.tokens_used) + 50)
        self.assertEqual(run_rupees(live.pk), 50)

    def test_a_parked_failed_write_counts_toward_the_cap(self):
        from agents.spend import AgentSpendGuard

        live = ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                           status='running', unrecorded_rupees=120)
        guard = AgentSpendGuard(agent=self.agent, user=self.user, cap=100,
                                execution_pk=live.pk, pausable=False)
        hit = async_to_sync(guard.check)()
        self.assertEqual(hit.spent, 120)


class DecideTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='decider', password='pw')
        self.agent = SubAgent.objects.create(
            user=self.user, name='Decider', guardrails={'spendCapRupees': 100},
        )
        ExecutionLog.objects.create(subagent=self.agent, user=self.user,
                                    status='completed', tokens_used=_tokens_for(120))

    def test_a_cap_that_does_not_cover_the_spend_is_refused_and_nothing_changes(self):
        with self.assertRaises(SpendCapRefused):
            async_to_sync(decide)(self.agent, self.user, thread_id='t-1',
                                  call_id='spend-cap:0', approve=True, new_cap=50)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.guardrails['spendCapRupees'], 100)

    def test_approving_saves_the_new_cap_through_the_serializer(self):
        async_to_sync(decide)(self.agent, self.user, thread_id='t-2',
                              call_id='spend-cap:0', approve=True, new_cap=800)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.guardrails['spendCapRupees'], 800)

    def test_approving_unlimited_stores_null(self):
        async_to_sync(decide)(self.agent, self.user, thread_id='t-3',
                              call_id='spend-cap:0', approve=True, new_cap=None)
        self.agent.refresh_from_db()
        self.assertIsNone(self.agent.guardrails['spendCapRupees'])

    def test_approving_without_a_number_raises_the_offered_cap(self):
        async_to_sync(decide)(self.agent, self.user, thread_id='t-4',
                              call_id='spend-cap:0', approve=True, new_cap=SUGGESTED)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.guardrails['spendCapRupees'], 220)  # max(200, 120 + 100)


class InboxSpendCapAnswerTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='inbox', password='pw')
        self.client.force_authenticate(user=self.user)
        self.agent = SubAgent.objects.create(user=self.user, name='Inbox agent')
        self.log = ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status='paused', thread_id='thread-9',
            input_data={'thread_id': 'thread-9', 'goal': 'g'},
        )
        self.row = HITLRequest.objects.create(
            user=self.user, execution=self.log, node_id='spend-cap:2',
            request_type='approval', title='Raise the spend cap?', message='m',
            context_data={'tool': 'spend_cap', 'call_id': 'spend-cap:2',
                          'thread_id': 'thread-9', 'agent_id': self.agent.id},
        )

    def respond(self, **body):
        return self.client.post(f'/api/orchestrator/hitl/{self.row.request_id}/respond/',
                                body, format='json')

    def test_approving_with_unlimited_passes_null_and_resumes(self):
        with patch('agents.agent.spend_cap.decide', new_callable=AsyncMock) as decide_mock, \
             patch('agents.agent.runtime.resume_agent_run', new_callable=AsyncMock) as resume:
            resume.return_value = 'exec-1'
            response = self.respond(action='approve', value='unlimited')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['resumed'])
        kwargs = decide_mock.await_args.kwargs
        self.assertTrue(kwargs['approve'])
        self.assertIsNone(kwargs['new_cap'])

    def test_approving_without_a_value_offers_the_suggested_cap(self):
        with patch('agents.agent.spend_cap.decide', new_callable=AsyncMock) as decide_mock, \
             patch('agents.agent.runtime.resume_agent_run', new_callable=AsyncMock) as resume:
            resume.return_value = 'exec-2'
            self.respond(action='approve')
        self.assertEqual(decide_mock.await_args.kwargs['new_cap'], SUGGESTED)

    def test_a_value_that_is_not_a_cap_is_refused_and_the_row_stays_open(self):
        with patch('agents.agent.spend_cap.decide', new_callable=AsyncMock) as decide_mock:
            response = self.respond(action='approve', value='lots')
        self.assertEqual(response.status_code, 400)
        decide_mock.assert_not_awaited()
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, 'pending')
