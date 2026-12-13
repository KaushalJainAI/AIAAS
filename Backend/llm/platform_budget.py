"""
The per-user daily budget for spend on the platform's own key.

Every call the platform pays for on a user's behalf is counted here: chat
turns, the context fold, session notes, solution capture, the auto-mode
reviewer, scanned-PDF reading (all through `llm/access.py`), and the safety
checks in `core/safety/moderation.py`. `llm/credits.py` meters a user's
balance; this caps what one account can make the platform pay in a day, by
plan tier (`PLATFORM_SPEND_DAILY_*_RUPEES`, read in `workflow_backend/thresholds.py`).

Rules, each deliberate:

- **Counted, always.** A call on the platform's key adds to today's row even
  for a tier with no limit, so the spend is visible and the enterprise default
  (unlimited) does not switch the counting off.
- **Reserved before, settled after.** `reserve` adds the estimate in one
  conditional UPDATE (`spent + est <= limit`), so two concurrent calls cannot
  both pass a limit that only one of them fits. `record` then moves the row to
  the actual cost. A call that fails after it was sent is settled at its
  estimate when the provider reported no usage: a billed failure must still
  count, and "we do not know" is charged, never free.
- **Free models are not counted.** A free model costs the platform nothing,
  the same rule `llm/credits.py` uses.
- **Safety checks fail closed; convenience calls degrade.** When a safety check
  finds the budget spent it refuses (moderation) or taints the turn (injection
  checks), and never skips the check. Every other caller gets
  `LLMQuotaExhausted` and degrades the way its own daily cap already does.
- **Days are UTC.** The row is keyed by the UTC date.

A database error while reserving is logged and the call is allowed, uncounted.
The same stance as `llm/credits.py`: a cost control must not take the product
down with a database hiccup. It is a blast-radius control, not invoicing.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal
from typing import Any

from asgiref.sync import sync_to_async
from django.db import IntegrityError, transaction
from django.db.models import F, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from workflow_backend.thresholds import PLATFORM_SPEND_DAILY_RUPEES, RUPEES_PER_MILLION_TOKENS

logger = logging.getLogger(__name__)

#: What a safety check's refusal says. The check refuses or taints; it never
#: skips, so the person is told why and what to do.
SAFETY_EXHAUSTED_MESSAGE = 'Daily safety-check budget reached; try tomorrow or upgrade.'

#: What a convenience call's caller says when it is turned away.
SPEND_EXHAUSTED_MESSAGE = (
    "Today's platform AI budget is used up. Try again tomorrow, add your own "
    "key in Credentials, or upgrade."
)

#: Tier used when the account has no profile row, the same fallback
#: storage quotas use.
DEFAULT_TIER = 'free'


@dataclass(frozen=True)
class Hold:
    """A reservation made by `reserve`, settled by `record`.

    `paise` is what was added up front. `day` is the day it was added to, so a
    call that straddles midnight is settled on the row it was reserved on.
    """

    user_id: int
    day: date
    paise: int


def today() -> date:
    """The UTC day the budget row is keyed by."""
    return timezone.now().date()


def to_paise(rupees: Decimal | float | int | str | None) -> int:
    """Rupees as whole paise, rounded up so no call is free."""
    if rupees is None:
        return 0
    value = Decimal(str(rupees)) * 100
    if value <= 0:
        return 0
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def rupees_for_tokens(tokens: int | None) -> Decimal:
    """Blended-rate cost of `tokens`, for a model with no price on record."""
    tokens = int(tokens or 0)
    if tokens <= 0:
        return Decimal('0')
    return Decimal(tokens) * RUPEES_PER_MILLION_TOKENS / Decimal(1_000_000)


def cost_rupees_for_usage(model_value: str, usage: Any) -> Decimal | None:
    """What one platform-key call cost, in rupees, or None when nothing was reported.

    `usage` is a `llm.usage.TokenUsage`. Uses the provider's own charge when it
    sent one, the price table when the model has a rate, and the blended rate
    otherwise. None means the provider reported no usage: the caller settles at
    its estimate instead of at zero.
    """
    from llm.pricing import cost_for_usage, usd_to_inr

    if usage is None or usage.is_empty:
        return None
    usd, source = cost_for_usage(model_value, usage)
    if source == 'unpriced':
        return rupees_for_tokens(usage.total)
    return usd_to_inr(usd)


def limit_paise(user_id: int) -> int | None:
    """Today's limit for this account in paise, or None for no limit."""
    from core.models import UserProfile

    tier = (
        UserProfile.objects.filter(user_id=user_id)
        .values_list('tier', flat=True)
        .first()
    ) or DEFAULT_TIER
    table = PLATFORM_SPEND_DAILY_RUPEES
    rupees = table.get(tier, table[DEFAULT_TIER])
    if rupees is None:
        return None
    return max(0, int(rupees)) * 100


