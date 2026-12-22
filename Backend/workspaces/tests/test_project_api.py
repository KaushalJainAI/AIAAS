"""The workspace project routes: capabilities, list, and clone-from-GitHub.

The engine and GitHub are replaced with fakes that record the order of calls,
so the tests can check the rules that matter: reap runs before a clone that
carries a token, the token travels only in the command's environment, and no
response, row or error ever holds it.
"""
import re
from types import SimpleNamespace
from unittest import mock
from unittest.mock import AsyncMock, MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core.http.throttling import WorkspaceCloneThrottle
from workflow_backend.settings import base
from workspaces import github
from workspaces.engine import WorkspaceError
from workspaces.models import CodeProject, Workspace, WorkspaceJob

TOKEN = 'ghp_FAKE0123456789'
CAPS = '/api/workspaces/capabilities/'
PROJECTS = '/api/workspaces/projects/'
FINAL = '/home/user/projects/api'
TMP_RE = re.compile(r"/home/user/projects/\.clone-[0-9a-f]{32}")
PATH_TAKEN = ('A folder with this name already exists in your workspace. '
              'Choose another project name.')
NOT_FOUND = ('GitHub could not find this repository. If it is private, connect a '
             'GitHub token in Connections first.')
NOT_FOUND_TOKEN = ('GitHub could not find this repository, or your GitHub token '
                   'does not have access to it.')


class ProjectApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('coder', password='x')
        self.other = User.objects.create_user('someone', password='x')
        self.api = APIClient()
        self.api.force_authenticate(user=self.user)

        self.log = []          # ordered record of engine and GitHub calls
        self.exec_calls = []   # every command the engine was asked to run
        self.clone_exit = 0
        self.clone_stderr = ''
        self.clone_error = None
        self.branch_exit = 0
        self.branch_out = 'trunk\n'
        self.token_error = None
        self.engine_available = True
        self.exec_error = None
        self.final_exists = False
        self.move_exit = 0
        self.rm_exit = 0
        self.rm_error = None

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
        if cmd.startswith('test -e '):
            self.log.append('exists')
            return {'exit_code': 0 if self.final_exists else 1, 'stdout': '', 'stderr': ''}
        if cmd.startswith('mv -T -- '):
            self.log.append('move')
            return {'exit_code': self.move_exit, 'stdout': '', 'stderr': ''}
        if cmd.startswith('rm -rf -- '):
            self.log.append('rm')
            if self.rm_error is not None:
                raise self.rm_error
            return {'exit_code': self.rm_exit, 'stdout': '', 'stderr': ''}
        if 'clone --no-tags' in cmd:
            self.log.append('clone')
            if self.clone_error is not None:
                raise self.clone_error
            return {'exit_code': self.clone_exit, 'stdout': '', 'stderr': self.clone_stderr}
        self.log.append('branch')
        return {'exit_code': self.branch_exit, 'stdout': self.branch_out, 'stderr': ''}

    def _post(self, repo_url='https://github.com/acme/api', **extra):
        return self.api.post(PROJECTS, {'repo_url': repo_url, **extra}, format='json')

    def _clone_call(self):
        return next(c for c in self.exec_calls if 'clone --no-tags' in c['cmd'])

    def _tmp(self):
        """The request's own clone folder, read from the clone command."""
        return TMP_RE.search(self._clone_call()['cmd']).group(0)

    def _rm_targets(self):
        return [c['cmd'] for c in self.exec_calls if c['cmd'].startswith('rm -rf -- ')]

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
        self.assertEqual(self.log, ['ensure', 'exists', 'reap', 'clone', 'branch', 'move'])

        clone = self._clone_call()
        self.assertEqual(clone['env'], {'GH_TOKEN': TOKEN})
        self.assertEqual(clone['cwd'], '/home/user')
        self.assertNotIn(TOKEN, clone['cmd'])
        self.assertIn('https://github.com/acme/api.git', clone['cmd'])
        # The clone lands in a request-unique folder; the final name is only the move target.
        tmp = TMP_RE.search(clone['cmd']).group(0)
        self.assertNotIn(FINAL, clone['cmd'])
        self.assertEqual(self.exec_calls[-1]['cmd'], f'mv -T -- {tmp} {FINAL}')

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
        self.assertEqual(self.log, ['ensure', 'exists', 'clone', 'branch', 'move'])
        self.assertIsNone(self._clone_call()['env'])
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

    def test_a_failed_clone_is_a_502_with_detail_and_saves_nothing(self):
        self.clone_exit = 128
        self.clone_stderr = (
            "Cloning into '/home/user/projects/.clone-x'...\n"
            f"fatal: unable to access 'https://x-access-token:{TOKEN}@github.com/acme/api/': "
            'Could not resolve host: github.com\n'
            '\n'
        )
        r = self._post()
        self.assertEqual(r.status_code, 502)
        body = r.json()
        self.assertEqual(body['error'], 'The repository could not be cloned.')
        self.assertIn('Could not resolve host', body['detail'])
        self.assertNotIn(TOKEN, r.content.decode())
        self.assertFalse(CodeProject.objects.exists())

    def test_an_access_failure_with_a_token_is_a_400_with_only_the_error(self):
        for marker in ('Authentication failed', 'could not read Username',
                       'could not read Password', 'Repository not found'):
            with self.subTest(marker=marker):
                self.clone_exit = 128
                self.clone_stderr = f"fatal: {marker} for 'https://github.com/acme/api/'\n"
                r = self._post()
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json(), {'error': NOT_FOUND_TOKEN})
        self.assertFalse(CodeProject.objects.exists())

    def test_an_access_failure_without_a_token_asks_for_one(self):
        self.token_error = 'Connect a GitHub token in Connections first.'
        self.clone_exit = 128
        self.clone_stderr = "fatal: could not read Username for 'https://github.com': No such device\n"
        r = self._post()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json(), {'error': NOT_FOUND})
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

    # --- create: leftover folders ------------------------------------------------

    def test_a_folder_already_in_place_is_a_409_before_any_reap_or_clone(self):
        self.final_exists = True
        r = self._post()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json(), {'error': PATH_TAKEN})
        self.assertEqual(self.log, ['ensure', 'exists'])
        self.assertEqual(self._rm_targets(), [])
        self.assertFalse(CodeProject.objects.exists())

    def test_a_clone_failure_removes_only_the_tmp_folder(self):
        self.clone_exit = 128
        self.clone_stderr = 'fatal: Could not resolve host: github.com\n'
        r = self._post()
        self.assertEqual(r.status_code, 502)
        self.assertEqual(self._rm_targets(), [f'rm -rf -- {self._tmp()}'])
        self.assertNotIn('move', self.log)
        self.assertFalse(CodeProject.objects.exists())

    def test_an_access_failure_also_removes_only_the_tmp_folder(self):
        self.clone_exit = 128
        self.clone_stderr = 'fatal: repository not found\n'
        self.assertEqual(self._post().status_code, 400)
        self.assertEqual(self._rm_targets(), [f'rm -rf -- {self._tmp()}'])

    def test_a_workspace_error_during_the_clone_removes_only_the_tmp_folder(self):
        self.clone_error = WorkspaceError('The engine went away.')
        r = self._post()
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self._rm_targets(), [f'rm -rf -- {self._tmp()}'])
        self.assertNotIn('move', self.log)
        self.assertFalse(CodeProject.objects.exists())

    def test_a_failed_move_is_a_409_and_removes_only_the_tmp_folder(self):
        self.move_exit = 1          # e.g. final is a non-empty folder
        r = self._post()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json(), {'error': PATH_TAKEN})
        self.assertEqual(self._rm_targets(), [f'rm -rf -- {self._tmp()}'])
        self.assertFalse(CodeProject.objects.exists())

    def test_a_duplicate_row_on_save_is_a_409_and_keeps_the_folder(self):
        with patch('workspaces.views._save_project',
                   new=MagicMock(side_effect=IntegrityError('duplicate'))):
            r = self._post()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json(), {'error': 'You already have a project with this name.'})
        self.assertIn('move', self.log)
        self.assertEqual(self._rm_targets(), [])

    def test_any_other_save_error_removes_the_final_folder_and_propagates(self):
        with patch('workspaces.views._save_project',
                   new=MagicMock(side_effect=RuntimeError('db down'))):
            with self.assertRaisesMessage(RuntimeError, 'db down'):
                self._post()
        self.assertEqual(self._rm_targets(), [f'rm -rf -- {FINAL}'])
        self.assertFalse(CodeProject.objects.exists())

    def test_a_failing_cleanup_does_not_change_the_clone_error_response(self):
        self.clone_exit = 128
        self.clone_stderr = 'fatal: Could not resolve host: github.com\n'
        self.rm_error = WorkspaceError('engine unreachable')
        r = self._post()
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json()['error'], 'The repository could not be cloned.')
        self.assertIn('Could not resolve host', r.json()['detail'])

    def test_a_failing_cleanup_does_not_hide_a_save_error(self):
        self.rm_error = WorkspaceError('engine unreachable')
        with patch('workspaces.views._save_project',
                   new=MagicMock(side_effect=RuntimeError('db down'))):
            with self.assertRaisesMessage(RuntimeError, 'db down'):
                self._post()

    # --- create: throttle --------------------------------------------------------

    def test_the_shipped_rate_is_ten_clones_an_hour(self):
        self.assertEqual(base.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['workspace_clone'],
                         '10/hour')

    def test_the_eleventh_clone_in_an_hour_is_a_429_and_listing_is_not_limited(self):
        with mock.patch.dict(WorkspaceCloneThrottle.THROTTLE_RATES,
                             {'workspace_clone': '10/hour'}):
            gets = [self.api.get(PROJECTS).status_code for _ in range(11)]
            # A bad name is refused by the handler, after the throttle has counted it.
            posts = [self._post(name='bad name').status_code for _ in range(11)]
        self.assertEqual(gets, [200] * 11)
        self.assertEqual(posts, [400] * 10 + [429])
        self.assertEqual(self.exec_calls, [])
        self.assertFalse(CodeProject.objects.exists())
