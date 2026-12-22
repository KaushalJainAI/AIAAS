"""May this pull request be merged? (docs/CODE_FEATURE_PR_PLAN.md §5)

A pure function over plain records: the caller loads the rows and reads the
pull request, `evaluate` answers with every condition, passed or not, so a page
can show a checklist. Anything missing or unrecognised fails. Who may merge or
override is the route's job, not this function's.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

SEVERITIES = ('blocking', 'warning', 'info')


@dataclass(frozen=True)
class Round:
    id: int
    number: int
    status: str
    head_sha: str
    #: True only when this is the feature's latest round.
    is_current: bool = False


@dataclass(frozen=True)
class Group:
    id: int
    round_id: int
    title: str = ''


@dataclass(frozen=True)
class Finding:
    id: int
    group_id: int
    severity: str
    verified: bool
    message: str = ''


@dataclass(frozen=True)
class Decision:
    id: int
    round_id: int
    verdict: str
    sha: str
    created_at: datetime
    group_id: int | None = None
    finding_id: int | None = None
    note: str = ''


@dataclass(frozen=True)
class PullState:
    state: str
    merged: bool
    head_sha: str
    mergeable_state: str | None


@dataclass(frozen=True)
class Condition:
    key: str
    ok: bool
    message: str


@dataclass(frozen=True)
class GateResult:
    ok: bool
    conditions: tuple[Condition, ...]


def evaluate(round: Round | None, groups: Iterable[Group] | None,
             findings: Iterable[Finding] | None,
             decisions: Iterable[Decision] | None,
             pull: PullState | None) -> GateResult:
    """Every condition of the merge gate, in the order a person would check them."""
    conditions = (
        _round_current(round),
        _round_ready(round),
        _pull_open(pull),
        _head_matches(round, pull),
        _groups_approved(round, groups, decisions),
        _findings_settled(round, findings, decisions),
        _github_clean(pull),
    )
    return GateResult(all(c.ok for c in conditions), conditions)


def _condition(key: str, ok: bool, passed: str, failed: str) -> Condition:
    return Condition(key, ok, passed if ok else failed)


def _round_current(round) -> Condition:
    return _condition(
        'round_current', round is not None and round.is_current is True,
        'This is the latest review.',
        'This is not the latest review of the pull request.')


def _round_ready(round) -> Condition:
    return _condition(
        'round_ready', round is not None and round.status == 'ready',
        'The review is finished.', 'The review is not finished.')


def _pull_open(pull) -> Condition:
    return _condition(
        'pull_open',
        pull is not None and pull.state == 'open' and pull.merged is False,
        'The pull request is open.', 'The pull request is not open.')


def _head_matches(round, pull) -> Condition:
    ok = (round is not None and pull is not None and bool(round.head_sha)
          and pull.head_sha == round.head_sha)
    return _condition(
        'head_matches', ok, 'The pull request has not changed since the review.',
        'The pull request changed after this review, or could not be read.')


def _counts(decision, round) -> bool:
    """A decision made on this round, about the version this round reviewed."""
    return decision.round_id == round.id and bool(round.head_sha)


def _latest(decisions: list) -> Decision | None:
    """By `created_at`, then id. None when the order cannot be told."""
    if not all(isinstance(d.created_at, datetime) and d.id is not None
               for d in decisions):
        return None
    try:
        return max(decisions, key=lambda d: (d.created_at, d.id), default=None)
    except TypeError:  # times with and without a time zone, or mixed ids
        return None


def _groups_approved(round, groups, decisions) -> Condition:
    key = 'groups_approved'
    groups = list(groups) if groups is not None else []
    if round is None or not groups or decisions is None:
        return Condition(key, False, 'There are no approved groups to merge.')
    decisions = list(decisions)
    waiting = []
    for group in groups:
        mine = [
            d for d in decisions
            if group.id is not None and d.group_id == group.id and _counts(d, round)
            # An override is about one finding, not about the group.
            and not (d.verdict == 'override' and d.finding_id is not None)
        ]
        latest = _latest(mine)
        if (group.round_id != round.id or latest is None
                or latest.verdict != 'approve' or latest.sha != round.head_sha):
            waiting.append(group)
    return _condition(
        key, not waiting, 'Every group is approved.',
        f'{len(waiting)} of {len(groups)} groups are not approved: '
        + ', '.join(g.title or f'group {g.id}' for g in waiting[:5])
        + (', ...' if len(waiting) > 5 else ''))


def _overridden(finding, round, decisions) -> bool:
    return finding.id is not None and any(
        d.verdict == 'override' and d.finding_id == finding.id
        and _counts(d, round) and d.sha == round.head_sha
        and isinstance(d.note, str) and bool(d.note.strip())
        for d in decisions)


def _findings_settled(round, findings, decisions) -> Condition:
    key = 'findings_settled'
    if round is None or findings is None:
        return Condition(key, False, 'The findings could not be read.')
    decisions = list(decisions or ())
    open_count = unknown = 0
    for finding in findings:
        if finding.severity not in SEVERITIES:
            unknown += 1
        # Only a plain False counts as unverified.
        elif (finding.severity == 'blocking' and finding.verified is not False
                and not _overridden(finding, round, decisions)):
            open_count += 1
    if unknown:
        return Condition(key, False, f'{unknown} findings have an unknown severity.')
    return _condition(
        key, not open_count, 'No blocking finding is left open.',
        f'{open_count} blocking findings are still open.')


def _github_clean(pull) -> Condition:
    key = 'github_clean'
    if pull is None:
        return Condition(key, False, 'The pull request could not be read from GitHub.')
    if pull.mergeable_state in (None, 'unknown'):
        return Condition(key, False, 'GitHub is still checking the pull request.')
    return _condition(
        key, pull.mergeable_state == 'clean', 'GitHub says it can be merged.',
        f'GitHub says the pull request is "{pull.mergeable_state}", not "clean".')
