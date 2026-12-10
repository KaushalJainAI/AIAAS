"""T1 (gap register): an event trigger fired through the scheduler path
must launch, not be switched off as a schedule with no next cron slot."""
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase

from agents import scheduler
from agents.models import SubAgent, Trigger
from agents.sweep import Launch, prepare


class EventTriggerT1Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='t1user', password='pw')
        self.agent = SubAgent.objects.create(
            user=self.user, name='OnJob', prompt='A job finished.',
            allow_unattended=True)
        self.trigger = Trigger.objects.create(
            subagent=self.agent, mode='event',
            config={'event': 'job.finished'}, goal='Job finished; report it.')

    def test_t1_prepare_launches_an_event_trigger_and_keeps_it_enabled(self):
        step = prepare(self.trigger)
        self.assertIsInstance(step, Launch)
        self.trigger.refresh_from_db()
        self.assertTrue(self.trigger.enabled)
        self.assertIsNone(self.trigger.next_due_at)

    def test_t1_scheduler_launch_fires_an_event_trigger(self):
        async def fake_start(agent, goal, **kwargs):
            return 'e-t1'

        with patch('agents.agent.runtime.start_agent_run', fake_start):
            outcome = async_to_sync(scheduler.launch)(self.trigger)
        self.assertEqual(outcome, 'fired')
        self.trigger.refresh_from_db()
        self.assertTrue(self.trigger.enabled)
