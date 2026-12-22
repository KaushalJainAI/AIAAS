"""Git in a user's workspace, on a repository that must be assumed hostile.

The project folder is writable by agents and by the repo's own test and install
code, so `.git/config`, `.gitattributes` and hooks are untrusted input. Two
rules keep them from running anything or reading the GitHub token:

- **Local commands** (status, diff, add, commit, checkout) run with system and
  global config off and with every setting that can start a program overridden
  (hooks, fsmonitor, external diff, textconv, clean/smudge filters, signing).
- **Commands that carry the token never run inside the project.** A push goes
  from a throwaway bare repository that fetched the branch first; a fetch lands
  in one and is copied over without the token. The project's config (which could
  rewrite the URL with `url.insteadOf`, or point a proxy at another host) is
  never read by a process that holds the token.

The token is only ever the `GH_TOKEN` environment variable of one command
(`workspaces/github.py`). Nothing here imports `chat`, `agents` or any view.
"""
from __future__ import annotations

import logging
import re
import shlex
import uuid

from credentials.refs import redact

from . import engine as ws_engine
from . import github
from .engine import WorkspaceError

logger = logging.getLogger(__name__)

#: A plain branch name: no `:` or `+` (refspecs), no leading `-`.
BRANCH_NAME = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9._/-]*$')
AUTHOR_NAME = 'AIAAS'
AUTHOR_EMAIL = 'noreply@aiaas.local'
#: A diff over this is refused, never cut.
MAX_DIFF_BYTES = 1_000_000
OUTPUT_CHARS = 20_000

BUSY_MESSAGE = (
    'A background job is still running in the workspace. Pushing restarts '
    'the workspace, which would stop it: wait for it to finish, or cancel it.')

_CLEAN_ENV = 'export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0;'
_OVERRIDES = (
    ('core.hooksPath', '/dev/null'), ('core.fsmonitor', 'false'),
    ('core.attributesFile', '/dev/null'), ('core.pager', 'cat'),
    ('core.bare', 'false'), ('core.quotePath', 'false'),
    ('commit.gpgsign', 'false'), ('tag.gpgsign', 'false'),
    ('log.showSignature', 'false'), ('gc.auto', '0'),
    ('maintenance.auto', 'false'), ('submodule.recurse', 'false'),
)
_GIT = 'git --git-dir=.git --work-tree=.'


class GitError(RuntimeError):
    """Written for a person. Never holds a token."""


def check_branch_name(name: str, default_branch: str) -> str:
    """'' when `name` may be pushed, else why not."""
    default = (default_branch or '').strip() or 'main'
    if name in ('HEAD', default):
        return 'Push a feature branch; the default branch is never pushed directly.'
    # A plain branch name only: `x:main` or `+x` is a refspec, and `x:main`
    # would push to the default branch past the check above.
    if not BRANCH_NAME.match(name) or '..' in name or name.endswith(('/', '.lock')):
        return f'"{name[:80]}" is not a plain branch name.'
    return ''


def _tmp_dir() -> str:
    return f'/tmp/aiaas-git-{uuid.uuid4().hex}'


async def _exec(ws, cmd: str, cwd: str, *, env: dict | None = None, timeout: int = 120) -> dict:
    kwargs = {'env': env} if env else {}
    return await ws_engine.exec(ws, cmd, cwd=cwd, timeout=timeout, **kwargs)


async def _safe_env(ws, path: str) -> dict:
    """Config overrides for a local command, including the repo's own filters."""
    overrides = list(_OVERRIDES)
    listed = await _exec(
        ws, f"{_CLEAN_ENV} git --git-dir=.git config --includes --name-only "
            "--get-regexp '^filter\\.'", path)
    names = set()
    for line in (listed.get('stdout') or '').splitlines():
        key = line.strip()
        if key.startswith('filter.') and key.count('.') >= 2:
            names.add(key[len('filter.'):key.rindex('.')])
    for name in sorted(names):
        overrides += [(f'filter.{name}.clean', ''), (f'filter.{name}.smudge', ''),
                      (f'filter.{name}.process', ''), (f'filter.{name}.required', 'false')]
    env = {
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
        'GIT_TERMINAL_PROMPT': '0', 'GIT_CONFIG_COUNT': str(len(overrides)),
        'GIT_AUTHOR_NAME': AUTHOR_NAME, 'GIT_AUTHOR_EMAIL': AUTHOR_EMAIL,
        'GIT_COMMITTER_NAME': AUTHOR_NAME, 'GIT_COMMITTER_EMAIL': AUTHOR_EMAIL,
    }
    for i, (key, value) in enumerate(overrides):
        env[f'GIT_CONFIG_KEY_{i}'] = key
        env[f'GIT_CONFIG_VALUE_{i}'] = value
    return env


