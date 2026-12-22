"""Phase 3, engine level: where a branch hangs, what a refusal changes.

These call `chat.turn.versions` directly, so each assertion is about the
tree itself: which rows are active and which parent each one holds.
"""
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase

from chat.models import ChatMessage, ChatSession
from chat.turn import versions

User = get_user_model()


def _upload_marker(session, parent_id=None):
    return ChatMessage.objects.create(
        session=session, role='system', content='',
        parent_id=parent_id,
        metadata={'attachment_id': str(uuid4()), 'filename': 'notes.txt'})


class BranchEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='engine', email='engine@example.com', password='pw')
        self.session = ChatSession.objects.create(user=self.user, title='T')

    def _row(self, role, content, parent_id=None):
        return ChatMessage.objects.create(
            session=self.session, role=role, content=content, parent_id=parent_id)

    def _active(self, *rows):
        return [ChatMessage.all_objects.get(id=r.id).active for r in rows]

    def _pv(self):
        self.session.refresh_from_db()
        return self.session.path_version

    def test_retry_of_a_question_that_had_an_upload_keeps_the_upload(self):
        # A1 -> U -> Q2 -> A2: the file was attached before the question.
        q1 = self._row('user', 'Q1')
        a1 = self._row('assistant', 'A1', parent_id=q1.id)
        u = _upload_marker(self.session, parent_id=a1.id)
        q2 = self._row('user', 'Q2', parent_id=u.id)
        a2 = self._row('assistant', 'A2', parent_id=q2.id)

        new_id, _ = versions.insert_branch(
            self.session, q2.id, path_version=self._pv(),
            content='Q2 again', metadata={})
        self.assertEqual(ChatMessage.all_objects.get(id=new_id).parent_id, u.id)

        versions.switch(self.session, a2.id)
        self.assertEqual(self._active(u), [True])
        versions.switch(self.session, new_id)
        self.assertEqual(self._active(u), [True])
        self.assertEqual(self._active(q2, a2), [False, False])

    def test_trailing_uploads_chain_from_the_real_end_before_the_fork(self):
        # A1 -> Q2 -> A2 -> U1 -> U2: two files sent for the next question.
        q1 = self._row('user', 'Q1')
        a1 = self._row('assistant', 'A1', parent_id=q1.id)
        q2 = self._row('user', 'Q2', parent_id=a1.id)
        a2 = self._row('assistant', 'A2', parent_id=q2.id)
        u1 = _upload_marker(self.session, parent_id=a2.id)
        u2 = _upload_marker(self.session, parent_id=u1.id)

        new_id, _ = versions.insert_branch(
            self.session, q2.id, path_version=self._pv(),
            content='Q2 again', metadata={})
        self.assertEqual(ChatMessage.all_objects.get(id=u1.id).parent_id, a1.id)
        self.assertEqual(ChatMessage.all_objects.get(id=u2.id).parent_id, u1.id)
        self.assertEqual(ChatMessage.all_objects.get(id=new_id).parent_id, u2.id)

        versions.switch(self.session, new_id)
        self.assertEqual(self._active(u1, u2), [True, True])
        self.assertEqual(self._active(q2, a2), [False, False])

    def test_a_fork_that_is_not_on_the_current_path_is_refused(self):
        q1 = self._row('user', 'Q1')
        a1 = self._row('assistant', 'A1', parent_id=q1.id)
        q2 = self._row('user', 'Q2', parent_id=a1.id)
        versions.insert_branch(
            self.session, q2.id, path_version=self._pv(),
            content='Q2 again', metadata={})
        before = list(ChatMessage.all_objects.filter(session=self.session)
                      .order_by('id').values_list('id', 'active', 'parent_id'))
        pv = self._pv()

        # q2 is now inactive: forking from it must not cut the live path.
        with self.assertRaisesMessage(
                versions.NotOnPath, 'not in the current version'):
            versions.insert_branch(self.session, q2.id, path_version=pv,
                                   content='nope', metadata={})
        self.assertEqual(self._pv(), pv)
        after = list(ChatMessage.all_objects.filter(session=self.session)
                     .order_by('id').values_list('id', 'active', 'parent_id'))
        self.assertEqual(after, before)

    def test_a_pinned_record_is_refused_as_a_fork(self):
        q1 = self._row('user', 'Q1')
        record = ChatMessage.objects.create(
            session=self.session, role='assistant', content='late result',
            metadata={'delegated_run': {'execution_id': 'x'}})
        pv = self._pv()
        with self.assertRaises(versions.NotOnPath):
            versions.insert_branch(self.session, record.id, path_version=pv,
                                   content='nope', metadata={})
        self.assertEqual(self._pv(), pv)
        self.assertEqual(self._active(q1), [True])

    def test_a_new_message_moves_the_path_version(self):
        # D9: a second tab's branch must not cut a message it has not seen.
        pv = self._pv()
        self.assertEqual(versions.note_appended(self.session), pv + 1)
        self.assertEqual(self._pv(), pv + 1)
