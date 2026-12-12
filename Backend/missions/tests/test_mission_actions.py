"""Pause, resume and cancel respect the mission's state, and cancel stops its run (R4, R17).

Cancelled and finished missions are final (409). A cancel stops the run the
mission is waiting on and withdraws the approvals that run left pending, and
it clears the run id, so the sweep never settles a cancelled mission as if
its run had finished. The slash command `/goal` goes through the same door.
"""
import asyncio
from datetime import timedelta
from unittest import mock

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from agents.agent.runtime import _open_log
from agents.models import HITLRequest, SubAgent
from logs.models import ExecutionLog
from missions import service
from missions import sweep as mission_sweep
from missions.models import Mission


class MissionActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner-act', password='pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Scout',
                                             allow_unattended=True)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _mission(self, **fields):
        defaults = dict(user=self.user, agent=self.agent, goal='Ship it', budget_inr=500)
        defaults.update(fields)
        return Mission.objects.create(**defaults)

    def _post(self, mission, verb):
        return self.client.post(f'/api/missions/{mission.id}/{verb}/')

    def _run(self, status_='paused', **fields):
        return ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status=status_,
            trigger_type='api', caller='mission', started_at=timezone.now(),
            input_data={'thread_id': 'thread-x'}, **fields)

    # --- R4: the state guard ---------------------------------------------

    def test_a_cancelled_mission_cannot_be_resumed(self):
        mission = self._mission(status='cancelled')
        response = self._post(mission, 'resume')
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn('cancelled', response.json()['error'])
        mission.refresh_from_db()
        self.assertEqual(mission.status, 'cancelled')

    def test_a_finished_mission_cannot_be_paused_or_cancelled(self):
        for verb in ('pause', 'cancel'):
            mission = self._mission(status='done')
            response = self._post(mission, verb)
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, verb)
            mission.refresh_from_db()
            self.assertEqual(mission.status, 'done')

    def test_pausing_a_paused_mission_is_a_conflict(self):
        mission = self._mission(status='paused')
        self.assertEqual(self._post(mission, 'pause').status_code, status.HTTP_409_CONFLICT)

    def test_an_active_mission_pauses_and_a_paused_one_resumes(self):
        mission = self._mission(status='active')
        self.assertEqual(self._post(mission, 'pause').json()['status'], 'paused')
        response = self._post(mission, 'resume')
        self.assertEqual(response.json()['status'], 'active')
        mission.refresh_from_db()
        self.assertIsNotNone(mission.next_wake_at)

    def test_a_foreign_or_unknown_mission_is_404(self):
        other = User.objects.create_user(username='stranger-act', password='pw')
        mission = self._mission(user=other, status='active')
        self.assertEqual(self._post(mission, 'pause').status_code, status.HTTP_404_NOT_FOUND)

    # --- R17: cancel stops the run and withdraws its approvals ------------

    def test_cancel_closes_the_paused_run_and_withdraws_its_approval(self):
        run = self._run('paused')
        HITLRequest.objects.create(execution=run, user=self.user, node_id='c1',
                                   status='pending')
        mission = self._mission(status='paused', current_execution_id=str(run.execution_id))

        response = self._post(mission, 'cancel')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mission.refresh_from_db()
        self.assertEqual(mission.status, 'cancelled')
        self.assertEqual(mission.current_execution_id, '')
        run.refresh_from_db()
        self.assertEqual(run.status, 'cancelled')
        self.assertFalse(HITLRequest.objects.filter(execution=run, status='pending').exists())

    def test_cancel_withdraws_approvals_even_when_the_run_is_elsewhere(self):
        """A run this process cannot reach is left to recovery, but its approval
        is withdrawn anyway: nobody is asked about a step that will not happen."""
        run = self._run('running')
        HITLRequest.objects.create(execution=run, user=self.user, node_id='c2',
                                   status='pending')
        mission = self._mission(status='active', current_execution_id=str(run.execution_id))

        self.assertEqual(self._post(mission, 'cancel').status_code, status.HTTP_200_OK)

        mission.refresh_from_db()
        self.assertEqual(mission.current_execution_id, '')
        self.assertFalse(HITLRequest.objects.filter(execution=run, status='pending').exists())

    def test_cancel_stops_a_task_running_in_this_process(self):
        run = self._run('running')
        mission = self._mission(status='active', current_execution_id=str(run.execution_id))
        seen = {}

        async def scenario():
            async def worker():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    seen['cancelled'] = True
                    raise

            task = asyncio.get_running_loop().create_task(
                worker(), name=f'agent-run:{run.execution_id}')
            await asyncio.sleep(0)
            await service.act(self.user.id, mission.id, 'cancel')
            return task.cancelled()

        self.assertTrue(async_to_sync(scenario)())
        self.assertTrue(seen.get('cancelled'))

    # --- the slash command goes through the same door ---------------------

    def test_the_slash_command_cannot_cancel_a_finished_mission(self):
        from chat.commands.missions import _mission_action
        from chat.commands.registry import CommandContext

        mission = self._mission(status='done')
        ctx = CommandContext(user_id=self.user.id)
        result = async_to_sync(_mission_action)('cancel', mission.id, ctx)
        self.assertEqual(result.status, 'error')
        mission.refresh_from_db()
        self.assertEqual(mission.status, 'done')