async def _local(ws, path: str, script: str, *, timeout: int = 120, ok=(0,),
                 what: str = 'git command') -> dict:
    """Run a shell script of git commands in the project with the safe config."""
    result = await _exec(ws, script, path, env=await _safe_env(ws, path), timeout=timeout)
    if result.get('exit_code') not in ok:
        lines = [ln for ln in (result.get('stderr') or '').strip().splitlines() if ln.strip()]
        detail = lines[-1][:200] if lines else ''
        raise GitError(f'The {what} failed. {detail}'.strip())
    return result


async def current_branch(ws, path: str) -> str:
    result = await _local(
        ws, path, f'{_GIT} symbolic-ref --short -q HEAD', ok=(0, 1), what='branch lookup')
    return (result.get('stdout') or '').strip()


def _under(path: str, roots) -> bool:
    return any(path == r or (r.endswith('/') and path.startswith(r)) for r in roots)


async def untracked(ws, path: str) -> list[str]:
    """Untracked, not ignored paths; a wholly new folder is one `name/` entry."""
    result = await _local(
        ws, path, f'{_GIT} ls-files -z --others --exclude-standard --directory '
                  '--no-empty-directory', what='file listing')
    return [p for p in (result.get('stdout') or '').split('\0') if p]


async def dirty_paths(ws, path: str, *, ignore=()) -> list[str]:
    """Uncommitted paths, leaving out untracked ones listed in `ignore`."""
    result = await _local(
        ws, path, f'{_GIT} status --porcelain -z --ignore-submodules', what='status check')
    entries = iter((result.get('stdout') or '').split('\0'))
    found = []
    for entry in entries:
        if len(entry) < 4:
            continue
        code, name = entry[:2], entry[3:]
        if code[0] in 'RC':
            next(entries, None)  # the source name of a rename
        if code == '??' and _under(name, ignore):
            continue
        found.append(name)
    return found


def _add(exclude) -> str:
    specs = ' '.join(shlex.quote(f':(exclude,literal){p}') for p in exclude)
    return f'{_GIT} add -A -- . {specs}'.rstrip()


def _snapshot(base_sha: str, exclude, tail: str) -> str:
    """Stage the whole working tree into a throwaway index, then run `tail`."""
    index = f'{_tmp_dir()}.index'
    return (f'export GIT_INDEX_FILE={index}; trap "rm -f {index} {index}.diff" EXIT; '
            f'{_GIT} read-tree HEAD || exit 2; {_add(exclude)} || exit 2; '
            f'{tail.format(git=_GIT, base=shlex.quote(base_sha), index=index)}')


async def has_changes(ws, path: str, base_sha: str, *, exclude=()) -> bool:
    result = await _local(
        ws, path, _snapshot(base_sha, exclude, '{git} diff --cached --quiet {base}'),
        ok=(0, 1), what='change check')
    return result.get('exit_code') == 1


async def diff(ws, path: str, base_sha: str, *, exclude=(), head: str = '') -> str:
    """The diff against `base_sha`: the working tree, or the commit `head`.

    Refused, never cut, over `MAX_DIFF_BYTES`.
    """
    flags = 'diff --no-ext-diff --no-textconv --no-color --ignore-submodules'
    if head:
        out = f'{_tmp_dir()}.diff'
        script = (f'trap "rm -f {out}" EXIT; {_GIT} {flags} {shlex.quote(base_sha)} '
                  f'{shlex.quote(head)} -- > {out} || exit 2; ')
    else:
        out = None
        script = ''
    size = (f'[ "$(wc -c < OUT)" -le {MAX_DIFF_BYTES} ] || exit 3; cat OUT')
    if head:
        script += size.replace('OUT', out)
    else:
        script = _snapshot(
            base_sha, exclude,
            '{git} ' + flags + ' --cached {base} > {index}.diff || exit 2; '
            + size.replace('OUT', '{index}.diff'))
    result = await _local(ws, path, script, ok=(0, 3), what='diff')
    if result.get('exit_code') == 3:
        raise GitError(f'The diff is over {MAX_DIFF_BYTES:,} bytes, too large to show. '
                       'Split the change into smaller features.')
    return result.get('stdout') or ''


async def commit_all(ws, path: str, message: str, *, exclude=()) -> bool:
    """Commit the working tree (not ignored or excluded files). False if nothing to commit."""
    result = await _local(
        ws, path,
        f'{_GIT} reset -q || exit 2; {_add(exclude)} || exit 2; '
        f'{_GIT} diff --cached --quiet && exit 4; '
        f'{_GIT} -c core.hooksPath=/dev/null commit --no-verify --no-gpg-sign -q '
        f'-m {shlex.quote(message[:2000])}',
        ok=(0, 4), what='commit')
    return result.get('exit_code') == 0


