"""
Workspace job webhooks: a finished job wakes whoever is waiting on it.

On exit the workspace posts here with its secret; the view fires
`Trigger(mode='event', config={event: 'job.finished', job_id})` so a mission
(P7) or a waiting run resumes. No polling loop inside a run. The inbound
body is context, never the goal — the same webhook rule as messaging.
Every refusal is the same 404.

Two rules added 2026-09-25 (S4 in `docs/SECURITY_REVIEW_FIX_PLAN.md`):

- **Only the workspace owner's triggers fire, and only for this job.** It used
  to loop over every enabled `job.finished` trigger in the database, and an
  empty filter matched every job — so anyone holding their own workspace's
  secret could start any other user's agents, on that user's money.
- **Runs start detached** (`agents.scheduler.launch`, the scheduler's own
  path). `sweep.fire` blocked the request until every agent had finished.
"""
from __future__ import annotations

import logging
import re
import shlex

from adrf.decorators import api_view as async_api_view
from asgiref.sync import sync_to_async
from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from credentials.refs import redact

from . import engine as ws_engine
from . import github
from .engine import WorkspaceError
from .serializers import (
    CodeProjectCreateSerializer,
    CodeProjectListSerializer,
    CodeProjectSerializer,
    WorkspaceCapabilitiesSerializer,
    WorkspaceErrorSerializer,
)

logger = logging.getLogger(__name__)


def _finish_job(secret: str, data) -> tuple | None:
    """Close the job; return (job, owner's matching triggers), or None."""
    from django.utils import timezone

    from agents.models import Trigger
    from workspaces.models import Workspace, WorkspaceJob

    if not secret:  # an unset secret is '' on every row; never a credential
        return None
    ws = Workspace.objects.filter(secret=secret).first()
    if ws is None:
        return None
    from django.db import transaction

    with transaction.atomic():
        job = WorkspaceJob.objects.select_for_update().filter(
            id=data.get('job_id'), workspace=ws).first()
        if job is None:
            return None
        if job.status != 'running':
            # Already finished (or cancelled): a retried delivery changes nothing
            # and wakes no waiter a second time (T9).
            return job, []
        job.status = 'done' if data.get('ok', True) else 'failed'
        job.exit_code = data.get('exit_code')
        job.ended_at = timezone.now()
        job.save(update_fields=['status', 'exit_code', 'ended_at'])

    # An event trigger keeps its event in `config` ({"event": ..., "job_id":
    # ...}); there is no `event` or `filter` column. The old query named both,
    # raised FieldError on every call, and a bare `except: pass` hid it.
    triggers = [
        t for t in Trigger.objects.select_related('subagent', 'subagent__user')
        .filter(mode='event', enabled=True, config__event='job.finished',
                subagent__user_id=ws.user_id)
        # A trigger waits on one job; one naming no job waits on none.
        if str((t.config or {}).get('job_id', '')) == str(job.id)
    ]
    return job, triggers


@async_api_view(['POST'])
@permission_classes([AllowAny])
async def job_finished(request, secret: str):
    from agents.scheduler import launch

    found = await sync_to_async(_finish_job)(secret, request.data)
    if found is None:
        return Response({'detail': 'Not found.'}, status=404)
    _job, triggers = found
    for trigger in triggers:
        try:
            await launch(trigger, trigger_type='webhook')
        except Exception:  # noqa: BLE001 — one waiter must not stop the rest
            logger.exception('[WorkspaceHook] trigger %s failed to launch', trigger.id)
    return Response({'ok': True})


# ---------------------------------------------------------------------------
# Projects: a GitHub repo cloned into the caller's workspace.
# ---------------------------------------------------------------------------

_LIST_CAP = 100
_PROJECTS_DIR = '/home/user/projects'
_HOME = '/home/user'
_CLONE_TIMEOUT_S = 300
_DETAIL_CHARS = 300
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}')
_BRANCH = re.compile(r'[A-Za-z0-9._/-]{1,120}')
_NAME_RULE = ('The project name must start with a letter or digit, use only '
              'letters, digits, dots, dashes and underscores, and be at most 100 characters.')
_NO_ENGINE = 'No workspace engine is configured on this platform.'
_RUNNING_JOB = ('A background job is running in your workspace. Wait for it to '
                'finish, then add the repo again.')


def _error(status: int, message: str) -> Response:
    return Response({'error': message}, status=status)


def _list_rows(user) -> tuple[list, bool]:
    from .models import CodeProject

    rows = list(CodeProject.objects.filter(user=user).order_by('-id')[:_LIST_CAP + 1])
    return rows[:_LIST_CAP], len(rows) > _LIST_CAP


