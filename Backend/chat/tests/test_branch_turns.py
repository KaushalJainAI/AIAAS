"""Phase 3: edit/retry make versions through the real pipeline.

The scripted model sees the wire (H-174), so the poison check asserts
on the actual requests: a unique word planted on an abandoned version
must appear in no request sent after the branch.
"""
import json
from unittest.mock import patch
from uuid import uuid4

from asgiref.sync import async_to_sync, sync_to_async
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from chat.models import ChatMessage, ChatSession
from chat.turn import versions
from chat.turn.events import Event
from chat.turn.pipeline import TurnError, TurnRequest, run_chat_turn
from llm.access import LLMUnavailable
from llm.testing import ScriptedModel, always, text
from logs.models import RunSignal

User = get_user_model()
POISON = "XYZZY-ABANDONED-9942"


class _Sink:
    async def __call__(self, event, payload) -> None:
        return None


class BranchTurnTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='branch', email='b@example.com', password='pw')
        self.session = ChatSession.objects.create(user=self.user, title='T')
        self.scripted = ScriptedModel([always(self._respond)])
        self._responded = 0
        p = patch("chat.turn.agent.suggest_follow_ups", self._none)
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    async def _none(*_a, **_k):
        return []

    def _respond(self, request):
        self._responded += 1
        if self._responded == 1:
            return text(f"old answer {POISON}")
        return text("Answer.")

    def _turn(self, payload):
        with self.scripted.installed():
            return async_to_sync(run_chat_turn)(
                session=self.session, user=self.user,
                request=TurnRequest.parse(payload), sink=_Sink())

    def _active(self):
        return list(ChatMessage.objects.filter(session=self.session)
                    .order_by('id'))

    def test_retry_keeps_old_version_and_old_text_never_reaches_model(self):
        # The poison word is planted on the first *answer*; the retry
        # re-sends the (clean) question, so any later sighting of the
        # word can only be the abandoned answer leaking back.
        self._turn({"content": "first question"})
        self._turn({"content": "second question"})
        first_user = ChatMessage.objects.filter(
            session=self.session, role='user').order_by('id').first()
        before = len(self.scripted.requests)
        pv = self.session.path_version
        self._turn({
            "content": "first question",
            "branch": {"message_id": first_user.id, "kind": "retry",
                       "path_version": pv},
            "regenerate_of": ChatMessage.objects.filter(
                session=self.session, role='assistant').order_by('id').first().id,
        })
        # The old pair is kept, inactive; the retry is a new user row.
        self.assertTrue(ChatMessage.all_objects.filter(
            id=first_user.id, active=False).exists())
        users = [m for m in ChatMessage.all_objects.filter(
            session=self.session, role='user').order_by('id')]
        self.assertEqual(len(users), 3)
        self.assertEqual(users[-1].content, "first question")
        # No request after the branch contains the abandoned text: the
        # retry's own request replays only the new path (its history is
        # before the fork), and the next turn must be clean too.
        self._turn({"content": "third question"})
        for req in self.scripted.requests[before:]:
            self.assertNotIn(POISON, json.dumps(req.messages))

    def test_refused_branch_leaves_old_path_untouched(self):
        self._turn({"content": "keep me"})
        active_before = [m.id for m in self._active()]
        user = self._active()[0]
        with self.assertRaises(TurnError):
            self._turn({
                "content": "edited",
                "branch": {"message_id": user.id, "kind": "edit",
                           "path_version": 99},
            })
        self.assertEqual([m.id for m in self._active()], active_before)

    def test_approval_with_branch_is_refused_at_parse(self):
        with self.assertRaises(TurnError):
            TurnRequest.parse({
                "content": "x", "approve_tool_call": "call_1",
                "branch": {"message_id": 1, "kind": "edit", "path_version": 0},
            })

    def test_retry_copies_command_and_records_regenerate(self):
        q = ChatMessage.objects.create(
            session=self.session, role='user', content='do it',
            metadata={'command': {'name': 'research', 'args': {}}})
        a = ChatMessage.objects.create(
            session=self.session, role='assistant', content='done',
            parent_id=q.id)
        self._turn({
            "content": "do it",
            "branch": {"message_id": a.id, "kind": "retry", "path_version": 0},
            "regenerate_of": a.id,
        })
        new_user = ChatMessage.objects.filter(
            session=self.session, role='user').order_by('-id').first()
        self.assertEqual(new_user.metadata.get('command'),
                         {'name': 'research', 'args': {}})
        self.assertTrue(RunSignal.objects.filter(
            kind='regenerated', chat_message_id=a.id).exists())

    def _snapshot(self):
        self.session.refresh_from_db()
        rows = list(ChatMessage.all_objects.filter(session=self.session)
                    .order_by('id').values_list('id', 'active', 'parent_id', 'content'))
        return (rows, self.session.path_version, self.session.llm_provider,
                self.session.llm_model, self.session.llm_effort)

    def test_a_marker_made_mid_turn_stays_with_its_answer(self):
        # An upload marker saved while the turn runs sits between the
        # question and the answer. After a retry and a switch back to the
        # answer, all three must be on the path.
        session = self.session

        class MarkerSink(_Sink):
            # The planning status comes after the question is saved and
            # before the answer; the marker is saved from here, where the
            # ORM may run (the scripted responder is synchronous).
            def __init__(self):
                self.made = []

            async def __call__(self, event, payload) -> None:
                if (event == Event.STATUS and payload.get('phase') == 'planning'
                        and not self.made):
                    self.made.append(await sync_to_async(ChatMessage.objects.create)(
                        session=session, role='system', content='',
                        metadata={'attachment_id': str(uuid4()), 'filename': 'mid.txt'}))

        sink = MarkerSink()
        with self.scripted.installed():
            async_to_sync(run_chat_turn)(
                session=self.session, user=self.user,
                request=TurnRequest.parse({"content": "question"}), sink=sink)
        self.assertEqual(len(sink.made), 1)
        question = ChatMessage.objects.get(session=self.session, role='user')
        answer = ChatMessage.objects.get(session=self.session, role='assistant')
        self._turn({
            "content": "question again",
            "branch": {"message_id": question.id, "kind": "retry",
                       "path_version": self.session.path_version},
        })
        versions.switch(self.session, answer.id)
        self.assertEqual(
            ChatMessage.objects.filter(
                id__in=[question.id, sink.made[0].id, answer.id]).count(), 3)

    def test_a_branch_from_an_inactive_question_says_it_is_not_current(self):
        self._turn({"content": "first"})
        first = ChatMessage.objects.get(session=self.session, role='user')
        self._turn({"content": "second"})
        self._turn({
            "content": "first again",
            "branch": {"message_id": first.id, "kind": "retry",
                       "path_version": self.session.path_version},
        })
        before = self._snapshot()
        with self.assertRaisesMessage(TurnError, 'not in the current version'):
            self._turn({
                "content": "nope",
                "branch": {"message_id": first.id, "kind": "edit",
                           "path_version": self.session.path_version},
            })
        self.assertEqual(self._snapshot(), before)

    def test_a_stale_branch_that_loses_the_race_changes_nothing(self):
        # A send with a stale path_version is refused in the transaction,
        # after preflight; a model choice sent with it must not be saved.
        self._turn({"content": "keep me"})
        question = ChatMessage.objects.get(session=self.session, role='user')
        before = self._snapshot()
        with self.assertRaises(TurnError) as ctx:
            self._turn({
                "content": "edited", "llm_effort": "high",
                "branch": {"message_id": question.id, "kind": "edit",
                           "path_version": 99},
            })
        self.assertEqual(ctx.exception.code, 'path_changed')
        self.assertEqual(self._snapshot(), before)

    def test_a_branch_refused_by_preflight_changes_nothing(self):
        self._turn({"content": "keep me"})
        question = ChatMessage.objects.get(session=self.session, role='user')
        before = self._snapshot()
        with patch('llm.access.preflight',
                   side_effect=LLMUnavailable('No credit left on this account.')):
            with self.assertRaises(TurnError):
                self._turn({
                    "content": "edited", "llm_effort": "high",
                    "branch": {"message_id": question.id, "kind": "edit",
                               "path_version": self.session.path_version},
                })
        self.assertEqual(self._snapshot(), before)

    def test_a_new_message_moves_the_path_version(self):
        before = self.session.path_version
        self._turn({"content": "hello"})
        self.assertEqual(self._snapshot()[1], before + 1)
