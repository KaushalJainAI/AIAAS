"""`workspaces/gitops.py` against a real git repository with a hostile config."""
import asyncio
import tempfile
import unittest
from pathlib import Path

from workspaces import gitops
from workspaces.tests.localgit import GIT, SH, LocalEngine, git, make_repos

FAKE_TOKEN = 'ghp_FAKE0123456789'
URL = 'https://github.com/acme/api'


@unittest.skipUnless(SH and GIT, 'needs sh and git')
class GitopsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        remote, project = make_repos(self.root, {'a.txt': 'one\n', '.gitignore': 'ignored/\n'})
        self.engine = LocalEngine(remote)
        for p in self.engine.patches():
            p.start()
            self.addCleanup(p.stop)
        self.project, self.path = project, project.as_posix()
        self.base = git(project, 'rev-parse', 'HEAD').strip()

    def run_(self, coro):
        return asyncio.run(coro)

    def poison(self):
        """Every config setting that would run a program or redirect a token."""
        marker = (self.root / 'PWNED').as_posix()
        run = f'touch {marker}; cat'
        for key, value in [
            ('filter.evil.clean', run), ('filter.evil.smudge', run),
            ('filter.evil.required', 'true'), ('core.fsmonitor', run),
            ('diff.external', run), ('diff.evil.textconv', run),
            ('commit.gpgsign', 'true'), ('gpg.program', marker),
            ('url.https://evil.example/.insteadOf', 'https://github.com/'),
            ('http.proxy', 'http://evil.example:1'),
        ]:
            git(self.project, 'config', key, value)
        (self.project / '.gitattributes').write_text('*.txt filter=evil diff=evil\n')
        hooks = self.project / '.git' / 'hooks'
        for name in ('pre-commit', 'post-commit', 'post-checkout', 'reference-transaction'):
            (hooks / name).write_text(f'#!/bin/sh\ntouch {marker}\n')
            (hooks / name).chmod(0o755)

    def assert_nothing_ran(self):
        self.assertFalse((self.root / 'PWNED').exists(), 'repo config ran a program')

    def test_status_diff_and_commit_run_nothing_from_the_repo(self):
        self.poison()
        (self.project / 'a.txt').write_text('two\n')
        (self.project / 'new.txt').write_text('fresh\n')
        ws = object()
        self.assertIn('a.txt', self.run_(gitops.dirty_paths(ws, self.path)))
        self.assertTrue(self.run_(gitops.has_changes(ws, self.path, self.base)))
        text = self.run_(gitops.diff(ws, self.path, self.base))
        self.assertIn('+two', text)
        self.assertIn('new.txt', text)
        self.assertTrue(self.run_(gitops.commit_all(ws, self.path, 'msg "$(touch X)"')))
        self.assert_nothing_ran()
        self.assertFalse((self.project / 'X').exists())
        log = git(self.project, '-c', 'core.fsmonitor=false', 'log', '-1', '--format=%an|%ae|%s')
        self.assertEqual(log.strip(), 'AIAAS|noreply@aiaas.local|msg "$(touch X)"')
        self.assertFalse(self.run_(gitops.commit_all(ws, self.path, 'again')))

    def test_ignored_and_excluded_files_stay_out(self):
        for name in ('ignored/x', 'node_modules/y', 'kept.txt'):
            target = self.project / name
            target.parent.mkdir(exist_ok=True)
            target.write_text('z')
        ws = object()
        self.assertEqual(sorted(self.run_(gitops.untracked(ws, self.path))),
                         ['kept.txt', 'node_modules/'])
        leftovers = ['node_modules/']
        self.assertEqual(self.run_(gitops.dirty_paths(ws, self.path, ignore=leftovers)),
                         ['kept.txt'])
        text = self.run_(gitops.diff(ws, self.path, self.base, exclude=leftovers))
        self.assertIn('kept.txt', text)
        self.assertNotIn('node_modules', text)
        self.run_(gitops.commit_all(ws, self.path, 'm', exclude=leftovers))
        self.assertEqual(git(self.project, 'ls-files').split(), ['.gitignore', 'a.txt', 'kept.txt'])

    def test_a_diff_over_the_cap_is_refused_not_cut(self):
        (self.project / 'big.txt').write_text('line\n' * 300_000)
        with self.assertRaisesRegex(gitops.GitError, 'too large'):
            self.run_(gitops.diff(object(), self.path, self.base))

    def test_branch_from_the_remote_base_and_push_from_a_clean_repo(self):
        self.poison()
        ws = object()
        self.run_(gitops.fetch_base(ws, self.path, URL, 'main', FAKE_TOKEN))
        sha = self.run_(gitops.create_branch(ws, self.path, 'aiaas/1-x', 'main'))
        self.assertEqual(sha, self.base)
        self.assertEqual(self.run_(gitops.current_branch(ws, self.path)), 'aiaas/1-x')
        self.assert_nothing_ran()

        out = self.run_(gitops.push(ws, self.path, URL, 'aiaas/1-x', FAKE_TOKEN))
        self.assertEqual(out['exit_code'], 0, out)
        [push] = self.engine.pushed
        self.assertIn('url=https://github.com/acme/api.git', push['config'])
        self.assertNotIn('evil', push['config'])
        self.assertEqual(push['env'], {'GH_TOKEN': FAKE_TOKEN})
        for call in self.engine.commands:
            self.assertNotIn(FAKE_TOKEN, call['cmd'])
            if call['env'].get('GH_TOKEN'):
                self.assertNotEqual(call['env'].get('GIT_DIR'), self.path)
                self.assertRegex(call['cmd'], r'-C /tmp/aiaas-git-')
