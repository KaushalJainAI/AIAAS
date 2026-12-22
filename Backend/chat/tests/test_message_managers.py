"""Phase 1: `ChatMessage.objects` is the current path (plan §6, §8)."""
import pathlib

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db.models import Prefetch
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from chat.models import ChatMessage, ChatSession

User = get_user_model()

# Files allowed to read every version, each for the reason in plan §8.
# A new entry is a decision, recorded in the plan.
ALL_OBJECTS_ALLOWED = {
    'chat/admin.py',                 # staff see every version
    'chat/models.py',                # the manager declaration itself
    'chat/turn/context_view.py',     # cache_stats: money/token totals
    'chat/turn/versions.py',         # the engine (Phase 2)
    'chat/tools/tasks.py',           # already-posted check
    'chat/views.py',                 # permanent delete / version routes
    'core/account_views.py',         # data export
    'logs/queries.py',               # spend, usage, message counts
    'logs/signals_api.py',           # regenerate signal names old row
    'solutions/api.py',              # card update by id
    'solutions/capture.py',          # draft write by id
    'chat/serializers.py',           # versions field (Phase 5)
}


class ManagerTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='o', password='pw')
        self.session = ChatSession.objects.create(user=self.user)
        self.live = ChatMessage.objects.create(
            session=self.session, role='user', content='live')
        self.old = ChatMessage.all_objects.create(
            session=self.session, role='user', content='old', active=False)

    def test_default_hides_inactive(self):
        ids = set(ChatMessage.objects.filter(session=self.session)
                  .values_list('id', flat=True))
        self.assertEqual(ids, {self.live.id})
        self.assertEqual(
            set(ChatMessage.all_objects.filter(session=self.session)
                .values_list('id', flat=True)),
            {self.live.id, self.old.id})

    def test_related_manager_and_prefetch_hide_inactive(self):
        self.assertEqual(
            set(self.session.messages.values_list('id', flat=True)),
            {self.live.id})
        prefetched = ChatSession.objects.prefetch_related(
            Prefetch('messages', queryset=ChatMessage.objects.all())
        ).get(id=self.session.id)
        # The plain string prefetch the views use behaves the same way.
        plain = ChatSession.objects.prefetch_related('messages__attachments').get(
            id=self.session.id)
        self.assertEqual({m.id for m in prefetched.messages.all()}, {self.live.id})
        self.assertEqual({m.id for m in plain.messages.all()}, {self.live.id})

    def test_deleting_a_chat_removes_inactive_rows_too(self):
        self.session.delete()
        self.assertFalse(ChatMessage.all_objects.filter(id=self.old.id).exists())


class SpendStillCountsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='o', password='pw')
        self.client.force_authenticate(user=self.user)
        self.session = ChatSession.objects.create(user=self.user)

    def test_session_api_shows_only_active_but_spend_counts_all(self):
        from decimal import Decimal
        ChatMessage.all_objects.create(
            session=self.session, role='assistant', content='old',
            active=False, cost_usd=Decimal('0.5'))
        ChatMessage.objects.create(
            session=self.session, role='assistant', content='new',
            cost_usd=Decimal('0.25'))
        url = f'/api/chat/sessions/{self.session.id}/'
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        contents = [m['content'] for m in response.data['messages']]
        self.assertEqual(contents, ['new'])

        from logs.queries import _chat_spend
        spend = _chat_spend(self.user, days=30)
        self.assertEqual(spend['messages'], 2)
        self.assertEqual(spend['cost_usd'], '0.750000')


class AllowListTests(TestCase):
    def test_only_listed_files_use_all_objects(self):
        root = pathlib.Path(settings.BASE_DIR)
        offenders = []
        for path in root.rglob('*.py'):
            rel = path.relative_to(root).as_posix()
            if '/tests/' in f'/{rel}' or rel.startswith('venv/'):
                continue
            if 'migrations' in path.parts:
                continue
            try:
                text = path.read_text(encoding='utf-8', errors='ignore')
            except OSError:
                continue
            if 'ChatMessage.all_objects' in text and rel not in ALL_OBJECTS_ALLOWED:
                offenders.append(rel)
        self.assertEqual(offenders, [])
