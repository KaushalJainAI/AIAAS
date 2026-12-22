"""Request and response shapes for the workspace project routes."""
from rest_framework import serializers

from .models import CodeProject


class WorkspaceCapabilitiesSerializer(serializers.Serializer):
    available = serializers.BooleanField()
    engine = serializers.CharField()


class CodeProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodeProject
        fields = ['id', 'name', 'repo_url', 'default_branch', 'workspace_path']
        read_only_fields = fields


class CodeProjectListSerializer(serializers.Serializer):
    results = CodeProjectSerializer(many=True)
    truncated = serializers.BooleanField()


class CodeProjectCreateSerializer(serializers.Serializer):
    repo_url = serializers.CharField(allow_blank=True)
    # No trimming: a name with a trailing newline must fail the name check, not
    # quietly pass as the trimmed name.
    name = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, trim_whitespace=False,
    )


class WorkspaceErrorSerializer(serializers.Serializer):
    error = serializers.CharField()
    detail = serializers.CharField(required=False)
