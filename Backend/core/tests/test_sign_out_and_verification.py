"""
U3 sign-out (web and mobile call `/api/auth/logout/`; "sign out everywhere" is
`/api/auth/logout-all/`) and U5 email verification for password accounts.

Pinned decisions (owner, 2026-12-12): API keys survive sign-out and password
reset, so the logout tests assert that they are untouched. Password reset and
credential reveal are not changed here.
"""
import importlib
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from django.apps import apps as django_apps
from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail, signing
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from core import email_verification as ev
from core.account_views import EmailVerifyResendThrottle
from core.auth import revocation
from core.models import APIKey, UserProfile
from inference.pages import PublishError, publish

LOGOUT = '/api/auth/logout/'
LOGOUT_ALL = '/api/auth/logout-all/'
VERIFY = '/api/auth/email/verify/'
RESEND = '/api/auth/email/verify/resend/'
REFRESH = '/api/auth/token/refresh/'
PROFILE = '/api/auth/profile/'
REGISTER = '/api/auth/register/'
PAGES = '/api/inference/pages/'
DASHBOARDS = '/api/inference/dashboards/'


def _aged_pair(user, seconds_ago=30):
    """A token pair issued `seconds_ago`, so a revocation made now is newer."""
    refresh = RefreshToken.for_user(user)
    at = timezone.now() - timedelta(seconds=seconds_ago)
    refresh.set_iat(at_time=at)
    access = refresh.access_token
    access.set_iat(at_time=at)
    return str(access), str(refresh)


class _Base(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            'owner', email='owner@example.com', password='Correct-Horse-9')
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})


# ----------------------------------------------------------------- U3 sign-out


class LogoutTests(_Base):
    def test_logout_blacklists_the_presented_refresh_token(self):
        _, refresh = _aged_pair(self.user)
        r = self.client.post(LOGOUT, {'refresh': refresh}, format='json')
        self.assertEqual(r.status_code, 204)
        # The web and mobile clients clear local tokens after this; the server
        # side is what this test pins: the refresh token can no longer mint.
        self.assertEqual(self.client.post(REFRESH, {'refresh': refresh}, format='json').status_code, 401)

    def test_logout_works_with_an_expired_access_token_on_the_header(self):
        _, refresh = _aged_pair(self.user)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-token')
        r = self.client.post(LOGOUT, {'refresh': refresh}, format='json')
        self.assertEqual(r.status_code, 204)

    def test_a_garbage_or_missing_token_still_signs_out(self):
        self.assertEqual(self.client.post(LOGOUT, {'refresh': 'junk'}, format='json').status_code, 204)
        self.assertEqual(self.client.post(LOGOUT, {}, format='json').status_code, 204)

    def test_logout_does_not_touch_other_sessions(self):
        _, mine = _aged_pair(self.user)
        _, other = _aged_pair(self.user)
        self.client.post(LOGOUT, {'refresh': mine}, format='json')
        self.assertEqual(self.client.post(REFRESH, {'refresh': other}, format='json').status_code, 200)


