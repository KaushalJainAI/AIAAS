"""The docker dev engine, with no docker: subprocess and shutil.which are patched.

Covers availability gating, the hardened `docker run` argv, secrets passed by
name (value in the subprocess env only), the exec timeout, the write path as a
positional argument, and reap.
"""
import asyncio
import subprocess
from io import StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from workspaces import engine
from workspaces.engine import WorkspaceError
from workspaces.engines import docker_dev
from workspaces.models import Workspace, WorkspaceJob

DEV_MSG = 'The docker workspace engine is for local development only and is not available here.'
NONE_MSG = 'No workspace engine is configured on this platform.'
WHICH = 'workspaces.engines.docker_dev.shutil.which'
SYNC_RUN = 'workspaces.engines.docker_dev.subprocess.run'
#: Async calls also go through `subprocess.run`, on a worker thread.
ASYNC_EXEC = SYNC_RUN
FAKE_TOKEN = 'FAKE-GH-TOKEN-0123456789'


class FakeProc:
    """What one docker call returns: records stdin; `hang` runs out of time."""

    def __init__(self, returncode=0, stdout=b'', stderr=b'', hang=False):
        self.returncode = returncode
        self._result = (stdout, stderr)
        self._hang = hang
        self.input = None
        self.killed = False


def _async_exec(proc):
    """A `subprocess.run` replacement for the async calls; records (argv, kwargs)."""
    calls = []

    def run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        proc.input = kwargs.get('input')
        if proc._hang:
            # `subprocess.run` kills the child when its timeout passes.
            proc.killed = True
            raise subprocess.TimeoutExpired(argv, kwargs.get('timeout'))
        return MagicMock(returncode=proc.returncode, stdout=proc._result[0],
                         stderr=proc._result[1])

    return run, calls


def _sync_result(returncode=0, stdout=b'', stderr=b''):
    return MagicMock(returncode=returncode, stdout=stdout, stderr=stderr)


DOCKER_ON = override_settings(DEBUG=True, WORKSPACE_ENGINE='docker')

IMAGE_ID = 'sha256:' + 'a' * 64
OLD_ID = 'sha256:' + 'b' * 64


def _image_found(image_id=IMAGE_ID):
    return _sync_result(stdout=f'{image_id}\n'.encode())


def _image_missing():
    return _sync_result(returncode=1, stderr=b'Error response from daemon: No such image: x')


def _container_is(state, image_id=IMAGE_ID):
    return _sync_result(stdout=f'{state} {image_id}\n'.encode())