def _name_taken(user, name: str) -> bool:
    from .models import CodeProject

    return CodeProject.objects.filter(user=user, name=name).exists()


def _running_job(user) -> bool:
    from .models import WorkspaceJob

    return WorkspaceJob.objects.filter(user=user, status='running').exists()


def _save_project(user, **fields):
    from .models import CodeProject

    with transaction.atomic():
        return CodeProject.objects.create(user=user, **fields)


async def _default_branch(ws, path: str) -> str:
    result = await ws_engine.exec(
        ws, 'git symbolic-ref --short HEAD', cwd=path, timeout=30)
    branch = (result.get('stdout') or '').strip()
    if result.get('exit_code') == 0 and _BRANCH.fullmatch(branch):
        return branch
    return 'main'


async def _clone(user, owner: str, repo: str, name: str, token: str):
    """Clone the repo into the workspace. Returns (project fields) or a Response."""
    path = f'{_PROJECTS_DIR}/{name}'
    url = f'https://github.com/{owner}/{repo}.git'
    try:
        if token and await sync_to_async(_running_job)(user):
            return _error(409, _RUNNING_JOB)
        ws = await sync_to_async(ws_engine.ensure)(user)
        if token:
            # A clone with a token restarts the workspace; stop leftovers first.
            await ws_engine.reap(ws)
        command = github.git_auth_command(
            'clone --no-tags -- ' + shlex.quote(url) + ' ' + shlex.quote(path))
        result = await ws_engine.exec(
            ws, command, cwd=_HOME, env={'GH_TOKEN': token} if token else None,
            timeout=_CLONE_TIMEOUT_S)
        if result.get('exit_code') != 0:
            lines = [ln.strip() for ln in (result.get('stderr') or '').splitlines()
                     if ln.strip()]
            last = lines[-1] if lines else ''
            detail = redact(last, [token] if token else [])[:_DETAIL_CHARS]
            return Response(
                {'error': 'The repository could not be cloned.', 'detail': detail},
                status=502)
        branch = await _default_branch(ws, path)
    except WorkspaceError as exc:
        return _error(503, redact(str(exc), [token] if token else []))
    return {'default_branch': branch, 'workspace_path': path}


@extend_schema(methods=['GET'], responses={200: CodeProjectListSerializer})
@extend_schema(
    methods=['POST'],
    request=CodeProjectCreateSerializer,
    responses={
        201: CodeProjectSerializer,
        400: WorkspaceErrorSerializer,
        409: WorkspaceErrorSerializer,
        502: WorkspaceErrorSerializer,
        503: WorkspaceErrorSerializer,
    },
)
@async_api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
async def projects(request):
    """List the caller's workspace projects, or clone a GitHub repo as a new one."""
    if request.method == 'GET':
        rows, truncated = await sync_to_async(_list_rows)(request.user)
        return Response({
            'results': CodeProjectSerializer(rows, many=True).data,
            'truncated': truncated,
        })

    body = CodeProjectCreateSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    user = request.user

    try:
        owner, repo = github.parse_repo(body.validated_data['repo_url'])
    except github.GitHubError as exc:
        return _error(400, str(exc))

    name = body.validated_data.get('name')
    if name in (None, ''):
        name = repo
    if not _NAME.fullmatch(name):
        return _error(400, _NAME_RULE)
    if await sync_to_async(_name_taken)(user, name):
        return _error(409, 'You already have a project with this name.')
    if not ws_engine.workspace_available():
        return _error(503, _NO_ENGINE)

    try:
        token = await github.token_for(user.id)
    except github.GitHubError:
        token = ''

    cloned = await _clone(user, owner, repo, name, token)
    if isinstance(cloned, Response):
        return cloned

    try:
        project = await sync_to_async(_save_project)(
            user,
            name=name,
            repo_url=f'https://github.com/{owner}/{repo}',
            default_branch=cloned['default_branch'],
            workspace_path=cloned['workspace_path'],
            github_secret_ref='github.token' if token else '',
        )
    except IntegrityError:
        # A concurrent request saved the same name first.
        return _error(409, 'You already have a project with this name.')
    return Response(CodeProjectSerializer(project).data, status=201)


@extend_schema(responses={200: WorkspaceCapabilitiesSerializer})
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def capabilities(request):
    """Whether this platform has a workspace engine, and which one."""
    return Response({
        'available': ws_engine.workspace_available(),
        'engine': ws_engine.engine(),
    })
