"""One poll of a video generation, and the sweep that polls them all (O2).

Production runs no Celery worker, so the Celery `poll_video_generation`
task's retries never happen there: the job was billed, the row stayed
`pending` for ever. The in-process scheduler (`agents.scheduler`) runs
`sweep_pending_videos` on an interval instead — same one-poll-per-call
rule, no broker. The Celery task shares `poll_video_once` and only adds
its retry countdown on top.
"""
import logging

from ..models import Generation
from .events import broadcast_generation
from .openrouter import MissingOpenRouterCredentialError, OpenRouterService

logger = logging.getLogger(__name__)

#: Polls before a still-running job is declared failed by the sweep —
#: mirrors the Celery task's 20 retries.
MAX_SWEEP_POLLS = 20


def poll_video_once(gen: Generation, service=None) -> str:
    """Poll one pending video generation once.

    Returns 'completed', 'failed' or 'pending'. Transport failures from
    the service come back as status 'error' and count as 'pending' here;
    the caller (sweep or Celery retry) decides when to try again.
    """
    if service is None:
        try:
            service = OpenRouterService.for_user(gen.user)
        except MissingOpenRouterCredentialError as e:
            gen.status = "failed"
            gen.error_message = str(e)
            gen.save()
            broadcast_generation(gen, "generation.failed")
            return 'failed'

    result = service.poll_video_status(gen.job_id)

    if result["status"] == "completed":
        gen.status = "completed"
        gen.output_url = result["url"]
        gen.output_urls = [result["url"]] if result["url"] else []
        gen.save()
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
        gen.save()
        broadcast_generation(gen, "generation.failed")
        return 'failed'

    if result["status"] == "error":
        logger.warning(
            "Video poll failed for generation %s: %s",
            gen.id, result.get("error"))
    broadcast_generation(gen, "generation.progress")
    return 'pending'


def sweep_pending_videos(limit: int = 20) -> dict:
    """Poll every pending video generation that has a provider job.

    One poll each; a job still running after `MAX_SWEEP_POLLS` sweeps is
    marked failed (counted in `metadata['polls']`) so a wedged job ends
    rather than polling — and potentially billing — for ever.
    """
    tally = {'polled': 0, 'completed': 0, 'failed': 0, 'pending': 0}
    pending = (Generation.objects
               .filter(type='video', status='pending')
               .exclude(job_id__isnull=True).exclude(job_id='')
               .order_by('created_at')[:limit])
    for gen in pending:
        tally['polled'] += 1
        polls = int((gen.metadata or {}).get('polls') or 0) + 1
        gen.metadata = {**(gen.metadata or {}), 'polls': polls}
        try:
            outcome = poll_video_once(gen)
        except Exception as e:  # noqa: BLE001 — one bad poll must not stop the sweep
            logger.exception("Video poll sweep failed for %s", gen.id)
            if polls >= MAX_SWEEP_POLLS:
                gen.status = 'failed'
                gen.error_message = str(e) or 'Video generation polling failed'
                gen.save()
                broadcast_generation(gen, "generation.failed")
                tally['failed'] += 1
            else:
                gen.save(update_fields=['metadata'])
                tally['pending'] += 1
            continue
        if outcome == 'pending' and polls >= MAX_SWEEP_POLLS:
            gen.status = 'failed'
            gen.error_message = (
                'Video generation still in progress after the polling limit')
            gen.metadata = {**(gen.metadata or {}), 'polls': polls}
            gen.save()
            broadcast_generation(gen, "generation.failed")
            tally['failed'] += 1
        else:
            tally[outcome] += 1
            if outcome == 'pending':
                gen.save(update_fields=['metadata'])
    return tally
