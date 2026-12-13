"""
The send window: a message sent while a person is watching waits a few
seconds so they can cancel it (docs/UNDO_PLAN.md §5, decisions D12-D14).

Every change of state goes through one conditional UPDATE in this module, so
the timer, Cancel, Send now and the periodic sweep cannot send the same message
twice. A row in `sending` is never sent again: if the process died mid-send, the
sweep says so to the user instead of retrying.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

#: A send stuck in `sending` this long is treated as interrupted (D14).
STUCK_AFTER = timedelta(minutes=5)
#: The sweep leaves a held row alone until it is this far past its send time,
#: so it does not race the timer that is about to fire.
SWEEP_GRACE = timedelta(seconds=5)
#: Rows one sweep pass handles at most.
SWEEP_CAP = 100


class DeliveryError(Exception):
    """A send that did not go out, with plain words for the user.

    `code` is set only where a caller needs the provider's own code back
    (Gmail). `sent_unrecorded` means the provider accepted the message and only
    our outbox write failed, so the message did go out.
    """

    def __init__(self, message: str, code: str = ''):
        super().__init__(message)
        self.code = code


def hold_seconds() -> int:
    """`OUTBOUND_HOLD_SECONDS`, never negative. A bad value means no hold."""
    try:
        return max(0, int(settings.OUTBOUND_HOLD_SECONDS))
    except (TypeError, ValueError):
        return 0


def should_hold(context: dict) -> bool:
    """True when a person is watching this send, so it waits for them to cancel.

    Watched means `agents.grants.is_attended`: a chat turn or a run a person
    started, and a worker started from one of those (`context['attended']`,
    passed down by the delegation tools). Schedules, triggers and missions send
    at once. Nobody watches an eval, and a held send would land after the run
    that asked for it had ended, so evals send at once too (they meet their own
    recipient allowlist instead, `core/safety/outbound.py::eval_refusal`).
    """
    from agents.grants import is_attended

    if not is_attended(str(context.get('caller') or ''), context.get('attended')):
        return False
    return hold_seconds() > 0 and bool(context.get('user_id'))


def create(user_id, tool: str, payload: dict, label: str, context: dict):
    """Queue a send for `hold_seconds()` from now. Does not send it.

    `context['queued_at']` is when the send tool began (captured at its entry,
    before the checks and writes that precede this call); the delivery-time
    stop check compares a chat's `stopped_at` against it, so a stop pressed
    while this insert was still landing cancels the send even though the
    row's `created_at` is after the stop (sprint follow-up 3).
    """
    from messaging.models import PendingSend

    return PendingSend.objects.create(
        user_id=user_id,
        tool=tool,
        payload=payload,
        label=label[:200],
        send_at=timezone.now() + timedelta(seconds=hold_seconds()),
        chat_session_id=str(context.get('session_id') or '')[:100],
        execution_id=str(context.get('execution_id') or '')[:64],
        queued_at=context.get('queued_at') or timezone.now(),
    )


async def deliver(hold_id: int) -> str:
    """Send one held message if nobody has claimed it yet.

    Returns the row's new status, or 'skipped' when it was already claimed,
    cancelled or sent. A hold whose run was stopped, or whose account is
    paused, is cancelled here with the reason in `error` ('cancelled').
    """
    from messaging.models import PendingSend

    now = timezone.now()
    due = await PendingSend.objects.filter(
        pk=hold_id, status='held', send_at__lte=now).afirst()
    if due is None:
        return 'skipped'
    # The hold was queued while the person was watching. If they have since
    # stopped the run that queued it, or paused everything, the send is off:
    # cancel it here, with the reason, instead of sending.
    stop_reason = await _stop_reason(due)
    if stop_reason:
        cancelled = await PendingSend.objects.filter(
            pk=hold_id, status='held',
        ).aupdate(status='cancelled', error=stop_reason, updated_at=now)
        return 'cancelled' if cancelled else 'skipped'

    # The claim. Exactly one caller can move a row out of `held`; any other
    # caller matches no row. `updated_at` is set by hand because a queryset
    # update does not bump `auto_now`, and the sweep reads it.
    claimed = await PendingSend.objects.filter(
        pk=hold_id, status='held', send_at__lte=now,
    ).aupdate(status='sending', updated_at=now)
    if not claimed:
        return 'skipped'

    row = await PendingSend.objects.aget(pk=hold_id)
    # The claim took time; a stop pressed in between the first check and the
    # claim must still land. Re-check now, before anything goes out: at queue
    # time the row did not exist yet, so this second delivery-time comparison
    # is the one that sees a stop from inside the claim (sprint follow-up 3).
    stop_reason = await _stop_reason(row)
    if stop_reason:
        cancelled = await PendingSend.objects.filter(
            pk=hold_id, status='sending',
        ).aupdate(status='cancelled', error=stop_reason, updated_at=timezone.now())
        return 'cancelled' if cancelled else 'skipped'
    try:
        result = await _send(row)
    except DeliveryError as exc:
        if exc.code == 'sent_unrecorded':
            # It went out; only our record of it failed. Say "sent", never
            # "not sent", or the user may send it a second time.
            await PendingSend.objects.filter(pk=hold_id).aupdate(
                status='sent', error=str(exc), updated_at=timezone.now())
            return 'sent'
        return await _failed(row, str(exc))
    except Exception:  # noqa: BLE001 - the send is over either way; never retry
        logger.exception('[Holds] Held send %s could not be sent', hold_id)
        return await _failed(row, 'The message could not be sent.')

    await PendingSend.objects.filter(pk=hold_id).aupdate(
        status='sent', result=result, error='', updated_at=timezone.now())
    return 'sent'


async def _stop_reason(row) -> str:
    """Why this held send must not go out any more, or '' when it may go.

    Three things stop a hold: the account is paused (`UserProfile.paused_until`
    in the future, set by `/pause`), the agent run that queued it was
    cancelled, or a chat turn was stopped after it was queued, in the chat that
    queued it or in the chat whose worker queued it. A run or turn that ended
    normally is not a reason: the hold is 20 s and outlives many turns.

    The chat stop is read from `ChatSession.stopped_at`, which the stop route
    writes. The in-process run registry is only a second look (it also sees a
    hold whose insert finished just after the stop): its entry is replaced by
    the next turn on the same chat and is gone after a restart, so on its own it
    could lose a stop.
    """
    from core.models import UserProfile

    if await UserProfile.objects.filter(
            user_id=row.user_id, paused_until__gt=timezone.now()).aexists():
        return 'Not sent: all runs are paused for this account.'
    if row.execution_id and await _run_cancelled(row.execution_id):
        return 'Not sent: the run that queued it was stopped.'
    if await _chat_stopped_since(row):
        return 'Not sent: the chat turn that queued it was stopped.'
    if row.chat_session_id:
        from chat.turn import runs as chat_runs

        run = chat_runs.get(row.chat_session_id)
        if run is not None and run.user_id == row.user_id and run.status == 'stopped':
            return 'Not sent: the chat turn that queued it was stopped.'
    return ''


def _uuid_or_none(value: str):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


async def _chat_stopped_since(row) -> bool:
    """True when the person pressed Stop, at or after this hold was queued, in
    the chat it came from: the chat itself (`chat_session_id` is the chat's id
    for a chat turn) or the chat its run worked for (`ExecutionLog.chat_session`,
    for a worker). The owner is matched too, so nobody else's stop counts."""
    from django.db.models import Q

    from chat.models import ChatSession

    where = Q()
    if (session_id := _uuid_or_none(row.chat_session_id)) is not None:
        where |= Q(pk=session_id)
    if (execution_id := _uuid_or_none(row.execution_id)) is not None:
        where |= Q(agent_runs__execution_id=execution_id)
    if not where:
        return False
    # Against when the tool began queueing, not when the row landed: a stop
    # pressed while the insert was in flight has stopped_at before created_at
    # but after queued_at, and it is that stop the person meant (follow-up 3).
    since = row.queued_at or row.created_at
    return await ChatSession.objects.filter(
        where, user_id=row.user_id, stopped_at__gte=since).aexists()


