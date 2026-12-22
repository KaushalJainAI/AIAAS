"""The merge gate: each condition on its own, and everything passing."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase

from workspaces.gate import (
    Decision, Finding, Group, PullState, Round, evaluate,
)

HEAD = 'a' * 40
OLD = 'b' * 40
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)

ROUND = Round(id=2, number=2, status='ready', head_sha=HEAD, is_current=True)
GROUPS = [Group(1, 2, 'Auth'), Group(2, 2, 'Docs')]
FINDING = Finding(id=5, group_id=1, severity='blocking', verified=True)
PULL = PullState(state='open', merged=False, head_sha=HEAD, mergeable_state='clean')


def decision(id, verdict='approve', group_id=None, finding_id=None, sha=HEAD,
             round_id=2, note='', minutes=0):
    return Decision(id=id, round_id=round_id, verdict=verdict, sha=sha, note=note,
                    created_at=T0 + timedelta(minutes=minutes),
                    group_id=group_id, finding_id=finding_id)


APPROVED = [decision(1, group_id=1), decision(2, group_id=2)]
OVERRIDE = decision(3, 'override', finding_id=5, note='known, accepted')
ALL_KEYS = ['round_current', 'round_ready', 'pull_open', 'head_matches',
            'groups_approved', 'findings_settled', 'github_clean']


class GateTests(TestCase):
    def run_gate(self, round=ROUND, groups=GROUPS, findings=(), decisions=APPROVED,
                 pull=PULL):
        result = evaluate(round, groups, findings, decisions, pull)
        self.assertEqual([c.key for c in result.conditions], ALL_KEYS)
        self.assertTrue(all(c.message for c in result.conditions))
        self.assertEqual(result.ok, all(c.ok for c in result.conditions))
        return result

    def fails(self, *keys, **kwargs):
        result = self.run_gate(**kwargs)
        self.assertEqual([c.key for c in result.conditions if not c.ok], list(keys))
        return {c.key: c.message for c in result.conditions}

    def test_everything_passes(self):
        self.assertTrue(self.run_gate().ok)
        self.assertTrue(self.run_gate(
            findings=[FINDING], decisions=APPROVED + [OVERRIDE]).ok)

    def test_the_round_must_be_current(self):
        self.fails('round_current', round=replace(ROUND, is_current=False))

    def test_the_round_must_be_ready(self):
        for status in ['reviewing', 'failed', 'superseded', '', None]:
            self.fails('round_ready', round=replace(ROUND, status=status))

    def test_the_pull_must_be_open(self):
        for pull in [replace(PULL, state='closed'), replace(PULL, merged=True),
                     replace(PULL, merged=None)]:
            self.fails('pull_open', pull=pull)

    def test_the_head_must_not_have_moved(self):
        self.fails('head_matches', pull=replace(PULL, head_sha=OLD))
        self.fails('head_matches', pull=replace(PULL, head_sha=None))

    def test_every_group_needs_an_approval(self):
        messages = self.fails('groups_approved', decisions=APPROVED[:1])
        self.assertIn('Docs', messages['groups_approved'])

    def test_the_latest_decision_wins(self):
        for verdict in ['reopen', 'request_changes', 'override', 'mystery']:
            later = decision(3, verdict, group_id=1, minutes=1)
            self.fails('groups_approved', decisions=APPROVED + [later])
        # The same moment: the higher id is the later one, in any list order.
        reopen = decision(3, 'reopen', group_id=1)
        self.fails('groups_approved', decisions=[reopen] + APPROVED)
        again = decision(4, group_id=1, minutes=2)
        self.assertTrue(self.run_gate(decisions=[again, reopen] + APPROVED).ok)

    def test_an_approval_of_another_version_or_round_does_not_count(self):
        for stale in [decision(1, group_id=1, sha=OLD),
                      decision(1, group_id=1, round_id=1)]:
            self.fails('groups_approved', decisions=[stale, APPROVED[1]])

    def test_a_round_with_no_groups_never_passes(self):
        self.fails('groups_approved', groups=[])
        self.fails('groups_approved', groups=None)

    def test_a_group_from_another_round_fails(self):
        self.fails('groups_approved', groups=[Group(1, 1), GROUPS[1]])

    def test_an_order_that_cannot_be_told_fails(self):
        for created_at in [None, datetime(2026, 1, 1)]:
            odd = replace(decision(3, group_id=1), created_at=created_at)
            self.fails('groups_approved', decisions=APPROVED + [odd])

    def test_a_blocking_finding_blocks(self):
        self.fails('findings_settled', findings=[FINDING])
        self.fails('findings_settled', findings=[replace(FINDING, verified=None)])
        self.assertTrue(self.run_gate(findings=[
            replace(FINDING, verified=False),
            replace(FINDING, severity='warning'),
            replace(FINDING, severity='info')]).ok)

    def test_an_override_must_be_complete_and_current(self):
        for bad in [replace(OVERRIDE, note=''), replace(OVERRIDE, note='  \n'),
                    replace(OVERRIDE, note=None), replace(OVERRIDE, sha=OLD),
                    replace(OVERRIDE, round_id=1), replace(OVERRIDE, finding_id=6),
                    replace(OVERRIDE, verdict='approve')]:
            with self.subTest(bad=bad):
                self.fails('findings_settled', findings=[FINDING],
                           decisions=APPROVED + [bad])

    def test_an_override_that_names_the_group_does_not_reopen_it(self):
        override = replace(OVERRIDE, group_id=1,
                           created_at=T0 + timedelta(minutes=1))
        self.assertTrue(self.run_gate(
            findings=[FINDING], decisions=APPROVED + [override]).ok)

    def test_unknown_severity_and_missing_findings_fail(self):
        self.fails('findings_settled', findings=[replace(FINDING, severity='critical')])
        self.fails('findings_settled', findings=None)

    def test_github_must_say_clean(self):
        for state in [None, 'unknown']:
            messages = self.fails(
                'github_clean', pull=replace(PULL, mergeable_state=state))
            self.assertIn('still checking', messages['github_clean'])
        for state in ['blocked', 'behind', 'dirty', 'unstable', 'has_hooks', 'CLEAN', '']:
            self.fails('github_clean', pull=replace(PULL, mergeable_state=state))

    def test_nothing_at_all_fails_every_condition(self):
        result = self.run_gate(None, None, None, None, None)
        self.assertEqual([c.ok for c in result.conditions], [False] * 7)

    def test_all_failures_are_reported_together(self):
        self.fails(
            'round_ready', 'head_matches', 'groups_approved', 'findings_settled',
            'github_clean',
            round=replace(ROUND, status='reviewing'), findings=[FINDING], decisions=[],
            pull=replace(PULL, head_sha=OLD, mergeable_state='dirty'))
