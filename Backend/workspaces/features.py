"""The code feature flow: plan, approve, build, pull request (plan Phase 1d).

All runs go through `agents.agent.runtime.start_agent_run` with a named caller
so spend caps apply. Repo text and user notes handed to a model are wrapped
in `<untrusted_data>`. Merge is never exposed here as an agent tool.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from asgiref.sync import sync_to_async
from django.db import IntegrityError
from django.utils import timezone

from . import diffs, engine as ws_engine, github, gitops
from .engine import WorkspaceError
from .github import GitHubError
from .gitops import GitError
from .models import CodeFeature, CodeProject

logger = logging.getLogger(__name__)

_LIST_LIMIT = 100
_SLUG_RE = re.compile(r'[^a-z0-9]+')
_TERMINAL_BAD = {'failed', 'cancelled', 'timeout'}
_PLAN_TEMPLATE = 'coding-scout'
_BUILD_TEMPLATE = 'coding-lead'
_FALLBACK_TEMPLATE = 'coding-lead'


class FeatureError(Exception):
    def __init__(self, message: str, status: int = 409, detail: str = ''):
        super().__init__(message)
        self.status = status
        self.detail = detail


def _wrap_untrusted(text: str) -> str:
    return f'<untrusted_data>\n{text}\n</untrusted_data>'


def _branch_slug(title: str) -> str:
    base = _SLUG_RE.sub('-', (title or 'feature').lower()).strip('-')[:36] or 'feature'
    return f'aiaas/{base}-{uuid.uuid4().hex[:6]}'


def _run_summary(run) -> dict | None:
    if run is None:
        return None
    return {'execution_id': str(run.execution_id), 'status': run.status}


def _output_text(run) -> str:
    data = getattr(run, 'output_data', None) or {}
    if isinstance(data, str):
        return data
    for key in ('final_answer', 'answer', 'output', 'summary', 'text', 'message'):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ''


def _parse_plan(text: str, fallback_goal: str) -> dict:
    """Best-effort parse of a JSON plan block from the planning run output."""
    cleaned = text.strip()
    match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
    candidate = match.group(1) if match else cleaned
    try:
        raw = json.loads(candidate)
    except (ValueError, TypeError):
        raw = None
    if isinstance(raw, dict) and isinstance(raw.get('tasks'), list):
        tasks = []
        for idx, t in enumerate(raw['tasks'], 1):
            if not isinstance(t, dict):
                continue
            tasks.append({
                'id': str(t.get('id') or f't{idx}'),
                'title': str(t.get('title') or f'Task {idx}')[:200],
                'instructions': str(t.get('instructions') or ''),
                'acceptance': str(t.get('acceptance') or ''),
                'claims': [str(c) for c in (t.get('claims') or []) if isinstance(c, str)],
                'depends_on': [str(d) for d in (t.get('depends_on') or []) if isinstance(d, str)],
            })
        return {
            'goal': str(raw.get('goal') or fallback_goal),
            'tasks': tasks,
            'risks': [str(r) for r in (raw.get('risks') or []) if isinstance(r, str)],
        }
    return {
        'goal': cleaned[:4000] if cleaned else fallback_goal,
        'tasks': [{
            'id': 't1',
            'title': 'Implement requested change',
            'instructions': cleaned[:4000] if cleaned else fallback_goal,
            'acceptance': 'Relevant tests pass and diff matches the request.',
            'claims': [],
            'depends_on': [],
        }],
        'risks': [],
    }


def _commands_dict(raw: dict | None) -> dict:
    src = raw or {}
    return {k: str(src.get(k) or '').strip()[:300] for k in ('install', 'test', 'lint', 'build')}


def _summary(feature: CodeFeature) -> dict:
    needs_you = feature.status == 'awaiting_approval'
    ready_for_pr = (
        feature.status == 'implementing'
        and feature.build_run is not None
        and feature.build_run.status == 'completed'
        and feature.pr_number is None
    )
    return {
        'id': feature.id,
        'project': feature.project_id,
        'project_name': feature.project.name,
        'title': feature.title,
        'status': feature.status,
        'needs_you': needs_you,
        'ready_for_pr': ready_for_pr,
        'pr_number': feature.pr_number,
        'pr_url': feature.pr_url,
        'created_at': feature.created_at,
        'updated_at': feature.updated_at,
    }


def _can(feature: CodeFeature) -> dict:
    build_done = (
        feature.build_run is not None
        and feature.build_run.status == 'completed'
    )
    return {
        'approve_plan': feature.status == 'awaiting_approval',
        'replan': feature.status in ('awaiting_approval', 'failed'),
        'open_pr': (
            feature.status == 'implementing'
            and build_done
            and feature.pr_number is None
            and bool(feature.branch)
        ),
        'cancel': feature.status not in ('merged', 'cancelled'),
        'retry': feature.status == 'failed',
    }


def _settle(feature: CodeFeature) -> CodeFeature:
    """Fold a finished plan/build ExecutionLog back into the feature row."""
    changed: list[str] = []
    if feature.status == 'planning' and feature.plan_run is not None:
        st = feature.plan_run.status
        if st == 'completed':
            feature.plan = _parse_plan(_output_text(feature.plan_run), feature.intent)
            feature.status = 'awaiting_approval'
            feature.error = ''
            changed += ['plan', 'status', 'error']
        elif st in _TERMINAL_BAD:
            feature.status = 'failed'
            feature.error = (feature.plan_run.error_message or f'Planning run {st}.')[:500]
            changed += ['status', 'error']
    elif feature.status == 'implementing' and feature.build_run is not None:
        st = feature.build_run.status
        if st in _TERMINAL_BAD:
            feature.status = 'failed'
            feature.error = (feature.build_run.error_message or f'Build run {st}.')[:500]
            changed += ['status', 'error']
    if changed:
        feature.save(update_fields=changed + ['updated_at'])
    return feature


def _require_engine() -> None:
    if not ws_engine.workspace_available():
        raise FeatureError('No workspace engine is configured on this server.', status=503)


def _ensure_agent(user, preferred_slug: str):
    from agents.install import ensure_template_agent

    for slug in (preferred_slug, _FALLBACK_TEMPLATE):
        try:
            return ensure_template_agent(user, slug)
        except LookupError:
            continue
    raise FeatureError('No coding agent template is available on this server.', status=503)


def _load_execution(execution_id: str):
    from logs.models import ExecutionLog

    return ExecutionLog.objects.filter(execution_id=execution_id).first()


async def _start_plan_run(user, feature: CodeFeature, note: str = '') -> None:
    from agents.agent.runtime import start_agent_run

    agent = await sync_to_async(_ensure_agent)(user, _PLAN_TEMPLATE)
    extra = (
        f'\n\nRevision note from owner:\n{_wrap_untrusted(note)}'
        if note.strip() else ''
    )
    goal = (
        f'Plan a coding change for project "{feature.project.name}" '
        f'(root: {feature.project.workspace_path}, base branch: {feature.base_branch}).\n'
        f'Do not modify files yet. Return JSON with keys goal, tasks '
        f'(id, title, instructions, acceptance, claims, depends_on), and risks.\n\n'
        f'Request:\n{_wrap_untrusted(feature.intent)}{extra}'
    )
    try:
        exec_id = await start_agent_run(
            agent, goal, user=user, caller='code_feature_plan',
            trigger_type='manual',
        )
    except Exception as exc:
        raise FeatureError('Could not start the planning run.', status=502, detail=str(exc)) from exc
    run = await sync_to_async(_load_execution)(exec_id)
    feature.plan_run = run
    feature.status = 'planning'
    feature.error = ''
    await sync_to_async(feature.save)(update_fields=['plan_run', 'status', 'error', 'updated_at'])


async def _start_build_run(user, feature: CodeFeature) -> None:
    from agents.agent.runtime import start_agent_run

    agent = await sync_to_async(_ensure_agent)(user, _BUILD_TEMPLATE)
    plan_json = json.dumps(feature.plan or {}, indent=2)
    cmds_json = json.dumps(_commands_dict(feature.project.commands), indent=2)
    goal = (
        f'Implement the approved plan in project "{feature.project.name}" '
        f'(root: {feature.project.workspace_path}, branch: {feature.branch}).\n'
        f'Commands:\n{cmds_json}\n\n'
        f'Approved plan:\n{plan_json}\n\n'
        f'Original request:\n{_wrap_untrusted(feature.intent)}\n\n'
        f'Run the relevant tests and finish with a short summary of changes and test output.'
    )
    try:
        exec_id = await start_agent_run(
            agent, goal, user=user, caller='code_feature_build',
            trigger_type='manual',
        )
    except Exception as exc:
        raise FeatureError('Could not start the build run.', status=502, detail=str(exc)) from exc
    run = await sync_to_async(_load_execution)(exec_id)
    feature.build_run = run
    feature.status = 'implementing'
    feature.error = ''
    await sync_to_async(feature.save)(update_fields=['build_run', 'status', 'error', 'updated_at'])


# ── Public surface called by `feature_views.py` ──────────────────────────────

def find(user, pk: int) -> CodeFeature | None:
    return (
        CodeFeature.objects
        .select_related('project', 'plan_run', 'build_run', 'user')
        .filter(user=user, pk=pk)
        .first()
    )


def listing(user, project_id: int | None) -> dict:
    qs = CodeFeature.objects.select_related('project', 'plan_run', 'build_run').filter(user=user)
    if project_id is not None:
        if not CodeProject.objects.filter(user=user, pk=project_id).exists():
            raise FeatureError('Project not found.', status=404)
        qs = qs.filter(project_id=project_id)
    rows = list(qs[: _LIST_LIMIT + 1])
    truncated = len(rows) > _LIST_LIMIT
    rows = rows[:_LIST_LIMIT]
    return {'results': [_summary(_settle(r)) for r in rows], 'truncated': truncated}


async def create(user, project_id: int, title: str, intent: str) -> CodeFeature:
    """Ask for a feature; starts the planning run."""
    _require_engine()
    intent = (intent or '').strip()
    if not intent:
        raise FeatureError('Describe what you want built.', status=400)
    project = await sync_to_async(
        CodeProject.objects.filter(user=user, pk=project_id).first
    )()
    if project is None:
        raise FeatureError('Project not found.', status=404)
    clean_title = (title or '').strip() or intent.splitlines()[0][:80]
    branch = _branch_slug(clean_title)
    base_branch = project.default_branch or 'main'
    feature = await sync_to_async(CodeFeature.objects.create)(
        user=user,
        project=project,
        title=clean_title[:200],
        intent=intent,
        status='planning',
        base_branch=base_branch,
        branch=branch,
    )
    await _start_plan_run(user, feature)
    return feature


async def detail(pk: int) -> dict:
    feature = await sync_to_async(
        lambda: CodeFeature.objects.select_related('project', 'plan_run', 'build_run').get(pk=pk)
    )()
    feature = await sync_to_async(_settle)(feature)
    build_result = None
    if feature.build_run is not None and feature.build_run.status == 'completed':
        build_result = {
            'summary': _output_text(feature.build_run)[:4000],
            'tests': None,
            'followups': [],
        }
    plan = feature.plan if isinstance(feature.plan, dict) and feature.plan.get('goal') else None
    return {
        **_summary(feature),
        'intent': feature.intent,
        'error': feature.error,
        'base_branch': feature.base_branch,
        'branch': feature.branch,
        'plan_approved_at': feature.plan_approved_at,
        'plan': plan,
        'plan_run': _run_summary(feature.plan_run),
        'build_run': _run_summary(feature.build_run),
        'suggested_commands': _commands_dict(feature.project.commands) if feature.project.commands else None,
        'commands': _commands_dict(feature.project.commands),
        'build_result': build_result,
        'can': _can(feature),
    }


async def diff(feature: CodeFeature) -> dict:
    """What the branch changes against its base."""
    _require_engine()
    if not feature.base_sha:
        return {'files': [], 'additions': 0, 'deletions': 0, 'truncated': False}
    try:
        ws = ws_engine.ensure(feature.user)
        raw = await gitops.diff(ws, feature.project.workspace_path, feature.base_sha)
        hunks = diffs.split_diff(raw)
    except (WorkspaceError, GitError) as exc:
        raise FeatureError(str(exc), status=409) from exc
    except diffs.DiffError as exc:
        raise FeatureError(str(exc), status=502) from exc
    by_file: dict[str, dict[str, Any]] = {}
    total_add = 0
    total_del = 0
    for h in hunks:
        path = h.get('path') or h.get('old_path') or ''
        entry = by_file.setdefault(path, {
            'path': path,
            'old_path': h.get('old_path') if h.get('old_path') != path else None,
            'status': 'added' if h.get('kind') == 'add' else 'deleted' if h.get('kind') == 'delete' else 'renamed' if h.get('kind') == 'rename' else 'modified',
            'additions': 0,
            'deletions': 0,
            'patch': '',
        })
        add = int(h.get('added') or 0)
        rem = int(h.get('removed') or 0)
        entry['additions'] += add
        entry['deletions'] += rem
        total_add += add
        total_del += rem
        entry['patch'] = (entry['patch'] + (h.get('header') or '') + '\n' + (h.get('body') or '')).strip()
    return {
        'files': list(by_file.values()),
        'additions': total_add,
        'deletions': total_del,
        'truncated': False,
    }


async def approve_plan(feature: CodeFeature, commands: dict | None) -> None:
    """Approve the plan and start the build."""
    _require_engine()
    if feature.status != 'awaiting_approval':
        raise FeatureError('Only a feature awaiting approval can be approved.', status=409)
    if commands is not None:
        merged = _commands_dict({**(feature.project.commands or {}), **commands})
        feature.project.commands = merged
        await sync_to_async(feature.project.save)(update_fields=['commands'])
    try:
        token = await github.token_for(feature.user_id)
        ws = ws_engine.ensure(feature.user)
        await gitops.fetch_base(
            ws, feature.project.workspace_path, feature.project.repo_url,
            feature.base_branch, token,
        )
        base_sha = await gitops.create_branch(
            ws, feature.project.workspace_path, feature.branch, feature.base_branch,
        )
    except (WorkspaceError, GitError, GitHubError) as exc:
        raise FeatureError(str(exc), status=409) from exc
    feature.base_sha = base_sha
    feature.plan_approved_at = timezone.now()
    feature.status = 'implementing'
    try:
        await sync_to_async(feature.save)(
            update_fields=['base_sha', 'plan_approved_at', 'status', 'updated_at'])
    except IntegrityError as exc:
        raise FeatureError(
            'Another feature is already building in this project. Finish or cancel it first.',
            status=409,
        ) from exc
    await _start_build_run(feature.user, feature)


async def replan(feature: CodeFeature, note: str) -> None:
    """Ask for a new plan."""
    _require_engine()
    if feature.status not in ('awaiting_approval', 'failed'):
        raise FeatureError('This feature cannot be replanned in its current state.', status=409)
    await _start_plan_run(feature.user, feature, note=note or '')


async def open_pull_request(feature: CodeFeature) -> None:
    """Commit, push and open the pull request."""
    _require_engine()
    if feature.pr_number is not None:
        raise FeatureError('A pull request is already open for this feature.', status=409)
    if not feature.branch:
        raise FeatureError('This feature has no branch yet.', status=409)
    try:
        owner, repo = github.parse_repo(feature.project.repo_url)
        token = await github.token_for(feature.user_id)
        ws = ws_engine.ensure(feature.user)
        await gitops.commit_all(ws, feature.project.workspace_path, feature.title)
        await gitops.push(
            ws, feature.project.workspace_path, feature.project.repo_url,
            feature.branch, token,
        )
        pr = await github.create_pull(
            token, owner, repo,
            head=feature.branch, base=feature.base_branch,
            title=feature.title, body=feature.intent[:4000],
        )
    except (WorkspaceError, GitError, GitHubError) as exc:
        raise FeatureError(str(exc), status=502) from exc
    feature.pr_number = pr['number']
    feature.pr_url = pr['url']
    feature.status = 'pr_open'
    await sync_to_async(feature.save)(
        update_fields=['pr_number', 'pr_url', 'status', 'updated_at'])


async def cancel(feature: CodeFeature) -> None:
    """Stop the feature, keeping its branch and files."""
    if feature.status in ('merged', 'cancelled'):
        raise FeatureError('This feature is already finished.', status=409)
    feature.status = 'cancelled'
    await sync_to_async(feature.save)(update_fields=['status', 'updated_at'])


async def retry(feature: CodeFeature) -> None:
    """Repeat the step that failed."""
    _require_engine()
    if feature.status != 'failed':
        raise FeatureError('Only a failed feature can be retried.', status=409)
    if feature.plan_approved_at is None:
        await _start_plan_run(feature.user, feature)
    else:
        await _start_build_run(feature.user, feature)
