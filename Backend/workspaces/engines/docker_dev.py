"""Local Docker workspace engine. DEV ONLY, never deployed.

Selected by ``WORKSPACE_ENGINE=docker``. It runs one container per user,
``aiaas-ws-<user_id>``, with a named volume of the same name mounted at
``/home/user``, which is where the user's files and packages live. The
container is started with the hardening the compute plan asks for: non-root
user, read-only root filesystem, no capabilities, no new privileges, memory,
CPU and process limits, and no docker socket.

The default image (``workspaces/image/Dockerfile``) is built on this machine by
``manage.py build_workspace_image`` and is never pulled: its name is not ours on
any registry. A container made from an older build is replaced on the next
``ensure``; the volume, and so the user's files, stays.

Availability is gated twice. ``available()`` needs ``settings.DEBUG`` *and* a
``docker`` binary on the PATH, so a deployment (DEBUG off) can never reach this
engine. ``workspaces/engine.py`` checks it before every call.

Host commands are always argv lists, never a shell string. Secret env values
go through the subprocess environment with only ``-e KEY`` on the argv, so a
value never shows in a process list.

A command runs under ``timeout`` inside the container, so it dies when its time
is up (exit code 124). A process it started in the background can outlive it;
``reap`` restarts the container, and runs before any command that carries a
secret.
"""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess

from django.conf import settings

from ..engine import WorkspaceError

DEV_ONLY_MESSAGE = (
    'The docker workspace engine is for local development only and is not available here.'
)
HOME = '/home/user'
DEFAULT_IMAGE = 'aiaas-workspace:latest'
_NOT_BUILT = (
    f'The workspace image {DEFAULT_IMAGE} is not built on this machine. From Backend/, run: '
    'python manage.py build_workspace_image'
)
#: PATH for a command that carries a secret: system folders only, so a program
#: planted in the user's writable home cannot stand in for `git` or `timeout`
#: and read it.
_SYSTEM_PATH = (
    '/opt/cargo/bin:/usr/local/go/bin:/opt/java/openjdk/bin:/opt/maven/bin:/opt/gradle/bin:'
    '/usr/share/dotnet:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
)
_USER = '1000:1000'
_UNREACHABLE = 'Docker is not reachable from the backend.'
_ENV_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
#: Host env keys the docker CLI needs. Never the rest of os.environ.
_HOST_ENV_KEYS = ('PATH', 'SYSTEMROOT', 'USERPROFILE', 'HOME', 'DOCKER_HOST', 'DOCKER_CONFIG')
#: ``$1`` is the path, passed as a positional argument and never interpolated.
_WRITE_SCRIPT = 'mkdir -p "$(dirname "$1")" && cat > "$1"'


def available() -> bool:
    """True only for local development: DEBUG on and a docker binary present."""
    return bool(getattr(settings, 'DEBUG', False)) and shutil.which('docker') is not None


def require_available() -> None:
    if not available():
        raise WorkspaceError(DEV_ONLY_MESSAGE)


def _setting(name: str, default):
    return getattr(settings, name, default)


def _name(ws) -> str:
    return f'aiaas-ws-{ws.user_id}'


def _host_env(extra: dict | None = None) -> dict:
    env = {key: os.environ[key] for key in _HOST_ENV_KEYS if key in os.environ}
    if extra:
        env.update({key: str(value) for key, value in extra.items()})
    return env


def _text(data: bytes | None) -> str:
    return (data or b'').decode('utf-8', errors='replace')


def _last_line(err: bytes | None) -> str:
    lines = [line.strip() for line in _text(err).splitlines() if line.strip()]
    return lines[-1][:200] if lines else ''


def _failed(message: str, err: bytes | None = None) -> WorkspaceError:
    detail = _last_line(err)
    return WorkspaceError(f'{message} {detail}'.strip() if detail else message)


def _no_such(err: bytes | None) -> bool:
    return b'No such' in (err or b'')


