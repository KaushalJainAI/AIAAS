"""
A per-account sign-in limit (U4), on top of the per-IP throttle.

The per-IP throttle (`LoginRateThrottle`, 5 a minute) stops one machine guessing
fast, but a botnet spreads the guesses over many addresses and the same account
still takes every one. So failed sign-ins are also counted per email: after
`MAX_FAILURES` in `WINDOW_SECONDS`, that email is refused for the rest of the
window, even with the right password.

Every answer during the lock is the one a wrong password gets, so the response
never says whether the account exists or is locked. The count is kept for any
email typed, registered or not, for the same reason. The key is a hash, so no
address sits in the cache as a key.

Known trade-off: anyone can lock a known address out for 15 minutes by guessing
at it. That is the price of a per-account limit, and it is bounded by the window.
A cache outage fails open (the per-IP throttle still applies): a lock that
depended on the cache would lock everybody out whenever the cache went down.
"""
from __future__ import annotations

import hashlib
import logging

from django.core.cache import cache

logger = logging.getLogger(__name__)

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60


def _key(email: str) -> str:
    digest = hashlib.sha256((email or '').strip().lower().encode('utf-8')).hexdigest()
    return f'auth:login_fail:{digest}'


def _count(email: str) -> int:
    try:
        return int(cache.get(_key(email)) or 0)
    except Exception:  # noqa: BLE001 — fail open, see the module docstring
        logger.warning('login lock: cache read failed; not locking', exc_info=True)
        return 0


def is_locked(email: str) -> bool:
    return _count(email) >= MAX_FAILURES


def record_failure(email: str) -> None:
    key = _key(email)
    try:
        if not cache.add(key, 1, WINDOW_SECONDS):
            try:
                cache.incr(key)
            except ValueError:  # expired between add and incr
                cache.set(key, 1, WINDOW_SECONDS)
    except Exception:  # noqa: BLE001
        logger.warning('login lock: cache write failed', exc_info=True)


def clear(email: str) -> None:
    """A correct sign-in starts the count again."""
    try:
        cache.delete(_key(email))
    except Exception:  # noqa: BLE001
        logger.warning('login lock: cache delete failed', exc_info=True)
