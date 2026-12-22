"""
Account export and deletion (U2): the DPDP/GDPR door for one's own data.

Export is a JSON document of everything the account owns that a person
would want back — profile, chats and their messages, agents, files
(metadata; the bytes stay fetchable while the account lives), generations,
notifications and credential *metadata*. Credential secret material
(`encrypted_data`, token columns) is never exported: an export that could
impersonate every connected service is a breach with a download button.

Deletion requires the account password (accounts signed in only via a
social provider, with no usable password, confirm with `{"confirm":
"DELETE"}`). Outstanding refresh tokens are blacklisted first; the user
row's deletion then cascades to everything they own. Organisations they
created survive (`Organization.created_by` is SET_NULL): an ownerless org
is an admin problem, not a reason to refuse erasure. Stored file bytes
(documents, chat attachments) are removed best-effort before the rows go.

Also here (2026-12-12): sign-out (U3) — `LogoutView` blacklists the presented
refresh token, `LogoutAllView` ends every session — and the email verification
door (U5) — `EmailVerifyView` (GET checks a link, POST verifies it) and
`EmailVerifyResendView`. The rules live in `core/auth/revocation.py` and
`core/email_verification.py`.
"""
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


def _iso(value):
    return value.isoformat() if value else None


def build_account_export(user) -> dict:
    """Everything the account owns, as one JSON-safe dict.

    Cross-app models are imported here, at call time: `core` is a
    foundation app and must not import product apps at module scope.
    """
    from agents.models import SubAgent
    from chat.models import ChatMessage, ChatSession, ToolPermission
    from credentials.models import Credential
    from imagine.models import Generation
    from inference.models import Document
    from notifications.models import Notification

    profile = {
        'username': user.username,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'date_joined': _iso(user.date_joined),
        'last_login': _iso(user.last_login),
    }
    db_profile = getattr(user, 'profile', None)
    if db_profile is not None:
        profile['tier'] = db_profile.tier

    chats = []
    for session in ChatSession.objects.filter(user=user).order_by('created_at'):
        messages = [
            {'role': m.role, 'content': m.content,
             'created_at': _iso(m.created_at), 'active': m.active}
            for m in ChatMessage.all_objects.filter(session=session)
            .order_by('created_at')
        ]
        chats.append({'title': session.title, 'messages': messages})

    return {
        'exported_for': profile,
        'chats': chats,
        'agents': [
            {'name': a.name, 'prompt': a.prompt,
             'llm_provider': a.llm_provider, 'llm_model': a.llm_model,
             'tool_grants': a.tool_grants or {},
             'status': a.status, 'created_at': _iso(a.created_at)}
            for a in SubAgent.objects.filter(user=user).order_by('created_at')
        ],
        'documents': [
            {'name': d.name, 'file_type': d.file_type, 'status': d.status,
             'file_size': d.file_size, 'created_at': _iso(d.created_at)}
            for d in Document.objects.filter(user=user).order_by('created_at')
        ],
        'generations': [
            {'type': g.type, 'prompt': g.prompt, 'model': g.model,
             'status': g.status, 'created_at': _iso(g.created_at)}
            for g in Generation.objects.filter(user=user).order_by('created_at')
        ],
        'notifications': [
            {'type': n.type, 'title': n.title, 'message': n.message,
             'created_at': _iso(n.created_at)}
            for n in Notification.objects.filter(user=user).order_by('created_at')
        ],
        'credentials': [
            # Metadata only — never the secret columns (see module docstring).
            {'name': c.name, 'type': c.credential_type.slug,
             'is_active': c.is_active, 'created_at': _iso(c.created_at)}
            for c in Credential.objects.filter(user=user)
            .select_related('credential_type').order_by('created_at')
        ],
        'tool_permissions': [
            {'tool': p.tool_name, 'session_key': p.session_key}
            for p in ToolPermission.objects.filter(user=user)
        ],
    }


