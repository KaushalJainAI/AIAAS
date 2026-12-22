"""
One persistent, isolated Linux machine per user.

`execute_python` is a dead process per snippet; a pipeline, a test suite or a
scheduled job needs a place that keeps files, keeps packages and keeps
running. That place is a `Workspace`: one per user in v1, idle-hibernated
after 15 min, quotas enforced, destroyed on account deletion.

What never enters one: platform secrets. No `.env`, no DB credentials, no
`SECRET_KEY` — secrets arrive only as named references into a single
command's environment, resolved after approval. The workspace is the one
place in this platform where model-chosen commands run outside a denylist,
and the VM boundary (or the docker container standing in for it in dev) is
what makes that acceptable — not a list of forbidden words.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models


class Workspace(models.Model):
    """One user's machine."""

    STATUS_CHOICES = [
        ('creating', 'Creating'),
        ('running', 'Running'),
        ('hibernated', 'Hibernated'),
        ('failed', 'Failed'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workspace',
        help_text='One per user in v1. Destroyed with the account.',
    )
    #: The engine-side id (docker container name, provider id).
    provider_id = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='creating')
    disk_gb = models.IntegerField(default=5)
    #: `none` (no network) or `bridge` (default routes). The per-host
    #: allowlist (`workspaceEgress`) is enforced by the production provider;
    #: the docker engine honours `none` vs anything else.
    egress_policy = models.CharField(max_length=12, default='bridge')
    #: Webhook credential for job completion callbacks.
    secret = models.CharField(max_length=64, blank=True, default='')
    last_active_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'workspace of {self.user_id} ({self.status})'


class WorkspaceJob(models.Model):
    """One detached command: started by a run, finished on its own time."""

    STATUS_CHOICES = [
        ('running', 'Running'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name='jobs',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workspace_jobs',
    )
    name = models.CharField(max_length=120)
    cmd = models.TextField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='running')
    exit_code = models.IntegerField(null=True, blank=True)
    #: Where the log lives: engine-side path, fetched on `job_logs`.
    log_path = models.CharField(max_length=500, blank=True, default='')
    timeout_s = models.IntegerField(default=6 * 3600)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['workspace', 'status']),
        ]

    def __str__(self):
        return f'job {self.id} ({self.status}): {self.name}'


