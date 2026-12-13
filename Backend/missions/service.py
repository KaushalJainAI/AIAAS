"""
After a mission run ends: decide done / waiting / next run / paused.

A run ends; `after_run` decides: the agent called
`complete_mission(summary)` with all todos done -> done; the agent called
`wait_for(event, filter, timeout)` -> waiting; open todos, budget left,
under max_runs -> next run now; budget, deadline or max_runs exhausted ->
paused, and the user is notified with what is left.

Safety: max_runs (default 20), budget_inr (required), deadline (default 7
days), and a no-progress detector (three consecutive runs with no todo
change and no new file -> pause and ask the user).
"""
from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

logger = logging.getLogger(__name__)

#: Consecutive runs with no todo change and no new file before pausing.
NO_PROGRESS_RUNS = 3


def after_run(mission, run_result: dict) -> str:
    """Decide the mission's next state after one run. Returns the new status."""
    from missions.models import Mission

    mission.runs_done = (mission.runs_done or 0) + 1
    mission.spent_inr = (mission.spent_inr or 0) + int(run_result.get('spend_inr') or 0)
    todos = run_result.get('todos') or []
    mission.plan = todos

    if run_result.get('completed'):
        mission.status = 'done'
        mission.last_report = str(run_result.get('summary') or '')[:2000]
        mission.save(update_fields=[
            'runs_done', 'spent_inr', 'plan', 'status', 'last_report',
            'updated_at'])
        return 'done'

    if run_result.get('wait_for'):
        mission.wait_for = run_result['wait_for'] or {}
        timeout = run_result.get('wait_timeout_s') or 86400
        mission.status = 'waiting'
        mission.next_wake_at = timezone.now() + timedelta(seconds=timeout)
        mission.save(update_fields=[
            'runs_done', 'spent_inr', 'plan', 'status', 'wait_for',
            'next_wake_at', 'updated_at'])
        return 'waiting'

    open_todos = [t for t in todos
                  if str(t.get('status') or 'open').lower() not in ('done', 'blocked')]
    exhausted = (
        (mission.runs_done or 0) >= (mission.max_runs or 20)
        or (mission.budget_inr and mission.spent_inr >= mission.budget_inr)
        or (mission.deadline and timezone.now() > mission.deadline)
    )
    if not open_todos and not run_result.get('wait_for'):
        mission.status = 'done'
        mission.save(update_fields=[
            'runs_done', 'spent_inr', 'plan', 'status', 'updated_at'])
        return 'done'
    if exhausted:
        mission.status = 'paused'
        mission.save(update_fields=[
            'runs_done', 'spent_inr', 'plan', 'status', 'updated_at'])
        try:
            _notify(mission, 'Mission paused',
                    'Budget, deadline or run limit reached with work left.')
        except Exception:  # noqa: BLE001
            pass
        return 'paused'

    no_progress = int(run_result.get('no_progress_streak') or 0)
    mission.no_progress_runs = no_progress
    if no_progress >= NO_PROGRESS_RUNS:
        mission.status = 'paused'
        mission.save(update_fields=[
            'runs_done', 'spent_inr', 'plan', 'status', 'no_progress_runs',
            'updated_at'])
        try:
            _notify(mission, 'Mission paused',
                    f'{NO_PROGRESS_RUNS} runs in a row made no progress. '
                    'Check the plan, then resume it.')
        except Exception:  # noqa: BLE001
            pass
        return 'paused'

    mission.status = 'active'
    mission.next_wake_at = timezone.now()
    mission.wait_for = {}
    mission.save(update_fields=[
        'runs_done', 'spent_inr', 'plan', 'status', 'next_wake_at',
        'wait_for', 'no_progress_runs', 'updated_at'])
    return 'active'


#: How long a mission waits before retrying after a run failed.
FAILED_RUN_BACKOFF = timedelta(minutes=10)


def after_failed_run(mission, spend_inr: int, error: str) -> str:
    """A run ended failed or timed out: count it, then retry later or pause.

    Not `after_run`: a failed run's empty plan would read as "no open todos",
    which `after_run` treats as done — a mission would be marked finished by
    the first provider outage. A failure counts as a run with no progress, so
    three in a row pause the mission and tell the owner why.
    """
    mission.runs_done = (mission.runs_done or 0) + 1
    mission.spent_inr = (mission.spent_inr or 0) + int(spend_inr or 0)
    mission.no_progress_runs = (mission.no_progress_runs or 0) + 1
    mission.last_report = f'Last run failed: {error}'[:2000]
    exhausted = (
        (mission.runs_done or 0) >= (mission.max_runs or 20)
        or (mission.budget_inr and mission.spent_inr >= mission.budget_inr)
        or (mission.deadline and timezone.now() > mission.deadline)
        or mission.no_progress_runs >= NO_PROGRESS_RUNS
    )
    if exhausted:
        mission.status = 'paused'
        mission.next_wake_at = None
    else:
        mission.status = 'active'
        mission.next_wake_at = timezone.now() + FAILED_RUN_BACKOFF
    mission.save(update_fields=[
        'runs_done', 'spent_inr', 'no_progress_runs', 'last_report', 'status',
        'next_wake_at', 'updated_at'])
    if exhausted:
        try:
            _notify(mission, 'Mission paused', mission.last_report)
        except Exception:  # noqa: BLE001
            pass
    return mission.status


