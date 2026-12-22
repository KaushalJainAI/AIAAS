"""Stay inside OpenRouter's limits on free (`:free`) model ids.

OpenRouter allows a key 20 requests a minute on `:free` ids, and 50 a day, or
1,000 once the account has ever bought $10 of credits. Past either it answers
429, and a run that collects a 429 mid-turn fails (a provider's own error is
never retried, H-103). Cases run one at a time are not enough on their own: an
agent can make several calls within seconds.

So every free call through `llm/access.py` asks `pace()` first:

- **Per minute**: a sliding 60-second window per key. A call that would be
  the 21st waits until the oldest one leaves the window. Waiting is right
  here: the cap frees up within a minute, and a 429 would cost the whole run.
- **Per day**: a counter per key and UTC day, in the Django cache (Redis in
  production, so every worker shares it, and a restart does not reset it).
  Past the cap the call is refused at once with `FreeTierExhausted`. It does
  not free up until 00:00 UTC, so waiting would only look busy.

A key is named by its credential id, or `platform` for the platform key,
never by the key itself. The caps are `OPENROUTER_FREE_REQUESTS_PER_MINUTE`
and `OPENROUTER_FREE_REQUESTS_PER_DAY`; 0 turns one off.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Awaitable, Callable

FREE_SUFFIX = ':free'
WINDOW_SECONDS = 60.0
#: Kept a little past the day it counts, so a clock skew at midnight still reads it.
DAY_KEY_TTL_SECONDS = 2 * 24 * 3600


class FreeTierExhausted(Exception):
    """The key has used its free requests for this UTC day."""


def is_free(provider: str, model: str) -> bool:
    return provider == 'openrouter' and (model or '').endswith(FREE_SUFFIX)


def _utc_day() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%d')


class Pacer:
    """Per-minute window in process, per-day count in the cache.

    `now` and `sleep` are parameters so tests move time by hand instead of
    waiting a real minute.
    """

    def __init__(
        self,
        *,
        per_minute: int,
        per_day: int,
        now: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        day: Callable[[], str] = _utc_day,
    ) -> None:
        self.per_minute = per_minute
        self.per_day = per_day
        self._now = now
        self._sleep = sleep
        self._day = day
        self._windows: dict[str, deque[float]] = {}
        # A thread lock, not an asyncio one: the check and the append happen
        # with no await between them, and runs may sit on different loops.
        self._lock = threading.Lock()

    async def pace(self, bucket: str) -> None:
        await self._count_today(bucket)
        if self.per_minute <= 0:
            return
        while True:
            wait = self._take_slot(bucket)
            if wait <= 0:
                return
            await self._sleep(wait)

    def _take_slot(self, bucket: str) -> float:
        """Claim a slot and return 0, or return how long until one frees."""
        with self._lock:
            window = self._windows.setdefault(bucket, deque())
            now = self._now()
            while window and now - window[0] >= WINDOW_SECONDS:
                window.popleft()
            if len(window) < self.per_minute:
                window.append(now)
                return 0.0
            return WINDOW_SECONDS - (now - window[0]) + 0.05

    async def _count_today(self, bucket: str) -> None:
        if self.per_day <= 0:
            return
        from django.core.cache import cache

        day = self._day()
        key = f'llm:free-tier:{bucket}:{day}'
        await cache.aadd(key, 0, DAY_KEY_TTL_SECONDS)
        used = await cache.aincr(key)
        if used > self.per_day:
            raise FreeTierExhausted(
                f'The free model limit is used up: {self.per_day} requests on {day} (UTC). '
                'It resets at 00:00 UTC. Pick a paid model to keep going, or wait.'
            )


_pacer: Pacer | None = None
_pacer_lock = threading.Lock()


def pacer() -> Pacer:
    """The process's pacer, built from settings on first use."""
    global _pacer
    with _pacer_lock:
        if _pacer is None:
            from django.conf import settings

            _pacer = Pacer(
                per_minute=int(getattr(settings, 'OPENROUTER_FREE_REQUESTS_PER_MINUTE', 20)),
                per_day=int(getattr(settings, 'OPENROUTER_FREE_REQUESTS_PER_DAY', 1000)),
            )
        return _pacer


async def pace(*, provider: str, model: str, credential_id: str | None) -> None:
    """Wait for a free-tier slot, or raise `FreeTierExhausted`. No-op for paid ids."""
    if not is_free(provider, model):
        return
    await pacer().pace(f'cred:{credential_id}' if credential_id else 'platform')
