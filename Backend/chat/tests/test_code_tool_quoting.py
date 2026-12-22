"""Model-supplied values reach the workspace shell as one quoted word each.

`{x!r}` is Python quoting, not shell quoting: a value holding `'` comes out
in double quotes, where `$(...)` and backticks run. A prompt injection can
choose these values, so every one is `shlex.quote`d.
"""
import asyncio
import shlex
from types import SimpleNamespace
from unittest import TestCase, mock

from chat.tools import code, tasks

HOSTILE = "fix it'$(touch /tmp/pwned)`id`\"; rm -rf ."


class GitToolQuotingTests(TestCase):
    def _capture(self, fn, args):
        seen = {}

        async def fake_git(_args, _context, cmd):
            seen['cmd'] = cmd
            return '{}'

        with mock.patch.object(code, '_git', fake_git):
            asyncio.run(fn(args, {}))
        return seen['cmd']

    def test_commit_message_is_one_shell_word(self):
        cmd = self._capture(code.git_commit, {'message': HOSTILE})
        words = shlex.split(cmd)
        self.assertEqual(words[-1], HOSTILE)
        self.assertEqual(words[-2], '-m')

    def test_a_hostile_branch_never_reaches_a_command(self):
        # git_push no longer goes through `_git` (it needs the token in env).
        # A branch with shell characters is not a plain branch name, so it is
        # refused before any command is built; quoting is the second line.
        seen = {}

        async def fake_git_with_env(_context, _project, cmd, **_kwargs):
            seen['cmd'] = cmd
            return {'exit_code': 0, 'output': '', 'stderr': ''}

        async def fake_project(_context, _name):
            return SimpleNamespace(default_branch='main', workspace_path='/w'), ''

        async def fake_token(_user_id):
            return 'ghp_FAKE0123456789'

        with mock.patch.object(code, '_git_with_env', fake_git_with_env), \
                mock.patch.object(code, '_project_async', fake_project), \
                mock.patch('workspaces.github.token_for', fake_token):
            out = asyncio.run(code.git_push({'branch': 'feat;id'}, {'user_id': 7}))
        self.assertIn('not a plain branch name', out)
        self.assertNotIn('cmd', seen)

    def test_branch_cannot_be_a_flag(self):
        async def fail(*_a):
            raise AssertionError('must not run')

        with mock.patch.object(code, '_git', fail):
            out = asyncio.run(code.git_push({'branch': '--force'}, {}))
        self.assertIn('cannot start with', out)


class RevertQuotingTests(TestCase):
    def test_revert_quotes_the_path(self):
        commands = []

        class Engine:
            async def read(self, ws, path):
                return b''

            async def exec(self, ws, cmd, **kw):
                commands.append(cmd)
                return {'exit_code': 0}

        async def fake_ws(_context):
            return object()

        project = SimpleNamespace(workspace_path='/w')
        for before_hash in ('', 'abc'):
            change = SimpleNamespace(after_hash='', before_hash=before_hash)
            with mock.patch.object(tasks, '_workspace_of', fake_ws):
                self.assertIsNone(asyncio.run(
                    tasks._revert_one(Engine(), {}, project, change, HOSTILE)))

        self.assertEqual(shlex.split(commands[0]), ['rm', '--', HOSTILE])
        self.assertEqual(shlex.split(commands[1]), ['git', 'checkout', '--', HOSTILE])
