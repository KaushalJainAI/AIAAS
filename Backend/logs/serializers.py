"""
Query-parameter validation for `/api/logs/`.

These are `Serializer`s used as input validators, not output renderers — the
responses are assembled as plain dicts in `queries.py`, because most of them are
aggregates with no single model behind them.

`workflow_id` keeps its name because it is part of the wire contract; see the
module docstring in `views.py`.
"""
from rest_framework import serializers

from workflow_backend.thresholds import CHANGE_LIST_LIMIT, REVISION_TIMELINE_LIMIT


class AnalyticsFilterSerializer(serializers.Serializer):
    """Filters for the insights endpoints."""

    days = serializers.IntegerField(default=30, min_value=1, max_value=365)
    workflow_id = serializers.IntegerField(required=False, allow_null=True)
    #: When true, the overview also returns the previous `days` window as
    #: `previous` so the page can show deltas rather than bare totals.
    compare = serializers.BooleanField(default=False, required=False)


class ExecutionListFilterSerializer(serializers.Serializer):
    """Filters and cursor for the execution list.

    Pagination is cursor-based, so there is deliberately no `offset` here: an
    `offset` alongside a cursor is a promise the API cannot keep (the query
    layer reads the cursor and ignores the number). A caller that needs a total
    gets it from the first (uncursored) page's `count`.
    """

    workflow_id = serializers.IntegerField(required=False, allow_null=True)
    status = serializers.CharField(required=False, allow_null=True)
    #: Who started the run. Validated against the model's own choices so a
    #: typo returns 400 rather than an empty list that reads as "no such runs".
    caller = serializers.ChoiceField(
        choices=['api', 'chat', 'orchestrator', 'trigger', 'eval', 'mission'],
        required=False, allow_null=True,
    )
    limit = serializers.IntegerField(default=20, min_value=1, max_value=100)
    cursor = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    #: Machine-readable failure kind (`ExecutionLog.failure_category`). Validated
    #: against the model's own choices so a typo 400s rather than returning an
    #: empty list that reads as "no such runs".
    failure_category = serializers.ChoiceField(
        choices=[
            'provider', 'step_budget', 'tool_error', 'guardrail', 'contract',
            'timeout', 'cancelled', 'interrupted', 'other',
        ],
        required=False, allow_null=True, allow_blank=True,
    )


class RevisionListFilterSerializer(serializers.Serializer):
    """Page controls for the configuration timeline.

    Keyset, not offset: `SubAgentRevision.number` is monotonic per agent and is
    already the sort key, so a cursor stays correct even when a save lands
    between two pages. An offset would silently repeat a row there — and the
    page that reads this is the one someone opens *while* tuning the agent.
    """

    limit = serializers.IntegerField(
        default=20, min_value=1, max_value=REVISION_TIMELINE_LIMIT
    )
    cursor = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class BulkDeleteSerializer(serializers.Serializer):
    """One of `{ids}` or `{status, older_than_days}` — never neither.

    `ids` are execution UUIDs as strings (validated as UUIDs here so a typo
    400s rather than silently matching nothing). `status` is limited to
    terminal failure states: deleting finished work in bulk is for clearing
    failures and old noise, not for wiping successes by accident.
    """

    ids = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False,
    )
    status = serializers.ChoiceField(
        choices=['failed', 'cancelled', 'timeout'], required=False,
    )
    older_than_days = serializers.IntegerField(
        min_value=1, max_value=365, required=False,
    )

    def validate(self, data):
        if not data.get('ids') and not data.get('status'):
            raise serializers.ValidationError(
                'Pass `ids` or `status` (with optional `older_than_days`).'
            )
        return data


class ChangeRevertSerializer(serializers.Serializer):
    """Body of `POST /api/logs/changes/sets/<id>/revert/`.

    Absent `change_ids` means "the whole set". Present, it is the subset to undo,
    and the list is capped so the request cannot name an unbounded set of ids.
    """

    change_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        max_length=CHANGE_LIST_LIMIT, required=False,
    )


class UsageFilterSerializer(serializers.Serializer):
    """The window for `/api/logs/usage/`: whole days back from now."""

    days = serializers.IntegerField(default=30, min_value=1, max_value=365)


class _UsageFigures(serializers.Serializer):
    """The figures every usage row carries. Money is a string, never a float."""

    calls = serializers.IntegerField()
    input_tokens = serializers.IntegerField()
    output_tokens = serializers.IntegerField()
    images = serializers.IntegerField()
    videos = serializers.IntegerField()
    audio = serializers.IntegerField()
    cost_usd = serializers.CharField()
    cost_inr = serializers.CharField()
    #: `billed` | `estimated` | `unpriced`: the weakest part of the row.
    cost_source = serializers.CharField()
    #: Calls that did not produce their output (a failed reply, a run that
    #: ended failed, a generation the provider failed). Their charge is in the
    #: cost columns and again in `failed_cost_*`.
    failed_attempts = serializers.IntegerField()
    failed_cost_usd = serializers.CharField()
    failed_cost_inr = serializers.CharField()


class UsageTotalsSerializer(_UsageFigures):
    pass


class UsageModelRowSerializer(_UsageFigures):
    model = serializers.CharField()


class UsageDayRowSerializer(_UsageFigures):
    date = serializers.CharField()


class UsageSummarySerializer(serializers.Serializer):
    period_days = serializers.IntegerField()
    totals = UsageTotalsSerializer()
    by_model = UsageModelRowSerializer(many=True)
    #: True when there were more models than `by_model` holds (costliest kept).
    by_model_truncated = serializers.BooleanField()
    by_day = UsageDayRowSerializer(many=True)