async def _run_cancelled(execution_id: str) -> bool:
    from django.core.exceptions import ValidationError

    from logs.models import ExecutionLog

    try:
        return await ExecutionLog.objects.filter(
            execution_id=execution_id, status='cancelled').aexists()
    except (ValueError, TypeError, ValidationError):  # not a run id: nothing to check
        return False


async def _send(row) -> dict:
    if row.tool == 'message_send':
        from chat.tools.talk import deliver_message, record_held_cost

        result = await deliver_message(row.user_id, row.payload)
        # Charged on delivery, not on queueing: a cancelled hold costs nothing.
        await record_held_cost(row.user_id, row.payload)
        return result
    if row.tool == 'gmail_send_message':
        from chat.tools.google.gmail import deliver_gmail

        return await deliver_gmail(row.user_id, row.payload)
    if row.tool in ('calendar_create_event', 'calendar_update_event',
                    'calendar_delete_event', 'calendar_respond_to_event'):
        from chat.tools.google.calendar import deliver_calendar_event

        return await deliver_calendar_event(row.tool, row.user_id, row.payload)
    raise DeliveryError('This kind of message can no longer be sent.')


async def _failed(row, error: str) -> str:
    from messaging.models import PendingSend

    await PendingSend.objects.filter(pk=row.pk).aupdate(
        status='failed', error=error, updated_at=timezone.now())
    await sync_to_async(_notify)(
        row, 'A message was not sent', f'{row.label}: {error}')
    return 'failed'


