"""
One stable URL per published page (O7).

Republishing the same source (a file, or a report or html page with the same
title) updates that page's one live row in place: the URL does not change, the
link shows the newest snapshot, and the old file bytes are removed. A `link`
page's slug carries a random part, so it cannot be guessed from the title. A
withdrawn page is not reopened by a republish. Rows made before this change keep
their URL and keep working.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from inference import vfs
from inference.models import PublishedPage
from inference.pages import mint_slug, publish

User = get_user_model()


class StableUrlTests(TestCase):
    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(MEDIA_ROOT=self._media)
        self._override.enable()
        self.owner = User.objects.create_user('owner', 'owner@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.owner, defaults={'email_verified': True})  # U5 gate
        self.anon = APIClient()
        self.me = APIClient()
        self.me.force_authenticate(self.owner)

    def tearDown(self):
        self._override.disable()
        shutil.rmtree(self._media, ignore_errors=True)

    def report(self, title='Q3 review', body='# Q3', visibility='platform'):
        return publish(self.owner, title=title, kind='report', body=body, visibility=visibility)

    def test_republishing_the_same_report_keeps_the_url_and_updates_the_content(self):
        first = self.report(body='# Version one')
        second = self.report(body='# Version two')

        self.assertEqual(second.pk, first.pk)
        self.assertEqual(second.slug, first.slug)
        self.assertEqual(PublishedPage.objects.filter(owner=self.owner).count(), 1)
        resp = self.me.get(f'/api/inference/pages/{first.slug}/')
        self.assertEqual(resp.json()['body'], '# Version two')

    def test_a_public_page_republished_stays_public_at_the_same_url(self):
        first = self.report(visibility='public', body='# one')
        self.report(visibility='public', body='# two')

        resp = self.anon.get(f'/api/inference/public/pages/{first.slug}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['body'], '# two')

    def test_republishing_with_a_new_visibility_changes_who_can_read_it_not_the_url(self):
        first = self.report(visibility='link')
        self.assertEqual(self.anon.get(f'/api/inference/public/pages/{first.slug}/').status_code, 404)

        second = self.report(visibility='public')
        self.assertEqual(second.slug, first.slug)
        self.assertEqual(self.anon.get(f'/api/inference/public/pages/{first.slug}/').status_code, 200)

    def test_a_different_title_is_a_different_page(self):
        first = self.report(title='Q3 review')
        other = self.report(title='Q4 review')
        self.assertNotEqual(first.slug, other.slug)

    def test_a_withdrawn_page_is_not_reopened_by_a_republish(self):
        first = self.report(visibility='public')
        self.me.delete(f'/api/inference/pages/{first.slug}/')

        again = self.report(visibility='public')
        self.assertNotEqual(again.slug, first.slug)
        self.assertEqual(self.anon.get(f'/api/inference/public/pages/{first.slug}/').status_code, 404)

    def test_link_slugs_carry_a_random_part(self):
        a = self.report(title='Launch notes', visibility='link')
        self.assertTrue(a.slug.startswith('launch-notes-'), a.slug)
        self.assertGreaterEqual(len(a.slug) - len('launch-notes-'), 16)

        # Another account with the same title gets a different, unguessable slug.
        stranger = User.objects.create_user('stranger', 'stranger@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=stranger, defaults={'email_verified': True})  # U5 gate
        b = publish(stranger, title='Launch notes', kind='report', body='# x', visibility='link')
        self.assertNotEqual(a.slug, b.slug)

    def test_public_slugs_stay_readable_and_unique(self):
        first = publish(self.owner, title='Notes', kind='report', body='# a', visibility='public')
        stranger = User.objects.create_user('stranger2', 'stranger2@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=stranger, defaults={'email_verified': True})  # U5 gate
        second = publish(stranger, title='Notes', kind='report', body='# b', visibility='public')
        self.assertEqual(first.slug, 'notes')
        self.assertEqual(second.slug, 'notes-2')

    def test_mint_slug_never_returns_a_taken_slug(self):
        self.report(title='Dup', visibility='public')
        self.assertEqual(mint_slug('Dup', 'public'), 'dup-2')
        link = mint_slug('Dup', 'link')
        self.assertTrue(link.startswith('dup-'))
        self.assertNotEqual(link, 'dup')

    def test_existing_rows_keep_working_at_their_url(self):
        old = PublishedPage.objects.create(
            owner=self.owner, slug='old-report', title='Old report', kind='report',
            body='# old', visibility='link')
        resp = self.me.get(f'/api/inference/pages/{old.slug}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['body'], '# old')


class StableFileUrlTests(TestCase):
    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(MEDIA_ROOT=self._media)
        self._override.enable()
        self.owner = User.objects.create_user('fileowner', 'fo@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.owner, defaults={'email_verified': True})  # U5 gate
        self.anon = APIClient()
        self.scope = vfs.chat_scope(self.owner)
        self.written = vfs.write_file(self.scope, '/Chat/notes.md', 'version one')

    def tearDown(self):
        self._override.disable()
        shutil.rmtree(self._media, ignore_errors=True)

    def share(self, title='Notes', visibility='public'):
        body = json.dumps({'document_id': self.written['document_id']})
        return publish(self.owner, title=title, kind='file', body=body, visibility=visibility)

    def test_republishing_a_file_keeps_the_url_and_replaces_the_snapshot(self):
        first = self.share()
        old_path = first.file.path
        vfs.edit_file(self.scope, '/Chat/notes.md', 'one', 'two')

        second = self.share()

        self.assertEqual(second.slug, first.slug)
        self.assertEqual(PublishedPage.objects.filter(owner=self.owner).count(), 1)
        resp = self.anon.get(f'/api/inference/public/pages/{first.slug}/download/')
        self.assertEqual(b''.join(resp.streaming_content), b'version two')
        self.assertFalse(os.path.exists(old_path), 'The old snapshot is removed, not left as a copy.')
        self.assertEqual(second.file_size, len(b'version two'))

    def test_renaming_the_file_keeps_its_url(self):
        first = self.share(title='Notes')
        second = self.share(title='Renamed notes')
        self.assertEqual(second.slug, first.slug)
        self.assertEqual(second.title, 'Renamed notes')

    def test_a_different_file_with_the_same_title_gets_its_own_url(self):
        other = vfs.write_file(self.scope, '/Chat/other.md', 'other')
        first = self.share(title='Notes')
        second = publish(self.owner, title='Notes', kind='file',
                         body=json.dumps({'document_id': other['document_id']}), visibility='public')
        self.assertNotEqual(second.slug, first.slug)