@DOCKER_ON
class DockerEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username='ws-dev')
        self.ws = SimpleNamespace(user_id=self.user.id, egress_policy='bridge')
        which = patch(WHICH, return_value='/usr/bin/docker')
        which.start()
        self.addCleanup(which.stop)

    # --- availability ---------------------------------------------------

    def test_unavailable_when_debug_is_off(self):
        with override_settings(DEBUG=False):
            self.assertFalse(engine.workspace_available())
            with self.assertRaisesMessage(WorkspaceError, DEV_MSG):
                engine.ensure(self.user)

    def test_unavailable_when_docker_binary_is_missing(self):
        with patch(WHICH, return_value=None):
            self.assertFalse(engine.workspace_available())
            with self.assertRaisesMessage(WorkspaceError, DEV_MSG):
                engine.ensure(self.user)
            with self.assertRaisesMessage(WorkspaceError, DEV_MSG):
                asyncio.run(engine.exec(self.ws, 'true'))

    def test_available_with_debug_and_binary(self):
        self.assertTrue(engine.workspace_available())

    def test_none_still_raises_the_original_message(self):
        with override_settings(WORKSPACE_ENGINE='none'):
            self.assertFalse(engine.workspace_available())
            with self.assertRaisesMessage(WorkspaceError, NONE_MSG):
                engine.ensure(self.user)
            with self.assertRaisesMessage(WorkspaceError, NONE_MSG):
                asyncio.run(engine.reap(self.ws))

    # --- ensure: the hardened run ---------------------------------------

    @override_settings(WORKSPACE_DOCKER_IMAGE='python:3.12-bookworm',
                       WORKSPACE_DOCKER_RUNTIME='', WORKSPACE_DOCKER_MEMORY='2g',
                       WORKSPACE_DOCKER_CPUS='1', WORKSPACE_DOCKER_PIDS=256)
    def test_ensure_builds_the_hardened_run_argv(self):
        name = f'aiaas-ws-{self.user.id}'
        # image present, container missing, then the chown run and the real run.
        results = [_image_found(), _sync_result(returncode=1), _sync_result(), _sync_result()]
        with patch(SYNC_RUN, side_effect=results) as run:
            ws = engine.ensure(self.user)

        self.assertEqual(run.call_args_list[0].args[0][:3], ['docker', 'image', 'inspect'])
        inspect_argv = run.call_args_list[1].args[0]
        self.assertEqual(inspect_argv[:2], ['docker', 'inspect'])
        self.assertIn(name, inspect_argv)

        chown_argv = run.call_args_list[2].args[0]
        self.assertEqual(
            chown_argv,
            ['docker', 'run', '--rm', '-v', f'{name}:/home/user',
             'python:3.12-bookworm', 'chown', '1000:1000', '/home/user'],
        )

        argv = run.call_args_list[3].args[0]
        self.assertEqual(argv[:2], ['docker', 'run'])
        # A configured image of the operator's own may be pulled, as before.
        self.assertNotIn('--pull', argv)
        self.assertEqual(argv[argv.index('--name') + 1], name)
        self.assertEqual(argv[argv.index('--user') + 1], '1000:1000')
        self.assertIn('--read-only', argv)
        self.assertEqual(argv[argv.index('--cap-drop') + 1], 'ALL')
        self.assertIn('no-new-privileges', argv)
        self.assertEqual(argv[argv.index('--pids-limit') + 1], '256')
        self.assertEqual(argv[argv.index('--memory') + 1], '2g')
        self.assertEqual(argv[argv.index('--cpus') + 1], '1')
        self.assertEqual(argv[argv.index('-v') + 1], f'{name}:/home/user')
        self.assertNotIn('--runtime', argv)
        # `-w` on the create call leaves the empty volume owned by root (real-docker find).
        self.assertNotIn('-w', argv)
        self.assertEqual(argv[-3:], ['python:3.12-bookworm', 'sleep', 'infinity'])
        self.assertFalse(any('docker.sock' in part for part in argv))
        self.assertFalse(any(part.startswith('--privileged') for part in argv))

        self.assertEqual(ws.provider_id, name)
        self.assertEqual(ws.status, 'running')

    @override_settings(WORKSPACE_DOCKER_RUNTIME='runsc')
    def test_ensure_adds_the_gvisor_runtime_when_set(self):
        results = [_image_found(), _sync_result(returncode=1), _sync_result(), _sync_result()]
        with patch(SYNC_RUN, side_effect=results) as run:
            engine.ensure(self.user)
        argv = run.call_args_list[3].args[0]
        self.assertEqual(argv[argv.index('--runtime') + 1], 'runsc')

    def test_ensure_starts_a_stopped_container_instead_of_creating(self):
        results = [_image_found(), _container_is('exited'), _sync_result()]
        with patch(SYNC_RUN, side_effect=results) as run:
            engine.ensure(self.user)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args_list[2].args[0][:2], ['docker', 'start'])

    # --- the default image -----------------------------------------------

    def test_missing_default_image_says_how_to_build_it_and_creates_nothing(self):
        with patch(SYNC_RUN, side_effect=[_image_missing()]) as run:
            with self.assertRaisesMessage(WorkspaceError, 'python manage.py build_workspace_image'):
                engine.ensure(self.user)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(Workspace.objects.get(user=self.user).status, 'failed')

    def test_a_docker_error_is_not_reported_as_a_missing_image(self):
        broken = _sync_result(returncode=1, stderr=b'Cannot connect to the Docker daemon')
        with patch(SYNC_RUN, side_effect=[broken]):
            with self.assertRaisesMessage(WorkspaceError, 'Docker is not reachable'):
                engine.ensure(self.user)

    def test_the_default_image_is_never_pulled(self):
        results = [_image_found(), _sync_result(returncode=1), _sync_result(), _sync_result()]
        with patch(SYNC_RUN, side_effect=results) as run:
            engine.ensure(self.user)
        for call in run.call_args_list[2:]:
            argv = call.args[0]
            self.assertEqual(argv[argv.index('--pull') + 1], 'never')
            self.assertIn('aiaas-workspace:latest', argv)

    def test_default_limits(self):
        results = [_image_found(), _sync_result(returncode=1), _sync_result(), _sync_result()]
        with patch(SYNC_RUN, side_effect=results) as run:
            engine.ensure(self.user)
        argv = run.call_args_list[3].args[0]
        self.assertEqual(argv[argv.index('--memory') + 1], '4g')
        self.assertEqual(argv[argv.index('--pids-limit') + 1], '1024')

    # --- a rebuilt image -------------------------------------------------

    def test_a_changed_image_replaces_the_container_and_keeps_the_volume(self):
        for state in ('running', 'exited'):
            results = [_image_found(), _container_is(state, OLD_ID), _sync_result(),
                       _sync_result(), _sync_result()]
            with patch(SYNC_RUN, side_effect=results) as run:
                engine.ensure(self.user)
            argvs = [call.args[0] for call in run.call_args_list]
            self.assertEqual(argvs[2], ['docker', 'rm', '-f', f'aiaas-ws-{self.user.id}'])
            self.assertEqual(argvs[4][:3], ['docker', 'run', '-d'])
            self.assertFalse(any(argv[:2] == ['docker', 'volume'] for argv in argvs))

    def test_a_running_job_keeps_the_old_container(self):
        ws = Workspace.objects.create(user=self.user)
        WorkspaceJob.objects.create(workspace=ws, user=self.user, name='build', cmd='make')
        results = [_image_found(), _container_is('running', OLD_ID)]
        with patch(SYNC_RUN, side_effect=results) as run:
            engine.ensure(self.user)
        self.assertEqual(run.call_count, 2)

    def test_secret_commands_look_only_in_system_folders(self):
        create, calls = _async_exec(FakeProc())
        with patch(ASYNC_EXEC, new=create):
            asyncio.run(engine.exec(self.ws, 'true', env={'GH_TOKEN': FAKE_TOKEN}))
            asyncio.run(engine.exec(self.ws, 'true'))
        pinned = [part for part in calls[0][0] if part.startswith('PATH=')]
        self.assertEqual(len(pinned), 1)
        self.assertNotIn('/home/', pinned[0])
        self.assertFalse(any(part.startswith('PATH=') for part in calls[1][0]))

    # --- exec: secrets by name only --------------------------------------

    def test_exec_puts_the_secret_name_on_argv_and_the_value_in_env(self):
        proc = FakeProc(stdout=b'ok\n')
        create, calls = _async_exec(proc)
        with patch(ASYNC_EXEC, new=create):
            result = asyncio.run(
                engine.exec(self.ws, 'echo "$GH_TOKEN"', env={'GH_TOKEN': FAKE_TOKEN}),
            )

        argv, kwargs = calls[0]
        self.assertIn('GH_TOKEN', argv)
        self.assertEqual(argv[argv.index('GH_TOKEN') - 1], '-e')
        self.assertFalse(any(FAKE_TOKEN in part for part in argv))
        self.assertEqual(kwargs['env']['GH_TOKEN'], FAKE_TOKEN)
        self.assertNotIn('shell', kwargs)
        # The command dies inside the container when its time is up.
        self.assertEqual(
            argv[-7:], ['timeout', '-k', '5', '300', 'sh', '-c', 'echo "$GH_TOKEN"'])
        self.assertEqual(result, {'exit_code': 0, 'stdout': 'ok\n', 'stderr': ''})

    def test_exec_host_env_is_minimal(self):
        create, calls = _async_exec(FakeProc())
        with patch(ASYNC_EXEC, new=create):
            asyncio.run(engine.exec(self.ws, 'true'))
        host_env = calls[0][1]['env']
        allowed = {'PATH', 'SYSTEMROOT', 'USERPROFILE', 'HOME', 'DOCKER_HOST', 'DOCKER_CONFIG'}
        self.assertTrue(set(host_env) <= allowed)

    def test_exec_refuses_an_env_name_that_is_not_an_identifier(self):
        with self.assertRaises(WorkspaceError):
            asyncio.run(engine.exec(self.ws, 'true', env={'BAD -e x': '1'}))

    def test_exec_timeout_returns_124(self):
        proc = FakeProc(hang=True)
        create, _ = _async_exec(proc)
        # The client-side backstop: `_run` kills a docker client that hangs.
        with patch(ASYNC_EXEC, new=create):
            code, out, err = asyncio.run(
                docker_dev._run(['docker', 'exec'], env={}, timeout=0.01))
        self.assertEqual(code, 124)
        self.assertEqual(out, b'')
        self.assertIn(b'Timed out after', err)
        self.assertTrue(proc.killed)

    # --- file I/O --------------------------------------------------------

    def test_write_passes_the_path_as_a_positional_argument(self):
        path = '/home/user/a b.txt; rm -rf /'
        proc = FakeProc()
        create, calls = _async_exec(proc)
        with patch(ASYNC_EXEC, new=create):
            asyncio.run(engine.write(self.ws, path, b'hello'))
        argv = calls[0][0]
        self.assertEqual(argv[-2:], ['sh', path])
        script = argv[argv.index('-c') + 1]
        self.assertNotIn(path, script)
        self.assertEqual(proc.input, b'hello')

    def test_read_failure_gives_the_model_message(self):
        create, _ = _async_exec(FakeProc(returncode=1, stderr=b'cat: no such file'))
        with patch(ASYNC_EXEC, new=create):
            with self.assertRaisesMessage(WorkspaceError, 'Could not read /home/user/x.'):
                asyncio.run(engine.read(self.ws, '/home/user/x'))

    def test_listdir_returns_names_with_directories_marked(self):
        create, calls = _async_exec(FakeProc(stdout=b'src/\nREADME.md\n'))
        with patch(ASYNC_EXEC, new=create):
            names = asyncio.run(engine.listdir(self.ws, '/home/user/project'))
        self.assertEqual(names, ['src/', 'README.md'])
        self.assertEqual(calls[0][0][-4:], ['ls', '-1Ap', '--', '/home/user/project'])

    # --- lifecycle -------------------------------------------------------

    def test_reap_restarts_the_container(self):
        create, calls = _async_exec(FakeProc())
        with patch(ASYNC_EXEC, new=create):
            asyncio.run(engine.reap(self.ws))
        argv = calls[0][0]
        self.assertEqual(argv[:2], ['docker', 'restart'])
        self.assertEqual(argv[-1], f'aiaas-ws-{self.user.id}')

    def test_destroy_ignores_containers_already_gone(self):
        create, calls = _async_exec(FakeProc(returncode=1, stderr=b'Error: No such container'))
        with patch(ASYNC_EXEC, new=create):
            asyncio.run(engine.destroy(self.ws))
        self.assertEqual(calls[0][0][:3], ['docker', 'rm', '-f'])
        self.assertEqual(calls[1][0][:3], ['docker', 'volume', 'rm'])


@DOCKER_ON
class BuildImageCommandTests(TestCase):
    def test_without_docker_it_says_what_is_needed(self):
        with patch(WHICH, return_value=None):
            with self.assertRaisesMessage(CommandError, 'Docker installed'):
                call_command('build_workspace_image')

    def test_builds_the_default_tag_from_the_image_folder_alone(self):
        with patch(WHICH, return_value='/usr/bin/docker'), \
                patch(SYNC_RUN, return_value=_sync_result()) as run:
            call_command('build_workspace_image', stdout=StringIO())
        argv = run.call_args.args[0]
        self.assertEqual(argv[:4], ['docker', 'build', '-t', 'aiaas-workspace:latest'])
        self.assertTrue(argv[4].replace('\\', '/').endswith('workspaces/image'))
        self.assertNotIn('shell', run.call_args.kwargs)
