"""
Answering a run that paused at its spend cap.

A watched run that reaches its cap pauses before its next model call and opens
an Inbox row, the same row an approval makes (`agent/stream.py::_spend_cap_requested`).
Whoever answers it does one of two things, and both go through `decide`:

* **Raise the cap** (approve): the agent's `spendCapRupees` is saved through
  `AgentSerializer`, the one save path, to the number they gave (or unlimited),
  and the run is then resumed by the caller, which reads the cap afresh.
* **Stop** (reject): the run is resumed past the pause and stops with the cap
  message (`chat/turn/agent.py::_spend_gate`), closed as failed.

The new cap has to cover what is already spent. Refusing a cap that would
pause the run again straight away is cheaper than letting an approval do
nothing and the run ask again.
"""
from __future__ import annotations

import logging
import types
from typing import Any

from asgiref.sync import sync_to_async

logger = logging.getLogger(__name__)

#: Asked for: the cap the pause offered (double the current cap, and always
#: above what is spent). The default when an answer names no number.
SUGGESTED = 'suggested'

#: The call-id prefix every spend-cap pause is filed under.
SPEND_CAP_PREFIX = 'spend-cap:'


class SpendCapRefused(ValueError):
    """The answer cannot be applied (a cap that does not cover the spend, or a
    value that is not a cap). Shown to the person; nothing is changed."""


def is_spend_cap_call(call_id: str) -> bool:
    return str(call_id or '').startswith(SPEND_CAP_PREFIX)


def parse_cap(value: Any) -> int | None:
    """A cap as a person typed or picked it: a whole number of rupees, or
    unlimited (`None`, `''` or the word). Refuses anything else."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise SpendCapRefused('The cap must be a number of rupees, or unlimited.')
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('', 'unlimited', 'none', 'null'):
            return None
        try:
            value = int(text)
        except ValueError as exc:
            raise SpendCapRefused('The cap must be a number of rupees, or unlimited.') from exc
    if not isinstance(value, int):
        raise SpendCapRefused('The cap must be a number of rupees, or unlimited.')
    if value < 0:
        raise SpendCapRefused('The cap cannot be negative.')
    return value


async def decide(agent, user, *, thread_id: str, call_id: str, approve: bool,
                 new_cap: int | None | str = SUGGESTED, reason: str = '') -> None:
    """Record the answer to a spend-cap pause. The caller resumes the run.

    Approve saves the new cap first, so a save that fails leaves the pause
    open for another answer. Reject only records the refusal; the run stops
    itself when it resumes.
    """
    from chat.turn.agent import approve_tool_call, reject_tool_call

    if not approve:
        await reject_tool_call(thread_id, call_id,
                               reason=reason or 'The spend cap was not raised.',
                               user_id=user.id)
        return
    spent, suggested = await sync_to_async(_spent_and_suggested)(agent, user, thread_id)
    cap = suggested if new_cap == SUGGESTED else new_cap
    if cap is not None and cap <= spent:
        raise SpendCapRefused(
            f'₹{cap} does not cover the ₹{spent} already spent. Choose a higher cap, '
            f'or unlimited.')
    await sync_to_async(_save_cap)(agent, user, cap)
    await approve_tool_call(thread_id, call_id, scope='once',
                            session_key=thread_id, user_id=user.id)
    logger.info('[Agent] Spend cap of agent %s set to %s on thread %s',
                agent.id, 'unlimited' if cap is None else cap, thread_id)


def _spent_and_suggested(agent, user, thread_id: str) -> tuple[int, int]:
    """What the paused run has spent so far, and the cap offered for it. Sync."""
    from agents.agent.runtime import spend_cap_of
    from agents.spend import agent_rupees_this_month, run_rupees, suggested_cap
    from logs.models import ExecutionLog

    # Read directly: `runtime._find_paused_log` is an async wrapper, and this
    # runs inside `sync_to_async` already.
    log_pk = (ExecutionLog.objects.filter(
        subagent=agent, status='paused', thread_id=thread_id,
    ).order_by('-started_at').values_list('pk', flat=True).first())
    spent = agent_rupees_this_month(agent, user, exclude_execution_pk=log_pk) + run_rupees(log_pk)
    return spent, suggested_cap(spend_cap_of(agent) or 0, spent)


def _save_cap(agent, user, cap: int | None) -> None:
    """Save the agent with its cap changed, through `AgentSerializer` — the same
    path a PATCH from the builder takes, so nothing else about the agent moves.
    Sync."""
    from agents.config import AgentSerializer
    from logs import revisions

    current = AgentSerializer.to_config(agent)
    merged = {k: v for k, v in current.items()
              if k not in ('id', 'status', 'created_at', 'updated_at')}
    merged['spendCapRupees'] = cap
    merged = AgentSerializer.prune_missing_refs(dict(merged), user)
    serializer = AgentSerializer(data=merged,
                                 context={'request': types.SimpleNamespace(user=user)})
    if not serializer.is_valid():
        first = next(iter(serializer.errors.values()), ['The agent could not be saved.'])
        raise SpendCapRefused(str(first[0] if isinstance(first, list) else first))
    AgentSerializer.apply(agent, serializer.validated_data).save()
    AgentSerializer.sync_schedule(agent, serializer.validated_data)
    revisions.record(agent, user=user, source='update')
