"""GitHub for the coding tools: repo addresses, the user's token, pull requests.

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


async def create_pull(token: str, owner: str, repo: str, *, head: str, base: str,
                      title: str, body: str) -> dict:
    """Open a pull request. Returns `{'number', 'url'}`."""
    from workflow_backend.httpclient import shared_client

    url = (f'{GITHUB_API}/repos/{quote(owner, safe="")}/'
           f'{quote(repo, safe="")}/pulls')
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
    }
    payload = {'title': title, 'head': head, 'base': base, 'body': body}
    try:
        response = await shared_client().post(
            url, json=payload, headers=headers, timeout=30)
    except httpx.HTTPError:
        raise GitHubError('GitHub could not be reached. Try again in a moment.')

    try:
        data = response.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}

    if 200 <= response.status_code < 300:
        number, html_url = data.get('number'), data.get('html_url')
        if not number or not html_url:
            raise GitHubError('GitHub answered without the pull request details.')
        return {'number': number, 'url': html_url}

    errors = data.get('errors') if isinstance(data.get('errors'), list) else []
    messages = [str(e.get('message') or '') for e in errors if isinstance(e, dict)]
    if response.status_code == 422 and any(
            'already exists' in m.lower() for m in messages):
        raise GitHubError('A pull request for this branch already exists.')

    detail = '; '.join(x for x in [str(data.get('message') or '').strip(), *messages] if x)
    detail = detail.replace(token, '[redacted]')[:200]
    text = f'GitHub refused the pull request ({response.status_code}).'
    raise GitHubError(f'{text} {detail}'.rstrip() if detail else text)


def git_auth_command(subcommand: str) -> str:
    """`git <auth flags> <subcommand>` as one shell string, token-free.

    The caller quotes its own arguments inside `subcommand`. The token must be
    passed as the `GH_TOKEN` environment variable of the command.
    """
    flags = ' '.join(shlex.quote(part) for part in GIT_AUTH_ARGS)
    return f'git {flags} {subcommand}'
