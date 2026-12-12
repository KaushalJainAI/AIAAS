"""
U4: the account system does not reveal which addresses have accounts.

- Signup answers a taken address exactly as it answers a free one, and tells
  the owner of the taken address instead (`core/views.py::UserRegistrationView`).
- Email change answers a taken address exactly as a free one, and tells its
  owner (`EmailChangeRequestView`).
- Sign-in counts failures per email as well as per IP, and a locked email gets
  the same answer a wrong password gets (`core/auth/login_lock.py`).
"""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from core.auth import login_lock
from core.models import PasswordOTP, UserProfile

REGISTER = '/api/auth/register/'
LOGIN = '/api/auth/login/'
EMAIL_CHANGE = '/api/auth/email/change/request/'
GENERIC = {'message': 'Check your email to continue.'}
PASSWORD = 'Correct-Horse-9'


def _register(client, email, password=PASSWORD):
    # The client sends username = email, as the web app does.
    return client.post(REGISTER, {
        'username': email, 'email': email,
        'password': password, 'password2': password,
    }, format='json')


class SignupPrivacyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        # Username equal to the email, as the web app registers, so the clash is real.
        User.objects.create_user('taken@example.com', email='taken@example.com', password=PASSWORD)

    def test_a_taken_and_a_free_address_get_the_same_answer(self):
        taken = _register(self.client, 'taken@example.com')
        free = _register(self.client, 'free@example.com')
        self.assertEqual(taken.status_code, 201, taken.data)
        self.assertEqual(free.status_code, 201, free.data)
        self.assertEqual(taken.data, GENERIC)
        self.assertEqual(free.data, GENERIC)
        for r in (taken, free):
            self.assertNotIn('access', r.data)
            self.assertNotIn('refresh', r.data)

    def test_a_taken_address_creates_no_account(self):
        before = User.objects.count()
        _register(self.client, 'taken@example.com')
        self.assertEqual(User.objects.count(), before)

    def test_the_owner_of_a_taken_address_is_told(self):
        _register(self.client, 'taken@example.com')
        notices = [m for m in mail.outbox if m.to == ['taken@example.com']]
        self.assertEqual(len(notices), 1)
        self.assertIn('tried to create an AIAAS account', notices[0].body)
        # The notice carries no link: nothing to click on someone else's behalf.
        self.assertNotIn('/verify-email', notices[0].body)

    def test_a_free_address_gets_the_verification_link_instead(self):
        _register(self.client, 'free@example.com')
        mine = [m for m in mail.outbox if m.to == ['free@example.com']]
        self.assertEqual(len(mine), 1)
        self.assertIn('/verify-email?token=', mine[0].body)

    def test_a_weak_password_gets_the_same_answer_for_either_kind_of_address(self):
        taken = _register(self.client, 'taken@example.com', password='short')
        free = _register(self.client, 'free@example.com', password='short')
        self.assertEqual(taken.status_code, 400)
        self.assertEqual(free.status_code, 400)
        self.assertEqual(set(taken.data), set(free.data))
        self.assertNotIn('email', taken.data)

    def test_the_username_clash_that_the_email_causes_is_not_shown(self):
        # Username is the email in this client, so a taken email also clashes on
        # the username. That clash must not be the thing that answers.
        r = _register(self.client, 'taken@example.com')
        self.assertEqual(r.status_code, 201)
        self.assertNotIn('username', r.data)


class EmailChangePrivacyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('me', email='me@example.com', password=PASSWORD)
        UserProfile.objects.get_or_create(user=self.user)
        User.objects.create_user('holder', email='holder@example.com', password=PASSWORD)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _request(self, email):
        return self.client.post(EMAIL_CHANGE, {'new_email': email, 'password': PASSWORD}, format='json')

    def test_a_taken_address_gets_the_same_answer_as_a_free_one(self):
        with patch('core.email_verification.NOTICE_IN_BACKGROUND', False):
            taken = self._request('holder@example.com')
        free = self._request('free@example.com')
        self.assertEqual(taken.status_code, 200, taken.data)
        self.assertEqual(free.status_code, 200, free.data)
        self.assertEqual(taken.data, {'detail': 'A code was sent to holder@example.com.'})
        self.assertEqual(free.data, {'detail': 'A code was sent to free@example.com.'})

    def test_a_taken_address_issues_no_code_and_tells_its_owner(self):
        with patch('core.email_verification.NOTICE_IN_BACKGROUND', False):
            self._request('holder@example.com')
        self.assertFalse(PasswordOTP.objects.filter(
            user=self.user, purpose=PasswordOTP.PURPOSE_EMAIL_CHANGE).exists())
        notices = [m for m in mail.outbox if m.to == ['holder@example.com']]
        self.assertEqual(len(notices), 1)
        self.assertIn('asked to use this email address', notices[0].body)

    def test_a_free_address_does_issue_a_code(self):
        self._request('free@example.com')
        self.assertTrue(PasswordOTP.objects.filter(
            user=self.user, purpose=PasswordOTP.PURPOSE_EMAIL_CHANGE,
            target_email='free@example.com').exists())


class LoginLockTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user('owner', email='owner@example.com', password=PASSWORD)
        User.objects.create_user('other', email='other@example.com', password=PASSWORD)

    def _login(self, email, password):
        return self.client.post(LOGIN, {'email': email, 'password': password}, format='json')

    def _fail_n(self, email, n):
        for _ in range(n):
            r = self._login(email, 'wrong-guess')
            self.assertEqual(r.status_code, 401)
        return r

    def test_after_ten_failures_the_right_password_is_refused_with_the_same_answer(self):
        wrong = self._fail_n('owner@example.com', login_lock.MAX_FAILURES)
        locked = self._login('owner@example.com', PASSWORD)
        self.assertEqual(locked.status_code, 401)
        self.assertEqual(locked.data, wrong.data)
        self.assertEqual(locked.data['detail'], 'Invalid email or password. Please try again.')

    def test_a_missing_account_is_counted_and_answers_the_same_when_locked(self):
        wrong = self._fail_n('ghost@example.com', login_lock.MAX_FAILURES)
        locked = self._login('ghost@example.com', 'anything')
        self.assertEqual(locked.status_code, 401)
        self.assertEqual(locked.data, wrong.data)

    def test_the_lock_is_per_email_not_per_address_of_the_caller(self):
        self._fail_n('owner@example.com', login_lock.MAX_FAILURES)
        self.assertEqual(self._login('owner@example.com', PASSWORD).status_code, 401)
        self.assertEqual(self._login('other@example.com', PASSWORD).status_code, 200)

    def test_a_correct_sign_in_starts_the_count_again(self):
        self._fail_n('owner@example.com', login_lock.MAX_FAILURES - 1)
        self.assertEqual(self._login('owner@example.com', PASSWORD).status_code, 200)
        self._fail_n('owner@example.com', login_lock.MAX_FAILURES - 1)
        self.assertEqual(self._login('owner@example.com', PASSWORD).status_code, 200)

    def test_the_lock_lifts_when_its_window_ends(self):
        self._fail_n('owner@example.com', login_lock.MAX_FAILURES)
        cache.delete(login_lock._key('owner@example.com'))  # the window's end
        self.assertEqual(self._login('owner@example.com', PASSWORD).status_code, 200)

    def test_a_cache_outage_fails_open(self):
        with patch('core.auth.login_lock.cache.get', side_effect=RuntimeError('cache down')):
            self.assertFalse(login_lock.is_locked('owner@example.com'))
        self.assertEqual(self._login('owner@example.com', PASSWORD).status_code, 200)

    def test_the_limit_is_ten_in_fifteen_minutes(self):
        self.assertEqual(login_lock.MAX_FAILURES, 10)
        self.assertEqual(login_lock.WINDOW_SECONDS, 15 * 60)