async def fetch_base(ws, path: str, repo_url: str, branch: str, token: str) -> None:
    """Update `refs/remotes/origin/<branch>` from GitHub.

    With a token the caller must have checked for running jobs: the workspace
    is reaped first.
    """
    owner, repo = github.parse_repo(repo_url)
    error = check_branch_name(branch, '\0')
    if error:
        raise GitError(error)
    url = f'https://github.com/{owner}/{repo}.git'
    temp = _tmp_dir()
    ref = shlex.quote(f'+refs/heads/{branch}:refs/heads/{branch}')
    if token:
        await ws_engine.reap(ws)
    command = github.git_auth_command(
        f'-C {temp} fetch -q --no-tags -- {shlex.quote(url)} {ref}')
    result = await _exec(
        ws, f'{_CLEAN_ENV} git init -q --bare {temp} && {command}', path,
        env={'GH_TOKEN': token} if token else None, timeout=300)
    if result.get('exit_code') != 0:
        await _exec(ws, f'rm -rf -- {temp}', path)
        detail = redact(result.get('stderr') or '', [token] if token else []).strip()
        raise GitError(f'Could not fetch "{branch}" from GitHub. '
                       f'{detail.splitlines()[-1][:200] if detail else ""}'.strip())
    tracking = shlex.quote(f'+refs/heads/{branch}:refs/remotes/origin/{branch}')
    await _local(
        ws, path,
        f'{_GIT} fetch -q --no-tags {temp} {tracking}; code=$?; rm -rf -- {temp}; exit $code',
        what='fetch')


async def create_branch(ws, path: str, branch: str, base_branch: str) -> str:
    """Check out `branch`, creating it from the fetched base. Returns the base sha.

    An existing branch is checked out as it is, never reset. The caller makes
    sure nothing uncommitted would be carried along.
    """
    base = shlex.quote(f'refs/remotes/origin/{base_branch}')
    ref = shlex.quote(f'refs/heads/{branch}')
    name = shlex.quote(branch)
    result = await _local(
        ws, path,
        f'if {_GIT} rev-parse -q --verify {ref} >/dev/null; then {_GIT} checkout -q {name}; '
        f'else {_GIT} checkout -q --no-track -b {name} {base}; fi && '
        f'{_GIT} merge-base {base} HEAD',
        what='branch setup')
    return (result.get('stdout') or '').strip()[:40]


async def checkout(ws, path: str, branch: str) -> None:
    await _local(ws, path, f'{_GIT} checkout -q {shlex.quote(branch)} --', what='checkout')


async def push(ws, path: str, repo_url: str, branch: str, token: str) -> dict:
    """Push `branch` to the project's GitHub repo.

    Returns `{'exit_code', 'output', 'stderr'}` or `{'error'}`, with the token
    scrubbed. The caller checks for running jobs (`BUSY_MESSAGE`) and the
    branch name first; the workspace is reaped here.
    """
    def scrub(text) -> str:
        return redact(str(text or ''), [token])

    try:
        owner, repo = github.parse_repo(repo_url)
    except github.GitHubError as exc:
        return {'error': str(exc)}
    url = f'https://github.com/{owner}/{repo}.git'
    temp = _tmp_dir()
    ref = shlex.quote(f'+refs/heads/{branch}:refs/heads/{branch}')
    try:
        await ws_engine.reap(ws)
        prepared = await _exec(
            ws, f'{_CLEAN_ENV} git init -q --bare {temp} && '
                f'git -C {temp} fetch -q --no-tags {shlex.quote(path)} {ref} && '
                f'git -C {temp} remote add origin {shlex.quote(url)}', path)
        if prepared.get('exit_code') != 0:
            return {'exit_code': prepared.get('exit_code'), 'output': '',
                    'stderr': scrub(prepared.get('stderr'))[:4000]}
        command = github.git_auth_command(
            f'-C {temp} push --no-verify -u origin {shlex.quote(branch)}')
        out = await _exec(
            ws, f'{_CLEAN_ENV} trap "rm -rf {temp}" EXIT; {command}', path,
            env={'GH_TOKEN': token}, timeout=300)
    except WorkspaceError as exc:
        return {'error': scrub(exc)}
    except Exception as exc:  # noqa: BLE001 — the message may carry the env; log the type only
        logger.warning('[gitops] push failed (%s)', type(exc).__name__)
        return {'error': 'The git command failed.'}
    return {
        'exit_code': out.get('exit_code', 0),
        'output': scrub(out.get('stdout'))[:OUTPUT_CHARS],
        'stderr': scrub(out.get('stderr'))[:4000],
    }
