"""
The one place a document is handed off to be extracted and embedded.

Every producer of a `Document` used to start its own thread for
`tasks.process_document` — the upload view, the chat upload, a restore from
the trash, a generated text file. A thread per file means the number of jobs
running at once is set by how many files someone selected: the file picker is
`multiple`, so two hundred files were two hundred extractions and two hundred
embedding batches inside one memory-capped container.

`submit` puts the job on a queue drained by `INDEXING_CONCURRENCY` worker
threads. Nothing about the job changes; only how many run together.

In-process on purpose, like the threads it replaces: this deployment has no
Celery broker, and a queued job that dies with the process leaves its document
`pending`, exactly as a dead thread did.
"""
from __future__ import annotations

import logging
import queue
import threading

logger = logging.getLogger(__name__)

_jobs: queue.Queue = queue.Queue()
_workers: list[threading.Thread] = []
_lock = threading.Lock()


def _concurrency() -> int:
    from workflow_backend.thresholds import INDEXING_CONCURRENCY

    return max(1, int(INDEXING_CONCURRENCY))


def _drain() -> None:
    from django.db import connections

    while True:
        fn, args = _jobs.get()
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 — one bad document must not stop the queue
            logger.exception('[Indexing] Job failed: %s%r', getattr(fn, '__name__', fn), args)
        finally:
            # A worker lives for the life of the process; a connection it kept
            # would be one the pool never gets back.
            connections.close_all()
            _jobs.task_done()


def _ensure_workers() -> None:
    with _lock:
        _workers[:] = [w for w in _workers if w.is_alive()]
        while len(_workers) < _concurrency():
            worker = threading.Thread(
                target=_drain, daemon=True, name=f'indexing-{len(_workers)}')
            worker.start()
            _workers.append(worker)


def submit(fn, *args) -> None:
    """Run `fn(*args)` on the indexing workers, after the jobs ahead of it."""
    _jobs.put((fn, args))
    _ensure_workers()


def index_document(document_id, kb_id=None) -> None:
    """Queue one document for `tasks.process_document`."""
    from .tasks import process_document

    submit(process_document, document_id, kb_id)


#: How long a `pending`/`processing` document may sit untouched before the
#: stall sweep assumes the queue entry died with its process (F6: a deploy
#: between enqueue and run left rows here for ever, unsearchable).
STALLED_AFTER_SECONDS = 900


def sweep_stalled_documents(now=None, *, stale_after_seconds: int =
                            STALLED_AFTER_SECONDS, limit: int = 50) -> int:
    """Re-queue documents stuck in `pending`/`processing` (F6).

    Returns how many were re-queued. Each row's `updated_at` is bumped as it
    is re-queued, so a document already waiting on this process's queue is
    not queued again by the next sweep.
    """
    from django.utils import timezone

    from .models import Document

    now = now or timezone.now()
    from datetime import timedelta

    cutoff = now - timedelta(seconds=stale_after_seconds)
    stalled = (Document.objects
               .filter(status__in=('pending', 'processing'),
                       updated_at__lt=cutoff)
               .order_by('updated_at')[:limit])
    queued = 0
    for doc in stalled:
        index_document(doc.id, doc.knowledge_base_id)
        Document.objects.filter(pk=doc.pk).update(updated_at=now)
        queued += 1
    if queued:
        logger.info('[Indexing] Re-queued %d stalled document(s)', queued)
    return queued


def pending() -> int:
    """Jobs waiting or running. For tests and the health view."""
    return _jobs.unfinished_tasks


def wait(timeout: float = 30.0) -> bool:
    """Block until the queue is empty; False if `timeout` passed first."""
    import time

    deadline = time.monotonic() + timeout
    while _jobs.unfinished_tasks:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True
