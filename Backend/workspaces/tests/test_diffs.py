"""Splitting diffs: nothing is lost, and broken input is refused."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import TestCase

from workspaces.diffs import DiffError, split_diff


def _diff(*lines):
    return ''.join(f'{line}\n' for line in lines)


def _modify(path='a.py', hunk=('@@ -1 +1 @@', '-x', '+y')):
    return _diff(f'diff --git a/{path} b/{path}', 'index 1111111..2222222 100644',
                 f'--- a/{path}', f'+++ b/{path}', *hunk)


class ParseTests(TestCase):
    def test_a_plain_change_with_omitted_counts(self):
        (hunk,) = split_diff(_modify())
        self.assertEqual(
            (hunk['path'], hunk['old_path'], hunk['kind'], hunk['old_start'],
             hunk['old_lines'], hunk['new_start'], hunk['new_lines'],
             hunk['added'], hunk['removed'], hunk['header'], hunk['body']),
            ('a.py', 'a.py', 'modified', 1, 1, 1, 1, 1, 1, '@@ -1 +1 @@', '-x\n+y\n'))
        self.assertEqual(len(hunk['id']), 16)

    def test_content_that_looks_like_headers_stays_content(self):
        (hunk,) = split_diff(_modify(hunk=(
            '@@ -1,3 +1,3 @@', '--- a/evil', '-@@ -9 +9 @@', '+++ b/evil',
            '+diff --git a/z b/z', ' diff --git a/q b/q')))
        self.assertEqual((hunk['added'], hunk['removed']), (2, 2))

    def test_crlf_content_and_no_newline_marker_are_kept(self):
        (hunk,) = split_diff(_modify(hunk=(
            '@@ -1 +1 @@', '-x\r', '\\ No newline at end of file', '+x\r',
            '\\ No newline at end of file')))
        self.assertEqual(hunk['body'].count('No newline'), 2)
        self.assertIn('+x\r\n', hunk['body'])

    def test_quoted_and_spaced_paths(self):
        quoted = _diff(
            'diff --git "a/\\303\\251\\t1.txt" "b/\\303\\251\\t1.txt"',
            'index 1111111..2222222 100644', '--- "a/\\303\\251\\t1.txt"',
            '+++ "b/\\303\\251\\t1.txt"', '@@ -1 +1 @@', '-x', '+y')
        self.assertEqual(split_diff(quoted)[0]['path'], '\u00e9\t1.txt')
        spaced = _diff(
            'diff --git a/my file b/x b/my file b/x', 'old mode 100644',
            'new mode 100755')
        self.assertEqual(split_diff(spaced)[0]['path'], 'my file b/x')

    def test_files_without_text_hunks_each_give_an_entry(self):
        text = _diff(
            'diff --git a/img.png b/img.png', 'index 1111111..2222222 100644',
            'Binary files a/img.png and b/img.png differ',
            'diff --git a/old name b/new name', 'similarity index 100%',
            'rename from old name', 'rename to new name',
            'diff --git a/run.sh b/run.sh', 'old mode 100644', 'new mode 100755',
            'diff --git a/empty b/empty', 'new file mode 100644',
            'index 0000000..e69de29',
            'diff --git a/gone b/gone', 'deleted file mode 100644',
            'index e69de29..0000000')
        self.assertEqual(
            [(h['path'], h['old_path'], h['kind']) for h in split_diff(text)], [
                ('img.png', 'img.png', 'binary'),
                ('new name', 'old name', 'renamed'),
                ('run.sh', 'run.sh', 'mode'),
                ('empty', None, 'added'),
                ('gone', 'gone', 'deleted')])

    def test_a_mode_change_beside_another_change_is_not_lost(self):
        renamed = _diff(
            'diff --git a/a b/b', 'old mode 100644', 'new mode 100755',
            'similarity index 100%', 'rename from a', 'rename to b')
        self.assertEqual([h['kind'] for h in split_diff(renamed)], ['renamed', 'mode'])
        edited = _diff(
            'diff --git a/a b/a', 'old mode 100644', 'new mode 100755',
            'index 1111111..2222222', '--- a/a', '+++ b/a', '@@ -1 +1 @@', '-x', '+y')
        self.assertEqual([h['kind'] for h in split_diff(edited)], ['modified', 'mode'])

    def test_a_changed_binary_gets_a_new_id(self):
        def one(blob):
            return split_diff(_diff(
                'diff --git a/i b/i', f'index 1111111..{blob} 100644',
                'Binary files a/i and b/i differ'))[0]['id']
        self.assertNotEqual(one('2222222'), one('3333333'))

    def test_ids_survive_a_shift_and_stay_unique(self):
        def body(start):
            return (f'@@ -{start} +{start} @@', '-x', '+y')
        first = split_diff(_modify(hunk=body(1)))[0]['id']
        self.assertEqual(first, split_diff(_modify(hunk=body(50)))[0]['id'])
        self.assertNotEqual(first, split_diff(_modify('b.py', body(1)))[0]['id'])
        twins = split_diff(_modify(hunk=body(1) + body(9)))
        self.assertEqual(twins[0]['id'], first)
        self.assertNotEqual(twins[0]['id'], twins[1]['id'])

    def test_empty_is_empty(self):
        self.assertEqual(split_diff(''), [])

    def test_broken_input_is_refused(self):
        good = _modify(hunk=('@@ -1,2 +1,2 @@', ' a', '-x', '+y'))
        bad = [
            None, b'diff', 'hello\n', good[:-1], good[:-3],
            _modify(hunk=('@@ -1,2 +1,2 @@', ' a', '-x')),
            _modify(hunk=('@@ -1 +1 @@', '-x', '+y', '+z')),
            _modify(hunk=('@@ -1 +1 @@', '?x')),
            _modify(hunk=('@@ -1 +1 @@', '', '+y')),
            _modify(hunk=('@@ -1 +1 @@', ' x')),
            _modify(hunk=('@@ nonsense @@', '-x', '+y')),
            _modify(hunk=('@@@ -1 -1 +1 @@@', '-x', '+y')),
            _modify(hunk=()),
            _diff('diff --git a/a b/a'),
            _diff('diff --git a/a b/a', 'index 1111111..2222222 100644'),
            _diff('diff --git a/a b/a', 'index 1111111..2222222 100644',
                  '--- a/a', '+++ b/a'),
            _diff('diff --git a/a b/a', 'new file mode 100644'),
            _diff('diff --git a/a b/a', 'new file mode 100644',
                  'index 0000000..2222222'),
            _diff('diff --git a/a b/b', 'similarity index 90%',
                  'rename from a', 'rename to b'),
            _diff('diff --git a/a b/b', 'rename from a'),
            _diff('diff --git a/a b/a', 'old mode 100644'),
            _diff('diff --git a/a b/c', 'old mode 100644', 'new mode 100755'),
            _diff('diff --git "a/a b/a', 'old mode 100644', 'new mode 100755'),
            _diff('diff --cc a', 'index 1,2..3'),
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(DiffError):
                split_diff(text)


@unittest.skipUnless(shutil.which('git'), 'git is not installed')
class RealGitTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git('init', '-q')

    def git(self, *args):
        env = {**os.environ, 'GIT_CONFIG_GLOBAL': os.devnull,
               'GIT_CONFIG_NOSYSTEM': '1'}
        return subprocess.run(
            ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com',
             '-c', 'core.autocrlf=false', *args],
            cwd=self.root, env=env, check=True, capture_output=True,
        ).stdout.decode('utf-8', errors='replace')

    def write(self, name, data):
        (self.root / name).write_bytes(data)

    def test_counts_and_files_match_numstat(self):
        lines = b''.join(b'line %d\n' % n for n in range(60))
        self.write('edit.txt', lines)
        self.write('sql file.sql', b'-- note\nselect 1;\n-- end\n')
        self.write('crlf.txt', b'one\r\ntwo\r\n')
        self.write('tail.txt', b'no newline')
        self.write('gone.txt', b'bye\n')
        self.write('gone empty', b'')
        self.write('moved.txt', lines.replace(b'line', b'moved'))
        self.write('pure move.txt', b'same\n' * 5)
        self.write('blob.bin', b'\x00\x01\x02')
        self.write('mode.sh', b'echo\n')
        self.write('\u00e9 caf\u00e9.txt', b'a\n')
        self.git('add', '-A')
        self.git('commit', '-qm', 'one')

        self.write('edit.txt', lines.replace(b'line 3\n', b'three\n')
                   .replace(b'line 50\n', b'fifty\nmore\n'))
        self.write('sql file.sql', b'select 1;\n++ plus\ndiff --git a/x b/x\n')
        self.write('crlf.txt', b'one\r\nTWO\r\n')
        self.write('tail.txt', b'no newline\nnow\n')
        (self.root / 'gone.txt').unlink()
        (self.root / 'gone empty').unlink()
        self.git('mv', 'moved.txt', 'moved again.txt')
        self.write('moved again.txt',
                   lines.replace(b'line', b'moved').replace(b'moved 9\n', b'nine\n'))
        self.git('mv', 'pure move.txt', 'pure moved.txt')
        self.write('blob.bin', b'\x00\x09')
        self.write('\u00e9 caf\u00e9.txt', b'b\n')
        self.write('new empty', b'')
        self.write('new.txt', b'hi\n')
        self.git('add', '-A')
        self.git('update-index', '--chmod=+x', 'mode.sh')

        args = ('diff', '--cached', '-M', '--src-prefix=a/', '--dst-prefix=b/')
        hunks = split_diff(self.git(*args))

        fields = self.git(*args, '--numstat', '-z').split('\0')
        expected = {}
        i = 0
        while i < len(fields) - 1:
            added, removed, path = fields[i].split('\t', 2)
            if not path:  # a rename: the two names follow
                path = fields[i + 2]
                i += 2
            i += 1
            expected[path] = tuple(0 if n == '-' else int(n) for n in (added, removed))
        found = {}
        for hunk in hunks:
            added, removed = found.get(hunk['path'], (0, 0))
            found[hunk['path']] = (added + hunk['added'], removed + hunk['removed'])
        self.assertEqual(found, expected)
        self.assertEqual(len({h['id'] for h in hunks}), len(hunks))
        kinds = {h['path']: h['kind'] for h in hunks}
        # git itself pairs the two empty files as a rename.
        self.assertEqual(
            [kinds[p] for p in ('blob.bin', 'mode.sh', 'new empty', 'gone.txt',
                                'pure moved.txt', 'moved again.txt', 'new.txt')],
            ['binary', 'mode', 'renamed', 'deleted', 'renamed', 'renamed', 'added'])
        self.assertIn('\u00e9 caf\u00e9.txt', kinds)

    def test_an_empty_file_added_or_deleted_is_listed(self):
        self.write('gone empty', b'')
        self.git('add', '-A')
        self.git('commit', '-qm', 'one')
        args = ('diff', '--cached', '--no-renames', '--src-prefix=a/',
                '--dst-prefix=b/')
        (self.root / 'gone empty').unlink()
        self.write('new empty', b'')
        self.git('add', '-A')
        self.assertEqual(
            [(h['path'], h['kind']) for h in split_diff(self.git(*args))],
            [('gone empty', 'deleted'), ('new empty', 'added')])

    def test_a_binary_patch_is_one_entry(self):
        self.write('b.bin', b'\x00' * 200)
        self.git('add', '-A')
        text = self.git('diff', '--cached', '--binary', '--src-prefix=a/',
                        '--dst-prefix=b/')
        self.assertEqual([h['kind'] for h in split_diff(text)], ['binary'])