class LogoutAllTests(_Base):
    def test_sign_out_everywhere_ends_every_session(self):
        access, refresh_a = _aged_pair(self.user)
        _, refresh_b = _aged_pair(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(self.client.post(LOGOUT_ALL).status_code, 204)

        # The access token is refused (the revocation cutoff) ...
        self.assertEqual(self.client.get(PROFILE).status_code, 401)
        # ... and neither outstanding refresh token mints a new one.
        anon = APIClient()
        self.assertEqual(anon.post(REFRESH, {'refresh': refresh_a}, format='json').status_code, 401)
        self.assertEqual(anon.post(REFRESH, {'refresh': refresh_b}, format='json').status_code, 401)

    def test_sign_out_everywhere_needs_an_account(self):
        self.assertEqual(self.client.post(LOGOUT_ALL).status_code, 401)

    def test_api_keys_survive_sign_out_everywhere(self):
        # Owner decision 2026-12-12: API keys are not revoked by sign-out.
        APIKey.objects.create(user=self.user, name='ci', key='k' * 64, key_prefix='kkkkkkkk')
        access, _ = _aged_pair(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.client.post(LOGOUT_ALL)
        self.assertTrue(APIKey.objects.filter(user=self.user, is_active=True).exists())

    def test_blacklist_outstanding_counts_only_new_rows(self):
        _aged_pair(self.user)
        _aged_pair(self.user)
        self.assertEqual(revocation.blacklist_outstanding(self.user), 2)
        self.assertEqual(revocation.blacklist_outstanding(self.user), 0)


# ------------------------------------------------------- U5 email verification


class SignupSendsTheLinkTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_signup_emails_a_verification_link_and_leaves_the_account_unverified(self):
        r = self.client.post(REGISTER, {
            'username': 'newbie', 'email': 'newbie@example.com',
            'password': 'Correct-Horse-9', 'password2': 'Correct-Horse-9',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['newbie@example.com'])
        self.assertIn(f'{settings.PUBLIC_SITE_URL}/verify-email?token=', message.body)
        self.assertFalse(UserProfile.objects.get(user__email='newbie@example.com').email_verified)

    def test_an_unverified_account_can_still_sign_in(self):
        User.objects.create_user('quiet', email='quiet@example.com', password='Correct-Horse-9')
        r = APIClient().post('/api/auth/login/', {'email': 'quiet@example.com', 'password': 'Correct-Horse-9'},
                             format='json')
        self.assertEqual(r.status_code, 200)


class VerifyLinkTests(_Base):
    def setUp(self):
        super().setUp()
        UserProfile.objects.filter(user=self.user).update(email_verified=False, email_verified_at=None)

    def _token(self):
        return ev.make_token(self.user)

    def test_get_checks_the_link_without_changing_anything(self):
        r = self.client.get(VERIFY, {'token': self._token()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {'valid': True, 'already_verified': False})
        self.assertFalse(UserProfile.objects.get(user=self.user).email_verified)

    def test_post_verifies_and_marks_the_inbox_proven(self):
        r = self.client.post(VERIFY, {'token': self._token()}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {'verified': True, 'changed': True})
        profile = UserProfile.objects.get(user=self.user)
        self.assertTrue(profile.email_verified)
        # The S1 proof too, so a later Google sign-in does not retire the password.
        self.assertIsNotNone(profile.email_verified_at)
        self.user.refresh_from_db()
        self.assertTrue(self.user.has_usable_password())

    def test_a_second_post_is_harmless(self):
        self.client.post(VERIFY, {'token': self._token()}, format='json')
        r = self.client.post(VERIFY, {'token': self._token()}, format='json')
        self.assertEqual(r.data, {'verified': True, 'changed': False})

    def test_a_tampered_token_is_refused(self):
        r = self.client.post(VERIFY, {'token': self._token() + 'x'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(UserProfile.objects.get(user=self.user).email_verified)

    def test_an_expired_token_is_refused(self):
        token = self._token()
        with patch('core.email_verification.MAX_AGE_SECONDS', -1):
            r = self.client.post(VERIFY, {'token': token}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('expired', r.data['detail'])

    def test_a_token_for_an_address_the_account_no_longer_has_is_refused(self):
        token = self._token()
        self.user.email = 'someone-else@example.com'
        self.user.save(update_fields=['email'])
        r = self.client.post(VERIFY, {'token': token}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_a_token_naming_no_account_is_refused(self):
        token = signing.dumps({'uid': 999999, 'email': 'x@example.com'}, salt=ev.SALT)
        self.assertEqual(self.client.post(VERIFY, {'token': token}, format='json').status_code, 400)

    def test_the_link_lifetime_is_48_hours(self):
        self.assertEqual(ev.MAX_AGE_SECONDS, 48 * 3600)


class ResendTests(_Base):
    def setUp(self):
        super().setUp()
        UserProfile.objects.filter(user=self.user).update(email_verified=False)
        access, _ = _aged_pair(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

    def test_resend_sends_the_link_again(self):
        r = self.client.post(RESEND)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {'verified': False, 'sent': True})
        self.assertEqual(len(mail.outbox), 1)

    def test_resend_for_a_verified_account_sends_nothing(self):
        UserProfile.objects.filter(user=self.user).update(email_verified=True)
        r = self.client.post(RESEND)
        self.assertEqual(r.data, {'verified': True, 'sent': False})
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_needs_an_account(self):
        self.assertEqual(APIClient().post(RESEND).status_code, 401)

    def test_resend_is_rate_limited(self):
        # The test settings lift every rate; the shipped rate is in base.py.
        from workflow_backend.settings import base

        self.assertEqual(base.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['email_verify_resend'], '5/hour')
        self.assertEqual(EmailVerifyResendThrottle.scope, 'email_verify_resend')

    def test_a_mail_outage_is_a_503_not_a_crash(self):
        with patch('core.email_verification.send_mail', side_effect=OSError('smtp down')):
            r = self.client.post(RESEND)
        self.assertEqual(r.status_code, 503)


class GoogleVerifiesTests(TestCase):
    @patch('credentials.oauth.GoogleOAuthProvider.exchange_code',
           new_callable=AsyncMock, return_value={'access_token': 'g'})
    def test_google_sign_in_verifies_the_account(self, _x):
        with patch('credentials.oauth.GoogleOAuthProvider.get_user_info',
                   new_callable=AsyncMock,
                   return_value={'email': 'gfan@example.com', 'email_verified': True}):
            r = APIClient().post('/api/auth/google/', {'code': 'c'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        profile = UserProfile.objects.get(user__email='gfan@example.com')
        self.assertTrue(profile.email_verified)


class GatedActionsTests(_Base):
    """The four refused actions, each at its door: publishing, dashboards,
    org sharing (KB) and invites, and outbound sends (the shared floor)."""

    def setUp(self):
        super().setUp()
        UserProfile.objects.filter(user=self.user).update(email_verified=False)
        access, _ = _aged_pair(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

    def test_a_platform_page_is_still_allowed(self):
        page = publish(self.user, title='Notes', kind='report', body='hi', visibility='platform')
        self.assertEqual(page.visibility, 'platform')

    def test_a_link_or_public_page_is_refused_with_the_message(self):
        for visibility in ('link', 'public'):
            with self.assertRaises(PublishError) as ctx:
                publish(self.user, title='Notes', kind='report', body='hi', visibility=visibility)
            self.assertIn('Verify your email address', str(ctx.exception))

    def test_rest_publish_above_platform_is_refused_then_allowed_after_verifying(self):
        r = self.client.post(PAGES, {'title': 'T', 'kind': 'report', 'body': 'x', 'visibility': 'link'},
                             format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('Verify your email address', r.data['error'])

        UserProfile.objects.filter(user=self.user).update(email_verified=True)
        r = self.client.post(PAGES, {'title': 'T', 'kind': 'report', 'body': 'x', 'visibility': 'link'},
                             format='json')
        self.assertEqual(r.status_code, 201, r.data)

    def test_a_public_dashboard_is_refused_and_a_platform_one_is_not(self):
        spec = {'title': 'D', 'tiles': [{'kind': 'text', 'title': 'T', 'text': 'hi'}]}
        r = self.client.post(DASHBOARDS, {**spec, 'visibility': 'public'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data['code'], 'email_unverified')
        self.assertIn('Verify your email address', r.data['error'])

        r = self.client.post(DASHBOARDS, {**spec, 'visibility': 'platform'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)

    def test_an_org_invite_is_refused_until_verified(self):
        from core import orgs

        org = orgs.create(self.user, 'Team')
        with self.assertRaises(orgs.OrgError) as ctx:
            orgs.invite(self.user, org.id, 'friend@example.com')
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('Verify your email address', str(ctx.exception))

        UserProfile.objects.filter(user=self.user).update(email_verified=True)
        self.assertIn('invited', orgs.invite(self.user, org.id, 'friend@example.com'))

    def test_outbound_sends_are_refused_at_the_shared_floor(self):
        from core.safety import outbound

        refused = outbound.check(self.user.pk, 'hello')
        self.assertIsNotNone(refused)
        self.assertIn('Verify your email address', refused)
        self.assertIn('not sent', refused)

        UserProfile.objects.filter(user=self.user).update(email_verified=True)
        self.assertIsNone(outbound.check(self.user.pk, 'hello'))

    def test_the_resend_banner_message_names_the_action(self):
        msg = ev.unverified_message('send messages')
        self.assertTrue(msg.startswith('Verify your email address before you send messages.'))


class MigrationBackfillTests(TestCase):
    """Migration 0020 marks every existing account verified, without touching S1."""

    def test_existing_accounts_are_marked_verified_and_profileless_ones_get_a_profile(self):
        migration = importlib.import_module('core.migrations.0020_userprofile_email_verified')
        has_profile = User.objects.create_user('old', email='old@example.com', password='x' * 12)
        UserProfile.objects.update_or_create(user=has_profile, defaults={'email_verified': False})
        profileless = User.objects.create_user('bare', email='bare@example.com', password='x' * 12)
        UserProfile.objects.filter(user=profileless).delete()

        migration._verify_existing_accounts(django_apps, None)

        self.assertTrue(UserProfile.objects.get(user=has_profile).email_verified)
        bare = UserProfile.objects.get(user=profileless)
        self.assertTrue(bare.email_verified)
        # The S1 proof is not backfilled: the Google-link takeover guard still holds.
        self.assertIsNone(bare.email_verified_at)
        self.assertIsNone(UserProfile.objects.get(user=has_profile).email_verified_at)