class MissionStaleRunTests(TestCase):
    """A mission must never wait on a run that has already ended (R17)."""

    def setUp(self):
        self.user = User.objects.create_user(username='owner-stale', password='pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Scout',
                                             allow_unattended=True)

    def test_resume_forgets_a_run_that_already_ended(self):
        run = ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status='cancelled',
            trigger_type='api', caller='mission', started_at=timezone.now())
        mission = Mission.objects.create(
            user=self.user, agent=self.agent, goal='g', budget_inr=100,
            status='paused', current_execution_id=str(run.execution_id))

        async_to_sync(service.act)(self.user.id, mission.id, 'resume')

        mission.refresh_from_db()
        self.assertEqual(mission.status, 'active')
        self.assertEqual(mission.current_execution_id, '')
        self.assertIsNotNone(mission.next_wake_at)

    def test_a_cancelled_mission_with_a_stale_run_id_is_settled_not_launched(self):
        run = ExecutionLog.objects.create(
            user=self.user, subagent=self.agent, status='completed',
            trigger_type='api', caller='mission', started_at=timezone.now())
        mission = Mission.objects.create(
            user=self.user, agent=self.agent, goal='g', budget_inr=100,
            status='cancelled', current_execution_id=str(run.execution_id),
            next_wake_at=timezone.now() - timedelta(seconds=1))

        with mock.patch('agents.agent.runtime.start_agent_run') as start:
            async_to_sync(mission_sweep.sweep)()

        start.assert_not_called()
        mission.refresh_from_db()
        self.assertEqual(mission.status, 'cancelled')
        self.assertEqual(mission.current_execution_id, '')

    def test_a_run_cancelled_while_its_launch_was_starting_is_stopped(self):
        """The owner cancels between the claim and the recorded run: the new run
        is stopped rather than left going under a cancelled mission."""
        mission = Mission.objects.create(
            user=self.user, agent=self.agent, goal='Ship it', budget_inr=500,
            next_wake_at=timezone.now() - timedelta(seconds=1))
        seen = {}

        async def start(agent, goal, *, user, trigger_type, caller, mission_id):
            log = await _open_log(agent, user, goal, 'api', 't',
                                  caller='mission', mission_id=mission_id)

            async def worker():
                try:
                    await asyncio.sleep(60)
                except asyncio.CancelledError:
                    seen['stopped'] = True
                    raise

            asyncio.get_running_loop().create_task(
                worker(), name=f'agent-run:{log.execution_id}')
            # The owner cancels while the run is being started.
            await service.act(self.user.id, mission.id, 'cancel')
            return str(log.execution_id)

        with mock.patch('agents.agent.runtime.start_agent_run', start):
            counts = async_to_sync(mission_sweep.sweep)()

        self.assertEqual(counts.get('cancelled'), 1)
        self.assertTrue(seen.get('stopped'))
        mission.refresh_from_db()
        self.assertEqual(mission.status, 'cancelled')
        self.assertEqual(mission.current_execution_id, '')
