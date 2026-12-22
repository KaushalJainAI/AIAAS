from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.conf import settings
import uuid


class ChatSession(models.Model):
    """
    A standalone chat session, independent of the workflows.
    Ensures per-chat LLM configuration.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name='chat_sessions'
)
    
    title = models.CharField(max_length=255, default="New Chat", blank=True)
    
    # Per-conversation AI Settings.
    #
    # Defaults moved from NVIDIA NIM to OpenRouter's free router on 2026-09-03.
    # The NVIDIA catalogue is dead upstream — every `nvidia/*` row answers 410
    # "reached end of life" — so the old default pointed every new chat at a
    # model that could not answer. `openrouter/free` routes to whatever free
    # model is currently served, which is the closest thing to a default that
    # keeps working without being re-pinned each time a model is retired.
    #
    # Note the trade this makes: NVIDIA had a platform key (`NVIDIA_API_KEY`),
    # OpenRouter does not unless `OPENROUTER_API_KEY` is set, so out-of-the-box
    # now depends on that key being configured. That is a live-key problem, not
    # a model-id problem, and it is the one of the two that can actually be
    # fixed — a dead catalogue cannot be.
    llm_provider = models.CharField(max_length=50, default='openrouter')
    llm_model = models.CharField(max_length=100, default='openrouter/free')
    # How hard the model is asked to think, from `llm.effort.LADDER`. Blank is
    # the model's own default and is what every existing session keeps, so
    # turning the knob on changes nothing until someone chooses. Stored beside
    # the model rather than derived from it because it is a preference, not a
    # capability: two users on the same model want different answers here.
    #
    # Defaults to `medium` rather than blank: the routers declare the standard
    # three rungs, so a new chat has the knob from its first message, and
    # `medium` is the rung that is neither paying for reasoning nobody asked
    # for nor withholding it from work that needs it. Blank remains reachable
    # and still means "let the model decide".
    llm_effort = models.CharField(max_length=10, blank=True, default='medium')
    intent = models.CharField(max_length=50, default='chat')
    system_prompt = models.TextField(blank=True, default="")

    # When off, the assistant answers from the current message alone: no earlier
    # turns are replayed and the history-search tool is withheld.
    #
    # This gates *recall*, not *retention* — messages are still written to the DB
    # exactly as before. That distinction matters: a user who turns this off to
    # ask a one-off question expects the conversation to still be there when they
    # turn it back on. Purging on toggle would be a different, destructive feature
    # and is deliberately not what this does.
    memory_enabled = models.BooleanField(default=True)

    #: How much this conversation asks before acting: `ask` (today's behaviour),
    #: `auto` (the reviewer may let matching irreversible calls through) or
    #: `plan` (mutating tools withheld — look and report only) or `full`
    #: ("Full auto": nothing asks for approval, here or in the agents this
    #: chat starts). `full` is chosen per conversation and can never be the
    #: account default. Switchable mid-turn through the steer mailbox, exactly
    #: like an agent run's level.
    AUTONOMY_CHOICES = [
        ('ask', 'Ask'),
        ('auto', 'Auto'),
        ('full', 'Full auto'),
        ('plan', 'Plan'),
    ]
    autonomy = models.CharField(max_length=10, default='ask')

    #: The organisation this conversation happened in, copied from the owner's
    #: active org when the chat is created and never changed afterwards —
    #: solutions captured here belong to this org and no other, so a person in
    #: two orgs cannot carry one org's fix into the other (`solutions/`).
    org = models.ForeignKey(
        'core.Organization', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='+',
    )
    #: Whether solutions from this chat are shared with `org`. Starts at the
    #: org's `share_by_default`; the person can flip it at any time. Off, a
    #: solution saved here stays private to its author. Meaningless without an
    #: org.
    share_solutions = models.BooleanField(default=False)
    #: True while the last turn stopped at an approval or a question, so the
    #: history list can show the conversation as waiting on the person. Set by
    #: `pipeline.run_chat_turn` and cleared at the start of every turn.
    awaiting_approval = models.BooleanField(default=False)
    #: When the person last pressed Stop in this chat (`chat/views.py::
    #: stop_message_stream`). A send still waiting in the send window that was
    #: queued before this, by the chat or by a worker it started, is cancelled
    #: when its timer fires (`messaging/holds.py::_stop_reason`). Kept here, not
    #: in the in-process run registry, because the registry entry is replaced by
    #: the next turn on the same chat and is gone after a restart.
    stopped_at = models.DateTimeField(null=True, blank=True)
    #: Display name of the worker the last turn delegated to, for the history
    #: list ("Researcher" under a conversation). Blank until a turn names one.
    last_agent = models.CharField(max_length=120, blank=True, default="")
    #: Bumped by `chat/turn/versions.py` on every path change (edit, retry,
    #: switch, go-back). A change sends the number it saw; a mismatch is 409
    #: `path_changed`, so two tabs cannot silently fight over one path (D9).
    path_version = models.PositiveIntegerField(default=0, db_default=0)

    # ── The conversation's own notes (`chat/turn/session_notes.py`) ──
    #
    # What `CLAUDE.md` is to a repository, these are to one conversation: a
    # summary, the decisions, a task index and how to fetch more, read before
    # anything else on every turn. `notes_state` is the structure (tasks with
    # their message ids, what has been processed); `notes_document` is the
    # markdown file rendered from it, in the user's tree under
    # `/Chat/Conversations/`, which the user may open and edit. Edits to the
    # file are read back, so the file wins over the state where they differ.
    # SET_NULL: deleting the file loses the prose, never the conversation —
    # the next turn writes a new one.
    notes_document = models.ForeignKey(
        'inference.Document', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='+',
    )
    notes_state = models.JSONField(default=dict, blank=True)
    # Token usage tracking
    total_tokens_used = models.IntegerField(default=0)

    # ── What the conversation has cost ──
    #
    # Accumulated from the assistant messages rather than recomputed on read:
    # a session's model can change mid-conversation (the picker is per-session
    # and the user may switch), so there is no single rate that could be
    # applied to `total_tokens_used`. Each turn is priced against the model
    # that actually answered it, and this is the running sum.
    total_cost_usd = models.DecimalField(
        max_digits=12, decimal_places=6, default=Decimal('0.000000'),
    )
    #: `billed` | `estimated` | `unpriced`, combined across the conversation's
    #: turns — one unpriced turn makes the whole conversation unpriced, because
    #: a total that silently omits a turn is worse than an admitted gap. See
    #: `llm/pricing.py::combine_sources`.
    cost_source = models.CharField(max_length=12, blank=True, default='')
    #: Every turn's `paid_by` if they agree, else `mixed` — a conversation that
    #: switched from the platform key to the user's own partway through.
    paid_by = models.CharField(max_length=12, blank=True, default='')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-updated_at']
        indexes = [
            # The history list: one user's sessions, newest first.
            models.Index(fields=['user', '-updated_at'], name='chat_session_user_recent'),
        ]
        
    def __str__(self):
        return f"{self.title} ({self.id})"


class ActiveManager(models.Manager):
    """The current path only: rows with `active=True`.

    This is the **default** manager on `ChatMessage` (declared first), the
    same pattern as `inference.LiveManager` for trash. About forty places
    read this table; making the default the current path means a reader we
    missed is wrong in the safe direction — it cannot feed abandoned text
    to the model. Readers that must see every version (money, export, the
    version engine) say `all_objects`. The base manager stays unfiltered
    (no `base_manager_name`), so cascade deletes still reach inactive rows.
    Only `chat/turn/versions.py` writes `parent`, `active`, `path_version`.
    """

    def get_queryset(self):
        return super().get_queryset().filter(active=True)


class ChatMessage(models.Model):
    """
    Messages within a Standalone Chat Session.
    """
    ROLE_CHOICES = [
        ('user', 'User'),
        ('assistant', 'Assistant'),
        ('system', 'System'),
    ]
    
    MESSAGE_TYPE_CHOICES = [
        ('chat', 'Chat'),
        ('search', 'Search'),
        ('image', 'Image Generation'),
        ('video', 'Video Generation'),
        ('coding', 'Coding'),
        ('file_manipulation', 'File Manipulation'),
        ('workflow_suggestion', 'Workflow Suggestion'),
        ('workflow_result', 'Workflow Result'),
        ('system', 'System'),
    ]
    
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    #: The message this one follows on its version's path; NULL for a root
    #: (and, until `linearise` fills it, for rows written before versions).
    #: SET_NULL so a permanent delete reparents nothing implicitly — the
    #: engine reparents explicitly (plan §10). related_name='+' : the tree
    #: is built by the engine, not by reverse FK walks.
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+',
    )
    #: On the current path. Inactive rows are kept versions: hidden from
    #: every default reader, still counted in spend, still deletable.
    active = models.BooleanField(default=True, db_default=True)
    #: A person-given name for this point in the conversation (save point,
    #: Phase 7). Blank = unnamed. Plain column now (§6); UI later.
    checkpoint_name = models.CharField(
        max_length=80, blank=True, default='', db_default='')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    message_type = models.CharField(max_length=30, choices=MESSAGE_TYPE_CHOICES, default='chat')
    
    # Stores: citations, follow_ups, search_results, image_url, workflow_id, token_count, etc.
    metadata = models.JSONField(default=dict, blank=True)

    # ── What this message cost, on assistant rows ──
    #
    # Real columns rather than keys in `metadata` because a figure buried in a
    # JSON blob cannot be summed, filtered or indexed — the same lesson the
    # `AgentStep.config['iteration']` blob taught when it had to be backfilled
    # into `AgentTurn`. `input_tokens` excludes the cached buckets, so the four
    # are disjoint and can be priced at four rates and added.
    input_tokens = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    output_tokens = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    cached_read_tokens = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    cached_write_tokens = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    cost_usd = models.DecimalField(
        max_digits=12, decimal_places=6, default=Decimal('0.000000'),
    )
    cost_source = models.CharField(max_length=12, blank=True, default='')
    #: Whose money `cost_usd` is: `own_key` (the provider bills the user),
    #: `platform` (the platform pays; the user is charged credits), `free`,
    #: `local`, or `''` when it could not be told. See `llm.access.payer`.
    #: A cost without this was read as "you were charged this", which is only
    #: true on the user's own key.
    paid_by = models.CharField(max_length=12, blank=True, default='')
    #: The model that produced this message. Recorded per message, not read off
    #: the session, because the session's model is *current* configuration and
    #: this is a fact about the past — switching model must not retroactively
    #: reprice the answers an earlier one gave.
    model_id = models.CharField(max_length=200, blank=True, default='')
    
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ActiveManager()      # declared first: this is _default_manager
    all_objects = models.Manager()

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['session', 'created_at']),
        ]

    def __str__(self):
        return f"{self.role}: {self.content[:30]}"

    #: `metadata[RECORD_KEY]` marks a session record: what happened to a turn or
    #: to work it started (a reply that failed, a reply that was stopped, an
    #: agent's result that arrived after its turn). Records are the
    #: conversation's log, so they are never deleted: a rewind or regenerate
    #: removes the messages after a point *except* these, and deleting one on
    #: its own is refused (`chat/views.py::delete_message`, H-187).
    RECORD_KEY = 'record'

    @property
    def is_record(self) -> bool:
        return bool((self.metadata or {}).get(self.RECORD_KEY))


class ChatNotesSnapshot(models.Model):
    """The notes state as it stood after `through_message` was filed.

    One row per (session, through_message), written by the notes update
    (Phase 4) and kept newest-50 per chat. On a path change the newest
    snapshot whose message is on the new path restores that version's
    notes, so facts learnt on an abandoned version do not leak (§9).
    """

    session = models.ForeignKey(
        ChatSession, on_delete=models.CASCADE, related_name='notes_snapshots')
    through_message = models.ForeignKey(
        ChatMessage, on_delete=models.CASCADE, related_name='+')
    state = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'through_message'],
                name='unique_notes_snapshot_per_message'),
        ]

    def __str__(self):
        return f"notes after message {self.through_message_id}"


class ChatAttachment(models.Model):
    """
    File attachments uploaded to a chat session (images, PDFs, PPTs, etc.)
    """
    ATTACHMENT_TYPE_CHOICES = [
        ('image', 'Image'),
        ('pdf', 'PDF'),
        ('pptx', 'PowerPoint'),
        ('docx', 'Word Document'),
        ('xlsx', 'Excel Workbook'),
        ('text', 'Text File'),
        ('other', 'Other'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='attachments')
    message = models.ForeignKey(
        ChatMessage, on_delete=models.SET_NULL, 
        null=True, blank=True, related_name='attachments'
    )
    
    file = models.FileField(upload_to='chat_attachments/%Y/%m/')
    filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=20, choices=ATTACHMENT_TYPE_CHOICES, default='other')
    file_size = models.IntegerField(default=0)  # bytes
    
    # Extracted text content for PDFs/PPTs/text files
    extracted_text = models.TextField(blank=True, default="")
    
    # Hierarchical RAG Support
    inference_document = models.ForeignKey(
        'inference.Document', on_delete=models.SET_NULL, 
        null=True, blank=True, related_name='chat_attachments'
    )
    is_large_file = models.BooleanField(default=False)
    # The text the injection scan reads is not all of a raw document (a reader
    # stopped, a cap cut it, or there was no text layer). The turn is tainted
    # when such a file is sent, because nothing has checked the rest of it.
    scan_incomplete = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.filename} ({self.file_type})"


class VisionExchange(models.Model):
    """
    One question the main agent asked a vision model about an attachment, and
    the answer it got back.

    Doing three jobs at once: it is the witness's memory (a follow-up arrives
    with the earlier exchanges already in context), the audit trail of what was
    asked on the user's behalf, and the data behind the UI affordance that shows
    a user the assistant did not see their image — it questioned something that
    could.
    """

    session = models.ForeignKey(
        ChatSession, on_delete=models.CASCADE, related_name='vision_exchanges'
    )
    attachment = models.ForeignKey(
        ChatAttachment, on_delete=models.CASCADE, related_name='vision_exchanges'
    )
    question = models.TextField()
    answer = models.TextField()
    model = models.CharField(max_length=120, blank=True, default="")
    #: Set when the VLM and the parser read the same glyphs differently. The
    #: readings themselves stay in `answer`; this is the flag a UI can filter on.
    disagreement = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['session', 'attachment', 'created_at']),
        ]

    def __str__(self):
        return f"vision Q on {self.attachment_id}: {self.question[:40]}"


def _tool_output_id() -> str:
    """Short, quotable handle. The model has to copy it back verbatim."""
    return uuid.uuid4().hex[:12]


class ToolOutput(models.Model):
    """
    The complete text of a tool result that was too large to replay to the model.

    A tool that returns more than `TOOL_OUTPUT_CHAR_LIMIT` used to have its
    result dropped into the transcript whole, where it either ate the context
    window or was blindly trimmed by `llm.clamp_input` — which trims from the
    middle and tells nobody. The agent could not distinguish "the page said
    nothing more" from "we threw the rest away".

    So the bounded preview stays in the transcript as the durable record, and
    the full text lands here where `read_tool_output` can page through it. That
    is the same trade the per-tool budgets already make, moved to one place and
    made recoverable: the model is told what it is missing and how to go get it,
    instead of being handed a silent stump.

    Not a `ChatSession` foreign key on purpose. `tools_node` is shared with the
    agent runtime, whose `session_id` identifies an agent run rather than a chat,
    so the scope is stored as an opaque key and checked as one.
    """

    id = models.CharField(
        primary_key=True, max_length=12, default=_tool_output_id, editable=False
    )
    #: Null for guest chat, which has no account behind it. A null owner is not
    #: a wildcard: `read_tool_output` matches on it exactly, so one guest cannot
    #: read another's spill by guessing an id.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='tool_outputs', null=True, blank=True,
    )
    #: `TurnContext.session_id` — a chat session id or an agent run id.
    session_key = models.CharField(max_length=64, db_index=True)
    turn_id = models.CharField(max_length=64, blank=True, default="")
    tool_name = models.CharField(max_length=160)
    content = models.TextField()
    total_chars = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    #: Retention, not correctness. Once this passes the row is collectable and
    #: `read_tool_output` reports the text as expired rather than pretending the
    #: tool returned nothing.
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['session_key', 'created_at']),
        ]

    def __str__(self):
        return f"{self.tool_name} output {self.id} ({self.total_chars} chars)"


class ToolPermission(models.Model):
    """
    A standing "always allow" the user gave for one tool.

    Without it the per-call gate in `chat.permissions` is unusable in practice:
    a connector the user reaches for twenty times a day would prompt twenty
    times, and the twenty-first prompt gets approved without being read. A
    remembered decision is how a gate stays meaningful — the prompts that
    remain are the ones the user has not already thought about.

    `session_key` empty means the decision stands for every conversation;
    otherwise it is scoped to the one the user made it in. Nothing here records
    a *denial*: refusing is already expressed by not approving, and a stored
    "never" would need its own expiry and its own way to be taken back.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='tool_permissions',
    )
    tool_name = models.CharField(max_length=160)
    #: Empty for "in every conversation"; a `TurnContext.session_id` otherwise.
    session_key = models.CharField(max_length=64, blank=True, default="")
    #: Argument-shaped trust, from the approval card ("Always allow sending to
    #: #team-ops"). Exact match on the listed keys against the call's arguments;
    #: empty means the tool regardless of arguments. No patterns in v1 — a
    #: pattern is a second matching language to get wrong, and exact keys cover
    #: the channel/recipient cases that actually recur. Listed and revocable in
    #: Settings → Permissions.
    match = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'tool_name', 'session_key'],
                name='unique_tool_permission_scope',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'tool_name']),
        ]

    def __str__(self):
        scope = self.session_key or 'all conversations'
        return f"{self.user_id} allows {self.tool_name} ({scope})"
