"""
Email verification for password accounts (U5, 2026-12-12).

Signup used to leave the address unproven, so anyone could register an inbox
they did not own and then use the platform as if they had. Now signup emails a
link; until the link is opened the account can sign in and chat, but four
things are refused with a plain "verify your email" message: sending outbound
messages, publishing anything above link visibility, sharing a knowledge base
with an organisation, and inviting members. `refusal` and `EmailUnverified`
are the two doors every such action calls.

Two fields carry "proven", and they do different jobs:

- `UserProfile.email_verified` (this module's gate) is what the four actions
  above check. Google sign-in, every OTP path and the link set it.
- `UserProfile.email_verified_at` is the S1 proof (`core/orgs.py` accepts
  invitations on it, and `core/views.py` decides whether Google sign-in may
  retire a password). The link sets it too, so a user who verified is not
  later stripped of their password by Google sign-in (the U5 complaint).

The link is a `django.core.signing` token, 48 hours, naming the user and the
address it was sent to; a token for an address the account no longer has is
refused. Opening the link does not change anything on a GET: the web page
POSTs the token, so a mail scanner that prefetches links cannot verify anyone.
"""
from __future__ import annotations

import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.mail import send_mail
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

logger = logging.getLogger(__name__)

SALT = 'core.email-verification'
#: How long a verification link works.
MAX_AGE_SECONDS = 48 * 3600
#: The web route the link opens (`better-n8n-frontend` `/verify-email`).
VERIFY_PATH = '/verify-email'
UNVERIFIED_CODE = 'email_unverified'


class InvalidVerificationToken(Exception):
    """The link is not genuine, names another account, or its address has changed."""


class ExpiredVerificationToken(InvalidVerificationToken):
    """The link is genuine but older than `MAX_AGE_SECONDS`."""


class EmailUnverified(PermissionDenied):
    """Raised by a view or service when the signed-in account has not verified."""

    default_code = UNVERIFIED_CODE

    def __init__(self, action: str):
        super().__init__(unverified_message(action))


def unverified_message(action: str) -> str:
    return (
        f'Verify your email address before you {action}. Open the link we sent '
        'to your inbox, or resend it from the banner at the top of the app.'
    )


def is_verified(user_id) -> bool:
    from core.models import UserProfile

    return UserProfile.objects.filter(user_id=user_id, email_verified=True).exists()


def refusal(user_id, action: str) -> str | None:
    """The refusal message for `action` by this account, or None when it may act.

    Sync: call it through `sync_to_async` from async code (the chat tools do).
    """
    if not user_id or is_verified(user_id):
        return None
    return unverified_message(action)


def make_token(user) -> str:
    return signing.dumps(
        {'uid': user.pk, 'email': (user.email or '').lower()},
        salt=SALT, compress=True,
    )


def read_token(token: str):
    """The account a genuine, unexpired link names, for the address it was sent to."""
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.SignatureExpired as exc:
        raise ExpiredVerificationToken('This link has expired. Ask for a new one.') from exc
    except (signing.BadSignature, TypeError, ValueError) as exc:
        raise InvalidVerificationToken('This link is not valid. Ask for a new one.') from exc
    user = get_user_model().objects.filter(pk=data.get('uid')).first()
    if user is None or (user.email or '').lower() != data.get('email'):
        raise InvalidVerificationToken('This link is for an address this account no longer uses.')
    return user


def send_verification(user) -> bool:
    """Email the link to the account's address. Never raises: a mail outage must
    not fail signup or a resend. Returns whether the message was handed over."""
    if not user.email:
        return False
    link = f'{settings.PUBLIC_SITE_URL}{VERIFY_PATH}?token={quote(make_token(user), safe="")}'
    message = (
        'Confirm your email address for AIAAS by opening this link:\n\n'
        f'{link}\n\n'
        'The link works for 48 hours. If you did not create an AIAAS account, '
        'do not open it, and you can ignore this email.'
    )
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', '') or getattr(settings, 'EMAIL_HOST_USER', '')
    try:
        send_mail(
            subject='Verify your AIAAS email address',
            message=message,
            from_email=from_email,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:  # noqa: BLE001 — logged; the banner's resend is the retry
        logger.error('Could not send the verification email for user %s', user.pk, exc_info=True)
        return False
    return True


def confirm(user) -> bool:
    """Mark the account verified. True when this call changed it.

    Writes both fields: `email_verified` for the gate, and `email_verified_at`
    because the link proves the inbox exactly as a password reset does.
    """
    from core.models import UserProfile

    profile, _ = UserProfile.objects.get_or_create(user=user)
    if profile.email_verified and profile.email_verified_at is not None:
        return False
    profile.email_verified = True
    if profile.email_verified_at is None:
        profile.email_verified_at = timezone.now()
    profile.save(update_fields=['email_verified', 'email_verified_at'])
    return True


#: Visibility levels that reach outside the platform. `platform` (listed to
#: signed-in users) is not gated: it is inside the account system already.
OUTSIDE_PLATFORM = ('link', 'public')
OUTSIDE_PLATFORM_ACTION = 'share a page or dashboard outside the platform'


def outside_refusal(user_id, visibility: str) -> str | None:
    """The refusal for publishing at `visibility`, or None (U5)."""
    if visibility not in OUTSIDE_PLATFORM:
        return None
    return refusal(user_id, OUTSIDE_PLATFORM_ACTION)


# ------------------------------------------------- "someone tried your address" (U4)

#: Notices to the owner of a taken address. Signup sends its notice in the
#: request, like the verification mail it stands in for, so the two answers take
#: the same time. An email change answers with an OTP mail that goes on a thread,
#: so its notice does too. Tests switch this off to see the send synchronously.
NOTICE_IN_BACKGROUND = True

_SIGNUP_NOTICE = (
    'Someone tried to create an AIAAS account with this email address.',
    'Nothing changed: your account and its password are as they were. If it was '
    'you, sign in instead. If it was not you, you can ignore this email.',
)
_EMAIL_CHANGE_NOTICE = (
    'Someone asked to use this email address for an AIAAS account.',
    'Nothing changed: your address is still yours. If it was not you, change your '
    'password on AIAAS as a precaution.',
)


def _send_notice(user, subject_and_body, background: bool) -> None:
    headline, detail = subject_and_body
    if not user.email:
        return
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', '') or getattr(settings, 'EMAIL_HOST_USER', '')
    body = f'{headline}\n\n{detail}'

    def run():
        try:
            send_mail(subject=f'AIAAS: {headline}', message=body, from_email=from_email,
                      recipient_list=[user.email], fail_silently=False)
        except Exception:  # noqa: BLE001 — a notice that fails must not reach the answer
            logger.error('Could not send an address notice to user %s', user.pk, exc_info=True)

    if background:
        import threading

        threading.Thread(target=run, daemon=True).start()
    else:
        run()


def notify_already_registered(holder) -> None:
    """Someone signed up with `holder`'s address (U4). The signup answer does not say so."""
    _send_notice(holder, _SIGNUP_NOTICE, background=False)


def notify_address_in_use(holder) -> None:
    """Someone asked to move an account onto `holder`'s address (U4)."""
    _send_notice(holder, _EMAIL_CHANGE_NOTICE, background=NOTICE_IN_BACKGROUND)
