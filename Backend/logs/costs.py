"""
The only writer of `logs.CostEntry`.

Priced tools call `record(...)` at dispatch time — from the rows rather than
counted in memory, for the reason the turn rollup gives: a resumed run starts
with a fresh process but the same rows. Recording is idempotent per
`(execution, source, kind)` call site through `dedupe_key`: a step re-run on
resume updates its row instead of adding a second charge.

**A failed write is never silently an undercount (T7).** A spend cap is only as
good as the spend it can see, and a charge that vanished from the ledger let a
run go on past its cap. So `record` makes one retry; if that also fails, the
amount is parked on the run (`ExecutionLog.unrecorded_rupees`), which the
spend cap reads (`agents/spend.py`), and it is logged at ERROR with the amount.
A parked amount is not re-filed later, so a step that resumes and succeeds
after a parked failure can count twice. That is the lesser error: over-counting
stops a run early, under-counting lets it overspend.
"""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import F

logger = logging.getLogger(__name__)

#: One attempt and one retry. A ledger write is a single small INSERT or UPDATE,
#: so a second attempt covers a dropped connection or a lock timeout without
#: making a slow database hold up the tool call it accounts for.
WRITE_ATTEMPTS = 2


def record(
    *,
    user,
    kind: str,
    amount_inr: int,
    execution=None,
    session=None,
    units: Decimal | float | int | str = 0,
    unit: str = '',
    estimated: bool = True,
    source: str = '',
    dedupe_key: str = '',
    model: str = '',
    amount_usd: Decimal | float | str | None = None,
    failed: bool = False,
) -> Any | None:
    """Write one cost row. Never raises — a failed ledger write must not fail
    the tool call it accounts for, and must not vanish from the cap either.

    `dedupe_key` makes the write idempotent: a row with the same key, kind and
    owner (run, or for platform-attributed rows such as Imagine generations
    the user alone) is updated instead of added to. That is how a generation
    reserves its estimate when the call is made and then settles to the
    provider's reported cost without a second charge."""
    try:
        amount = int(amount_inr or 0)
    except (TypeError, ValueError):
        logger.error('[Costs] Unreadable %s amount %r for user %s; not recorded',
                     kind, amount_inr, getattr(user, 'pk', None))
        return None
    if amount <= 0 and not dedupe_key:
        # Unpriced is estimated, never free — but zero is zero, not a
        # charge. Callers that cannot price must pass at least 1. A keyed
        # row is still written at zero: it records a call (a free model's
        # generation counts against the daily count).
        return None
    kwargs: dict[str, Any] = dict(
        user=user,
        kind=kind,
        amount_inr=amount,
        execution=execution,
        session=session,
        units=_units(units),
        unit=unit,
        estimated=estimated,
        source=source,
        model=model or '',
        amount_usd=(Decimal(str(amount_usd)) if amount_usd is not None else None),
        failed=failed,
    )
    last_error: Exception | None = None
    for attempt in range(1, WRITE_ATTEMPTS + 1):
        try:
            return _write(kwargs, dedupe_key)
        except Exception as exc:  # noqa: BLE001 — retried, then parked below
            last_error = exc
            logger.warning('[Costs] Ledger write for %s failed (attempt %d of %d)',
                           kind, attempt, WRITE_ATTEMPTS, exc_info=True)
    _park(user=user, execution=execution, kind=kind, amount=amount,
          source=source, error=last_error)
    return None


def _units(units) -> Decimal:
    try:
        return Decimal(str(units or 0))
    except Exception:  # noqa: BLE001 — a bad unit count must not stop a charge
        return Decimal('0')


def _write(kwargs: dict[str, Any], dedupe_key: str):
    from logs.models import CostEntry

    # A savepoint, so a failed INSERT does not poison the surrounding
    # transaction for the retry (and for the caller that is still going).
    with transaction.atomic():
        execution = kwargs.get('execution')
        if dedupe_key and execution is not None:
            # One charge per step attempt: `source` carries the step's call id.
            entry, _created = CostEntry.objects.update_or_create(
                execution=execution,
                source=dedupe_key,
                kind=kwargs['kind'],
                defaults=kwargs,
            )
            return entry
        if dedupe_key:
            entry, _created = CostEntry.objects.update_or_create(
                user=kwargs['user'],
                execution=None,
                source=dedupe_key,
                kind=kwargs['kind'],
                defaults=kwargs,
            )
            return entry
        return CostEntry.objects.create(**kwargs)


def _park(*, user, execution, kind: str, amount: int, source: str,
          error: Exception | None) -> None:
    """The write failed twice: keep the amount where the cap reads it."""
    logger.error(
        '[Costs] NOT recorded in the ledger: %s ₹%s for user %s (source %r): %s. '
        'Parked on the run so the spend cap still counts it.',
        kind, amount, getattr(user, 'pk', None), source, error,
    )
    if execution is None:
        # Not a run's spend, so no run's cap can be charged with it. It still
        # shows in the log above, which is the only place it can be found.
        return
    from logs.models import ExecutionLog

    try:
        with transaction.atomic():
            ExecutionLog.objects.filter(pk=execution.pk).update(
                unrecorded_rupees=F('unrecorded_rupees') + amount,
            )
    except Exception:  # noqa: BLE001 — nothing left to try; the ERROR log stands
        logger.exception('[Costs] Parking ₹%s on run %s failed too; the amount is '
                         'not counted anywhere', amount, execution.pk)
