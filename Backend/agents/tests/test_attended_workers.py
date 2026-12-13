"""
A worker started from a chat the person is watching is watched too, so its
sends wait in the send window (owner decision, 2026-12-09; UNDO_PLAN §11 Q2).

What these pin: `agents.grants.is_attended`, the one rule; `should_hold`
reading it; each worker-starting tool (`invoke_subagent`, `start_tasks`,
`run_agent`) handing the chat's attendedness to the run it starts, and a
schedule's handing none; `run_agent` stamping it on the log so a resume keeps
it; and a worker of a watched chat really holding a `message_send`.

The run tests use the `run_turn` stub of `agents/tests/test_change_parent.py`:
it captures the `TurnContext` the runtime built.
"""
from __future__ import annotations

import json
from unittest import mock
from unittest.mock import patch

from asgiref.sync import async_to_sync, sync_to_async
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from agents.agent import tasks as task_registry
from agents.grants import is_attended
from agents.models import SubAgent
from chat.turn.agent import TurnResult
from llm.models import AIModel, AIProvider
from logs.models import ExecutionLog
from messaging import holds
from messaging.models import MessagingAccount, PendingSend
from workspaces.models import CodeProject


async def no_preflight(**kwargs):
    return None


class IsAttendedTests(SimpleTestCase):
    def test_the_rule(self):
        self.assertTrue(is_attended('chat'))
        self.assertTrue(is_attended('api'))
        self.assertTrue(is_attended('orchestrator', True))
        self.assertFalse(is_attended('orchestrator'))
        self.assertFalse(is_attended('orchestrator', False))
        for caller in ('trigger', 'mission', 'eval'):
            # Nothing passed down makes a schedule, a mission or an eval watched.
            self.assertFalse(is_attended(caller, True), caller)

    @override_settings(OUTBOUND_HOLD_SECONDS=20)
    def test_should_hold_follows_it(self):
        base = {'user_id': 1}
        self.assertTrue(holds.should_hold({**base, 'caller': 'orchestrator', 'attended': True}))
        self.assertFalse(holds.should_hold({**base, 'caller': 'orchestrator'}))
        self.assertFalse(holds.should_hold({**base, 'caller': 'orchestrator', 'attended': None}))
        self.assertFalse(holds.should_hold({**base, 'caller': 'trigger', 'attended': True}))
        self.assertFalse(holds.should_hold({**base, 'caller': 'eval', 'attended': True}))
        self.assertTrue(holds.should_hold({**base, 'caller': 'chat'}))


def _ctx(user, **kw):
    base = {
        'user_id': user.id, 'session_id': 'lead-thread', 'turn_id': 'turn-1', 'depth': 0,
        'delegation_scope': None, 'code_projects': None, 'write_paths': None,
        'command_scope': None, 'tool_permissions': {}, 'file_scope': None,
        'deadline': None,
    }
    base.update(kw)
    return base


class FakeRun:
    answer = 'did the thing'
    tokens = 10
    awaiting_approval = False


class WorkerTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        task_registry.clear()
        self.addCleanup(task_registry.clear)
        self.user = User.objects.create_user('lead', 'lead@example.test', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate
        provider, _ = AIProvider.objects.get_or_create(
            slug='openrouter', defaults={'name': 'OpenRouter'})
        AIModel.objects.get_or_create(
            value='stub/model',
            defaults={'provider': provider, 'name': 'Stub', 'is_active': True})
        self.worker = SubAgent.objects.create(
            user=self.user, name='Messenger', prompt='Tell the team.',
            tool_grants={}, guardrails={}, llm_provider='openrouter',
            llm_model='stub/model', allow_unattended=True)

    # -- invoke_subagent ---------------------------------------------------------

    def _invoke(self, ctx):
        async def scenario():
            from chat.tools.agents import invoke_subagent

            seen = []

            async def capture(turn, *, prompt, thread_id, **_):
                seen.append(turn)
                return TurnResult(answer='done')

            with patch('chat.turn.agent.run_turn', capture), \
                    patch('llm.access.preflight', no_preflight):
                await invoke_subagent(
                    {'agent_id': self.worker.id, 'tasks': ['tell them']}, ctx)
            return seen

        return async_to_sync(scenario)()

    def test_a_worker_of_a_watched_chat_is_watched(self):
        seen = self._invoke(_ctx(self.user, caller='chat'))
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].caller, 'orchestrator')
        self.assertTrue(seen[0].attended)

    def test_a_worker_of_a_schedule_is_not(self):
        seen = self._invoke(_ctx(self.user, caller='trigger'))
        self.assertFalse(seen[0].attended)

    def test_a_worker_of_a_watched_worker_is_watched(self):
        seen = self._invoke(_ctx(self.user, caller='orchestrator', attended=True))
        self.assertTrue(seen[0].attended)

    def test_a_worker_of_an_unwatched_worker_is_not(self):
        seen = self._invoke(_ctx(self.user, caller='orchestrator', attended=False))
        self.assertFalse(seen[0].attended)

    # -- start_tasks ---------------------------------------------------------------

    def test_start_tasks_hands_the_chats_attendedness_to_its_workers(self):
        CodeProject.objects.create(
            user=self.user, name='api', workspace_path='/home/user/projects/api')
        SubAgent.objects.create(
            user=self.user, name='Impl', template_slug='code-implementer',
            tool_grants={'shell': True, 'subAgents': False},
            guardrails={'autonomy': 'auto', 'spendCapRupees': 600},
            agent_context={}, allow_unattended=True)

        async def scenario(caller):
            from chat.tools import tasks as dispatch

            seen = []

            async def fake_run(agent, goal, **kwargs):
                seen.append(kwargs)
                return FakeRun()

            # Its own file and thread per call: the first call's lease is
            # still held when the second one starts.
            task = {'id': f't-{caller}', 'title': 'Task', 'agent': 'code-implementer',
                    'instructions': 'do it', 'claims': [f'src/{caller}.ts'],
                    'project': 'api'}
            ctx = _ctx(self.user, caller=caller, session_id=f'lead-{caller}')
            with patch('agents.agent.runtime.run_agent', side_effect=fake_run):
                out = json.loads(await dispatch.start_tasks({'tasks': [task]}, ctx))
                await dispatch.wait_tasks({'until': 'all', 'timeout_s': 30}, ctx)
            task_registry.clear()
            return out, seen

        out, seen = async_to_sync(scenario)('chat')
        self.assertEqual(len(out['started']), 1, out)
        self.assertTrue(seen[0]['attended'])
        out, seen = async_to_sync(scenario)('trigger')
        self.assertEqual(len(out['started']), 1, out)
        self.assertFalse(seen[0]['attended'])

    # -- run_agent (the chat tool) --------------------------------------------------

    def _run_agent_tool(self, ctx):
        async def scenario():
            from chat.tools.agents import run_agent as run_agent_tool

            started = {}

            async def fake_start(agent, goal, **kwargs):
                started.update(kwargs)
                now = timezone.now()
                log = await sync_to_async(ExecutionLog.objects.create)(
                    user=self.user, status='completed', trigger_type='api',
                    caller=kwargs['caller'], started_at=now, completed_at=now)
                return str(log.execution_id)

            with patch('agents.agent.runtime.start_agent_run', fake_start):
                await run_agent_tool(
                    {'agent_id': self.worker.id, 'goal': 'tell them', 'wait_seconds': 0},
                    ctx)
            return started

        return async_to_sync(scenario)()

    def test_run_agent_from_a_chat_starts_a_chat_run(self):
        self.assertEqual(self._run_agent_tool(_ctx(self.user, caller='chat'))['caller'], 'chat')

    def test_run_agent_from_a_schedule_starts_an_unattended_run(self):
        # It used to start a `chat` run: watched, no recipient allowlist, no
        # disclosure, no `allow_unattended` check, for a run nobody watched.
        started = self._run_agent_tool(_ctx(self.user, caller='trigger'))
        self.assertEqual(started['caller'], 'orchestrator')

    def test_run_agent_from_a_watched_worker_starts_a_chat_run(self):
        started = self._run_agent_tool(_ctx(self.user, caller='orchestrator', attended=True))
        self.assertEqual(started['caller'], 'chat')

    # -- the stamp survives a resume -------------------------------------------------

    def test_a_resumed_orchestrator_run_keeps_its_attendedness(self):
        async def scenario():
            from agents.agent.runtime import run_agent

            seen = []

            async def capture(turn, *, prompt, thread_id, **_):
                seen.append(turn)
                return TurnResult(answer='done')

            with patch('chat.turn.agent.run_turn', capture), \
                    patch('llm.access.preflight', no_preflight):
                await run_agent(self.worker, 'tell them', user=self.user,
                                thread_id='t-watched', caller='orchestrator',
                                attended=True)
                log = await sync_to_async(ExecutionLog.objects.get)(thread_id='t-watched')
                # A resume knows only the log, as `recovery` and a re-run do.
                await run_agent(self.worker, 'tell them', user=self.user,
                                thread_id='t-watched', caller='orchestrator', log=log)
            return seen, log

        seen, log = async_to_sync(scenario)()
        self.assertTrue(seen[0].attended)
        self.assertTrue(seen[1].attended)
        log.refresh_from_db()
        self.assertTrue(log.input_data['attended'])


