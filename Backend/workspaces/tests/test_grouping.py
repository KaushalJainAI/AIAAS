"""Grouping: whatever a model proposes, every hunk is in exactly one group."""
from __future__ import annotations

from unittest import TestCase

from workspaces.grouping import (
    MAX_MODEL_CHANGED_LINES, check_groups, group_by_folder, too_large_for_model,
    verify_citation,
)

HUNKS = [
    {'id': 'h1', 'path': 'src/a.py', 'added': 1, 'removed': 0},
    {'id': 'h2', 'path': 'src/b.py', 'added': 2, 'removed': 1},
    {'id': 'h3', 'path': 'README.md', 'added': 0, 'removed': 1},
]


class _Base(TestCase):
    def complete(self, groups, hunks=HUNKS):
        ids = [i for g in groups for i in g['hunk_ids']]
        self.assertEqual(sorted(ids), sorted({h['id'] for h in hunks}))
        self.assertEqual([g['order'] for g in groups], list(range(1, len(groups) + 1)))
        for group in groups:
            self.assertEqual(set(group), {
                'order', 'title', 'intent_summary', 'plan_ref', 'hunk_ids'})
            self.assertTrue(group['hunk_ids'])
            self.assertTrue(0 < len(group['title']) <= 200)
            self.assertLessEqual(len(group['plan_ref']), 120)


class CheckGroupsTests(_Base):
    def test_a_good_proposal_and_the_leftovers(self):
        groups = check_groups(HUNKS, [{
            'title': 'Auth', 'intent_summary': 'why', 'plan_ref': 'step 1',
            'hunk_ids': ['h2', 'h1']}])
        self.complete(groups)
        self.assertEqual(
            [(g['title'], g['hunk_ids']) for g in groups],
            [('Auth', ['h2', 'h1']), ('Ungrouped', ['h3'])])
        self.assertEqual((groups[0]['intent_summary'], groups[0]['plan_ref']),
                         ('why', 'step 1'))

    def test_unknown_repeated_and_empty(self):
        groups = check_groups(HUNKS, [
            {'title': 'one', 'hunk_ids': ['h1', 'h1', 'nope']},
            {'title': 'stolen', 'hunk_ids': ['h1']},
            {'title': 'empty', 'hunk_ids': []},
            {'title': 'two', 'hunk_ids': ['h1', 'h2', 'h3']},
        ])
        self.complete(groups)
        self.assertEqual([g['title'] for g in groups], ['one', 'two'])
        self.assertEqual(groups[1]['hunk_ids'], ['h2', 'h3'])

    def test_any_input_at_all(self):
        for proposed in [
            None, 5, 'h1', {}, {'hunk_ids': ['h1']}, [None, 1, 'x', []],
            [{'hunk_ids': 'h1'}], [{'hunk_ids': None}], [{'hunk_ids': 7}],
            [{'hunk_ids': [None, 1, ['h1'], {'id': 'h1'}]}],
            [{'title': None, 'intent_summary': 4, 'plan_ref': [], 'hunk_ids': ['h1']}],
        ]:
            with self.subTest(proposed=proposed):
                self.complete(check_groups(HUNKS, proposed))

    def test_over_long_text_is_replaced_not_cut(self):
        groups = check_groups(HUNKS, [{
            'title': 't' * 201, 'plan_ref': 'p' * 121, 'hunk_ids': ['h1', 'h2', 'h3']}])
        self.complete(groups)
        self.assertEqual((groups[0]['title'], groups[0]['plan_ref']),
                         ('Untitled group', ''))
        groups = check_groups(HUNKS, [{
            'title': 't' * 200, 'plan_ref': 'p' * 120, 'hunk_ids': ['h1']}])
        self.assertEqual((groups[0]['title'], groups[0]['plan_ref']),
                         ('t' * 200, 'p' * 120))

    def test_no_hunks_no_groups(self):
        self.assertEqual(check_groups([], [{'title': 'x', 'hunk_ids': ['h1']}]), [])


class ByFolderTests(_Base):
    def test_groups_by_folder_deterministically(self):
        groups = group_by_folder(HUNKS)
        self.complete(groups)
        self.assertEqual(
            [(g['title'], g['hunk_ids']) for g in groups],
            [('(repository root)', ['h3']), ('src', ['h1', 'h2'])])
        self.assertEqual(groups, group_by_folder(HUNKS))

    def test_a_very_long_folder(self):
        hunks = [{'id': 'x', 'path': 'd' * 400 + '/f', 'added': 1, 'removed': 0}]
        self.complete(group_by_folder(hunks), hunks)


class SizeAndCitationTests(TestCase):
    def test_the_line_cap(self):
        def hunk(added, removed):
            return {'id': 'x', 'added': added, 'removed': removed}
        self.assertFalse(too_large_for_model([hunk(MAX_MODEL_CHANGED_LINES, 0)]))
        self.assertTrue(too_large_for_model([hunk(2000, 0), hunk(0, 1001)]))

    def test_a_quote_must_be_there_and_long_enough(self):
        content = 'def login(user):\n    return  check_password(user)\n'
        self.assertTrue(verify_citation('return check_password(user)', content))
        self.assertTrue(verify_citation('def login(user): return check_password', content))
        self.assertFalse(verify_citation('return check_token(user)', content))
        self.assertFalse(verify_citation('def login(', content))  # 9 characters
        self.assertFalse(verify_citation('d e f   l o g i n', content))
        self.assertFalse(verify_citation('            ', content))
        self.assertFalse(verify_citation('', content))
        self.assertFalse(verify_citation(None, content))
        self.assertFalse(verify_citation('return check_password(user)', None))
        self.assertTrue(verify_citation('abcdefghijkl', 'abcdefghijkl'))
        self.assertFalse(verify_citation('abcdefghijk', 'abcdefghijk'))
