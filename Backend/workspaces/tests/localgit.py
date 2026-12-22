"""A workspace engine that is this machine: real `sh` and `git` in a temp folder.

Only GitHub itself is substituted: the fetch from github.com reads a local bare
repository instead, and the push command is recorded, not run.
"""
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

SH = shutil.which('sh') or next(
    (p for p in (r'C:\Program Files\Git\bin\sh.exe',) if os.path.exists(p)), None)
GIT = shutil.which('git')


def git(cwd, *args) -> str:
    env = {**os.environ, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.com',
           'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.com'}
    return subprocess.run(
        ['git', *args], cwd=cwd, env=env, check=True, capture_output=True,
        text=True).stdout


def make_repos(root: Path, files: dict) -> tuple[Path, Path]:
    """A bare "GitHub" repo holding `files` on main, and a clone of it."""
    remote, seed, project = root / 'remote.git', root / 'seed', root / 'project'
    git(root, 'init', '-q', '--bare', '-b', 'main', str(remote))
    git(root, 'init', '-q', '-b', 'main', str(seed))
    for name, content in files.items():
        (seed / name).parent.mkdir(parents=True, exist_ok=True)
        (seed / name).write_bytes(content.encode())
    git(seed, 'add', '-A')
    git(seed, 'commit', '-qm', 'start')
    git(seed, 'push', '-q', str(remote), 'main')
    git(root, 'clone', '-q', str(remote), str(project))
    return remote, project


class LocalEngine:
    def __init__(self, remote: Path, github_url: str = 'https://github.com/acme/api.git'):
        self.remote, self.github_url = remote.as_posix(), github_url
        self.commands: list[dict] = []
        self.pushed: list[dict] = []
        self.reaped = 0
        #: Command text -> result, checked first (to fake install or a failure).
        self.fake: dict = {}
        #: Command text -> callable(cwd) run in place of the command.
        self.scripts: dict = {}

    def ensure(self, user):
        return SimpleNamespace(user_id=user.id)

    async def reap(self, ws):
        self.reaped += 1

    async def exec(self, ws, cmd, *, cwd='', env=None, timeout=300, stdin=None):
        self.commands.append({'cmd': cmd, 'cwd': cwd, 'env': dict(env or {})})
        if ' push ' in cmd:
            temp = cmd.split(' -C ')[1].split()[0]
            config = self._run(f'git -C {temp} config --local --list', cwd, None, None)
            self.pushed.append({'cmd': cmd, 'config': config['stdout'],
                                'env': dict(env or {})})
            return {'exit_code': 0, 'stdout': '', 'stderr': ''}
        if cmd in self.scripts:
            self.scripts[cmd](cwd)
            return {'exit_code': 0, 'stdout': '', 'stderr': ''}
        if cmd in self.fake:
            return self.fake[cmd]
        if ' remote add ' not in cmd:
            cmd = cmd.replace(self.github_url, self.remote)
        return self._run(cmd, cwd, env, stdin)

    def _run(self, cmd, cwd, env, stdin):
        done = subprocess.run(
            [SH, '-c', cmd], cwd=cwd or None, env={**os.environ, **(env or {})},
            input=stdin if stdin is not None else b'', capture_output=True, timeout=60)
        return {'exit_code': done.returncode,
                'stdout': done.stdout.decode('utf-8', 'replace'),
                'stderr': done.stderr.decode('utf-8', 'replace')}

    async def read(self, ws, path):
        from workspaces.engine import WorkspaceError
        try:
            return Path(path).read_bytes()
        except OSError:
            raise WorkspaceError(f'Could not read {path}.')

    async def write(self, ws, path, data):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def listdir(self, ws, path):
        from workspaces.engine import WorkspaceError
        try:
            return [e.name + ('/' if e.is_dir() else '') for e in Path(path).iterdir()]
        except OSError:
            raise WorkspaceError(f'Could not list {path}.')

    def patches(self):
        """`mock.patch` objects that install this engine."""
        from unittest import mock
        targets = {name: getattr(self, name)
                   for name in ('ensure', 'reap', 'exec', 'read', 'write', 'listdir')}
        targets['workspace_available'] = lambda: True
        return [mock.patch(f'workspaces.engine.{n}', new) for n, new in targets.items()]
