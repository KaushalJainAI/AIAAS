"""
E5 and E6: a sweep's status is decided only by the sweep.

* E5: a review that lands while a sweep is still running must not complete it.
  Only the sweep's own finish (`recompute(sweep_done=True)`) moves a running run
  to completed; before that, a review moves the counts only.
* E6: a cancelled sweep whose process died is closed, still cancelled, so its
  suite can be deleted (the delete guard waits on `completed_at`).
"""
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from agents.models import SubAgent
from eval import recovery, supervision
from eval.models import EvalResult, EvalRun, EvalSuite
from workflow_backend.thresholds import EVAL_ORPHAN_SECONDS


class SweepStatusTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('sweeper', 'sw@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='A')
        self.suite = EvalSuite.objects.create(user=self.user, name='S', subagent=self.agent)

    def _run(self, **kwargs):
        defaults = dict(suite=self.suite, subagent=self.agent, user=self.user,
                        status='running', supervision='none')
        return EvalRun.objects.create(**{**defaults, **kwargs})

    def test_a_review_during_a_running_sweep_does_not_complete_it(self):
        run = self._run()
        EvalResult.objects.create(run=run, status='graded', review_state='not_required')

        supervision.recompute(run)

        run.refresh_from_db()
        self.assertEqual(run.status, 'running')
        self.assertEqual(run.total_cases, 1)

    def test_the_sweeps_own_finish_completes_it(self):
        run = self._run()
        EvalResult.objects.create(run=run, status='graded', review_state='not_required')

        supervision.recompute(run, sweep_done=True)

        run.refresh_from_db()
        self.assertEqual(run.status, 'completed')
        self.assertIsNotNone(run.completed_at)

    def test_a_finished_sweep_with_a_pending_review_waits_for_the_reviewer(self):
        run = self._run()
        EvalResult.objects.create(run=run, status='graded', review_state='pending')

        supervision.recompute(run, sweep_done=True)

        run.refresh_from_db()
        self.assertEqual(run.status, 'awaiting_review')


class CancelledOrphanTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('orphan', 'or@example.com', 'pw')
        self.agent = SubAgent.objects.create(user=self.user, name='A')
        self.suite = EvalSuite.objects.create(user=self.user, name='S', subagent=self.agent)

    def test_a_cancelled_sweep_whose_process_died_is_closed_and_stays_cancelled(self):
        run = EvalRun.objects.create(suite=self.suite, subagent=self.agent, user=self.user,
                                     status='cancelled', supervision='none')
        EvalResult.objects.create(run=run, status='running')
        old = timezone.now() - timedelta(seconds=EVAL_ORPHAN_SECONDS + 60)
        EvalRun.objects.filter(pk=run.pk).update(updated_at=old)

        tally = async_to_sync(recovery.sweep_orphaned_eval_runs)()

        self.assertEqual(tally['closed'], 1)
        run.refresh_from_db()
        self.assertEqual(run.status, 'cancelled')
        self.assertIsNotNone(run.completed_at, 'a closed cancelled run must stop blocking deletion')
