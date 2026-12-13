"""
Which runs are waiting for an admission slot right now (admission-wait telemetry).

A top-level agent run is opened (`ExecutionLog`, status `running`) and then
waits in `agents/admission.py::slot` until the box has room for it. The run
stream already says so with a `workflow_queued` frame, but that frame is sent
the moment the run is spawned, usually before the browser has opened its
socket on the 202, so a screen that listened only to frames would almost
never see it. This is the state behind the frame: a short-lived cache key set
while the run waits and cleared when it is admitted (or gives up), read by the
run list and the run detail so a page that loads late still says "queued".

A cache key rather than a column: the state lasts seconds to minutes, means
nothing once the process that holds the semaphore is gone, and must never
outlive it. The TTL is the backstop for a process that died mid-wait.

Lives in `logs` because it describes a run's record; `agents` writes it and
`logs/queries.py` reads it, which keeps the import going downwards.
"""
from __future__ import annotations

import logging
from typing import Iterable

from django.core.cache import cache

logger = logging.getLogger(__name__)

_PREFIX = "run_queued:"

#: Seconds past the admission wait before a forgotten key expires on its own.
_GRACE_SECONDS = 60


def _key(execution_id) -> str:
    return f"{_PREFIX}{execution_id}"


async def amark(execution_id, *, wait_seconds: float) -> None:
    """The run is waiting for a slot. Never raises: telemetry, not control."""
    try:
        await cache.aset(_key(execution_id), True, timeout=int(wait_seconds) + _GRACE_SECONDS)
    except Exception:  # noqa: BLE001
        logger.warning("[Queued] Could not mark %s as queued", execution_id, exc_info=True)


async def aclear(execution_id) -> None:
    """The run was admitted, or never will be. Never raises."""
    try:
        await cache.adelete(_key(execution_id))
    except Exception:  # noqa: BLE001
        logger.warning("[Queued] Could not clear %s", execution_id, exc_info=True)


def queued_ids(execution_ids: Iterable) -> set[str]:
    """The subset of these runs that are waiting for a slot, as strings.

    One cache round trip for a whole page. An unreachable cache reads as
    "nothing is queued": the run then shows as running, which it was before
    this existed.
    """
    ids = [str(e) for e in execution_ids]
    if not ids:
        return set()
    try:
        found = cache.get_many([_key(e) for e in ids])
    except Exception:  # noqa: BLE001
        return set()
    return {e for e in ids if found.get(_key(e))}