def _notify(mission, title: str, message: str) -> None:
    from notifications.utils import create_notification

    create_notification(mission.user, 'mission_update', title, message,
                        data={'mission_id': mission.id}, send_email=False)


#: What the owner may ask for, by verb: the statuses it applies from, and the
#: status it leaves. Finished missions (done, failed, cancelled) take no
#: action at all: cancelled is final, so a resume cannot re-arm a chain the
#: owner stopped (R4), and a finished mission is not paused.
TRANSITIONS = {
    'pause': (('active', 'waiting'), 'paused'),
    'resume': (('paused',), 'active'),
    'cancel': (('active', 'waiting', 'paused'), 'cancelled'),
}


class MissionConflict(Exception):
    """The mission is not in a state this action can apply to. The message says so."""


def _conflict(verb: str, status: str) -> MissionConflict:
    if status in ('done', 'failed', 'cancelled'):
        return MissionConflict(
            f'Cannot {verb} a mission that is {status}. Finished missions cannot be changed.')
    return MissionConflict(f'Cannot {verb} a mission that is {status}.')


async def stop_run(execution_id: str) -> str:
    """Stop a mission's run and withdraw the approvals it left pending (R17).

    Through the same door the Run view uses (`cancel_agent_run`). A run this
    process cannot reach (another worker, or one inside a parent run) is
    logged and left to recovery; its pending approvals are withdrawn either
    way, so nobody is asked to approve a step that no longer happens.
    Returns the status the run ends in, or '' when there was no run.
    """
    import logging as _logging

    from agents.agent.runtime import LIVE_RUN_STATUSES, CannotCancel, cancel_agent_run
    from agents.models import HITLRequest
    from logs.models import ExecutionLog
    from django.utils import timezone

    log = await ExecutionLog.objects.filter(execution_id=execution_id).afirst()
    status = ''
    if log is not None:
        status = log.status
        if log.status in LIVE_RUN_STATUSES:
            try:
                status = await cancel_agent_run(log)
            except CannotCancel as exc:
                _logging.getLogger(__name__).warning(
                    '[Missions] run %s could not be stopped here: %s', execution_id, exc)
            except Exception:  # noqa: BLE001 — the mission is cancelled either way
                _logging.getLogger(__name__).exception(
                    '[Missions] stopping run %s failed', execution_id)
    await HITLRequest.objects.filter(
        execution__execution_id=execution_id, status='pending',
    ).aupdate(status='cancelled', responded_at=timezone.now())
    return status


async def act(user_id, mission_id: int, verb: str):
    """Apply an owner's pause, resume or cancel to one mission.

    Returns the mission after the action, or None when it is not this user's.
    Raises `MissionConflict` when the verb does not apply to the mission's
    current status. Each status change is one conditional UPDATE, so two
    requests (or the sweep) cannot both win. A cancel clears the mission's
    run id before stopping the run, so the sweep never settles a cancelled
    mission as if its run had finished.
    """
    from asgiref.sync import sync_to_async
    from django.utils import timezone

    from missions.models import Mission
    from missions.sweep import STARTING

    allowed_from, to = TRANSITIONS[verb]
    now = timezone.now()

    for _ in range(3):
        row = await Mission.objects.filter(id=mission_id, user_id=user_id).afirst()
        if row is None:
            return None
        if row.status not in allowed_from:
            raise _conflict(verb, row.status)

        execution_id = row.current_execution_id
        fields: dict = {'status': to, 'updated_at': now}
        if verb == 'resume':
            fields['next_wake_at'] = now
            # A person looked and said go on: the stall count starts again.
            fields['no_progress_runs'] = 0
            if execution_id and execution_id != STARTING:
                from logs.models import ExecutionLog
                from agents.agent.runtime import LIVE_RUN_STATUSES

                log = await ExecutionLog.objects.filter(execution_id=execution_id).afirst()
                if log is None or log.status not in LIVE_RUN_STATUSES:
                    # The run it waits on has already ended: forget it, or the
                    # resumed mission would be settled against a dead run.
                    fields['current_execution_id'] = ''
        elif verb == 'cancel':
            fields['next_wake_at'] = None
            fields['current_execution_id'] = ''

        changed = await Mission.objects.filter(
            id=mission_id, user_id=user_id, status__in=allowed_from,
            current_execution_id=row.current_execution_id,
        ).aupdate(**fields)
        if not changed:
            continue  # moved under us: read it again and judge the new status
        if verb == 'cancel' and execution_id and execution_id != STARTING:
            await stop_run(execution_id)
        return await Mission.objects.filter(id=mission_id).afirst()

    raise MissionConflict('The mission changed while it was being updated. Try again.')
