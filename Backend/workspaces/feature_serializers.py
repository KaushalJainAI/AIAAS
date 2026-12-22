"""Request and response shapes of the code feature routes (fixed shapes)."""
from rest_framework import serializers

from .models import CodeFeature

_RUN_STATUSES = ['pending', 'running', 'paused', 'completed', 'failed',
                 'cancelled', 'timeout']
MAX_INTENT = 10_000
MAX_NOTE = 4_000
MAX_COMMAND = 300


class CodeFeatureSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    project = serializers.IntegerField()
    project_name = serializers.CharField()
    title = serializers.CharField()
    status = serializers.ChoiceField(choices=CodeFeature.STATUS_CHOICES)
    needs_you = serializers.BooleanField()
    ready_for_pr = serializers.BooleanField()
    pr_number = serializers.IntegerField(allow_null=True)
    pr_url = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class CodeFeatureListSerializer(serializers.Serializer):
    results = CodeFeatureSummarySerializer(many=True)
    truncated = serializers.BooleanField()


class CodePlanTaskSerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    instructions = serializers.CharField()
    acceptance = serializers.CharField()
    claims = serializers.ListField(child=serializers.CharField())
    depends_on = serializers.ListField(child=serializers.CharField())


class CodePlanSerializer(serializers.Serializer):
    goal = serializers.CharField()
    tasks = CodePlanTaskSerializer(many=True)
    risks = serializers.ListField(child=serializers.CharField())


class FeatureRunSerializer(serializers.Serializer):
    execution_id = serializers.CharField()
    status = serializers.ChoiceField(choices=_RUN_STATUSES)


class CodeCommandsSerializer(serializers.Serializer):
    """Each one line; `""` means none."""

    install = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    test = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    lint = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    build = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)


class BuildTestsSerializer(serializers.Serializer):
    command = serializers.CharField()
    passed = serializers.BooleanField(allow_null=True)
    output_tail = serializers.CharField()


class BuildResultSerializer(serializers.Serializer):
    summary = serializers.CharField()
    tests = BuildTestsSerializer(allow_null=True)
    followups = serializers.ListField(child=serializers.CharField())


class FeatureCanSerializer(serializers.Serializer):
    approve_plan = serializers.BooleanField()
    replan = serializers.BooleanField()
    open_pr = serializers.BooleanField()
    cancel = serializers.BooleanField()
    retry = serializers.BooleanField()


class CodeFeatureDetailSerializer(CodeFeatureSummarySerializer):
    intent = serializers.CharField()
    error = serializers.CharField()
    base_branch = serializers.CharField()
    branch = serializers.CharField()
    plan_approved_at = serializers.DateTimeField(allow_null=True)
    plan = CodePlanSerializer(allow_null=True)
    plan_run = FeatureRunSerializer(allow_null=True)
    build_run = FeatureRunSerializer(allow_null=True)
    suggested_commands = CodeCommandsSerializer(allow_null=True)
    commands = CodeCommandsSerializer()
    build_result = BuildResultSerializer(allow_null=True)
    can = FeatureCanSerializer()


class CodeDiffFileSerializer(serializers.Serializer):
    path = serializers.CharField()
    old_path = serializers.CharField(allow_null=True)
    status = serializers.ChoiceField(choices=['added', 'modified', 'deleted', 'renamed'])
    additions = serializers.IntegerField()
    deletions = serializers.IntegerField()
    patch = serializers.CharField(allow_null=True)


class CodeFeatureDiffSerializer(serializers.Serializer):
    files = CodeDiffFileSerializer(many=True)
    additions = serializers.IntegerField()
    deletions = serializers.IntegerField()
    truncated = serializers.BooleanField()


class CodeFeatureCreateSerializer(serializers.Serializer):
    project = serializers.IntegerField()
    intent = serializers.CharField(max_length=MAX_INTENT)
    title = serializers.CharField(required=False, allow_blank=True, max_length=200)


class ApprovePlanSerializer(serializers.Serializer):
    commands = CodeCommandsSerializer(required=False)


class ReplanSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=MAX_NOTE)