@override_settings(OUTBOUND_HOLD_SECONDS=20)
class WatchedWorkerSendTests(TransactionTestCase):
    """End to end through the real tool context: the worker's send is held."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('lead2', 'lead2@example.test', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate
        MessagingAccount.objects.create(
            user=self.user, channel='slack', label='team', verified=True)
        provider, _ = AIProvider.objects.get_or_create(
            slug='openrouter', defaults={'name': 'OpenRouter'})
        AIModel.objects.get_or_create(
            value='stub/model',
            defaults={'provider': provider, 'name': 'Stub', 'is_active': True})
        self.worker = SubAgent.objects.create(
            user=self.user, name='Messenger', prompt='Tell the team.',
            tool_grants={'talk': True}, guardrails={'autonomy': 'full'},
            agent_context={'recipients': ['#team-ops']},
            llm_provider='openrouter', llm_model='stub/model', allow_unattended=True)

    def _send_from_worker(self, *, attended):
        async def scenario():
            from agents.agent.runtime import run_agent
            from chat.tools import execute_tool
            from chat.turn.agent import AgentState, _tool_context

            outs = []

            async def sending_turn(turn, *, prompt, thread_id, **_):
                context = _tool_context(turn, AgentState(messages=[]))
                outs.append(json.loads(await execute_tool(
                    'message_send',
                    {'channel': 'slack', 'to': '#team-ops', 'body': 'Deploy at 5'},
                    context)))
                return TurnResult(answer='sent')

            slack = mock.AsyncMock(return_value='ts-1')
            with patch('chat.turn.agent.run_turn', sending_turn), \
                    patch('llm.access.preflight', no_preflight), \
                    patch('chat.tools.messaging.slack.send', new=slack), \
                    patch('chat.tools.talk.spawn') as start:
                await run_agent(self.worker, 'tell them', user=self.user,
                                caller='orchestrator', attended=attended)
            if start.called:
                start.call_args.args[0].close()
            return outs[0], slack

        return async_to_sync(scenario)()

    def test_a_watched_workers_send_waits(self):
        out, slack = self._send_from_worker(attended=True)
        self.assertTrue(out.get('queued'), out)
        slack.assert_not_awaited()
        self.assertEqual(PendingSend.objects.get().status, 'held')

    def test_an_unwatched_workers_send_goes_at_once(self):
        out, slack = self._send_from_worker(attended=False)
        self.assertTrue(out.get('sent'), out)
        slack.assert_awaited_once()
        self.assertEqual(PendingSend.objects.count(), 0)