class CodeProject(models.Model):
    """One repo checked out into the user's workspace."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='code_projects',
    )
    name = models.CharField(max_length=120)
    repo_url = models.CharField(max_length=500, blank=True, default='')
    default_branch = models.CharField(max_length=120, blank=True, default='main')
    workspace_path = models.CharField(
        max_length=500,
        help_text='Project root on the workspace disk, e.g. /home/user/projects/api',
    )
    github_secret_ref = models.CharField(max_length=200, blank=True, default='')
    #: Resolved commands per class, e.g. `{"test": "pytest -q", "lint":
    #: "ruff check ."}`. The scout's map fills this; `ws_run` accepts a class
    #: name or a literal that prefix-matches one of these for an allowed class.
    commands = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'name'], name='unique_code_project_per_user'),
        ]

    def __str__(self):
        return f'{self.name} ({self.user_id})'


class CodeChange(models.Model):
    """One file an agent run changed, so the UI shows and reverts per file."""

    run = models.ForeignKey(
        'logs.ExecutionLog',
        on_delete=models.CASCADE,
        related_name='code_changes',
    )
    path = models.CharField(max_length=500)
    before_hash = models.CharField(max_length=64, blank=True, default='')
    after_hash = models.CharField(max_length=64, blank=True, default='')
    diff = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.path} @ {self.run_id}'


class CodeLease(models.Model):
    """One file (or subtree) one run is writing, so no other run writes it.

    Only writes lock — readers are never blocked. A lease is a normalised path
    or a `dir/**` subtree pattern, held by the `ExecutionLog` that took it.
    Enforced in code under `select_for_update` on the project row: the table
    carries no DB-level exclusion because overlap is on glob prefixes, not on
    equality.
    """

    project = models.ForeignKey(
        CodeProject, on_delete=models.CASCADE, related_name='leases',
    )
    pattern = models.CharField(
        max_length=500,
        help_text='Normalised path or dir/** subtree, relative to the project root.',
    )
    holder = models.ForeignKey(
        'logs.ExecutionLog', on_delete=models.CASCADE, related_name='code_leases',
    )
    holder_label = models.CharField(max_length=120, blank=True, default='')
    mode = models.CharField(max_length=12, default='write')
    task_id = models.CharField(max_length=64, blank=True, default='')
    acquired_at = models.DateTimeField(auto_now_add=True)
    heartbeat_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-acquired_at']
        indexes = [
            models.Index(fields=['project', 'expires_at']),
            models.Index(fields=['holder', 'project']),
        ]

    def __str__(self):
        return f'{self.pattern} <- run {self.holder_id} ({self.holder_label})'


class CodeFeature(models.Model):
    """One thing the owner asked for on a repository (plan section 4.1)."""

    STATUS_CHOICES = [
        ('planning', 'Planning'),
        ('awaiting_approval', 'Awaiting approval'),
        ('implementing', 'Implementing'),
        ('pr_open', 'PR open'),
        ('reviewing', 'Reviewing'),
        ('fixing', 'Fixing'),
        ('merged', 'Merged'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='code_features',
    )
    project = models.ForeignKey(
        CodeProject, on_delete=models.CASCADE, related_name='features',
    )
    title = models.CharField(max_length=200)
    intent = models.TextField()
    plan = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planning')
    error = models.CharField(max_length=500, blank=True)
    base_branch = models.CharField(max_length=120)
    base_sha = models.CharField(max_length=40, blank=True)
    branch = models.CharField(max_length=200, blank=True)
    plan_run = models.ForeignKey(
        'logs.ExecutionLog', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    build_run = models.ForeignKey(
        'logs.ExecutionLog', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    plan_approved_at = models.DateTimeField(null=True, blank=True)
    pr_number = models.PositiveIntegerField(null=True, blank=True)
    pr_url = models.CharField(max_length=300, blank=True)
    max_rounds = models.PositiveSmallIntegerField(default=5)
    merge_attempted_at = models.DateTimeField(null=True, blank=True)
    merged_at = models.DateTimeField(null=True, blank=True)
    merged_sha = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'branch'], condition=~models.Q(branch=''),
                name='uniq_feature_project_branch'),
            models.UniqueConstraint(
                fields=['project'],
                condition=models.Q(status__in=['implementing', 'fixing']),
                name='uniq_feature_building_per_project'),
        ]
        indexes = [models.Index(fields=['user', 'status'])]

    def __str__(self):
        return f'feature {self.id} ({self.status}): {self.title}'


class ReviewRound(models.Model):
    """One review of one version of the PR (section 4.2)."""

    STATUS_CHOICES = [
        ('reviewing', 'Reviewing'),
        ('ready', 'Ready'),
        ('failed', 'Failed'),
        ('superseded', 'Superseded'),
    ]

    feature = models.ForeignKey(
        CodeFeature, on_delete=models.CASCADE, related_name='rounds',
    )
    number = models.PositiveSmallIntegerField()
    base_sha = models.CharField(max_length=40)
    head_sha = models.CharField(max_length=40)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='reviewing')
    hunks = models.JSONField(default=list, blank=True)
    fix_run = models.ForeignKey(
        'logs.ExecutionLog', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    review_run = models.ForeignKey(
        'logs.ExecutionLog', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['feature', 'number']
        constraints = [
            models.UniqueConstraint(
                fields=['feature', 'number'], name='uniq_round_feature_number'),
            models.UniqueConstraint(
                fields=['feature'],
                condition=models.Q(status__in=['reviewing', 'ready']),
                name='uniq_current_round_per_feature'),
        ]


class ReviewGroup(models.Model):
    """Changes that serve one purpose (section 4.3)."""

    round = models.ForeignKey(
        ReviewRound, on_delete=models.CASCADE, related_name='groups',
    )
    order = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=200)
    intent_summary = models.TextField(blank=True)
    agent_summary = models.TextField(blank=True)
    plan_ref = models.CharField(max_length=120, blank=True)
    hunk_ids = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ['round', 'order']
        constraints = [
            models.UniqueConstraint(
                fields=['round', 'order'], name='uniq_group_round_order'),
        ]


class ReviewFinding(models.Model):
    """A problem the agent raised (section 4.4)."""

    SEVERITY_CHOICES = [
        ('blocking', 'Blocking'), ('warning', 'Warning'), ('info', 'Info'),
    ]
    CATEGORY_CHOICES = [
        ('intent', 'Intent'), ('docs', 'Docs'), ('patterns', 'Patterns'),
        ('security', 'Security'), ('tests', 'Tests'),
    ]

    group = models.ForeignKey(
        ReviewGroup, on_delete=models.CASCADE, related_name='findings',
    )
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    path = models.CharField(max_length=500)
    line = models.PositiveIntegerField(null=True, blank=True)
    line_end = models.PositiveIntegerField(null=True, blank=True)
    hunk_id = models.CharField(max_length=64, blank=True)
    message = models.TextField()
    evidence = models.TextField(blank=True)
    cited_path = models.CharField(max_length=500, blank=True)
    cited_quote = models.TextField(blank=True)
    verified = models.BooleanField(default=False)


class ReviewComment(models.Model):
    """Something the owner wrote (section 4.5)."""

    round = models.ForeignKey(
        ReviewRound, on_delete=models.CASCADE, related_name='comments',
    )
    group = models.ForeignKey(
        ReviewGroup, null=True, blank=True, on_delete=models.CASCADE,
        related_name='comments',
    )
    finding = models.ForeignKey(
        ReviewFinding, null=True, blank=True, on_delete=models.CASCADE,
        related_name='comments',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='review_comments',
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_sha = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(finding__isnull=True) | models.Q(group__isnull=False),
                name='comment_on_finding_names_group'),
        ]


class ReviewDecision(models.Model):
    """Who decided what, on which version; rows are only added (section 4.6)."""

    VERDICT_CHOICES = [
        ('approve', 'Approve'), ('request_changes', 'Request changes'),
        ('reopen', 'Reopen'), ('override', 'Override'),
        ('request_fixes', 'Request fixes'), ('merge', 'Merge'),
    ]

    round = models.ForeignKey(
        ReviewRound, on_delete=models.CASCADE, related_name='decisions',
    )
    group = models.ForeignKey(
        ReviewGroup, null=True, blank=True, on_delete=models.CASCADE,
        related_name='decisions',
    )
    finding = models.ForeignKey(
        ReviewFinding, null=True, blank=True, on_delete=models.CASCADE,
        related_name='decisions',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='review_decisions',
    )
    verdict = models.CharField(max_length=20, choices=VERDICT_CHOICES)
    sha = models.CharField(max_length=40)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(verdict='override')
                | (models.Q(finding__isnull=False) & ~models.Q(note='')),
                name='override_needs_finding_and_note'),
            models.CheckConstraint(
                condition=~models.Q(verdict__in=['approve', 'request_changes', 'reopen'])
                | models.Q(group__isnull=False),
                name='group_verdicts_need_group'),
        ]
        indexes = [models.Index(fields=['round', 'group', 'created_at'])]
