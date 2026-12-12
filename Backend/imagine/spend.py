"""Imagine spend: the daily caps, and the ledger rows that make them count.

Every generation is a paid provider call, and the image, video and audio kinds
plus the chat image tool all draw on the same per-account daily allowance.

* `check_caps` runs BEFORE the provider is called. It returns a sentence for
  the user when the account is over its daily count for the kind, or over its
  daily rupee cap. The call's own estimate is added to the rupee check, so a
  cap of 500 does not admit a call that takes the day to 503.
* `record_generation` writes the call's row in `logs.CostEntry` (the only
  writer). It runs twice per call. First when the call is made, with no
  reported cost: the estimate reserves the allowance, so a burst of requests
  cannot all pass `check_caps` before any of them has settled. Then when the
  outcome is known, with the provider's reported cost if it gave one. A call
  the provider reports no cost for keeps its estimate: unpriced is estimated,
  never free.

Counts are calls, not successes. A failed call that reached the provider used
its allowance too, and a refusal that never reached it (content policy, no
credential, over cap) writes no row and uses none.

Limits are read from settings: `IMAGINE_DAILY_IMAGES`, `IMAGINE_DAILY_VIDEOS`,
`IMAGINE_DAILY_AUDIO`, `IMAGINE_DAILY_RUPEES` (`workflow_backend/settings/base.py`).
None means unlimited; 0 means none allowed. The day is the UTC day, as the
scanned-PDF cap's is.
"""
from __future__ import annotations

import logging
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Sum
from django.utils import timezone

logger = logging.getLogger(__name__)

KINDS = ('image', 'video', 'audio')

COUNT_SETTING = {
    'image': 'IMAGINE_DAILY_IMAGES',
    'video': 'IMAGINE_DAILY_VIDEOS',
    'audio': 'IMAGINE_DAILY_AUDIO',
}

#: What a call is charged when the provider reports no cost. A blast-radius
#: figure for the caps and the ledger, not a price list: the image figure is
#: the middle of the recommended image models' per-image prices, and the video
#: and audio figures are rough middles of what their catalogue models charge.
#: Chat's image tool uses the image figure too.
ESTIMATE_USD = {
    'image': Decimal('0.04'),
    'video': Decimal('0.50'),
    'audio': Decimal('0.05'),
}

_PLURAL = {'image': 'images', 'video': 'videos', 'audio': 'audio clips'}
_RESETS = 'The limit resets at midnight UTC.'
_REFUSED = 'Nothing was generated and nothing was charged.'


def _cap(name: str):
    return getattr(settings, name, None)


def _start_of_day():
    return timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)


def _today(user) -> dict[str, tuple[int, int]]:
    """`{kind: (calls, rupees)}` for the user's rows written today."""
    from logs.models import CostEntry

    rows = (CostEntry.objects
            .filter(user=user, kind__in=KINDS, created_at__gte=_start_of_day())
            .order_by()
            .values('kind')
            .annotate(calls=Count('id'), rupees=Sum('amount_inr')))
    return {r['kind']: (r['calls'], int(r['rupees'] or 0)) for r in rows}


def check_caps(user, kind: str) -> str | None:
    """None if `kind` may be made now; otherwise a sentence for the user.

    The sentence is shown as the generation's error, or returned to the chat
    model as the tool's error, so it says what happened and what did not.
    """
    count_cap = _cap(COUNT_SETTING[kind])
    rupee_cap = _cap('IMAGINE_DAILY_RUPEES')
    if count_cap is None and rupee_cap is None:
        return None
    today = _today(user)
    label = _PLURAL[kind]

    if count_cap is not None:
        if count_cap <= 0:
            return f'Making {label} is turned off on this account. {_REFUSED}'
        made = today.get(kind, (0, 0))[0]
        if made >= count_cap:
            return (f"You have reached today's limit of {count_cap} {label}. "
                    f'{_RESETS} {_REFUSED}')

    if rupee_cap is not None:
        if rupee_cap <= 0:
            return f'Imagine spend is turned off on this account. {_REFUSED}'
        from agents.spend import rupees_for_usd

        spent = sum(rupees for _, rupees in today.values())
        next_call = rupees_for_usd(ESTIMATE_USD[kind])
        if spent + next_call > rupee_cap:
            return (f"Today's Imagine spend is ₹{spent} and this {kind} would add about "
                    f'₹{next_call}, over the ₹{rupee_cap} daily limit. '
                    f'{_RESETS} {_REFUSED}')
    return None


def record_generation(generation, *, reported_usd=None, failed: bool = False) -> None:
    """File one generation's call in the cost ledger, idempotently.

    Keyed by the generation id, so the reserve and the settle are one row. The
    row is written even when the reported cost is zero (a free model): it is
    still a call, and the count caps count calls. Best-effort, like every
    ledger write: a failed write must not fail the generation.
    """
    kind = generation.type
    if kind not in ESTIMATE_USD:
        return
    try:
        from agents.spend import rupees_for_usd
        from logs.costs import record

        reported = reported_usd is not None
        usd = Decimal(str(reported_usd)) if reported else ESTIMATE_USD[kind]
        record(
            user=generation.user,
            kind=kind,
            amount_inr=rupees_for_usd(usd),
            units=1,
            unit=kind,
            estimated=not reported,
            source=f'imagine:{generation.id}',
            dedupe_key=f'imagine:{generation.id}',
            model=generation.model or '',
            amount_usd=usd,
            failed=failed,
        )
    except Exception:  # noqa: BLE001 — a ledger write must never fail the call
        logger.exception('[Imagine] Failed to record %s spend for %s', kind, generation.id)
