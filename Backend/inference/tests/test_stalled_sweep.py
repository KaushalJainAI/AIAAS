"""F6 (gap register): documents left pending/processing by a restart are
re-queued by the stall sweep instead of staying unsearchable for ever."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from inference.indexing import sweep_stalled_documents
from inference.models import Document


class StalledDocumentSweepF6Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='f6user', password='pw')

    def _doc(self, status, age_seconds):
        doc = Document.objects.create(
            user=self.user, name='f.txt', file='documents/f.txt',
            file_type='txt', file_size=3, status=status)
        Document.objects.filter(pk=doc.pk).update(
            updated_at=timezone.now() - timedelta(seconds=age_seconds))
        return doc

    def test_f6_a_stalled_processing_document_is_requeued(self):
        doc = self._doc('processing', 3600)
        with patch('inference.indexing.index_document') as queue:
            self.assertEqual(sweep_stalled_documents(), 1)
        queue.assert_called_once_with(doc.id, None)

    def test_f6_a_fresh_pending_document_is_left_alone(self):
        self._doc('pending', 10)
        with patch('inference.indexing.index_document') as queue:
            self.assertEqual(sweep_stalled_documents(), 0)
        queue.assert_not_called()

    def test_f6_a_requeued_document_is_not_requeued_by_the_next_sweep(self):
        self._doc('pending', 3600)
        with patch('inference.indexing.index_document'):
            self.assertEqual(sweep_stalled_documents(), 1)
            self.assertEqual(sweep_stalled_documents(), 0)
