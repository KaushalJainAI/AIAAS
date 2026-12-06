"""The built-in skills catalogue is well-formed and matches the UI's categories."""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from skills.catalogue import CATEGORIES, SKILLS
from skills.models import Skill


class CatalogueTests(SimpleTestCase):
    def test_every_skill_has_the_fields_the_seed_writes(self):
        for s in SKILLS:
            with self.subTest(title=s.get('title')):
                for field in ('title', 'description', 'category', 'content'):
                    self.assertTrue(s.get(field), field)
                self.assertIsInstance(s['is_shared'], bool)
                self.assertLessEqual(len(s['title']),
                                     Skill._meta.get_field('title').max_length)
                self.assertLessEqual(len(s['category']),
                                     Skill._meta.get_field('category').max_length)

    def test_titles_are_unique(self):
        # The seed matches rows on (user, title); a repeat would update one row twice.
        titles = [s['title'] for s in SKILLS]
        self.assertEqual(len(titles), len(set(titles)))

    def test_categories_are_ones_the_picker_offers(self):
        for s in SKILLS:
            self.assertIn(s['category'], CATEGORIES, s['title'])

    def test_categories_match_the_frontend_picker(self):
        src = (Path(settings.BASE_DIR).parent / 'better-n8n-frontend' / 'src' / 'pages'
               / 'Skills.tsx')
        if not src.exists():
            self.skipTest('frontend not checked out')
        block = src.read_text(encoding='utf-8').split('const CATEGORIES = [', 1)[1].split(']', 1)[0]
        self.assertEqual(tuple(re.findall(r"'([^']+)'", block)), CATEGORIES)

    def test_content_is_procedure_with_a_heading(self):
        # Pasted into a system prompt: it must open with a heading and say when it applies.
        for s in SKILLS:
            with self.subTest(title=s['title']):
                self.assertTrue(s['content'].lstrip().startswith('# '))
                self.assertIn('Use ', s['content'])
