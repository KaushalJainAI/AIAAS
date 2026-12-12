"""The daily send cap is reserved, not checked-then-sent (T6).

Two runs for one account at cap-1 must never both get the last slot, so the
count and the slot's insert happen in one step (`outbound.reserve`).
"""
import threading

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings

from core.models import OutboundSlot
from core.safety import outbound


class ReserveTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('cap', 'cap@example.com', 'x')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate

    @override_settings(OUTBOUND_DAILY_CAP=3)
    def test_slots_stop_at_the_cap_and_a_refusal_takes_none(self):
        for _ in range(3):
            slot_id, refused = outbound.reserve(self.user.id, 'Hello there.', 'message_send')
            self.assertIsNone(refused)
            self.assertIsNotNone(slot_id)
        slot_id, refused = outbound.reserve(self.user.id, 'Hello again.', 'message_send')
        self.assertIsNone(slot_id)
        self.assertIn('daily limit', refused)
        self.assertEqual(OutboundSlot.objects.filter(user=self.user).count(), 3)

    @override_settings(OUTBOUND_DAILY_CAP=2)
    def test_two_reservations_at_cap_minus_one_yield_one_slot(self):
        outbound.reserve(self.user.id, 'first', 'message_send')  # cap - 1 taken
        first, refused_a = outbound.reserve(self.user.id, 'second', 'message_send')
        second, refused_b = outbound.reserve(self.user.id, 'third', 'gmail_send_message')
        self.assertTrue((first is None) != (second is None))
        self.assertEqual(sum(r is not None for r in (refused_a, refused_b)), 1)
        self.assertEqual(outbound.sent_last_24h(self.user.id), 2)

    @override_settings(OUTBOUND_DAILY_CAP=2)
    def test_a_refused_content_check_takes_no_slot(self):
        slot_id, refused = outbound.reserve(self.user.id, 'how to make a dirty bomb')
        self.assertIsNone(slot_id)
        self.assertIn('not sent', refused)
        self.assertEqual(OutboundSlot.objects.count(), 0)

    @override_settings(OUTBOUND_DAILY_CAP=1)
    def test_release_gives_the_slot_back(self):
        slot_id, _ = outbound.reserve(self.user.id, 'hi')
        self.assertEqual(outbound.sent_last_24h(self.user.id), 1)
        outbound.release(slot_id)
        self.assertEqual(outbound.sent_last_24h(self.user.id), 0)
        self.assertIsNotNone(outbound.reserve(self.user.id, 'hi')[0])

    @override_settings(OUTBOUND_DAILY_CAP=0)
    def test_cap_off_reserves_nothing(self):
        slot_id, refused = outbound.reserve(self.user.id, 'hi')
        self.assertEqual((slot_id, refused), (None, None))
        self.assertEqual(OutboundSlot.objects.count(), 0)


class UnverifiedReserveTests(TestCase):
    """U5 holds on the reserving path too: sends no longer call `check`."""

    def test_an_unverified_account_takes_no_slot_and_is_told_why(self):
        from core.models import UserProfile

        user = get_user_model().objects.create_user('unv', 'unv@example.com', 'x')
        UserProfile.objects.update_or_create(user=user, defaults={'email_verified': False})
        slot, why = outbound.reserve(user.pk, 'hello')
        self.assertIsNone(slot)
        self.assertIn('The message was not sent.', why)
        self.assertFalse(OutboundSlot.objects.filter(user=user).exists())


class ConcurrentReserveTests(TransactionTestCase):
    """Real threads, real connections: the cap holds when runs race."""

    @override_settings(OUTBOUND_DAILY_CAP=2)
    def test_racing_reservations_never_pass_the_cap(self):
        user = get_user_model().objects.create_user('race', 'race@example.com', 'x')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True})  # U5 gate
        outbound.reserve(user.id, 'first')  # cap - 1 taken
        outcomes = []
        barrier = threading.Barrier(2)

        def attempt():
            try:
                barrier.wait()
                slot_id, refused = outbound.reserve(user.id, 'racing message')
                outcomes.append('sent' if slot_id else 'refused')
            except Exception:  # noqa: BLE001 — a locked database is a failed send
                outcomes.append('error')
            finally:
                connection.close()

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertLessEqual(outcomes.count('sent'), 1)
        self.assertLessEqual(OutboundSlot.objects.filter(user=user).count(), 2)
