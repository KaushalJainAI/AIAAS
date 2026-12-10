"""Smoke: open every main page's API as each demo role; fail on any 5xx.

The web pages are thin shells over these list endpoints, so walking them as
each seeded role is the cheap backend-level proof that a fresh `dev up`
world actually renders. Auth is `force_authenticate` — no logins, no model
calls, no network. 4xx is recorded but not a failure (an empty org or a
feature this install has off may legitimately 403/404); 5xx always fails.
"""
from __future__ import annotations

from rest_framework.test import APIClient

#: (label, path) — the main surfaces, in page order.
ENDPOINTS = (
    ('health', '/api/health/'),
    ('agents', '/api/orchestrator/agents/'),
    ('templates', '/api/orchestrator/templates/'),
    ('schedules', '/api/orchestrator/triggers/'),
    ('approvals', '/api/orchestrator/hitl/pending/'),
    ('runs', '/api/logs/executions/'),
    ('folders', '/api/inference/folders/'),
    ('documents', '/api/inference/documents/'),
    ('knowledge bases', '/api/inference/knowledge-bases/'),
    ('storage', '/api/inference/storage/'),
    ('models', '/api/llm/models/'),
    ('solutions', '/api/solutions/'),
    ('notification preferences', '/api/notifications/preferences/'),
    ('capabilities', '/api/orchestrator/capabilities/'),
)


def demo_users():
    """The seeded accounts, by the emails `seed_world` creates."""
    from django.contrib.auth import get_user_model

    from core.seedworld import DEMO_USERS

    emails = [e for e, *_rest in DEMO_USERS]
    User = get_user_model()
    return list(User.objects.filter(email__in=emails).order_by('email'))


def run_smoke(users=None) -> list[dict]:
    """Walk ENDPOINTS per user. Raises ValueError with no users to walk as."""
    if users is None:
        users = demo_users()
    users = list(users)
    if not users:
        raise ValueError(
            'smoke needs at least one user (run `manage.py seed_world` first)'
        )
    client = APIClient()
    results: list[dict] = []
    for user in users:
        client.force_authenticate(user=user)
        for label, path in ENDPOINTS:
            try:
                response = client.get(path)
                status = response.status_code
            except Exception as exc:  # noqa: BLE001 - a raised view is a 5xx-equivalent
                status = 500
                results.append({'user': user.email, 'label': label, 'path': path,
                                'status': status, 'error': repr(exc)})
                continue
            results.append({'user': user.email, 'label': label, 'path': path,
                            'status': status})
    client.force_authenticate(user=None)
    return results


def smoke_failures(results) -> list[dict]:
    return [r for r in results if r['status'] >= 500]
