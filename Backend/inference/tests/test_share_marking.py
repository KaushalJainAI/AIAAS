"""
T3: a document is marked shared to the platform library only after its copy is
saved. A failed copy leaves it private, so sharing it again works, and a file
whose text is not extracted yet is refused rather than copied empty.
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from inference.models import Document
from inference.tasks import share_document

User = get_user_model()


class FakePlatformKB:
    """The three calls `share_document` makes on the platform library."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.added = []

    async def initialize(self):
        return None

    async def has_document(self, doc_id):
        return any(d == doc_id for d, _text, _meta in self.added)

    async def add_document(self, doc_id, text, meta):
        if self.fail:
            raise RuntimeError('embedding backend is down')
        self.added.append((doc_id, text, meta))


class ShareMarkingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', 'o@example.com', 'pw')
        self.doc = Document.objects.create(
            user=self.owner, name="Policy.txt", file_type="txt", file_size=24,
            content_text='The leave policy in full.', status='indexed',
        )

    def _row(self):
        return Document.objects.get(id=self.doc.id)

    def test_a_failed_copy_leaves_the_file_private(self):
        with patch('inference.tasks.get_platform_knowledge_base', return_value=FakePlatformKB(fail=True)):
            result = share_document(self.doc.id, self.owner.id)
        self.assertTrue(result.startswith('Failed'), result)
        row = self._row()
        self.assertEqual(row.sharing_mode, 'private')
        self.assertFalse(row.is_shared)

    def test_a_retry_after_a_failure_shares_the_file(self):
        with patch('inference.tasks.get_platform_knowledge_base', return_value=FakePlatformKB(fail=True)):
            share_document(self.doc.id, self.owner.id)
        kb = FakePlatformKB()
        with patch('inference.tasks.get_platform_knowledge_base', return_value=kb):
            result = share_document(self.doc.id, self.owner.id)
        self.assertEqual(result, 'Added')
        row = self._row()
        self.assertEqual(row.sharing_mode, 'shared_read')
        self.assertTrue(row.is_shared)
        self.assertIsNotNone(row.shared_at)
        # The copy itself is recorded as read-only shared.
        self.assertEqual(kb.added[0][2]['sharing_mode'], 'shared_read')

    def test_a_file_still_being_read_is_refused_before_any_copy(self):
        Document.objects.filter(id=self.doc.id).update(status='processing')
        client = APIClient()
        client.force_authenticate(self.owner)
        with patch('inference.tasks.get_platform_knowledge_base') as kb:
            resp = client.post(f'/api/inference/documents/{self.doc.id}/share/', format='json')
        self.assertEqual(resp.status_code, 409)
        kb.assert_not_called()
        self.assertEqual(self._row().sharing_mode, 'private')
