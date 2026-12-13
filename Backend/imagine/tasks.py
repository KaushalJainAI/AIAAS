import logging
from celery import shared_task
from celery.exceptions import MaxRetriesExceededError, Retry
from .models import Generation
from .services.dispatcher import run_image_generation
from .services.events import broadcast_generation
from .services.openrouter import MissingOpenRouterCredentialError, OpenRouterService
from .services.video_poll import MAX_SWEEP_POLLS, keep_waiting, poll_video_once, sweep_pending_videos
from .spend import record_generation

logger = logging.getLogger(__name__)


@shared_task(name='imagine.sweep_video_polls', ignore_result=True)
def sweep_video_polls():
    """Poll pending video generations (O2 beat path; the in-process
    scheduler runs the same function where no Celery worker exists)."""
    return sweep_pending_videos()


@shared_task(bind=True, max_retries=20)
def poll_video_generation(self, generation_id):
    """Poll OpenRouter for video generation status.

    A poll whose HTTP call itself failed is retried, not treated as terminal —
    `poll_video_status` returns `{"status": "error"}` on a transport failure,
    which used to fall through every status branch and strand the row in
    `pending` forever. When the retry budget (20 × 30 s) runs out the job is
    NOT failed (T8): the provider is still rendering and billing it, so it
    moves to `rendering` and the in-process sweep collects it, with the same
    hard limit (`video_poll.keep_waiting`).
    """
    gen = None
    try:
        gen = Generation.objects.get(id=generation_id)
        if not gen.job_id:
            logger.error(f"Generation {generation_id} has no job_id")
            return

        # The one-poll rule lives in `video_poll.poll_video_once` (shared
        # with the in-process sweep, O2); this task only adds Celery's
        # retry countdown on top of a 'pending' outcome.
        if poll_video_once(gen) == 'pending':
            # `self.retry` raises `Retry`, which must reach the worker
            # untouched — the `except Retry: raise` below stops it being
            # re-caught as a generic error and re-retried a second time at
            # the wrong countdown.
            try:
                raise self.retry(countdown=30)
            except MaxRetriesExceededError:
                keep_waiting(gen, MAX_SWEEP_POLLS)

    except Retry:
        raise
    except Generation.DoesNotExist:
        logger.error(f"Generation {generation_id} not found")
    except Exception as e:
        logger.error(f"Error polling video status for {generation_id}: {e}")
        if gen is None:
            return
        try:
            raise self.retry(countdown=60)
        except MaxRetriesExceededError:
            keep_waiting(gen, MAX_SWEEP_POLLS)


@shared_task(bind=True)
def generate_image_task(self, generation_id):
    """Generate an image off the request cycle (`RUN_WORKFLOWS_ASYNC`).

    Shares `run_image_generation` with the inline dispatch path, so the worker
    produces exactly what the request cycle would have. No retries on purpose:
    the call itself is the billed operation, and retrying a paid generation
    risks double-spending on a transient failure.
    """
    try:
        gen = Generation.objects.get(id=generation_id)
    except Generation.DoesNotExist:
        logger.error(f"Generation {generation_id} not found")
        return

    try:
        service = OpenRouterService.for_user(gen.user)
    except MissingOpenRouterCredentialError as e:
        gen.status = "failed"
        gen.error_message = str(e)
        gen.save()
        record_generation(gen, failed=True)
        broadcast_generation(gen, "generation.failed")
        return

    try:
        run_image_generation(gen, service)
    except Exception as e:
        logger.exception(f"Image generation failed for {generation_id}")
        gen.status = "failed"
        gen.error_message = str(e)
        gen.save()
        # The call was reserved in the ledger at dispatch; settle it as failed.
        record_generation(gen, failed=True)

    broadcast_generation(
        gen,
        "generation.completed" if gen.status == "completed" else "generation.failed",
    )