def _notify(row, title: str, message: str) -> None:
    from notifications.utils import create_notification

    # Device-only: email is for the daily digest alone (notifications/utils.py).
    create_notification(row.user, 'outbound_failed', title, message,
                        data={'hold_id': row.id}, send_email=False)


async def deliver_after(hold_id: int, delay: float) -> None:
    """The timer for one hold. Started with `spawn()`; it never raises."""
    try:
        await asyncio.sleep(delay)
        await deliver(hold_id)
    except Exception:  # noqa: BLE001 - a lost timer is the sweep's job
        logger.exception('[Holds] Timer for held send %s failed', hold_id)


def status_of(user, hold_id: int) -> str | None:
    """The status of this user's hold, or None for unknown and foreign ids alike."""
    from messaging.models import PendingSend

    return (PendingSend.objects.filter(pk=hold_id, user=user)
            .values_list('status', flat=True).first())


def cancel(user, hold_id: int) -> str:
    """'cancelled', 'too_late' (already claimed or finished) or 'not_found'."""
    from messaging.models import PendingSend

    changed = PendingSend.objects.filter(
        pk=hold_id, user=user, status='held',
    ).update(status='cancelled', updated_at=timezone.now())
    if changed:
        return 'cancelled'
    return 'too_late' if status_of(user, hold_id) else 'not_found'


def send_now(user, hold_id: int) -> bool:
    """Make a held send due at once. The caller then starts `deliver`."""
    from messaging.models import PendingSend

    now = timezone.now()
    return bool(PendingSend.objects.filter(
        pk=hold_id, user=user, status='held',
    ).update(send_at=now, updated_at=now))


async def sweep() -> dict:
    """The periodic job. Delivers held sends whose timer was lost, and marks
    sends stuck in `sending` as unknown. Each pass handles at most SWEEP_CAP rows.
    """
    from messaging.models import PendingSend

    now = timezone.now()
    due_ids = [pk async for pk in PendingSend.objects.filter(
        status='held', send_at__lte=now - SWEEP_GRACE,
    ).order_by('send_at').values_list('pk', flat=True)[:SWEEP_CAP]]
    delivered = 0
    for pk in due_ids:
        if await deliver(pk) == 'sent':
            delivered += 1

    stuck_before = now - STUCK_AFTER
    stuck = [row async for row in PendingSend.objects.filter(
        status='sending', updated_at__lte=stuck_before,
    ).order_by('updated_at')[:SWEEP_CAP]]
    unknown = 0
    for row in stuck:
        # Conditional, so a row that finished between the two queries is left alone.
        changed = await PendingSend.objects.filter(
            pk=row.pk, status='sending', updated_at__lte=stuck_before,
        ).aupdate(status='unknown', updated_at=now,
                  error='The server stopped while this was being sent. It may or '
                        'may not have gone out. It was not sent again.')
        if changed:
            unknown += 1
            await sync_to_async(_notify)(
                row, 'A message may not have been sent',
                f'{row.label}: it may or may not have gone out. It was not sent again.')
    return {'delivered': delivered, 'unknown': unknown}
