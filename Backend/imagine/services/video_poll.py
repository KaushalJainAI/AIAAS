"""One poll of a video generation, and the sweep that polls them all (O2, T8).

Production runs no Celery worker, so the Celery `poll_video_generation`
task's retries never happen there. The in-process scheduler (`agents.scheduler`)
runs `sweep_pending_videos` on an interval instead, with the same
one-poll-per-call rule. The Celery task shares `poll_video_once` and hands
over to the same `keep_waiting` decision when its own budget runs out.

**A video the provider is still rendering is not a failed video (T8).** The
provider keeps rendering and bills the job whether or not we are listening, so
giving up on it after the fast budget left a paid video nobody collected, and
the user retried and paid twice. The job now moves through three states:

1. `pending`: polled every sweep, for `MAX_SWEEP_POLLS` polls (about ten
   minutes at the default sweep interval).
2. `rendering`: the provider has not finished it. Polled with backoff
   (`RENDER_BACKOFF_SECONDS`, from one minute up to five) so a long render is
   not hammered every half minute.
3. `failed`: only when the provider says it failed, or when the hard limit
   `VIDEO_MAX_RENDER_MINUTES` has passed since submission. A late finish is
   still collected, up to that limit.

The provider's reported cost is written to the ledger when the job settles
(`imagine/spend.py`); a job that never reports one keeps its estimate.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from ..models import Generation
from ..spend import record_generation
from .events import broadcast_generation
from .openrouter import MissingOpenRouterCredentialError, OpenRouterService

logger = logging.getLogger(__name__)

#: The fast budget: polls before a still-running job moves to `rendering`.
#: Mirrors the Celery task's 20 retries.
MAX_SWEEP_POLLS = 20

#: Seconds between polls of a `rendering` job, by how many times it has been
#: polled while rendering. The last value holds for the rest of the wait.
RENDER_BACKOFF_SECONDS = (60, 120, 240, 300)


def poll_video_once(gen: Generation, service=None) -> str:
    """Poll one video generation once.

    Returns 'completed', 'failed' or 'pending'. Transport failures from
    the service come back as status 'error' and count as 'pending' here;
    the caller decides when to try again. A terminal outcome is saved and
    its cost is settled in the ledger.
    """
    if service is None:
        try:
            service = OpenRouterService.for_user(gen.user)
        except MissingOpenRouterCredentialError as e:
            gen.status = "failed"
            gen.error_message = str(e)
            gen.save()
            record_generation(gen, failed=True)
            broadcast_generation(gen, "generation.failed")
            return 'failed'

    result = service.poll_video_status(gen.job_id)

    if result["status"] == "completed":
        gen.status = "completed"
        gen.output_url = result["url"]
        gen.output_urls = [result["url"]] if result["url"] else []
        gen.next_poll_at = None
        gen.save()
        record_generation(gen, reported_usd=result.get("cost"))
        try:
            from .documents import persist_generation_as_document

            persist_generation_as_document(gen)
        except Exception:
            logger.exception(
                "Failed to persist video generation %s as document", gen.id)
        broadcast_generation(gen, "generation.completed")
        return 'completed'

    if result["status"] == "failed":
        gen.status = "failed"
        gen.error_message = result.get("error", "Generation failed")
        gen.next_poll_at = None
        gen.save()
        record_generation(gen, reported_usd=result.get("cost"), failed=True)
        broadcast_generation(gen, "generation.failed")
        return 'failed'

    if result["status"] == "error":
        logger.warning(
            "Video poll failed for generation %s: %s",
            gen.id, result.get("error"))
    broadcast_generation(gen, "generation.progress")
    return 'pending'


def keep_waiting(gen: Generation, polls: int, now=None) -> str:
    """Decide what an unfinished video becomes after a poll found it running.

    `polls` is the job's poll count so far (the fast budget is measured on
    it). Returns 'failed' (the hard limit passed; saved and broadcast),
    'rendering' (past the fast budget, or still rendering) or 'pending'
    (still inside the fast budget). Saves the row in every case.
    """
    now = now or timezone.now()
    meta = dict(gen.metadata or {})
    minutes = int(getattr(settings, 'VIDEO_MAX_RENDER_MINUTES', 120))

    if gen.created_at and now - gen.created_at >= timedelta(minutes=minutes):
        gen.status = 'failed'
        gen.error_message = (
            f'The provider did not return this video within {minutes} minutes, '
            f'so it was given up. The provider may still bill the job.')
        gen.next_poll_at = None
        gen.metadata = meta
        gen.save()
        broadcast_generation(gen, 'generation.failed')
        return 'failed'

    if gen.status == 'pending' and polls >= MAX_SWEEP_POLLS:
        gen.status = 'rendering'
        meta['render_polls'] = 0
        gen.next_poll_at = now + timedelta(seconds=RENDER_BACKOFF_SECONDS[0])
        gen.metadata = meta
        gen.save()
        broadcast_generation(gen, 'generation.progress')
        return 'rendering'

    if gen.status == 'rendering':
        done = int(meta.get('render_polls') or 0) + 1
        meta['render_polls'] = done
        gen.next_poll_at = now + timedelta(
            seconds=RENDER_BACKOFF_SECONDS[min(done, len(RENDER_BACKOFF_SECONDS) - 1)])
        gen.metadata = meta
        gen.save()
        return 'rendering'

    gen.next_poll_at = None
    gen.metadata = meta
    gen.save()
    return 'pending'


def sweep_pending_videos(limit: int = 20) -> dict:
    """Poll every video job that is due, one poll each.

    Due means `pending` or `rendering` with a provider job and not waiting on
    a backoff (`next_poll_at`). Only `keep_waiting` fails a live job, and only
    at the hard limit.
    """
    now = timezone.now()
    tally = {'polled': 0, 'completed': 0, 'failed': 0, 'pending': 0, 'rendering': 0}
    due = (Generation.objects
           .filter(type='video', status__in=('pending', 'rendering'))
           .exclude(job_id__isnull=True).exclude(job_id='')
           .filter(Q(next_poll_at__isnull=True) | Q(next_poll_at__lte=now))
           .order_by('created_at')[:limit])
    for gen in due:
        tally['polled'] += 1
        meta = dict(gen.metadata or {})
        polls = int(meta.get('polls') or 0) + 1
        meta['polls'] = polls
        gen.metadata = meta
        try:
            outcome = poll_video_once(gen)
        except Exception:  # noqa: BLE001 — one bad poll must not stop the sweep
            logger.exception("Video poll sweep failed for %s", gen.id)
            outcome = 'pending'
        if outcome == 'pending':
            outcome = keep_waiting(gen, polls, now)
        tally[outcome] += 1
    return tally
