"""The workspace project routes: capabilities, list, and clone-from-GitHub.

The engine and GitHub are replaced with fakes that record the order of calls,
so the tests can check the rules that matter: reap runs before a clone that
carries a token, the token travels only in the command's environment, and no
response, row or error ever holds it.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from workspaces import github
from workspaces.engine import WorkspaceError
from workspaces.models import CodeProject, Workspace, WorkspaceJob

TOKEN = 'ghp_FAKE0123456789'
CAPS = '/api/workspaces/capabilities/'
PROJECTS = '/api/workspaces/projects/'


class ProjectApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('coder', password='x')
        self.other = User.objects.create_user('someone', password='x')
        self.api = APIClient()
        self.api.force_authenticate(user=self.user)

        self.log = []          # ordered record of engine and GitHub calls
        self.exec_calls = []   # every command the engine was asked to run
        self.clone_exit = 0
        self.clone_stderr = ''
        self.branch_exit = 0
        self.branch_out = 'trunk\n'
        self.token_error = None
        self.engine_available = True
        self.exec_error = None

        self._patch('workspaces.engine.workspace_available',
                    MagicMock(side_effect=lambda: self.engine_available))
        self._patch('workspaces.engine.ensure', MagicMock(side_effect=self._ensure))
        self._patch('workspaces.engine.reap', AsyncMock(side_effect=self._reap))
        self._patch('workspaces.engine.exec', self._exec)
        self._patch('workspaces.github.token_for', AsyncMock(side_effect=self._token_for))

    def _patch(self, target, new):
        p = patch(target, new=new)
        p.start()
        self.addCleanup(p.stop)

    # --- fakes -------------------------------------------------------------

    def _ensure(self, user):
        self.log.append('ensure')
        return SimpleNamespace(user_id=user.id)

    def _reap(self, ws):
        self.log.append('reap')

    async def _token_for(self, user_id):
        if self.token_error is not None:
            raise github.GitHubError(self.token_error)
        return TOKEN

    async def _exec(self, ws, cmd, *, cwd='', env=None, timeout=300, stdin=None):
        self.exec_calls.append({'cmd': cmd, 'cwd': cwd, 'env': env})
        if self.exec_error is not None:
            raise self.exec_error
        if 'clone' in cmd:
            self.log.append('clone')
            return {'exit_code': self.clone_exit, 'stdout': '', 'stderr': self.clone_stderr}
        self.log.append('branch')
        return {'exit_code': self.branch_exit, 'stdout': self.branch_out, 'stderr': ''}

    def _post(self, repo_url='https://github.com/acme/api', **extra):
        return self.api.post(PROJECTS, {'repo_url': repo_url, **extra}, format='json')

    # --- capabilities --------------------------------------------------------

    @override_settings(WORKSPACE_ENGINE='docker')
    def test_capabilities_when_an_engine_is_configured(self):
        self.engine_available = True
        r = self.api.get(CAPS)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'available': True, 'engine': 'docker'})

    @override_settings(WORKSPACE_ENGINE='none')
    def test_capabilities_when_no_engine(self):
        self.engine_available = False
        r = self.api.get(CAPS)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'available': False, 'engine': 'none'})

    def test_capabilities_needs_a_login(self):
        r = APIClient().get(CAPS)
        self.assertIn(r.status_code, (401, 403))

    # --- list ----------------------------------------------------------------

    def test_list_shows_only_my_projects_newest_first(self):
        for name in ('first', 'second'):
            CodeProject.objects.create(user=self.user, name=name, workspace_path=f'/x/{name}')
        CodeProject.objects.create(user=self.other, name='theirs', workspace_path='/x/theirs')
        r = self.api.get(PROJECTS)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual([p['name'] for p in body['results']], ['second', 'first'])
        self.assertFalse(body['truncated'])
        self.assertEqual(set(body['results'][0]),
                         {'id', 'name', 'repo_url', 'default_branch', 'workspace_path'})

    def test_list_is_capped_at_100(self):
        CodeProject.objects.bulk_create([
            CodeProject(user=self.user, name=f'p{i:03d}', workspace_path=f'/x/p{i}')
            for i in range(101)
        ])
        body = self.api.get(PROJECTS).json()
        self.assertEqual(len(body['results']), 100)
        self.assertTrue(body['truncated'])
        self.assertEqual(body['results'][0]['name'], 'p100')

    def test_list_needs_a_login(self):
        self.assertIn(APIClient().get(PROJECTS).status_code, (401, 403))

    # --- create: validation ----------------------------------------------------

    def test_a_non_github_url_is_refused(self):
        r = self._post('https://gitlab.com/acme/api')
        self.assertEqual(r.status_code, 400)
        self.assertIn('GitHub', r.json()['error'])
        self.assertEqual(self.exec_calls, [])
        self.assertFalse(CodeProject.objects.exists())

    def test_bad_names_are_refused(self):
        for bad in ('../x', 'x\n', '-lead', 'a' * 101, 'has space'):
            with self.subTest(name=bad):
                r = self._post(name=bad)
                self.assertEqual(r.status_code, 400)
        self.assertEqual(self.exec_calls, [])
        self.assertFalse(CodeProject.objects.exists())

    def test_a_duplicate_name_is_a_conflict(self):
        CodeProject.objects.create(user=self.user, name='api', workspace_path='/x/api')
        r = self._post()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.exec_calls, [])

    def test_no_engine_is_a_503_with_the_fixed_message(self):
        self.engine_available = False
        r = self._post()
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json(),
                         {'error': 'No workspace engine is configured on this platform.'})
        self.assertEqual(self.exec_calls, [])

    # --- create: clone -----------------------------------------------------------

    def test_with_a_token_the_workspace_is_reaped_before_the_clone(self):
        r = self._post()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.log, ['ensure', 'reap', 'clone', 'branch'])

        clone = self.exec_calls[0]
        self.assertEqual(clone['env'], {'GH_TOKEN': TOKEN})
        self.assertEqual(clone['cwd'], '/home/user')
        self.assertNotIn(TOKEN, clone['cmd'])
        self.assertIn('https://github.com/acme/api.git', clone['cmd'])
        self.assertIn('/home/user/projects/api', clone['cmd'])

        row = CodeProject.objects.get(user=self.user)
        self.assertEqual(r.json(), {
            'id': row.id,
            'name': 'api',
            'repo_url': 'https://github.com/acme/api',
            'default_branch': 'trunk',
            'workspace_path': '/home/user/projects/api',
        })
        self.assertEqual(row.github_secret_ref, 'github.token')
        self.assertEqual(row.default_branch, 'trunk')
        for value in (row.name, row.repo_url, row.default_branch,
                      row.workspace_path, row.github_secret_ref):
            self.assertNotIn(TOKEN, value)
        self.assertNotIn(TOKEN, r.content.decode())

    def test_without_a_token_there_is_no_reap_and_no_env(self):
        self.token_error = 'Connect a GitHub token in Connections first.'
        self.branch_exit = 1          # symbolic-ref fails: fall back to main
        r = self._post('https://github.com/acme/web', name='site')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.log, ['ensure', 'clone', 'branch'])
        self.assertIsNone(self.exec_calls[0]['env'])
        self.assertNotIn('reap', self.log)
        row = CodeProject.objects.get(user=self.user)
        self.assertEqual(row.name, 'site')
        self.assertEqual(row.repo_url, 'https://github.com/acme/web')
        self.assertEqual(row.github_secret_ref, '')
        self.assertEqual(row.default_branch, 'main')

    def test_a_running_job_blocks_a_clone_that_carries_a_token(self):
        ws = Workspace.objects.create(user=self.user)
        WorkspaceJob.objects.create(workspace=ws, user=self.user, name='build', cmd='make')
        r = self._post()
        self.assertEqual(r.status_code, 409)
        self.assertNotIn('reap', self.log)
        self.assertNotIn('ensure', self.log)
        self.assertEqual(self.exec_calls, [])
        self.assertFalse(CodeProject.objects.exists())

    def test_a_running_job_does_not_block_a_clone_without_a_token(self):
        self.token_error = 'Connect a GitHub token in Connections first.'
        ws = Workspace.objects.create(user=self.user)
        WorkspaceJob.objects.create(workspace=ws, user=self.user, name='build', cmd='make')
        r = self._post()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn('reap', self.log)

    def test_a_failed_clone_is_a_502_and_saves_nothing(self):
        self.clone_exit = 128
        self.clone_stderr = (
            "Cloning into '/home/user/projects/api'...\n"
            f"fatal: Authentication failed for 'https://x-access-token:{TOKEN}@github.com/'\n"
            '\n'
        )
        r = self._post()
        self.assertEqual(r.status_code, 502)
        body = r.json()
        self.assertEqual(body['error'], 'The repository could not be cloned.')
        self.assertIn('Authentication failed', body['detail'])
        self.assertNotIn(TOKEN, r.content.decode())
        self.assertFalse(CodeProject.objects.exists())

    def test_the_failure_detail_is_cut_to_300_characters(self):
        self.clone_exit = 128
        self.clone_stderr = 'fatal: ' + 'x' * 500 + '\n'
        body = self._post().json()
        self.assertLessEqual(len(body['detail']), 300)

    def test_a_workspace_error_is_a_503_and_its_text_is_redacted(self):
        self.exec_error = WorkspaceError(f'The engine echoed {TOKEN} back.')
        r = self._post()
        self.assertEqual(r.status_code, 503)
        self.assertNotIn(TOKEN, r.content.decode())
        self.assertIn('[redacted]', r.json()['error'])
        self.assertFalse(CodeProject.objects.exists())

    def test_create_needs_a_login(self):
        r = APIClient().post(PROJECTS, {'repo_url': 'https://github.com/acme/api'},
                             format='json')
        self.assertIn(r.status_code, (401, 403))
        self.assertEqual(self.exec_calls, [])
