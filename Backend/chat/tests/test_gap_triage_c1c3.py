"""C1 + C3 (gap register).

C1: with memory off, an approval/answer must resume the paused turn's own
checkpoint thread, not the throwaway id the new request mints.
C3: the paused call's detail is persisted on the saved message so a reload
rebuilds the approval/question card.
"""
from types import SimpleNamespace

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.test import TestCase

from chat.models import ChatSession
from chat.turn import pipeline
from chat.turn.agent import TurnResult


class PausedThreadC1Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('c1', 'c1@example.com', 'pw')
        self.session = ChatSession.objects.create(
            user=self.user, memory_enabled=False)

    def _persist_paused(self, thread_id):
        result = TurnResult(
            answer='', awaiting_approval=True,
            metadata={'pending_pause': {
                'kind': 'approval', 'call_id': 'call-9',
                'tool': 'gmail_send_message',
                'args': {'to': 'a@example.com'}, 'detail': {'title': 'Send'}}})
        turn = SimpleNamespace(provider='openrouter', model='stub/model',
                               user_id=self.user.id, change_owner=None)
        return async_to_sync(pipeline._persist_answer)(
            session=self.session, user=self.user, turn=turn, result=result,
            question='go', intent='chat', thread_id=thread_id)

    def test_c1_the_paused_thread_is_stamped_and_resolved(self):
        msg = self._persist_paused('sess:nomem:xyz-1')
        self.assertEqual(msg.metadata['paused_thread_id'], 'sess:nomem:xyz-1')
        resolved = async_to_sync(pipeline.paused_thread_id)(self.session)
        self.assertEqual(resolved, 'sess:nomem:xyz-1')

    def test_c3_the_pending_pause_is_persisted_on_the_message(self):
        msg = self._persist_paused('sess:nomem:xyz-2')
        self.assertEqual(msg.metadata['pending_pause']['kind'], 'approval')
        self.assertEqual(msg.metadata['pending_pause']['call_id'], 'call-9')
        self.assertTrue(msg.metadata['awaiting_approval'])

    def test_c1_memory_on_resolves_to_the_session_thread(self):
        self.session.memory_enabled = True
        self.session.save(update_fields=['memory_enabled'])
        resolved = async_to_sync(pipeline.paused_thread_id)(self.session)
        self.assertEqual(resolved, str(self.session.id))


class RealPauseRecordsC3Tests(TestCase):
    """A real paused turn (scripted model at the wire) carries
    `pending_pause` in its result metadata — the pipeline cannot persist
    what `run_turn` does not return."""

    def test_c3_a_real_pause_carries_its_detail_in_result_metadata(self):
        from chat.tests.test_approval_details_frame import (
            ApprovalFrameDetailsTests)

        harness = ApprovalFrameDetailsTests(methodName='test_a_send_frame_says_what_it_does_and_what_its_button_says')
        harness.setUp()
        result, _frames = harness._pause_on(
            'gmail_send_message',
            {'to': 'new.person@example.com', 'subject': 'Hi', 'body': 'x'},
            thread='c3-real')
        self.assertTrue(result.awaiting_approval)
        # The node's in-memory notes die with the interrupt; the pipeline
        # rebuilds the pause from the checkpoint snapshot at persist time.
        pause = async_to_sync(pipeline._derive_pending_pause)(
            'c3-real', SimpleNamespace(user_id=harness.user.id)) or {}
        self.assertEqual(pause.get('kind'), 'approval')
        self.assertEqual(pause.get('tool'), 'gmail_send_message')
        self.assertTrue(pause.get('call_id'))
        self.assertIn('detail', pause)
