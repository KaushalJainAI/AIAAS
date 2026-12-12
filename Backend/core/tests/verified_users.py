"""
Test helper: a user whose address is already proven (U5).

Most tests are about a feature, not about the verification gate. A new account
is unverified by design, so tests of sends, publishing, sharing and invites use
`verified_user(...)` instead of `create_user(...)`. The gate itself is tested in
`core/tests/test_sign_out_and_verification.py`.
"""
from django.contrib.auth import get_user_model

from core.models import UserProfile


def verified_user(*args, **kwargs):
    user = get_user_model().objects.create_user(*args, **kwargs)
    UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True})
    return user
