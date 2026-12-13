"""O2 (gap register): pending video generations are polled by the
in-process sweep — production runs no Celery worker, so the Celery
task's retries alone never finished a billed job."""
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from imagine.models import Generation
from imagine.services.video_poll import sweep_pending_videos


class VideoPollSweepO2Tests(TestCase):
    def _gen(self, **kw):
        user = get_user_model().objects.create_user(
            username='o2u', password='pw')
        defaults = dict(type='video', prompt='a wave',
                        model='some/video-model', job_id='job-9',
                        status='pending')
        return Generation.objects.create(user=user, **{**defaults, **kw})

    def test_o2_sweep_completes_a_pending_video(self):
        gen = self._gen()
        service = Mock()
        service.poll_video_status.return_value = {
            'status': 'completed', 'url': 'http://cdn/v.mp4'}
        with patch('imagine.services.video_poll.OpenRouterService.for_user',
                   return_value=service), patch(
                       'imagine.services.documents.'
                       'persist_generation_as_document'):
            tally = sweep_pending_videos()
        self.assertEqual(tally['completed'], 1)
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'completed')
        self.assertEqual(gen.output_url, 'http://cdn/v.mp4')

    def test_o2_sweep_keeps_a_running_video_pending_and_counts_the_poll(self):
        gen = self._gen()
        service = Mock()
        service.poll_video_status.return_value = {'status': 'in_progress'}
        with patch('imagine.services.video_poll.OpenRouterService.for_user',
                   return_value=service):
            tally = sweep_pending_videos()
        self.assertEqual(tally['pending'], 1)
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'pending')
        self.assertEqual(gen.metadata['polls'], 1)

    def test_t8_a_job_past_the_fast_budget_is_rendering_not_failed(self):
        """The old behaviour failed the job here while the provider kept
        rendering and billing it. It is now collected later (T8)."""
        gen = self._gen(metadata={'polls': 20})
        service = Mock()
        service.poll_video_status.return_value = {'status': 'in_progress'}
        with patch('imagine.services.video_poll.OpenRouterService.for_user',
                   return_value=service):
            tally = sweep_pending_videos()
        self.assertEqual(tally['rendering'], 1)
        self.assertEqual(tally['failed'], 0)
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'rendering')
        self.assertEqual(gen.error_message, None)
