"""T8: a video the provider is still rendering is not a failed video.

The provider bills the job whether or not we are polling it. So after the fast
budget the job moves to `rendering`, the sweep keeps collecting it with backoff,
and it fails only when the provider says so or the hard limit passes.
"""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from imagine.models import Generation
from imagine.services.video_poll import (
    MAX_SWEEP_POLLS, RENDER_BACKOFF_SECONDS, keep_waiting, sweep_pending_videos,
)
from logs.models import CostEntry


def _service(result):
    service = Mock()
    service.poll_video_status.return_value = result
    return service


@override_settings(VIDEO_MAX_RENDER_MINUTES=120)
class VideoRenderingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='t8', password='pw')

    def _gen(self, *, status='pending', polls=0, created_ago=timedelta(0), **kw):
        gen = Generation.objects.create(
            user=self.user, type='video', prompt='a wave', model='some/video',
            job_id='job-1', status=status, metadata={'polls': polls}, **kw)
        # created_at is auto_now_add: move it into the past where a test needs it.
        Generation.objects.filter(pk=gen.pk).update(
            created_at=timezone.now() - created_ago)
        gen.refresh_from_db()
        return gen

    def _sweep(self, result):
        patcher = patch('imagine.services.video_poll.OpenRouterService.for_user',
                        return_value=_service(result))
        with patcher:
            return sweep_pending_videos()

    def test_the_fast_budget_moves_a_job_to_rendering_not_failed(self):
        gen = self._gen(polls=MAX_SWEEP_POLLS - 1)
        tally = self._sweep({'status': 'pending'})
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'rendering')
        self.assertNotEqual(gen.status, 'failed')
        self.assertEqual(tally['rendering'], 1)
        self.assertIsNotNone(gen.next_poll_at)

    def test_a_video_that_finishes_late_is_collected(self):
        gen = self._gen(status='rendering', polls=MAX_SWEEP_POLLS + 5,
                        next_poll_at=timezone.now() - timedelta(seconds=1))
        with patch('imagine.services.documents.persist_generation_as_document'):
            tally = self._sweep({'status': 'completed', 'url': 'http://cdn/v.mp4',
                                 'cost': 0.35})
        gen.refresh_from_db()
        self.assertEqual(tally['completed'], 1)
        self.assertEqual(gen.status, 'completed')
        self.assertEqual(gen.output_url, 'http://cdn/v.mp4')
        row = CostEntry.objects.get(user=self.user, kind='video')
        self.assertEqual(row.amount_usd, Decimal('0.35'))
        self.assertFalse(row.estimated)

    def test_a_rendering_job_waits_for_its_backoff(self):
        self._gen(status='rendering', polls=MAX_SWEEP_POLLS,
                  next_poll_at=timezone.now() + timedelta(minutes=10))
        tally = self._sweep({'status': 'pending'})
        self.assertEqual(tally['polled'], 0)

    def test_the_backoff_grows_and_then_holds(self):
        gen = self._gen(status='rendering', polls=MAX_SWEEP_POLLS)
        gen.metadata = {'polls': MAX_SWEEP_POLLS, 'render_polls': 0}
        gen.save()
        now = timezone.now()
        keep_waiting(gen, MAX_SWEEP_POLLS + 1, now)
        gen.refresh_from_db()
        self.assertEqual(gen.next_poll_at, now + timedelta(seconds=RENDER_BACKOFF_SECONDS[1]))

        gen.metadata = {'polls': 9, 'render_polls': 10}
        gen.save()
        keep_waiting(gen, 9, now)
        gen.refresh_from_db()
        self.assertEqual(gen.next_poll_at, now + timedelta(seconds=RENDER_BACKOFF_SECONDS[-1]))

    def test_the_hard_limit_fails_a_job_that_never_finishes(self):
        gen = self._gen(status='rendering', polls=40,
                        created_ago=timedelta(minutes=121))
        tally = self._sweep({'status': 'in_progress'})
        gen.refresh_from_db()
        self.assertEqual(tally['failed'], 1)
        self.assertEqual(gen.status, 'failed')
        self.assertIn('did not return this video within 120 minutes', gen.error_message)

    def test_a_job_just_inside_the_hard_limit_keeps_rendering(self):
        gen = self._gen(status='rendering', polls=40,
                        created_ago=timedelta(minutes=100))
        self._sweep({'status': 'in_progress'})
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'rendering')

    def test_a_provider_failure_while_rendering_fails_and_records_its_cost(self):
        gen = self._gen(status='rendering', polls=40)
        tally = self._sweep({'status': 'failed', 'error': 'moderated', 'cost': 0.5})
        gen.refresh_from_db()
        self.assertEqual(tally['failed'], 1)
        self.assertEqual(gen.status, 'failed')
        row = CostEntry.objects.get(user=self.user, kind='video')
        self.assertTrue(row.failed)
        self.assertEqual(row.amount_usd, Decimal('0.5'))

    def test_an_unreported_cost_keeps_the_estimate_on_completion(self):
        self._gen(status='rendering', polls=40)
        with patch('imagine.services.documents.persist_generation_as_document'):
            self._sweep({'status': 'completed', 'url': 'http://cdn/v.mp4'})
        row = CostEntry.objects.get(user=self.user, kind='video')
        self.assertTrue(row.estimated)
        self.assertFalse(row.failed)

    def test_the_celery_budget_hands_over_to_rendering(self):
        gen = self._gen(polls=0)
        keep_waiting(gen, MAX_SWEEP_POLLS)
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'rendering')
