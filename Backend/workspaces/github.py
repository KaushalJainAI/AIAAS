"""GitHub for the coding tools: repo addresses, the user's token, pull requests,
diffs, files at a commit, and the merge call.

The token lives in the user's `github` credential (one field, `token`). It
reaches git only as the `GH_TOKEN` environment variable of a single command:
`git_auth_command` builds the command string, which never contains the token,
and a credential helper inside it reads the variable. Nothing here writes the
token to disk, logs it, or returns it; callers scrub it from any output.

This module imports nothing from `chat`, `agents` or any views.
"""
from __future__ import annotations

import re
import shlex
from urllib.parse import quote

import httpx

GITHUB_API = 'https://api.github.com'

#: Over these a diff or a file is refused. It is never cut short.
MAX_DIFF_BYTES = 2_000_000
MAX_FILE_BYTES = 1_000_000

_ACCEPT_JSON = 'application/vnd.github+json'
_ACCEPT_DIFF = 'application/vnd.github.diff'
_ACCEPT_RAW = 'application/vnd.github.raw+json'
_TIMEOUT = 30
_SHA = re.compile(r'[0-9a-fA-F]{40}')
_UNREACHABLE = 'GitHub could not be reached. Try again in a moment.'

#: `https://github.com/<owner>/<repo>`, with an optional `.git` and trailing slash.
_REPO_URL = re.compile(
    r'^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$')

_TOKEN_SLUG = 'github'
_TOKEN_FIELD = 'token'

#: Shell words git runs with: no hooks, no stored helpers, and one helper that
#: answers from `$GH_TOKEN`. The helper text holds no secret.
_HELPER = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
GIT_AUTH_ARGS = (
    '-c', 'core.hooksPath=/dev/null',
    '-c', 'credential.helper=',
    '-c', f'credential.helper={_HELPER}',
)


class GitHubError(RuntimeError):
    """Written for the model: what failed and what to do. Never holds a token."""


class HeadMoved(GitHubError):
    """The pull request's head is no longer the commit that was reviewed."""


class NotMergeable(GitHubError):
    """GitHub will not merge this pull request as it stands."""


class MergeOutcomeUnknown(GitHubError):
    """The merge was sent and no clear answer came back. Read the PR first."""


def parse_repo(url: str) -> tuple[str, str]:
    """`(owner, repo)` from a GitHub https address, or GitHubError."""
    text = str(url or '').strip()
    match = _REPO_URL.match(text)
    if match is None:
        raise GitHubError(
            'The project repo must be a GitHub address like '
            'https://github.com/<owner>/<repo>.')
    owner, repo = match.group(1), match.group(2)
    if owner in ('.', '..') or repo in ('.', '..', '.git'):
        raise GitHubError('The project repo must be a GitHub address like '
                          'https://github.com/<owner>/<repo>.')
    return owner, repo


async def token_for(user_id: int) -> str:
    """The user's GitHub token, or GitHubError if none is connected."""
    from credentials.refs import SecretRefError, aresolve_refs

    missing = 'Connect a GitHub token in Connections first.'
    try:
        value = await aresolve_refs(
            {'secret_ref': f'{_TOKEN_SLUG}.{_TOKEN_FIELD}'}, user_id, {_TOKEN_SLUG})
    except SecretRefError:
        raise GitHubError(missing)
    if not isinstance(value, str) or not value.strip():
        raise GitHubError(missing)
    return value.strip()


def _headers(token: str, accept: str) -> dict:
    return {
        'Authorization': f'Bearer {token}',
        'Accept': accept,
        'X-GitHub-Api-Version': '2022-11-28',
    }


def _repo_url(owner: str, repo: str, tail: str) -> str:
    if owner in ('', '.', '..') or repo in ('', '.', '..'):
        raise GitHubError('That is not a GitHub repository.')
    return (f'{GITHUB_API}/repos/{quote(owner, safe="")}/'
            f'{quote(repo, safe="")}/{tail}')


