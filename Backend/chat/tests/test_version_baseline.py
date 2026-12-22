"""Phase 0 baseline for CONVERSATION_VERSIONS_PLAN §2a, turned round.

Phase 2 turned P1/P2/P3/P7/P8: a rewind now cuts (marks inactive)
instead of deleting, so the old answer, its feedback, its signal, its
change set and a trailing upload all survive, and usage no longer
drops. P4 (notes) is turned in Phase 4. P5/P6/P9 are web-app
behaviours pinned on the frontend in Phase 3.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APITestCase

from chat.models import ChatAttachment, ChatMessage, ChatSession
from logs.models import ChangeSet, Feedback, RunSignal

User = get_user_model()


class RewindBaselineTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='owner', password='pw')
        self.client.force_authenticate(user=self.user)
        self.session = ChatSession.objects.create(user=self.user, title='T')

    def _rewind(self, message):
        url = reverse('delete_message', args=[str(self.session.id), message.id])
        return self.client.delete(f'{url}?rewind=true')

    def _msg(self, role, content, **kw):
        return ChatMessage.objects.create(
            session=self.session, role=role, content=content, **kw)

    def test_p1_a_rewind_keeps_the_old_answer_as_an_inactive_version(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'old answer')
        self.assertEqual(self._rewind(q).status_code, 204)
        self.assertTrue(ChatMessage.all_objects.filter(id=a.id).exists())
        self.assertFalse(ChatMessage.objects.filter(id=a.id).exists())

    def test_p2_the_change_set_keeps_its_message(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A')
        change_set = ChangeSet.objects.create(
            user=self.user, chat_message=q, owner_kind='chat')
        self._rewind(q)
        change_set.refresh_from_db()
        self.assertEqual(change_set.chat_message_id, q.id)

    def test_p3_usage_sums_do_not_drop_after_a_rewind(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A', cost_usd=Decimal('0.010000'))
        self._rewind(q)
        from logs.queries import _chat_spend
        self.assertEqual(_chat_spend(self.user, days=30)['cost_usd'], '0.010000')

    def test_p4_a_rewind_never_touches_the_notes(self):
        self.session.notes_state = {
            'summary': 'learned on the abandoned version', 'through': 999}
        self.session.save(update_fields=['notes_state'])
        q = self._msg('user', 'Q')
        self._rewind(q)
        self.session.refresh_from_db()
        self.assertEqual(self.session.notes_state['summary'],
                         'learned on the abandoned version')

    def test_p7_feedback_and_regenerate_signal_survive(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A')
        Feedback.objects.create(user=self.user, chat_message=a, rating=-1)
        RunSignal.objects.create(
            user=self.user, kind='regenerated', chat_message=a)
        self._rewind(q)
        self.assertTrue(Feedback.objects.filter(chat_message_id=a.id).exists())
        self.assertTrue(RunSignal.objects.filter(chat_message_id=a.id).exists())

    def test_p8_an_unsent_upload_marker_stays_active_through_a_rewind(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A')
        att = ChatAttachment.objects.create(
            session=self.session, filename='next.pdf', file_type='pdf')
        marker = self._msg(
            'system', 'File uploaded: next.pdf',
            metadata={'attachment_id': str(att.id)})
        self._rewind(q)
        self.assertTrue(ChatMessage.objects.filter(id=marker.id).exists())
        self.assertTrue(ChatAttachment.objects.filter(id=att.id).exists())
