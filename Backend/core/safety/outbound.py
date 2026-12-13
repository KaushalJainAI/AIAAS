"""
Messages an agent sends to other people: one floor for every channel.

Email (Gmail) and the chat channels (Slack, WhatsApp, Teams, SMS, Telegram)
each had their own per-run and per-recipient caps, but nothing looked across
runs or across channels. An agent on a schedule that fires every five minutes
never trips a per-run cap and can still send a few thousand messages a day
from the owner's own accounts — which is what anti-spam law (TRAI's
commercial-communication rules in India, CAN-SPAM in the US) and every
provider's terms treat as spam, and what gets an account banned. These checks,
run by the send tools after the user's approval and before the provider call:

* **Content** — the platform's content floor (`content_policy.check_text`)
  applies to what leaves as much as to what comes in.
* **A daily cap per account** across all send tools (`OUTBOUND_DAILY_CAP`,
  counted from `OutboundSlot` rows, so it survives restarts and spans
  channels). A slot is reserved before the send in one transaction
  (`reserve`), so concurrent runs cannot all pass the cap (T6).
* **Disclosure** — a message no person reviewed says it was sent by an AI
  assistant (`OUTBOUND_AI_DISCLOSURE`: `unattended` by default, `always`, or
  `never`). EU AI Act Art. 50 requires people to be told when they are dealing
  with an AI; a message the owner approved on a card is the owner's message,
  one written and sent by a schedule at 3 a.m. is not. An eval always
  discloses.
* **Evals** may send for real only to recipients on `EVAL_SEND_ALLOWLIST`
  (empty by default, so none): `eval_refusal`.
* **Calendar invites are sends** (2026-12-10): a calendar write that emails
  attendees meets this floor and the send window in `chat/tools/google/
  calendar.py`, like a message. The generic API caller is not a send — it
  has no recipient to check — but an eval may not write through it at all
  (`chat/tools/apicaller.py::call_api`).
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings

#: Every tool that delivers a message to another person.
SEND_TOOLS = ('message_send', 'gmail_send_message')

DEFAULT_DAILY_CAP = 100

DISCLOSURE = 'Sent by an AI assistant on behalf of the account owner.'


def _daily_cap() -> int:
    try:
        return max(0, int(getattr(settings, 'OUTBOUND_DAILY_CAP', DEFAULT_DAILY_CAP)))
    except (TypeError, ValueError):
        return DEFAULT_DAILY_CAP


def _window_start():
    from django.utils import timezone

    return timezone.now() - timedelta(hours=24)


def sent_last_24h(user_id: Any) -> int:
    """Message slots this account's agents took in the last 24 hours.

    A slot is taken before the send and kept once it is queued or delivered
    (`reserve`), so this is the count the cap compares against.
    """
    from core.models import OutboundSlot

    return OutboundSlot.objects.filter(user_id=user_id, created_at__gte=_window_start()).count()


def _cap_refusal(cap: int) -> str:
    return (f'This account has sent {cap} messages in the last 24 hours, the '
            f'daily limit. The message was not sent; tell the user, and do not '
            f'retry on another channel.')


def check(user_id: Any, body: str) -> str | None:
    """Why this message may not be sent, or None. A read: it takes no slot.

    Callers that send a message use `reserve`, which checks and takes the slot
    in one step. This stays for the calendar floor, which reads the cap only.
    Sync: call via sync_to_async.
    """
    from core.email_verification import refusal as unverified_refusal
    from core.safety.content_policy import check_text

    # U5: an account whose address was never proven does not send to channels.
    refused = unverified_refusal(user_id, 'send messages')
    if refused is not None:
        return f'{refused} The message was not sent.'
    refused = check_text(body or '', where='outbound message')
    if refused is not None:
        return f'{refused.message} The message was not sent.'
    cap = _daily_cap()
    if cap and user_id and sent_last_24h(user_id) >= cap:
        return _cap_refusal(cap)
    return None


def reserve(user_id: Any, body: str, tool: str = '') -> tuple[int | None, str | None]:
    """Check the content floor and take one slot of the daily cap, atomically.

    Returns `(slot_id, None)` when the message may go, `(None, why)` when it
    may not. `slot_id` is None when the cap is off or there is no account, so
    there is nothing to give back. Sync: call via sync_to_async.

    The count and the insert run in one transaction after a row lock on the
    account (`select_for_update`), so reservations for one account are
    serialised: with one slot left, two runs at once get one slot and one
    refusal. SQLite ignores the lock, but its writers are serialised too, so
    the cap still holds there (a second writer fails rather than over-spends).
    """
    from django.contrib.auth import get_user_model
    from django.db import transaction

    from core.models import OutboundSlot
    from core.safety.content_policy import check_text

    from core.email_verification import refusal as unverified_refusal

    # U5: an account whose address was never proven does not send to channels.
    refused = unverified_refusal(user_id, 'send messages')
    if refused is not None:
        return None, f'{refused} The message was not sent.'
    refused = check_text(body or '', where='outbound message')
    if refused is not None:
        return None, f'{refused.message} The message was not sent.'
    cap = _daily_cap()
    if not cap or not user_id:
        return None, None
    with transaction.atomic():
        list(get_user_model().objects.select_for_update()
             .filter(pk=user_id).values_list('pk', flat=True))
        if sent_last_24h(user_id) >= cap:
            return None, _cap_refusal(cap)
        slot = OutboundSlot.objects.create(user_id=user_id, tool=(tool or '')[:32])
    return slot.pk, None


def release(slot_id: int | None) -> None:
    """Give a slot back: the send failed before it reached anyone. Sync."""
    from core.models import OutboundSlot

    if slot_id:
        OutboundSlot.objects.filter(pk=slot_id).delete()


def disclose(body: str, context: dict | None) -> str:
    """`body` with the AI disclosure line when policy asks for one.

    An eval always carries it, whatever `OUTBOUND_AI_DISCLOSURE` says, `never`
    included: nobody reviews what an eval sends, and the person who receives a
    test message is owed the same notice as one from a schedule.
    """
    if DISCLOSURE in (body or ''):
        return body
    caller = (context or {}).get('caller')
    mode = str(getattr(settings, 'OUTBOUND_AI_DISCLOSURE', 'unattended')).lower()
    if caller != 'eval':
        if mode == 'never':
            return body
        if mode != 'always':
            from agents.grants import UNATTENDED_CALLERS

            if caller not in UNATTENDED_CALLERS:
                return body
    return f'{(body or "").rstrip()}\n\n— {DISCLOSURE}'


def recipient_allowed(to: str, allowed) -> bool:
    """Exact match, or an `@domain` entry matching that email domain. An
    allowlist that needs globbing to be useful is one nobody can audit.
    The one rule for every recipient allowlist (an agent's `recipients`, and
    `EVAL_SEND_ALLOWLIST` below)."""
    if to in allowed:
        return True
    lower = to.lower()
    return any(
        entry.startswith('@') and lower.endswith(entry.lower())
        for entry in allowed
    )


def eval_allowlist() -> tuple[str, ...]:
    """`EVAL_SEND_ALLOWLIST`: who an eval may really send to. A list, or one
    comma-separated string (the env form). Empty (the default) means nobody."""
    raw = getattr(settings, 'EVAL_SEND_ALLOWLIST', ()) or ()
    if isinstance(raw, str):
        raw = raw.split(',')
    return tuple(entry for entry in (str(r).strip() for r in raw) if entry)


def eval_refusal(context: dict | None, recipients) -> str | None:
    """Why an eval may not send this, or None (also None for every other caller).

    An eval run that reaches a real send tool (outside an eval world, whose
    simulators answer instead) would message real people with nobody watching
    and no hold. So it may send only to recipients on `EVAL_SEND_ALLOWLIST`,
    every one of them, and an empty list refuses all. A send whose recipient is
    not known yet (an email reply with no `to`) is refused too.
    """
    if (context or {}).get('caller') != 'eval':
        return None
    wanted = [str(r).strip() for r in recipients or () if str(r).strip()]
    if not wanted:
        return ('An evaluation run must name every recipient of a message. '
                'The message was not sent.')
    allowed = eval_allowlist()
    blocked = [r for r in wanted if not recipient_allowed(r, allowed)]
    if blocked:
        return (f'Evaluation runs may only send to recipients on the eval '
                f'allowlist (EVAL_SEND_ALLOWLIST), and {", ".join(blocked)} is not '
                f'on it. The message was not sent; do not retry on another channel.')
    return None
