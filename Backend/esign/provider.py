"""
The e-sign provider behind `ESIGN_ENGINE`.

`none` (default) — no sending; `request_signature` is not offered. With an
engine (decision D6: Documenso for v1), `send` delivers the document and
returns the provider's request id. Completion arrives on the webhook.
"""
from __future__ import annotations

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class EsignError(RuntimeError):
    """Written for the model: what failed and what to do instead."""


def engine() -> str:
    return (getattr(settings, 'ESIGN_ENGINE', 'none') or 'none').strip().lower()


def esign_available() -> bool:
    return engine() not in ('', 'none')


def callback_url_for(secret: str) -> str:
    """Where the provider reports completion (T2): the webhook hook for
    this one request, under the deployment's public base URL. Empty when
    no base is configured — a provider cannot call an address it was
    never given, and `ESIGN_CALLBACK_BASE_URL` unset means the platform
    cannot receive callbacks at all (completion then stays manual)."""
    base = (getattr(settings, 'ESIGN_CALLBACK_BASE_URL', '') or '').strip()
    if not base or not secret:
        return ''
    return f"{base.rstrip('/')}/api/esign/hooks/{secret}/"


async def send(*, filename: str, data: bytes, signers: list[dict],
               message: str = '', callback_url: str = '',
               webhook_secret: str = '') -> str:
    """Send `data` for signature. Returns the provider request id.

    `callback_url`/`webhook_secret` are sent when the caller has them
    (T2): without a callback the provider has nowhere to report, and
    requests could never complete — the returned id alone is not a
    completion channel. Tests patch this function.
    """
    if not esign_available():
        raise EsignError('No e-signature provider is configured on this platform.')
    from workflow_backend.httpclient import shared_client

    endpoint = getattr(settings, 'ESIGN_REMOTE_URL', '')
    token = getattr(settings, 'ESIGN_API_TOKEN', '')
    if not endpoint:
        raise EsignError('The e-signature provider has no endpoint configured.')
    form = {'signers': json.dumps(signers), 'message': message}
    if callback_url:
        form['callback_url'] = callback_url
    if webhook_secret:
        form['webhook_secret'] = webhook_secret
    try:
        resp = await shared_client().post(
            endpoint.rstrip('/'),
            headers={'Authorization': f'Bearer {token}'} if token else None,
            files={'document': (filename, data)},
            data=form,
            timeout=60,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning('[Esign] remote call failed: %s', exc)
        raise EsignError('The e-signature service could not be reached.') from exc
    if resp.status_code >= 400:
        raise EsignError(
            f'The e-signature service refused the request ({resp.status_code}).')
    try:
        payload = resp.json()
    except ValueError as exc:
        raise EsignError('The e-signature service returned something unreadable.') from exc
    request_id = str(payload.get('request_id') or payload.get('id') or '').strip()
    if not request_id:
        raise EsignError('The e-signature service returned no request id.')
    return request_id


def expire_stale(now=None, *, days: int | None = None) -> int:
    """Mark long-unanswered sent requests `expired` (T2).

    Nothing used to set the `expired` status: a request nobody signs sat
    in `sent` for ever, indistinguishable from one still circulating.
    Returns how many rows expired. Sync; callers wrap as needed.
    """
    from datetime import timedelta

    from django.utils import timezone

    from .models import SignatureRequest

    now = now or timezone.now()
    if days is None:
        days = int(getattr(settings, 'ESIGN_EXPIRY_DAYS', 30))
    cutoff = now - timedelta(days=days)
    return SignatureRequest.objects.filter(
        status='sent', created_at__lt=cutoff,
    ).update(status='expired', updated_at=now)
