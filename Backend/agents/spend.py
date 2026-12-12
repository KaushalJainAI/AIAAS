"""
What an agent has spent, in the unit its cap is written in.

One conversion, in one place, read by the guardrail that refuses a run
(`agent/runtime.py::check_guardrails`), by the guard that stops a run part-way
(`AgentSpendGuard`, read by `chat/turn/agent.py::agent_node`) and by the number
the agent list shows (`views/agents.py::_with_stats`). That is the whole point
of the module: a cap enforced against one number while the UI displays another
is a cap the user cannot reason about.

There are now two ways to price a run, and this module is where they meet.

**Accurate, when the run recorded a cost.** Since runs began recording their
token breakdown (`llm/usage.py`) and pricing each turn against the model it
actually ran on (`llm/pricing.py`), `ExecutionLog.cost_usd` is a real figure —
OpenRouter's own charge where it reported one, our price table otherwise.

**Blended, when it did not.** Every run predating that, and every run on a
model with no price on record, has only `tokens_used`. Those are costed at one
flat rate. It is deliberately not a per-model table: this is a blast-radius
control, not billing, and a second price table that must be kept current would
be neither right nor maintained.

The mix matters more than either half. A cap must never *stop* working because
a model is missing from the registry, so an unpriced run falls back rather than
counting as free — that is the whole reason the fallback survives at all.

**The cap itself** is `guardrails['spendCapRupees']`: a whole number of rupees,
or `None` for unlimited. `0` is a real cap: no spend at all. (Before 2026-12-12
`0` meant unlimited, and the migration that made `None` the unlimited value
rewrote every existing `0` to `None` so no agent changed behaviour.)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from workflow_backend.thresholds import RUPEES_PER_MILLION_TOKENS

#: Cost sources we trust enough to bill from. `unpriced` is deliberately absent:
#: it means "we do not know", and a run we cannot price must be charged at the
#: blended rate rather than at zero.
PRICED_SOURCES = ('billed', 'estimated')

#: CostEntry kinds already inside `ExecutionLog.cost_usd` through the step-result
#: rollup (`runtime._tool_costs` parses `cost_usd` out of `AgentStep.result`).
#: Those rows are the ledger copy of the same charge, so `aggregate_rupees`
#: excludes them — counting both would charge one image twice. Every other
#: kind is ledger-only and is added on top. A row marked `status='failed'` is
#: never in the rollup (the step failed, so it returned no cost), so it counts.
LEDGER_ROLLED_KINDS = frozenset({'image'})

#: How far above the current spend a suggested new cap sits, in rupees.
SPEND_CAP_STEP_RUPEES = 100


def rupees_for(tokens: int | None) -> int:
    """Approximate rupee cost of `tokens` at the blended rate, rounded up.

    Rounded *up* so a run is never free: a floor would let an unbounded number
    of small runs sit at zero and never approach the cap, which is the failure
    this whole path exists to prevent.
    """
    tokens = int(tokens or 0)
    if tokens <= 0:
        return 0
    return -(-tokens * RUPEES_PER_MILLION_TOKENS // 1_000_000)


def rupees_for_usd(usd: Decimal | float | str | None) -> int:
    """Rupee cost of a recorded USD figure, rounded up for the same reason."""
    from llm.pricing import usd_to_inr

    if usd is None:
        return 0
    inr = usd_to_inr(usd)
    if inr <= 0:
        return 0
    return int(inr.to_integral_value(rounding=ROUND_CEILING))


def aggregate_rupees(queryset) -> int:
    """Total rupee spend across an `ExecutionLog` queryset.

    Two sums rather than a row-by-row loop, because both callers are on a hot
    path (a guardrail before every run, and a list endpoint). Priced runs are
    summed in USD and converted once; the rest fall back to the blended rate.

    `cost_source` is a plain CharField, so `exclude` is safe here — unlike the
    JSON-key filter in `notifications/reminders.py`, where `NOT (key = False)`
    is NULL for a missing key and silences the rows it should match.

    On top of both, the cost ledger (`logs.CostEntry`): non-token spend filed
    by priced tools through `logs/costs.py::record`. Rolled rows
    (`LEDGER_ROLLED_KINDS`, status ok) are excluded, so one image is never
    charged twice; every other row counts here and nowhere else. Finally the
    amounts a run could not file in the ledger (`unrecorded_rupees`), so a
    failed write still counts against the cap.
    """
    from django.db.models import Q, Sum

    from logs.models import CostEntry

    totals = queryset.aggregate(
        priced_usd=Sum('cost_usd', filter=Q(cost_source__in=PRICED_SOURCES)),
        unpriced_tokens=Sum(
            'tokens_used', filter=~Q(cost_source__in=PRICED_SOURCES)
        ),
        parked=Sum('unrecorded_rupees'),
    )
    ledger = CostEntry.objects.filter(execution__in=queryset).exclude(
        kind__in=LEDGER_ROLLED_KINDS, status='ok',
    ).aggregate(total=Sum('amount_inr'))['total'] or 0
    return (
        rupees_for_usd(totals['priced_usd'])
        + rupees_for(totals['unpriced_tokens'])
        + int(ledger)
        + int(totals['parked'] or 0)
    )


def run_rupees(execution_pk: int | None) -> int:
    """What one run has spent so far, before it has closed. Sync.

    `aggregate_rupees` reads a run's `cost_usd`, which is only rolled up when
    the run closes, so a run in flight would show zero to its own cap. This
    reads the same three sources from the rows that exist already: its turns
    (one per model call, written as each call finishes), its ledger rows and
    what was parked on it. Curation folds are not in it until close — see the
    note on `AgentSpendGuard`.
    """
    if not execution_pk:
        return 0
    from django.db.models import Q, Sum

    from logs.models import AgentTurn, CostEntry, ExecutionLog

    turns = AgentTurn.objects.filter(execution_id=execution_pk).aggregate(
        priced_usd=Sum('cost_usd', filter=Q(cost_source__in=PRICED_SOURCES)),
        unpriced_tokens=Sum('tokens', filter=~Q(cost_source__in=PRICED_SOURCES)),
    )
    ledger = CostEntry.objects.filter(execution_id=execution_pk).aggregate(
        total=Sum('amount_inr'))['total'] or 0
    parked = ExecutionLog.objects.filter(pk=execution_pk).values_list(
        'unrecorded_rupees', flat=True).first() or 0
    return (
        rupees_for_usd(turns['priced_usd'])
        + rupees_for(turns['unpriced_tokens'])
        + int(ledger)
        + int(parked)
    )


def agent_rupees_this_month(agent, user, *, exclude_execution_pk: int | None = None) -> int:
    """What `agent` has cost `user` since the start of this month. Sync.

    `exclude_execution_pk` leaves one run out: a run asking how much it has
    spent must not count its own closed rows twice, once here and once live.
    """
    from django.utils import timezone

    from logs.models import ExecutionLog

    start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    runs = ExecutionLog.objects.filter(user=user, subagent=agent, created_at__gte=start)
    if exclude_execution_pk is not None:
        runs = runs.exclude(pk=exclude_execution_pk)
    return aggregate_rupees(runs.exclude(caller='eval'))


def suggested_cap(cap: int, spent: int) -> int:
    """The cap a person is offered when a run reaches it: double, and always
    above what is already spent, so one approval buys a real amount of work."""
    return max(2 * int(cap or 0), int(spent) + SPEND_CAP_STEP_RUPEES)


@dataclass(frozen=True, slots=True)
class SpendCapHit:
    """A run that has reached its cap. Read by `chat/turn/agent.py::agent_node`,
    which pauses on it (attended) or stops (unattended). Duck-typed there, so
    the turn engine never imports this module. The two sentences are built here
    so the words a person reads about a cap are written in one place."""

    spent: int
    cap: int
    suggested: int
    #: What the person is asked when the run pauses.
    ask: str
    #: What the run says when it stops because nobody raised the cap.
    stop: str


class AgentSpendGuard:
    """Checks an agent run's spend before each model call.

    Built by `agent/runtime.py::run_agent` once the run's log is open, so the
    guard knows the run's own row: its closed rows are left out of the month
    sum and its live rows are added instead, which is what keeps a paused and
    resumed run from being charged for the same turn twice.

    The cap is the value the run started under (`agent.guardrails`), not a
    fresh read: a worker's cap is its share of the parent's, set in memory, and
    a raised cap takes effect on the resume, which starts a new run.

    Not counted mid-run: the context-curation fold. It is a real model call,
    but it is written to the run only at close, so a run that folds its
    transcript can overshoot by one fold. A known gap, recorded in
    DESIGN_HISTORY.md.
    """

    def __init__(self, *, agent, user, cap: int | None, execution_pk: int | None,
                 pausable: bool) -> None:
        self.agent = agent
        self.user = user
        self.cap = cap
        self.execution_pk = execution_pk
        #: True when a person is watching: the run pauses and asks. False: the
        #: run stops with the same message and nobody is asked.
        self.pausable = pausable

    async def check(self) -> SpendCapHit | None:
        from asgiref.sync import sync_to_async

        if self.cap is None:
            return None
        spent = await sync_to_async(self._spent)()
        if spent < self.cap:
            return None
        return make_hit(spent, int(self.cap))

    def _spent(self) -> int:
        return (agent_rupees_this_month(self.agent, self.user,
                                        exclude_execution_pk=self.execution_pk)
                + run_rupees(self.execution_pk))


def make_hit(spent: int, cap: int) -> SpendCapHit:
    """A `SpendCapHit` for a run that has spent `spent` against `cap`."""
    suggested = suggested_cap(cap, spent)
    return SpendCapHit(
        spent=spent, cap=cap, suggested=suggested,
        ask=(f'This task has spent ₹{spent} of its ₹{cap} cap. Raise the cap '
             f'to ₹{suggested} (or unlimited) and continue?'),
        stop=(f'This agent stopped at its ₹{cap} monthly spend cap '
              f'(₹{spent} spent). Raise the cap in its settings to run it again.'),
    )
