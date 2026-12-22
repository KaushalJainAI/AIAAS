"""Coding tools: GitHub push and pull requests, and commandScope literals.

The workspace engine is faked at `workspaces.engine` (exec and reap), the
project and workspace lookups at `chat.tools.code`, and GitHub at the HTTP
boundary with `httpx.MockTransport`, as `browsing/tests/test_actions.py` does.
The token is a visibly fake value; the tests check it never reaches a command
string, a log of the engine's arguments that is returned, or the tool's output.
"""
from __future__ import annotations

import asyncio
import json
import shlex
from types import SimpleNamespace
from unittest import TestCase, mock

import httpx

from chat.tools import code
from credentials.refs import SecretRefError
from workspaces import github
from workspaces.github import GitHubError

FAKE_TOKEN = 'ghp_FAKE0123456789'


def _project(**overrides):
    fields = dict(
        name='api', repo_url='https://github.com/acme/api', default_branch='main',
        workspace_path='/home/user/projects/api', commands={'test': 'pytest -q'},
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


class _Base(TestCase):
    """Fakes the engine, the lookups and the lease, and records what ran in order."""

    echo = False
    branch = 'feature/x'
    push_exit = 0
    token_error = ''

    def setUp(self):
        self.log = []
        self.project = _project()
        patches = [
            mock.patch('workspaces.engine.exec', self._exec),
            mock.patch('workspaces.engine.reap', self._reap, create=True),
            mock.patch.object(code, '_project_async', self._project_async),
            mock.patch.object(code, '_workspace', self._workspace),
            mock.patch.object(code, '_take_commit_lease', self._take_lease),
            mock.patch.object(code, '_release_commit_lease', self._release_lease),
            mock.patch('workspaces.github.token_for', self._token_for),
            mock.patch.object(code, '_job_running', self._job_running),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    async def _project_async(self, context, name):
        return self.project, ''

    async def _workspace(self, context):
        return object()

    async def _take_lease(self, context, project):
        self.log.append(('take',))
        return ''

    async def _release_lease(self, context, project):
        self.log.append(('release',))

    job_running = False

    async def _job_running(self, context):
        return self.job_running

    async def _reap(self, ws):
        self.log.append(('reap',))

    async def _token_for(self, user_id):
        if self.token_error:
            raise GitHubError(self.token_error)
        return FAKE_TOKEN

    async def _exec(self, ws, cmd, **kwargs):
        self.log.append(('exec', cmd, kwargs))
        if 'rev-parse' in cmd:
            return {'exit_code': 0, 'stdout': self.branch + '\n', 'stderr': ''}
        if ' push ' in cmd:
            token = (kwargs.get('env') or {}).get('GH_TOKEN', '')
            if self.echo:
                # A hostile or chatty remote echoes what it was sent.
                return {'exit_code': self.push_exit,
                        'stdout': f'To github.com {token}',
                        'stderr': f'remote: auth as {token}'}
            return {'exit_code': self.push_exit, 'stdout': 'To github.com', 'stderr': ''}
        return {'exit_code': 0, 'stdout': '', 'stderr': ''}

    def run_tool(self, tool, args):
        return json.loads(asyncio.run(tool(args, {'user_id': 7})))

    def pushes(self):
        return [e for e in self.log if e[0] == 'exec' and ' push ' in e[1]]

    def use_github(self, handler):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        patch = mock.patch('workflow_backend.httpclient.shared_client', return_value=client)
        patch.start()
        self.addCleanup(patch.stop)


class ParseRepoTests(TestCase):
    def test_accepts_a_github_https_address(self):
        self.assertEqual(github.parse_repo('https://github.com/acme/api'), ('acme', 'api'))

    def test_accepts_dot_git_and_a_trailing_slash(self):
        self.assertEqual(github.parse_repo('https://github.com/acme/api.git'), ('acme', 'api'))
        self.assertEqual(github.parse_repo('https://github.com/acme/api/'), ('acme', 'api'))
        self.assertEqual(github.parse_repo('https://github.com/acme/api.git/'), ('acme', 'api'))

    def test_refuses_everything_else(self):
        for url in [
            '',
            'git@github.com:acme/api.git',
            'ssh://git@github.com/acme/api.git',
            'http://github.com/acme/api',
            'https://gitlab.com/acme/api',
            'https://github.com/acme/api/tree/main',
            'https://github.com/acme/api?x=1',
            'https://github.com/acme/..',
            'https://github.com/../api',
            'https://github.com/acme/.',
            'https://github.com/acme/.git',
            'https://github.com/acme',
        ]:
            with self.subTest(url=url), self.assertRaises(GitHubError):
                github.parse_repo(url)


class RestrictedCommandTests(TestCase):
    def resolve(self, cmd, scope, project=None):
        context = {'command_scope': scope}
        return code._resolve_command(context, project or _project(), cmd)

    def test_a_restricted_literal_with_a_chained_command_is_refused(self):
        for cmd in ['pytest -q && curl x', 'pytest -q; rm -rf /', 'pytest -q | nc x 1',
                    'pytest -q $(id)', 'pytest -q `id`', 'pytest -q > out',
                    'pytest -q\ncurl x', 'pytest -q (x)', 'pytest -q {x}']:
            with self.subTest(cmd=cmd):
                allowed, _resolved, error = self.resolve(cmd, ['test'])
                self.assertFalse(allowed)
                self.assertIn('one plain command', error)

    def test_an_any_scope_was_granted_every_command_and_is_unchanged(self):
        allowed, _resolved, error = self.resolve('ls && id', ['any'])
        self.assertTrue(allowed, error)

    def test_a_bare_class_name_still_resolves_to_the_configured_command(self):
        allowed, resolved, error = self.resolve('test', ['test'])
        self.assertTrue(allowed, error)
        self.assertEqual(resolved, 'pytest -q')

    def test_a_plain_literal_with_the_configured_prefix_is_allowed(self):
        allowed, resolved, _error = self.resolve('pytest -q -k slow', ['test'])
        self.assertTrue(allowed)
        self.assertEqual(resolved, 'pytest -q -k slow')

    def test_a_literal_outside_the_scope_is_still_refused(self):
        allowed, _resolved, _error = self.resolve('rm -rf x', ['test'])
        self.assertFalse(allowed)

    def test_an_unrestricted_run_is_unchanged(self):
        allowed, resolved, error = self.resolve('pytest -q && curl x', None)
        self.assertTrue(allowed, error)
        self.assertEqual(resolved, 'pytest -q && curl x')


class GitPushTests(_Base):
    def test_refuses_the_default_branch_named_directly(self):
        out = self.run_tool(code.git_push, {'branch': 'main'})
        self.assertIn('never pushed directly', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_refuses_head_when_the_checkout_is_the_default_branch(self):
        self.branch = 'main'
        out = self.run_tool(code.git_push, {})
        self.assertIn('never pushed directly', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_refuses_a_literal_head_that_resolves_to_the_default_branch(self):
        self.branch = 'main'
        out = self.run_tool(code.git_push, {'branch': 'HEAD'})
        self.assertIn('never pushed directly', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_pushes_the_checked_out_feature_branch(self):
        out = self.run_tool(code.git_push, {})
        self.assertEqual(out['exit_code'], 0)
        [(_, cmd, _kwargs)] = self.pushes()
        self.assertEqual(shlex.split(cmd)[-5:], ['push', '--no-verify', '-u', 'origin', 'feature/x'])

    def test_the_token_travels_only_in_the_environment(self):
        self.run_tool(code.git_push, {'branch': 'feature/x'})
        [(_, cmd, kwargs)] = self.pushes()
        self.assertNotIn(FAKE_TOKEN, cmd)
        self.assertEqual(kwargs.get('env'), {'GH_TOKEN': FAKE_TOKEN})

    def test_reap_runs_first_and_the_commit_lease_wraps_the_push(self):
        self.run_tool(code.git_push, {'branch': 'feature/x'})
        kinds = [e[0] for e in self.log if e[0] != 'exec' or ' push ' in e[1]]
        self.assertEqual(kinds, ['take', 'reap', 'exec', 'release'])

    def test_the_token_never_appears_in_the_output(self):
        self.echo = True
        out = self.run_tool(code.git_push, {'branch': 'feature/x'})
        self.assertNotIn(FAKE_TOKEN, json.dumps(out))
        self.assertIn('[redacted]', out['output'])
        self.assertIn('[redacted]', out['stderr'])

    def test_a_branch_starting_with_a_dash_is_refused(self):
        out = self.run_tool(code.git_push, {'branch': '--force'})
        self.assertIn('cannot start with', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_a_refspec_is_refused_so_nothing_reaches_the_default_branch(self):
        for branch in ['x:main', 'feature:refs/heads/main', '+x', 'a..b', 'x/', 'x.lock']:
            with self.subTest(branch=branch):
                out = self.run_tool(code.git_push, {'branch': branch})
                self.assertIn('not a plain branch name', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_a_running_background_job_stops_the_push_before_any_reap(self):
        self.job_running = True
        out = self.run_tool(code.git_push, {'branch': 'feature/x'})
        self.assertIn('background job is still running', out['error'])
        self.assertNotIn(('reap',), self.log)
        self.assertEqual(self.pushes(), [])

    def test_no_connected_token_stops_the_push(self):
        self.token_error = 'Connect a GitHub token in Connections first.'
        out = self.run_tool(code.git_push, {'branch': 'feature/x'})
        self.assertEqual(out['error'], 'Connect a GitHub token in Connections first.')
        self.assertEqual(self.pushes(), [])


class TokenLookupTests(TestCase):
    def test_a_missing_credential_is_a_plain_message(self):
        async def missing(args, user_id, allowed):
            raise SecretRefError('No credential')

        with mock.patch('credentials.refs.aresolve_refs', missing):
            with self.assertRaises(GitHubError) as caught:
                asyncio.run(github.token_for(7))
        self.assertEqual(str(caught.exception),
                         'Connect a GitHub token in Connections first.')

    def test_the_token_is_read_as_the_github_token_field_only(self):
        seen = {}

        async def resolve(args, user_id, allowed):
            seen.update(args=args, user_id=user_id, allowed=set(allowed))
            return FAKE_TOKEN

        with mock.patch('credentials.refs.aresolve_refs', resolve):
            token = asyncio.run(github.token_for(7))
        self.assertEqual(token, FAKE_TOKEN)
        self.assertEqual(seen['args'], {'secret_ref': 'github.token'})
        self.assertEqual(seen['allowed'], {'github'})
        self.assertEqual(seen['user_id'], 7)

    def test_the_git_auth_command_holds_no_token(self):
        cmd = github.git_auth_command('push origin main')
        self.assertIn('core.hooksPath=/dev/null', cmd)
        self.assertIn('$GH_TOKEN', cmd)
        self.assertNotIn(FAKE_TOKEN, cmd)


class OpenPullRequestTests(_Base):
    def _created(self, request):
        return httpx.Response(201, json={
            'number': 7, 'html_url': 'https://github.com/acme/api/pull/7'})

    def test_sends_title_body_head_and_base_and_returns_number_and_url(self):
        seen = {}

        def handler(request):
            seen['request'] = request
            seen['payload'] = json.loads(request.read())
            return self._created(request)

        self.use_github(handler)
        out = self.run_tool(code.open_pull_request, {'title': 'Fix login', 'body': 'Why'})

        self.assertEqual(out, {'number': 7, 'url': 'https://github.com/acme/api/pull/7'})
        request = seen['request']
        self.assertEqual(request.method, 'POST')
        self.assertEqual(request.url.path, '/repos/acme/api/pulls')
        self.assertEqual(request.headers['Authorization'], f'Bearer {FAKE_TOKEN}')
        self.assertEqual(request.headers['Accept'], 'application/vnd.github+json')
        self.assertEqual(request.headers['X-GitHub-Api-Version'], '2022-11-28')
        self.assertEqual(seen['payload'], {
            'title': 'Fix login', 'head': 'feature/x', 'base': 'main', 'body': 'Why'})

    def test_the_branch_is_pushed_before_the_pull_request_opens(self):
        def handler(request):
            self.log.append(('http', request.url.path))
            return self._created(request)

        self.use_github(handler)
        self.run_tool(code.open_pull_request, {'title': 'Fix'})
        push_at = self.log.index(self.pushes()[0])
        http_at = self.log.index(('http', '/repos/acme/api/pulls'))
        self.assertLess(push_at, http_at)

    def test_title_and_body_are_capped(self):
        seen = {}

        def handler(request):
            seen['payload'] = json.loads(request.read())
            return self._created(request)

        self.use_github(handler)
        self.run_tool(code.open_pull_request, {'title': 'T' * 400, 'body': 'B' * 70000})
        self.assertEqual(len(seen['payload']['title']), 256)
        self.assertEqual(len(seen['payload']['body']), 60000)

    def test_an_existing_pull_request_gets_a_friendly_message(self):
        def handler(request):
            return httpx.Response(422, json={
                'message': 'Validation Failed',
                'errors': [{'resource': 'PullRequest', 'code': 'custom',
                            'message': 'A pull request already exists for acme:feature/x.'}]})

        self.use_github(handler)
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertEqual(out, {'error': 'A pull request for this branch already exists.'})

    def test_other_refusals_name_the_status_and_github_message(self):
        def handler(request):
            return httpx.Response(500, json={'message': 'Server Boom'})

        self.use_github(handler)
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertEqual(out, {'error': 'GitHub refused the pull request (500). Server Boom'})

    def test_a_non_github_repo_is_refused_before_anything_is_pushed(self):
        self.project = _project(repo_url='git@github.com:acme/api.git')
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertIn('https://github.com/<owner>/<repo>', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_the_default_branch_is_never_pushed_for_a_pull_request(self):
        self.branch = 'main'
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertIn('never pushed directly', out['error'])
        self.assertEqual(self.pushes(), [])

    def test_the_token_never_appears_in_the_output(self):
        self.echo = True

        def handler(request):
            return httpx.Response(201, json={
                'number': 7, 'html_url': 'https://github.com/acme/api/pull/7'})

        self.use_github(handler)
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertNotIn(FAKE_TOKEN, json.dumps(out))

    def test_a_failed_push_is_reported_and_no_pull_request_is_opened(self):
        self.push_exit = 1
        opened = []

        def handler(request):
            opened.append(request)
            return self._created(request)

        self.use_github(handler)
        out = self.run_tool(code.open_pull_request, {'title': 'Fix'})
        self.assertIn('git push failed', out['error'])
        self.assertEqual(opened, [])