async def _request(method: str, url: str, token: str, *, accept: str = _ACCEPT_JSON,
                   stream: bool = False, **kwargs) -> httpx.Response:
    """Send one request with the token. Redirects are never followed.

    A transport failure becomes a `GitHubError` whose `__cause__` is the httpx
    error, so a caller can tell whether the request may have left. With
    `stream=True` the caller must close the response.
    """
    from workflow_backend.httpclient import shared_client

    client = shared_client()
    try:
        request = client.build_request(
            method, url, headers=_headers(token, accept), timeout=_TIMEOUT, **kwargs)
        return await client.send(request, stream=stream, follow_redirects=False)
    except httpx.HTTPError as exc:
        raise GitHubError(_UNREACHABLE) from exc
    except (httpx.InvalidURL, ValueError):
        # A token or address that cannot be put on the wire. The original error
        # may quote it, so it is dropped.
        raise GitHubError('The request to GitHub could not be built.') from None


def _json(response: httpx.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _errors(data: dict) -> list[str]:
    errors = data.get('errors') if isinstance(data.get('errors'), list) else []
    return [str(e.get('message') or '') for e in errors if isinstance(e, dict)]


def _refused(what: str, status: int, data: dict, token: str) -> str:
    """`GitHub refused <what> (<status>).` plus GitHub's words, token removed."""
    detail = '; '.join(
        x for x in [str(data.get('message') or '').strip(), *_errors(data)] if x)
    if token:
        detail = detail.replace(token, '[redacted]')
    text = f'GitHub refused {what} ({status}).'
    return f'{text} {detail[:200]}'.rstrip() if detail else text


async def _read_capped(response: httpx.Response, limit: int, too_big: str) -> bytes:
    body = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > limit:
                raise GitHubError(too_big)
    except httpx.HTTPError as exc:
        raise GitHubError(_UNREACHABLE) from exc
    return bytes(body)


async def _stream_error(response: httpx.Response, what: str, token: str) -> GitHubError:
    try:
        await response.aread()
    except httpx.HTTPError:
        return GitHubError(f'GitHub refused {what} ({response.status_code}).')
    return GitHubError(_refused(what, response.status_code, _json(response), token))


def _pull_number(number) -> int:
    if type(number) is not int or number <= 0:
        raise GitHubError('The pull request number must be a positive whole number.')
    return number


async def create_pull(token: str, owner: str, repo: str, *, head: str, base: str,
                      title: str, body: str) -> dict:
    """Open a pull request. Returns `{'number', 'url'}`."""
    payload = {'title': title, 'head': head, 'base': base, 'body': body}
    response = await _request(
        'POST', _repo_url(owner, repo, 'pulls'), token, json=payload)
    data = _json(response)

    if 200 <= response.status_code < 300:
        number, html_url = data.get('number'), data.get('html_url')
        if not number or not html_url:
            raise GitHubError('GitHub answered without the pull request details.')
        return {'number': number, 'url': html_url}

    if response.status_code == 422 and any(
            'already exists' in m.lower() for m in _errors(data)):
        raise GitHubError('A pull request for this branch already exists.')
    raise GitHubError(
        _refused('the pull request', response.status_code, data, token))


async def get_pull(token: str, owner: str, repo: str, number: int) -> dict:
    """One pull request. `mergeable` is None while GitHub is still working it out."""
    url = _repo_url(owner, repo, f'pulls/{_pull_number(number)}')
    response = await _request('GET', url, token)
    data = _json(response)
    if response.status_code != 200:
        raise GitHubError(
            _refused('reading the pull request', response.status_code, data, token))
    head = data.get('head') if isinstance(data.get('head'), dict) else {}
    base = data.get('base') if isinstance(data.get('base'), dict) else {}
    if not data.get('state') or not head.get('sha') or not base.get('sha'):
        raise GitHubError('GitHub answered without the pull request details.')
    merged = data.get('merged') is True
    return {
        'state': data['state'],
        'merged': merged,
        # Before a merge GitHub fills this with a test-merge commit.
        'merged_sha': data.get('merge_commit_sha') if merged else None,
        'head_sha': head['sha'],
        'head_ref': head.get('ref'),
        'base_ref': base.get('ref'),
        'base_sha': base['sha'],
        'mergeable': data.get('mergeable'),
        'mergeable_state': data.get('mergeable_state'),
        'url': data.get('html_url'),
    }


def _ref(ref: str) -> str:
    text = str(ref or '')
    if not text or '..' in text or any(p in ('', '.') for p in text.split('/')):
        raise GitHubError('That is not a branch or commit name.')
    return quote(text, safe='/')


async def compare(token: str, owner: str, repo: str, base: str, head: str) -> str:
    """The unified diff of `base...head`, whole or not at all.

    Bytes that are not UTF-8 (a Latin-1 file) come through as U+FFFD.
    """
    url = _repo_url(owner, repo, f'compare/{_ref(base)}...{_ref(head)}')
    response = await _request('GET', url, token, accept=_ACCEPT_DIFF, stream=True)
    try:
        if response.status_code != 200:
            raise await _stream_error(response, 'the comparison', token)
        body = await _read_capped(
            response, MAX_DIFF_BYTES,
            f'The diff is over {MAX_DIFF_BYTES:,} bytes, too large to review. '
            'Split the change into smaller pull requests.')
    finally:
        await response.aclose()
    return body.decode('utf-8', errors='replace')


async def read_file(token: str, owner: str, repo: str, path: str,
                    ref: str) -> str | None:
    """A file's text at a commit, or None if it is not there."""
    parts = str(path or '').split('/')
    if any(part in ('', '.', '..') for part in parts):
        raise GitHubError('The file path must be a plain path inside the repository.')
    if not _SHA.fullmatch(str(ref or '')):
        raise GitHubError('A file is read at a full 40 character commit sha.')
    tail = 'contents/' + '/'.join(quote(part, safe='') for part in parts)
    response = await _request(
        'GET', _repo_url(owner, repo, tail), token, accept=_ACCEPT_RAW,
        params={'ref': ref}, stream=True)
    try:
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise await _stream_error(response, 'reading the file', token)
        # A folder or submodule is answered with a JSON description instead.
        if response.headers.get('content-type', '').startswith('application/json'):
            raise GitHubError('That path is not a file.')
        body = await _read_capped(
            response, MAX_FILE_BYTES,
            f'The file is over {MAX_FILE_BYTES:,} bytes, too large to read.')
    finally:
        await response.aclose()
    try:
        return body.decode('utf-8')
    except UnicodeDecodeError:
        raise GitHubError('The file is not UTF-8 text.') from None


async def merge_pull(token: str, owner: str, repo: str, number: int, *,
                     sha: str, title: str) -> dict:
    """Squash-merge, only if the head is still `sha`. Sent once, never retried."""
    if not _SHA.fullmatch(str(sha or '')):
        raise GitHubError('A merge needs the full 40 character sha that was reviewed.')
    url = _repo_url(owner, repo, f'pulls/{_pull_number(number)}/merge')
    unknown = ('It is not known whether the pull request was merged. '
               'Check the pull request on GitHub before trying again.')
    payload = {'sha': sha, 'merge_method': 'squash', 'commit_title': title}
    try:
        response = await _request('PUT', url, token, json=payload)
    except GitHubError as exc:
        # No connection means nothing left this machine.
        never_sent = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
        if exc.__cause__ is None or isinstance(exc.__cause__, never_sent):
            raise
        raise MergeOutcomeUnknown(unknown) from exc

    data = _json(response)
    status = response.status_code
    if status == 200 and data.get('merged') is not False and data.get('sha'):
        return {'merged_sha': data['sha']}
    if status == 409:
        raise HeadMoved(
            'The pull request changed after it was reviewed. Review it again.')
    if status == 405:
        raise NotMergeable(_refused('the merge', status, data, token))
    if status == 200 or status >= 500:
        raise MergeOutcomeUnknown(unknown)
    raise GitHubError(_refused('the merge', status, data, token))


def git_auth_command(subcommand: str) -> str:
    """`git <auth flags> <subcommand>` as one shell string, token-free.

    The caller quotes its own arguments inside `subcommand`. The token must be
    passed as the `GH_TOKEN` environment variable of the command.
    """
    flags = ' '.join(shlex.quote(part) for part in GIT_AUTH_ARGS)
    return f'git {flags} {subcommand}'
