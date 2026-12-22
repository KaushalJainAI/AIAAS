"""Forgot-password reset (`core/views.py::PasswordReset*View`).

E1 (2026-12-22): a reset did not clear the per-email sign-in lock. Ten wrong
passwords lock an email for 15 minutes, and someone who then reset their
password was still refused with the new, correct one.

E2 (2026-12-22): the three reset views looked up the email exactly, so an
account stored as `Asha@Example.com` got no code for `asha@example.com`, while
sign-in accepted it. Their lookup now matches sign-in (case-insensitive).
"""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from core.auth import login_lock
from core.models import PasswordOTP

LOGIN = '/api/auth/login/'
OLD_PASSWORD = 'Old-Pass-Word-11'
NEW_PASSWORD = 'New-Pass-Word-77'
EMAIL = 'owner@example.com'


class _ResetHelpers:
    """Drive the three reset endpoints the way the forgot-password page does."""

    def _reset(self, email, otp_code='123456', new_password=NEW_PASSWORD):
        """Request a code, set a known one, verify it, then confirm. Returns the
        confirm response."""
        with patch('core.views._send_password_otp_email'):
            self.client.post(reverse('password-reset-request'), {'email': email}, format='json')
        otp = PasswordOTP.objects.filter(
            user=self.user, purpose=PasswordOTP.PURPOSE_PASSWORD_RESET, is_used=False,
        ).latest('created_at')
        otp.set_otp(otp_code)
        otp.failed_attempts = 0
        otp.save()
        verify = self.client.post(
            reverse('password-reset-verify'),
            {'email': email, 'otp_code': otp_code}, format='json')
        self.assertEqual(verify.status_code, 200, verify.data)
        return self.client.post(
            reverse('password-reset-confirm'),
            {
                'email': email,
                'verification_token': verify.data['verification_token'],
                'new_password': new_password,
                'confirm_password': new_password,
            },
            format='json',
        )

    def _login(self, email, password):
        return self.client.post(LOGIN, {'email': email, 'password': password}, format='json')

    def _lock(self, email, password=OLD_PASSWORD):
        for _ in range(login_lock.MAX_FAILURES):
            self.assertEqual(self._login(email, 'wrong-guess').status_code, 401)
        self.assertTrue(login_lock.is_locked(email))


class PasswordResetClearsLoginLockTests(_ResetHelpers, TestCase):
    """E1."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user('owner', email=EMAIL, password=OLD_PASSWORD)
        self.other = User.objects.create_user('other', email='other@example.com',
                                              password=OLD_PASSWORD)

    def test_a_completed_reset_lets_the_new_password_in_at_once(self):
        self._lock(EMAIL)
        self.assertEqual(self._reset(EMAIL).status_code, 200)
        self.assertFalse(login_lock.is_locked(EMAIL))
        self.assertEqual(self._login(EMAIL, NEW_PASSWORD).status_code, 200)

    def test_a_reset_leaves_other_locked_emails_locked(self):
        self._lock(EMAIL)
        self._lock('other@example.com')
        self.assertEqual(self._reset(EMAIL).status_code, 200)
        self.assertTrue(login_lock.is_locked('other@example.com'))
        self.assertEqual(self._login('other@example.com', OLD_PASSWORD).status_code, 401)

    def test_a_failed_confirm_does_not_clear_the_lock(self):
        self._lock(EMAIL)
        with patch('core.views._send_password_otp_email'):
            self.client.post(reverse('password-reset-request'), {'email': EMAIL}, format='json')
        otp = PasswordOTP.objects.get(user=self.user, purpose=PasswordOTP.PURPOSE_PASSWORD_RESET)
        otp.set_otp('123456')
        otp.save()
        self.client.post(reverse('password-reset-verify'),
                         {'email': EMAIL, 'otp_code': '123456'}, format='json')
        bad = self.client.post(
            reverse('password-reset-confirm'),
            {'email': EMAIL, 'verification_token': 'not-the-token',
             'new_password': NEW_PASSWORD, 'confirm_password': NEW_PASSWORD},
            format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertTrue(login_lock.is_locked(EMAIL))
        self.assertEqual(self._login(EMAIL, NEW_PASSWORD).status_code, 401)


class PasswordResetEmailCaseTests(_ResetHelpers, TestCase):
    """E2: the reset views find an account whatever the capitals, as sign-in does."""

    # Django lowercases the domain when it stores an address, so only the
    # local part keeps its capitals.
    STORED = 'Asha@example.com'

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user('asha', email=self.STORED, password=OLD_PASSWORD)

    def test_sign_in_already_accepts_a_different_capitalisation(self):
        # The asymmetry E2 is about: sign-in finds this account, reset did not.
        self.assertEqual(self._login('asha@example.com', OLD_PASSWORD).status_code, 200)

    def test_a_reset_for_another_capitalisation_sends_a_code_to_the_account(self):
        with patch('core.views._send_password_otp_email') as send:
            response = self.client.post(reverse('password-reset-request'),
                                        {'email': 'asha@example.com'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(PasswordOTP.objects.filter(
            user=self.user, purpose=PasswordOTP.PURPOSE_PASSWORD_RESET).exists())
        self.assertEqual(send.call_count, 1)

    def test_the_whole_reset_works_for_another_capitalisation(self):
        response = self._reset('ASHA@EXAMPLE.COM')
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

    def test_legacy_duplicate_addresses_do_not_error_and_use_the_first_account(self):
        # Two accounts that differ only in case (possible before sign-up was
        # case-insensitive). Sign-in takes the first; reset must not 500.
        second = User.objects.create_user('asha2', email='asha@example.com', password=OLD_PASSWORD)
        with patch('core.views._send_password_otp_email'):
            response = self.client.post(reverse('password-reset-request'),
                                        {'email': 'asha@example.com'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(PasswordOTP.objects.filter(
            user=self.user, purpose=PasswordOTP.PURPOSE_PASSWORD_RESET).exists())
        self.assertFalse(PasswordOTP.objects.filter(
            user=second, purpose=PasswordOTP.PURPOSE_PASSWORD_RESET).exists())

    def test_unknown_email_gets_the_same_answer_as_a_known_one(self):
        with patch('core.views._send_password_otp_email') as send:
            known = self.client.post(reverse('password-reset-request'),
                                     {'email': self.STORED}, format='json')
            unknown = self.client.post(reverse('password-reset-request'),
                                       {'email': 'nobody@example.com'}, format='json')
        self.assertEqual(known.status_code, 200)
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.data, unknown.data)
        self.assertEqual(send.call_count, 1)  # only the known account was sent a code

    def test_verify_and_confirm_for_an_unknown_email_say_what_they_always_said(self):
        verify = self.client.post(reverse('password-reset-verify'),
                                  {'email': 'nobody@example.com', 'otp_code': '123456'},
                                  format='json')
        confirm = self.client.post(
            reverse('password-reset-confirm'),
            {'email': 'nobody@example.com', 'verification_token': 'x',
             'new_password': NEW_PASSWORD, 'confirm_password': NEW_PASSWORD},
            format='json')
        for response in (verify, confirm):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data, {'detail': 'Invalid OTP or email.'})