def _purge_stored_files(user) -> None:
    """Best-effort removal of the account's file bytes before its rows go."""
    from chat.models import ChatAttachment
    from inference.models import Document

    for doc in Document.objects.filter(user=user):
        try:
            if doc.file:
                doc.file.delete(save=False)
        except Exception:  # noqa: BLE001 — rows still go; bytes are best-effort
            logger.warning('Could not remove stored file for document %s',
                           doc.pk, exc_info=True)
    for att in ChatAttachment.objects.filter(session__user=user):
        try:
            if att.file:
                att.file.delete(save=False)
        except Exception:  # noqa: BLE001
            logger.warning('Could not remove chat attachment %s',
                           att.pk, exc_info=True)


def delete_account(user) -> None:
    """Blacklist refresh tokens, purge file bytes, delete the user (cascade)."""
    from core.auth.revocation import blacklist_outstanding

    blacklist_outstanding(user)
    _purge_stored_files(user)
    user.delete()


class AccountExportView(APIView):
    """GET: the whole account as one JSON download (U2)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        import json

        body = json.dumps(build_account_export(request.user), default=str)
        response = HttpResponse(body, content_type='application/json')
        response['Content-Disposition'] = 'attachment; filename="account-export.json"'
        return response


class AccountDeleteView(APIView):
    """DELETE: erase the account, after password confirmation (U2)."""

    permission_classes = [IsAuthenticated]

    def delete(self, request):
        user = request.user
        if user.has_usable_password():
            password = str(request.data.get('password') or '')
            if not password or not user.check_password(password):
                return Response(
                    {'detail': 'Enter your current password to delete your account.'},
                    status=status.HTTP_400_BAD_REQUEST)
        elif str(request.data.get('confirm') or '') != 'DELETE':
            return Response(
                {'detail': 'Send {"confirm": "DELETE"} to delete your account.'},
                status=status.HTTP_400_BAD_REQUEST)

        delete_account(user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ----------------------------------------------------------------- sign-out (U3)


class LogoutView(APIView):
    """POST {refresh}: end this session on the server (U3).

    Anonymous on purpose: the client calls it when its access token has already
    expired. The presented refresh token is blacklisted; a token that is bad or
    already gone is not an error, so sign-out always succeeds on the client.
    API keys are not touched (a decision of 2026-12-12: keys outlive sign-out
    and password reset, and are revoked one by one).
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        from core.auth.revocation import blacklist_refresh

        refresh = str(request.data.get('refresh') or '')
        if refresh:
            blacklist_refresh(refresh)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutAllView(APIView):
    """POST: sign out everywhere (U3). Every session this account has ends.

    `revoke` refuses every access token issued before now (the same cutoff a
    password change sets), and every outstanding refresh token is blacklisted,
    so no session can mint a new access token either.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        from core.auth.revocation import blacklist_outstanding, revoke

        revoke(request.user)
        blacklist_outstanding(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------- email verification (U5)


class EmailVerifyResendThrottle(UserRateThrottle):
    """Resends per account per hour: a resend is an email, so it is rationed."""

    scope = 'email_verify_resend'


class EmailVerifyView(APIView):
    """The link's door. GET checks a token without changing anything; POST verifies.

    Anonymous, because the token is the credential: the link may be opened on a
    phone with no session. The GET exists so a page can say "expired" before
    the person presses anything; only the POST writes.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        from core.email_verification import (
            InvalidVerificationToken, is_verified, read_token)

        try:
            user = read_token(str(request.query_params.get('token') or ''))
        except InvalidVerificationToken as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'valid': True, 'already_verified': is_verified(user.pk)})

    def post(self, request):
        from core.email_verification import InvalidVerificationToken, confirm, read_token

        try:
            user = read_token(str(request.data.get('token') or ''))
        except InvalidVerificationToken as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        changed = confirm(user)
        return Response({'verified': True, 'changed': changed})


class EmailVerifyResendView(APIView):
    """POST: send the verification link again to the signed-in account's address."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [EmailVerifyResendThrottle]

    def post(self, request):
        from core.email_verification import is_verified, send_verification

        if is_verified(request.user.pk):
            return Response({'verified': True, 'sent': False})
        if not send_verification(request.user):
            return Response(
                {'detail': 'The verification email could not be sent. Try again in a few minutes.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'verified': False, 'sent': True})