def _add(user_id: int, day: date, delta: int, cap: int | None) -> bool:
    """Add `delta` paise to the (user, day) row in one statement.

    With `cap`, the add happens only if the result stays at or under it. The
    condition is part of the UPDATE, so the database decides, not this code:
    two callers racing for the last paise cannot both win it.
    """
    from llm.models import PlatformSpendDay

    def conditional() -> bool:
        qs = PlatformSpendDay.objects.filter(user_id=user_id, day=day)
        if cap is not None:
            qs = qs.filter(spent_paise__lte=cap - delta)
            return qs.update(spent_paise=F('spent_paise') + delta) == 1
        # Settling can lower the row (a call that cost less than it reserved).
        # Never below zero.
        return qs.update(
            spent_paise=Greatest(F('spent_paise') + delta, Value(0)),
        ) == 1

    if conditional():
        return True
    if PlatformSpendDay.objects.filter(user_id=user_id, day=day).exists():
        # The row is there, so the cap refused it. Looked at once more, which
        # also covers a row created between the two statements above.
        return conditional()
    if cap is not None and delta > cap:
        return False
    from django.contrib.auth import get_user_model

    if not get_user_model().objects.filter(pk=user_id).exists():
        # No account to charge (a system call, or one deleted mid-call): the
        # call is allowed and uncounted rather than written against a missing
        # user, which would fail its foreign key.
        return True
    try:
        with transaction.atomic():
            PlatformSpendDay.objects.create(
                user_id=user_id, day=day, spent_paise=max(delta, 0),
            )
        return True
    except IntegrityError:
        # Another call created today's row first.
        return conditional()


def reserve(user_id: int, est_rupees: Decimal | float | int | str) -> Hold | None:
    """Reserve `est_rupees` against today's budget.

    Returns the `Hold` when the call may go ahead, or None when it would take
    the account past its limit. Never raises: a database error is logged and
    the call is allowed, uncounted (`Hold` with zero paise).
    """
    paise = to_paise(est_rupees)
    day = today()
    if not user_id:
        # A call made for no account (system work, user id 0): nothing to count.
        return Hold(user_id=user_id, day=day, paise=0)
    try:
        if _add(user_id, day, paise, limit_paise(user_id)):
            return Hold(user_id=user_id, day=day, paise=paise)
    except Exception:  # noqa: BLE001 — a cost control must not take the product down
        logger.warning('[PlatformBudget] could not reserve for user %s; allowed, uncounted',
                       user_id, exc_info=True)
        return Hold(user_id=user_id, day=day, paise=0)
    logger.info('[PlatformBudget] user %s at today\'s platform-spend limit', user_id)
    return None


def record(user_id: int, cost_rupees: Decimal | float | int | str | None,
           hold: Hold | None = None) -> None:
    """Settle a call at its actual cost.

    With `hold`, moves the row by (actual - reserved) on the day it was reserved
    on. Without one, adds the whole cost to today. Never raises.
    """
    paise = to_paise(cost_rupees)
    if hold is None:
        day, delta = today(), paise
    else:
        day, delta = hold.day, paise - hold.paise
    if delta == 0 or not user_id:
        return
    try:
        _add(user_id, day, delta, None)
    except Exception:  # noqa: BLE001
        logger.warning('[PlatformBudget] could not record %s paise for user %s',
                       delta, user_id, exc_info=True)


def spent_today_paise(user_id: int) -> int:
    """What the account has spent on the platform's key today, in paise."""
    from llm.models import PlatformSpendDay

    return (
        PlatformSpendDay.objects.filter(user_id=user_id, day=today())
        .values_list('spent_paise', flat=True)
        .first()
    ) or 0


def has_room(user_id: int) -> bool:
    """A read-only answer for preflight: is there any budget left today?

    Not a reservation, so it can be stale by one concurrent call. The atomic
    check is `reserve`; this only lets a turn be refused before it starts.
    Fails open on a database error, like `reserve`.
    """
    try:
        limit = limit_paise(user_id)
        return limit is None or spent_today_paise(user_id) < limit
    except Exception:  # noqa: BLE001
        logger.warning('[PlatformBudget] could not read budget for user %s', user_id,
                       exc_info=True)
        return True


def settle(user_id: int, model_value: str, hold: Hold, usage: Any) -> None:
    """Move a reservation to what the call actually cost.

    `usage` is None when the provider reported nothing (a failed or unreadable
    call). Then the reservation stands as the cost, so a billed failure is never
    turned into a refund. Never raises.
    """
    if usage is None:
        return
    try:
        cost = cost_rupees_for_usage(model_value, usage)
    except Exception:  # noqa: BLE001
        logger.warning('[PlatformBudget] could not price a call for %s; reservation stands',
                       model_value, exc_info=True)
        return
    if cost is not None:
        record(user_id, cost, hold)


async def areserve(user_id: int, est_rupees: Decimal | float | int | str) -> Hold | None:
    return await sync_to_async(reserve)(user_id, est_rupees)


async def arecord(user_id: int, cost_rupees: Decimal | float | int | str | None,
                  hold: Hold | None = None) -> None:
    await sync_to_async(record)(user_id, cost_rupees, hold)


async def asettle(user_id: int, model_value: str, hold: Hold, usage: Any) -> None:
    if usage is None:
        return
    await sync_to_async(settle)(user_id, model_value, hold, usage)


async def ahas_room(user_id: int) -> bool:
    return await sync_to_async(has_room)(user_id)
