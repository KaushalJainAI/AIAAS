"""
The eval sweep's cost ceiling (E3).

A new suite starts at `EVAL_SWEEP_DEFAULT_MAX_RUPEES`, never unlimited; null is
an explicit opt-in. The ceiling is checked before each case and again before
every model call inside a case (`runner.SweepSpendGuard`), so a case that
crosses it mid-run stops there and fails the sweep with the ceiling's sentence.
"""
from __future__ import annotations

import importlib
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from agents.agent.runtime import AgentRunRefused
from agents.models import SubAgent
from eval import runner
from eval.models import EvalCase, EvalSuite
from logs.models import CostEntry, ExecutionLog

User = get_user_model()


class CeilingDefaultTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ceiling', 'ceiling@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Ceiling agent')

    @override_settings(EVAL_SWEEP_DEFAULT_MAX_RUPEES=200)
    def test_a_new_suite_starts_at_the_default_not_unlimited(self):
        suite = EvalSuite.objects.create(user=self.user, name='New', subagent=self.agent)
        suite.refresh_from_db()
        self.assertEqual(suite.max_cost_rupees, 200)

    def test_null_is_an_explicit_unlimited_choice(self):
        suite = EvalSuite.objects.create(user=self.user, name='Open', subagent=self.agent,
                                         max_cost_rupees=None)
        suite.refresh_from_db()
        self.assertIsNone(suite.max_cost_rupees)

    @override_settings(EVAL_SWEEP_DEFAULT_MAX_RUPEES=200)
    def test_the_migration_gives_unlimited_suites_the_default(self):
        module = importlib.import_module('eval.migrations.0009_alter_evalsuite_max_cost_rupees')
        suite = EvalSuite.objects.create(user=self.user, name='Old', subagent=self.agent,
                                         max_cost_rupees=None)
        module.ceiling_for_unlimited_suites(django_apps, None)
        suite.refresh_from_db()
        self.assertEqual(suite.max_cost_rupees, 200)


class MidRunCeilingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('sweeper', 'sweeper@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='Sweep agent')
        self.suite = EvalSuite.objects.create(user=self.user, name='Capped',
                                              subagent=self.agent, max_cost_rupees=100)
        from eval.models import EvalRun

        self.run = EvalRun.objects.create(suite=self.suite, subagent=self.agent,
                                          user=self.user, status='running')
        self.run.started_at = self.run.created_at
        self.run.save(update_fields=['started_at'])

    def test_the_guard_counts_closed_spend_and_the_live_case(self):
        guard = runner.SweepSpendGuard(self.run, 100)
        live = ExecutionLog.objects.create(user=self.user, subagent=self.agent,
                                           caller='eval', status='running')
        CostEntry.objects.create(user=self.user, kind='sms', amount_inr=50,
                                 execution=live, source='message_send:c1')
        with patch('eval.runner._run_spend_rupees', AsyncMock(return_value=60)):
            hit = async_to_sync(guard.check)()
        self.assertIsNotNone(hit)
        self.assertEqual(hit.spent, 60 + 50)
        self.assertIn('cost ceiling', hit.stop)
        self.assertFalse(guard.pausable)

    def test_under_the_ceiling_the_case_carries_on(self):
        guard = runner.SweepSpendGuard(self.run, 100)
        with patch('eval.runner._run_spend_rupees', AsyncMock(return_value=30)):
            self.assertIsNone(async_to_sync(guard.check)())

    def test_a_case_that_crosses_the_ceiling_fails_the_sweep_with_that_sentence(self):
        for i in range(2):
            EvalCase.objects.create(suite=self.suite, goal=f'g{i}', graders=[])
        refused = AgentRunRefused('This eval sweep reached its ₹100 cost ceiling.')
        run_agent = AsyncMock(side_effect=refused)
        with patch('agents.agent.runtime.run_agent', run_agent):
            async_to_sync(runner.sweep)(self.run, self.suite, self.agent, self.user)

        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'failed')
        self.assertIn('cost ceiling', self.run.error_message)
        guard = run_agent.await_args.kwargs['spend_guard']
        self.assertIsInstance(guard, runner.SweepSpendGuard)
        self.assertEqual(guard.ceiling, 100)