def _run_sync(argv: list, *, timeout: int):
    try:
        return subprocess.run(
            argv, capture_output=True, env=_host_env(), timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkspaceError('Docker did not answer in time. Try again in a moment.') from exc
    except OSError as exc:
        raise WorkspaceError(_UNREACHABLE) from exc


async def _run(argv: list, *, env: dict, timeout: float, stdin: bytes | None = None):
    """Run one docker command. Returns (returncode, stdout, stderr).

    On timeout the client is killed and (124, b'', b'Timed out after Ns.') is
    returned, so callers see one shape whether or not the time ran out.
    """
    # A worker thread running `subprocess.run`, not `asyncio.create_subprocess_exec`:
    # on Windows the dev server's loop can be a SelectorEventLoop, which cannot
    # start subprocesses at all (found by a real-docker smoke test, 2026-12-13).
    # `subprocess.run` kills the client itself when the time runs out.
    def call():
        return subprocess.run(
            argv, input=stdin if stdin is not None else b'', capture_output=True,
            env=env, timeout=timeout, check=False,
        )

    try:
        cp = await asyncio.to_thread(call)
    except subprocess.TimeoutExpired:
        return 124, b'', f'Timed out after {timeout}s.'.encode()
    except OSError as exc:
        raise WorkspaceError(_UNREACHABLE) from exc
    return cp.returncode, cp.stdout or b'', cp.stderr or b''


def _image() -> str:
    return _setting('WORKSPACE_DOCKER_IMAGE', DEFAULT_IMAGE)


def _image_id(image: str) -> str | None:
    """The local image's id, or None when this machine does not have it."""
    cp = _run_sync(['docker', 'image', 'inspect', '--format', '{{.Id}}', image], timeout=60)
    if cp.returncode != 0:
        if _no_such(cp.stderr):
            return None
        raise _failed(_UNREACHABLE, cp.stderr)
    return _text(cp.stdout).strip() or None


def _container(name: str) -> tuple[str | None, str]:
    """(state, image id) of the container; (None, '') when it does not exist."""
    cp = _run_sync(
        ['docker', 'inspect', '--format', '{{.State.Status}} {{.Image}}', name], timeout=60,
    )
    if cp.returncode != 0:
        return None, ''
    state, _, image_id = _text(cp.stdout).strip().partition(' ')
    return state or None, image_id


def _job_running(ws) -> bool:
    from workspaces.models import WorkspaceJob

    return WorkspaceJob.objects.filter(workspace=ws, status='running').exists()


def _create_container(ws, name: str) -> None:
    image = _image()
    # Someone else could own this unqualified name on Docker Hub.
    pull = ['--pull', 'never'] if image == DEFAULT_IMAGE else []
    runtime = _setting('WORKSPACE_DOCKER_RUNTIME', '')
    memory = _setting('WORKSPACE_DOCKER_MEMORY', '4g')
    cpus = _setting('WORKSPACE_DOCKER_CPUS', '1')
    pids = int(_setting('WORKSPACE_DOCKER_PIDS', 1024))
    volume = f'{name}:{HOME}'

    # The volume is created empty and owned by root; the user must own /home/user.
    cp = _run_sync(
        ['docker', 'run', '--rm', *pull, '-v', volume, image, 'chown', _USER, HOME], timeout=600,
    )
    if cp.returncode != 0:
        raise _failed('Could not prepare the workspace disk.', cp.stderr)

    argv = [
        'docker', 'run', '-d', '--init', *pull,
        '--name', name,
        '--user', _USER,
        '-e', f'HOME={HOME}',
        # No `-w HOME` here: with the volume still empty, Docker then resets the
        # mount to root:root and the user cannot write. `exec` passes its own `-w`.
        '-v', volume,
        '--read-only',
        '--tmpfs', '/tmp:rw,exec,size=512m',
        '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges',
        '--memory', str(memory),
        '--cpus', str(cpus),
        '--pids-limit', str(pids),
    ]
    if runtime:
        argv += ['--runtime', str(runtime)]
    if getattr(ws, 'egress_policy', 'bridge') == 'none':
        argv += ['--network', 'none']
    argv += [image, 'sleep', 'infinity']
    cp = _run_sync(argv, timeout=600)
    if cp.returncode != 0:
        raise _failed('Could not start the workspace container.', cp.stderr)


def ensure(user):
    """The user's workspace, its container created or started. SYNC."""
    from workspaces.models import Workspace

    ws, _ = Workspace.objects.get_or_create(user=user, defaults={'status': 'creating'})
    name = _name(ws)
    try:
        image_id = _image_id(_image())
        if image_id is None and _image() == DEFAULT_IMAGE:
            raise WorkspaceError(_NOT_BUILT)
        state, built_from = _container(name)
        # A stopped container has no processes, so only a running one can be
        # busy with a job.
        if (state is not None and image_id is not None and built_from != image_id
                and not (state == 'running' and _job_running(ws))):
            # `rm` without `-v`: the named volume, with the user's files, stays.
            cp = _run_sync(['docker', 'rm', '-f', name], timeout=120)
            if cp.returncode != 0:
                raise _failed('Could not replace the old workspace container.', cp.stderr)
            state = None
        if state is None:
            _create_container(ws, name)
        elif state != 'running':
            cp = _run_sync(['docker', 'start', name], timeout=120)
            if cp.returncode != 0:
                raise _failed('Could not start the workspace container.', cp.stderr)
    except WorkspaceError:
        ws.status = 'failed'
        ws.save(update_fields=['status', 'last_active_at'])
        raise
    ws.provider_id = name
    ws.status = 'running'
    ws.save(update_fields=['provider_id', 'status', 'last_active_at'])
    return ws


async def exec(ws, cmd: str, *, cwd: str = '', env: dict | None = None,
               timeout: int = 300, stdin: bytes | None = None) -> dict:
    """Run one command in the container. Returns {exit_code, stdout, stderr}."""
    extra = dict(env or {})
    for key in extra:
        if not _ENV_NAME.fullmatch(key):
            raise WorkspaceError('Environment variable names must be plain letters, digits and underscores.')
    argv = ['docker', 'exec', '-i', '-w', cwd or HOME]
    for key in extra:
        # The value travels in this process's environment, never on the argv.
        argv += ['-e', key]
    # `timeout` inside the container kills the command itself; killing only the
    # `docker exec` client below would leave it running. The client's own
    # limit is a little longer, as a backstop.
    seconds = max(1, int(timeout))
    if extra and _image() == DEFAULT_IMAGE:
        argv += ['-e', f'PATH={_SYSTEM_PATH}']
    argv += [_name(ws), 'timeout', '-k', '5', str(seconds), 'sh', '-c', cmd]
    code, out, err = await _run(argv, env=_host_env(extra), timeout=seconds + 15, stdin=stdin)
    return {'exit_code': code, 'stdout': _text(out), 'stderr': _text(err)}


async def read(ws, path: str) -> bytes:
    code, out, _ = await _run(
        ['docker', 'exec', _name(ws), 'cat', '--', path], env=_host_env(), timeout=60,
    )
    if code != 0:
        raise WorkspaceError(f'Could not read {path}.')
    return out


async def write(ws, path: str, data: bytes) -> None:
    code, _, err = await _run(
        ['docker', 'exec', '-i', _name(ws), 'sh', '-c', _WRITE_SCRIPT, 'sh', path],
        env=_host_env(), timeout=120, stdin=data,
    )
    if code != 0:
        raise WorkspaceError(f'Could not write {path}.')


async def listdir(ws, path: str) -> list:
    """Names in a folder; directories end with '/'."""
    code, out, _ = await _run(
        ['docker', 'exec', _name(ws), 'ls', '-1Ap', '--', path],
        env=_host_env(), timeout=60,
    )
    if code != 0:
        raise WorkspaceError(f'Could not list {path}.')
    return [line for line in _text(out).splitlines() if line]


async def hibernate(ws) -> None:
    """Stop the container. The volume keeps the disk; RAM is lost."""
    code, _, err = await _run(
        ['docker', 'stop', '-t', '5', _name(ws)], env=_host_env(), timeout=60,
    )
    if code != 0 and not _no_such(err):
        raise _failed('Could not pause the workspace.', err)
    ws.status = 'hibernated'


async def reap(ws) -> None:
    """Kill every process left running in the container. The volume survives."""
    code, _, err = await _run(
        ['docker', 'restart', '-t', '1', _name(ws)], env=_host_env(), timeout=60,
    )
    if code != 0:
        raise _failed('Could not stop the processes left running in the workspace.', err)


async def destroy(ws) -> None:
    """Remove the container and its volume."""
    name = _name(ws)
    code, _, err = await _run(['docker', 'rm', '-f', name], env=_host_env(), timeout=60)
    if code != 0 and not _no_such(err):
        raise _failed('Could not remove the workspace container.', err)
    code, _, err = await _run(['docker', 'volume', 'rm', name], env=_host_env(), timeout=60)
    if code != 0 and not _no_such(err):
        raise _failed('Could not remove the workspace disk.', err)
