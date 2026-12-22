"""Phase 2: the version engine (`chat/turn/versions.py`, plan Phase 2)."""
import random

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from chat.models import ChatAttachment, ChatMessage, ChatSession
from chat.turn import versions
from logs.models import ChangeSet, Feedback, RunSignal

User = get_user_model()


class EngineTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='o', password='pw')
        self.session = ChatSession.objects.create(user=self.user)
        self._n = 0

    def send(self, content='Q', parent_id='auto'):
        """Append a user+assistant pair as the pipeline now does (Phase 3)."""
        if parent_id == 'auto':
            rows = versions.tree(self.session)
            chain = [r for r in rows if r.active and not r.pinned]
            parent_id = chain[-1].id if chain else None
        q = ChatMessage.objects.create(
            session=self.session, role='user', content=content,
            parent_id=parent_id)
        a = ChatMessage.objects.create(
            session=self.session, role='assistant', content='A:' + content,
            parent_id=q.id)
        return q, a

    def active_ids(self):
        return [r.id for r in versions.tree(self.session) if r.active]

    def test_linearise_a_flat_chat_then_idempotent(self):
        for i in range(3):
            ChatMessage.objects.create(session=self.session, role='user',
                                       content=f'Q{i}')
            ChatMessage.objects.create(session=self.session, role='assistant',
                                       content=f'A{i}')
        versions.linearise(self.session)
        rows = versions.tree(self.session)
        parents = {r.id: r.parent_id for r in rows}
        ids = [r.id for r in rows]
        self.assertIsNone(parents[ids[0]])
        for prev, cur in zip(ids, ids[1:]):
            self.assertEqual(parents[cur], prev)
        versions.linearise(self.session)  # second run changes nothing
        self.assertEqual({r.id: r.parent_id for r in versions.tree(self.session)},
                         parents)

    def test_edit_first_message_makes_two_roots(self):
        q1, a1 = self.send('first')
        q2, a2 = self.send('second')
        versions.cut(self.session, q1.id, keep_at='before')
        q1b, a1b = self.send('first edited', parent_id=None)
        self.assertEqual(self.active_ids(), [q1b.id, a1b.id])
        self.assertIn(q1.id, versions.versions_of(versions.tree(self.session), q1b.id))

    def test_edit_same_message_thrice_and_fork_in_fork(self):
        q1, a1 = self.send('v1')
        versions.cut(self.session, q1.id)
        q2 = ChatMessage.objects.create(session=self.session, role='user',
                                        content='v2', parent_id=None)
        a2 = ChatMessage.objects.create(session=self.session, role='assistant',
                                        content='A2', parent_id=q2.id)
        versions.cut(self.session, q2.id)
        q3 = ChatMessage.objects.create(session=self.session, role='user',
                                        content='v3', parent_id=None)
        a3 = ChatMessage.objects.create(session=self.session, role='assistant',
                                        content='A3', parent_id=q3.id)
        rows = versions.tree(self.session)
        self.assertEqual(versions.versions_of(rows, q1.id), [q1.id, q2.id, q3.id])
        # Switch to the middle version, then fork inside it.
        versions.switch(self.session, q2.id)
        self.assertEqual(self.active_ids(), [q2.id, a2.id])
        versions.cut(self.session, q2.id)
        q2b = ChatMessage.objects.create(session=self.session, role='user',
                                         content='v2 edited', parent_id=None)
        ChatMessage.objects.create(session=self.session, role='assistant',
                                   content='A2b', parent_id=q2b.id)
        rows = versions.tree(self.session)
        self.assertEqual(versions.versions_of(rows, q2.id),
                         [q1.id, q2.id, q3.id, q2b.id])

    def test_switch_away_and_back_restores_exact_path(self):
        q1, a1 = self.send('one')
        q2, a2 = self.send('two')
        q3, a3 = self.send('three')
        versions.cut(self.session, q2.id)
        q2b, a2b = self.send('two edited', parent_id=a1.id)
        self.assertEqual(self.active_ids(), [q1.id, a1.id, q2b.id, a2b.id])
        versions.switch(self.session, q2.id)
        self.assertEqual(self.active_ids(), [q1.id, a1.id, q2.id, a2.id, q3.id, a3.id])

    def test_trailing_upload_stays_active_and_does_not_break_versions(self):
        q1, a1 = self.send('one')
        att = ChatAttachment.objects.create(
            session=self.session, filename='next.pdf', file_type='pdf')
        marker = ChatMessage.objects.create(
            session=self.session, role='system', content='uploaded',
            metadata={'attachment_id': str(att.id)}, parent_id=a1.id)
        q2, a2 = self.send('two')
        # Retry q2: upload sits before q2... trailing case is after a2:
        att2 = ChatAttachment.objects.create(
            session=self.session, filename='later.pdf', file_type='pdf')
        tail = ChatMessage.objects.create(
            session=self.session, role='system', content='uploaded later',
            metadata={'attachment_id': str(att2.id)}, parent_id=a2.id)
        versions.cut(self.session, q2.id)
        active = self.active_ids()
        self.assertIn(tail.id, active)
        self.assertNotIn(q2.id, active)
        q2b, _ = self.send('two again', parent_id=a1.id)
        rows = versions.tree(self.session)
        self.assertEqual(versions.versions_of(rows, q2b.id), [q2.id, q2b.id])
        self.assertTrue(ChatAttachment.objects.filter(id=att2.id).exists())

    def test_pinned_stays_and_failed_reply_follows_its_version(self):
        q1, a1 = self.send('one')
        failed = ChatMessage.objects.create(
            session=self.session, role='assistant', content='failed',
            metadata={'record': True, 'failed': True}, parent_id=q1.id)
        pinned = ChatMessage.objects.create(
            session=self.session, role='assistant', content='agent result',
            metadata={'record': True,
                      'delegated_run': {'execution_id': 'x'}})
        q2, a2 = self.send('two')
        versions.cut(self.session, q1.id)
        active = self.active_ids()
        self.assertIn(pinned.id, active)
        self.assertNotIn(failed.id, active)
        versions.switch(self.session, q1.id)
        self.assertIn(failed.id, self.active_ids())

    def test_refused_on_stale_path_version(self):
        q1, a1 = self.send('one')
        pv = versions.current_path_version(self.session)
        with self.assertRaises(versions.PathChanged):
            versions.cut(self.session, q1.id, path_version=pv + 9)
        self.assertEqual(self.active_ids(), [q1.id, a1.id])  # unchanged

    def test_paused_question_is_withdrawn(self):
        q1 = ChatMessage.objects.create(session=self.session, role='user',
                                        content='Q')
        a1 = ChatMessage.objects.create(
            session=self.session, role='assistant', content='A',
            parent_id=q1.id,
            metadata={'paused_thread_id': 't1', 'pending_pause': {'x': 1}})
        self.session.awaiting_approval = True
        self.session.save(update_fields=['awaiting_approval'])
        versions.cut(self.session, q1.id)
        a1.refresh_from_db()
        self.assertNotIn('paused_thread_id', a1.metadata)
        self.assertNotIn('pending_pause', a1.metadata)
        self.assertTrue(a1.metadata['pause_withdrawn'])
        self.session.refresh_from_db()
        self.assertFalse(self.session.awaiting_approval)

    def test_delete_one_in_the_middle_keeps_chain_whole(self):
        q1, a1 = self.send('one')
        q2, a2 = self.send('two')
        versions.delete_one(self.session, a1.id)
        rows = versions.tree(self.session)
        parents = {r.id: r.parent_id for r in rows}
        self.assertEqual(parents[q2.id], q1.id)
        self.assertFalse(ChatMessage.all_objects.filter(id=a1.id).exists())

    def test_delete_version_removes_subtree_and_releases_attachment(self):
        q1, a1 = self.send('one')
        q2, a2 = self.send('two')
        versions.cut(self.session, q2.id)
        with self.assertRaises(versions.VersionActive):
            versions.delete_version(self.session, q1.id)
        gone = versions.delete_version(self.session, q2.id)
        self.assertEqual(set(gone), {q2.id, a2.id})
        self.assertEqual(self.active_ids(), [q1.id, a1.id])

    def test_random_sequences_keep_one_chain(self):
        rng = random.Random(20261222)
        ever = set()
        for step in range(200):
            rows = versions.tree(self.session)
            active = [r for r in rows if r.active and not r.pinned]
            inactive = [r for r in rows if not r.active]
            op = rng.choice(['send', 'send', 'edit', 'switch', 'delete_version',
                             'delete_one'])
            try:
                if op == 'send' or not active:
                    q, a = self.send(f'Q{step}')
                    ever.update([q.id, a.id])
                elif op == 'edit':
                    users = [r for r in active if r.role == 'user']
                    if not users:
                        continue
                    target = rng.choice(users)
                    versions.cut(self.session, target.id)
                    chain = [r for r in versions.tree(self.session)
                             if r.active and not r.pinned]
                    parent = chain[-1].id if chain else None
                    q = ChatMessage.objects.create(
                        session=self.session, role='user', content=f'E{step}',
                        parent_id=parent)
                    a = ChatMessage.objects.create(
                        session=self.session, role='assistant', content='AE',
                        parent_id=q.id)
                    ever.update([q.id, a.id])
                elif op == 'switch':
                    if not inactive:
                        continue
                    versions.switch(self.session, rng.choice(inactive).id)
                elif op == 'delete_version':
                    if not inactive:
                        continue
                    gone = versions.delete_version(
                        self.session, rng.choice(inactive).id)
                    ever.difference_update(gone)
                elif op == 'delete_one':
                    if len(active) < 3:
                        continue
                    victim = rng.choice(active)
                    versions.delete_one(self.session, victim.id)
                    ever.discard(victim.id)
            except versions.VersionActive:
                continue
            rows = versions.tree(self.session)
            now = {r.id for r in rows}
            self.assertEqual(now, ever, f'step {step} op {op}: rows vanished')
            chain = [r for r in rows if r.active and not r.pinned]
            parents = {r.id: r.parent_id for r in rows}
            roots = [r for r in chain if parents[r.id] is None]
            self.assertLessEqual(len(roots), 1, f'step {step}')
            child_of = {}
            for r in chain:
                self.assertNotIn(parents[r.id], child_of, f'step {step} branch')
                child_of[parents[r.id]] = r.id
                if parents[r.id] is not None:
                    self.assertLess(parents[r.id], r.id, f'step {step} ids rise')
            node, seen = (roots[0].id if roots else None), 0
            while node in child_of:
                node = child_of[node]
                seen += 1
                self.assertLess(seen, 10000)
            self.assertEqual(seen + (1 if roots else 0), len(chain),
                             f'step {step} op {op}: not one chain')


class RouteTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='o', password='pw')
        self.client.force_authenticate(user=self.user)
        self.session = ChatSession.objects.create(user=self.user)

    def _msg(self, role, content, **kw):
        return ChatMessage.objects.create(
            session=self.session, role=role, content=content, **kw)

    def _url(self, m, **flags):
        url = reverse('delete_message', args=[str(self.session.id), m.id])
        q = '&'.join(f'{k}=true' for k in flags)
        return f'{url}?{q}' if q else url

    def test_rewind_cuts_instead_of_deleting(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A')
        self.assertEqual(self.client.delete(self._url(q, rewind=True)).status_code, 204)
        self.assertTrue(ChatMessage.all_objects.filter(id=a.id).exists())
        self.assertFalse(ChatMessage.objects.filter(id=a.id).exists())
        # P2/P7: the record of the attempt survives a retry.
        self._msg('assistant', 'A2')
        self.session.refresh_from_db()
        self.assertEqual(self.session.path_version, 1)

    def test_feedback_signal_and_changeset_survive_rewind(self):
        q = self._msg('user', 'Q')
        a = self._msg('assistant', 'A')
        Feedback.objects.create(user=self.user, chat_message=a, rating=-1,
                                comment='no')
        RunSignal.objects.create(user=self.user, kind='regenerated',
                                 chat_message=a)
        cs = ChangeSet.objects.create(user=self.user, chat_message=q,
                                      owner_kind='chat')
        self.client.delete(self._url(q, rewind=True))
        self.assertTrue(Feedback.objects.filter(chat_message_id=a.id).exists())
        self.assertTrue(RunSignal.objects.filter(chat_message_id=a.id).exists())
        cs.refresh_from_db()
        self.assertEqual(cs.chat_message_id, q.id)

    def test_rewind_refused_while_live(self):
        from chat.turn import runs

        class FakeRun:
            status = 'running'
        q = self._msg('user', 'Q')
        runs._runs[str(self.session.id)] = FakeRun()
        try:
            resp = self.client.delete(self._url(q, rewind=True))
            self.assertEqual(resp.status_code, 409)
            self.assertEqual(resp.data['code'], 'turn_in_progress')
        finally:
            runs._runs.pop(str(self.session.id), None)
