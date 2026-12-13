"""
No silent loss between writers of one office file (the owner's "no lost work" rule).

* F7: two agents editing one workbook. The version a read returns goes back with
  the write, so a second writer from the same read is refused, not overwritten.
* F8: a draft whose render a restart lost is rendered by the sweep, so the search
  index stops holding pre-edit text for a document nobody opens again.
* F9: a draft that cannot render blocks an agent overwrite instead of being cleared.
"""
from __future__ import annotations

import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from inference import drafts, vfs
from inference.models import Document

User = get_user_model()

_MEDIA = tempfile.mkdtemp(prefix='lost-work-')

GOOD_SPEC = {'title': 'Plan', 'blocks': [{'type': 'paragraph', 'text': 'first words'}]}
BROKEN_SPEC = {'blocks': 'not a list'}


def _stored_bytes(doc_id: int) -> bytes:
    doc = Document.objects.get(id=doc_id)
    with doc.file.open('rb') as fh:
        return fh.read()


@override_settings(MEDIA_ROOT=_MEDIA)
class LostWorkCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_MEDIA, ignore_errors=True)

    def setUp(self):
        self.owner = User.objects.create_user('owner', 'o@example.com', 'pw')
        self.me = APIClient()
        self.me.force_authenticate(self.owner)
        self.scope = vfs.build_scope(self.owner, 'full')

    def new(self, name):
        resp = self.me.post('/api/inference/documents/new/', {'name': name}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def draft(self, doc_id, body, expected=None):
        payload = dict(body)
        if expected is not None:
            payload['expected_updated_at'] = expected
        return self.me.post(f'/api/inference/documents/{doc_id}/draft/', payload, format='json')

    def backdate_draft(self, doc_id, seconds=60):
        doc = Document.objects.get(id=doc_id)
        meta = dict(doc.metadata or {})
        meta['draft']['saved_at'] = (timezone.now() - timedelta(seconds=seconds)).isoformat()
        Document.objects.filter(id=doc_id).update(metadata=meta)


class ConcurrentWorkbookWriters(LostWorkCase):
    def test_a_read_version_is_returned_with_the_bytes(self):
        doc = self.new('Budget.xlsx')
        data, version = vfs.read_binary_versioned(self.scope, '/Budget.xlsx')
        self.assertEqual(data, _stored_bytes(doc['id']))
        self.assertEqual(version, Document.objects.get(id=doc['id']).updated_at.isoformat())

    def test_a_second_writer_from_the_same_read_is_refused(self):
        self.new('Budget.xlsx')
        data, version = vfs.read_binary_versioned(self.scope, '/Budget.xlsx')
        # The first agent writes first, from the same read.
        vfs.write_binary(self.scope, '/Budget.xlsx', data, overwrite=True, expected_version=version)
        first_writer_bytes = _stored_bytes(Document.objects.get(name='Budget.xlsx').id)

        with self.assertRaises(vfs.VfsError) as ctx:
            vfs.write_binary(self.scope, '/Budget.xlsx', data + b'', overwrite=True,
                             expected_version=version)
        self.assertIn('changed since you read it', str(ctx.exception))
        # Nothing from the refused write reached the file.
        self.assertEqual(first_writer_bytes, _stored_bytes(Document.objects.get(name='Budget.xlsx').id))

    def test_a_fresh_version_writes(self):
        self.new('Budget.xlsx')
        data, version = vfs.read_binary_versioned(self.scope, '/Budget.xlsx')
        result = vfs.write_binary(self.scope, '/Budget.xlsx', data, overwrite=True,
                                  expected_version=version)
        self.assertTrue(result['replaced'])

    def test_a_deleted_file_is_refused_when_a_version_is_expected(self):
        doc = self.new('Budget.xlsx')
        data, version = vfs.read_binary_versioned(self.scope, '/Budget.xlsx')
        Document.objects.filter(id=doc['id']).delete()
        with self.assertRaises(vfs.VfsError):
            vfs.write_binary(self.scope, '/Budget.xlsx', data, overwrite=True,
                             expected_version=version)


class DraftThatCannotRenderBlocksAgentOverwrite(LostWorkCase):
    def test_an_unrendered_draft_is_not_cleared_by_an_overwrite(self):
        doc = self.new('Plan.docx')
        original = _stored_bytes(doc['id'])
        # A draft the renderer rejects: the render fails and the draft stays pending.
        resp = self.draft(doc['id'], {'spec': BROKEN_SPEC}, expected=doc['updated_at'])
        self.assertEqual(resp.status_code, 200, resp.content)

        with self.assertRaises(vfs.VfsError) as ctx:
            vfs.write_binary(self.scope, '/Plan.docx', original, overwrite=True)
        self.assertIn('not saved to the file yet', str(ctx.exception))
        stored = Document.objects.get(id=doc['id'])
        self.assertIsInstance(stored.metadata.get('draft'), dict, 'the draft was cleared')
        self.assertEqual(original, _stored_bytes(doc['id']))


class OrphanedDraftSweep(LostWorkCase):
    def test_a_quiet_orphaned_draft_is_rendered_by_the_sweep(self):
        doc = self.new('Plan.docx')
        before = _stored_bytes(doc['id'])
        self.draft(doc['id'], {'spec': GOOD_SPEC}, expected=doc['updated_at'])
        self.backdate_draft(doc['id'])

        stats = drafts.sweep_orphaned_drafts()

        self.assertEqual(stats, {'checked': 1, 'rendered': 1})
        stored = Document.objects.get(id=doc['id'])
        self.assertNotIn('draft', stored.metadata or {})
        self.assertNotEqual(before, _stored_bytes(doc['id']))

    def test_a_draft_still_inside_the_quiet_period_is_left_alone(self):
        doc = self.new('Plan.docx')
        self.draft(doc['id'], {'spec': GOOD_SPEC}, expected=doc['updated_at'])
        stats = drafts.sweep_orphaned_drafts()
        self.assertEqual(stats, {'checked': 1, 'rendered': 0})
        self.assertIn('draft', Document.objects.get(id=doc['id']).metadata)

    def test_the_sweep_is_registered_as_a_periodic_job(self):
        from django.conf import settings

        from agents.scheduler import PERIODIC_JOBS

        tasks = {job.task for job in PERIODIC_JOBS}
        self.assertIn('inference.sweep_pending_drafts', tasks)
        self.assertIn('sweep-pending-drafts', settings.CELERY_BEAT_SCHEDULE)
