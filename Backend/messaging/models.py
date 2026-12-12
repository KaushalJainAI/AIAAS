"""
Messaging channels: one account row, one outbox, one inbox per channel.

Gmail is the only channel that ends at send. Everything else — Slack, Teams,
WhatsApp, SMS, Telegram — goes through here so drafts, sends, searches and
inbound replies share one shape instead of five similar ones that drift.

- `MessagingAccount`: one user's presence on one channel. The `secret` in its
  webhook path attributes inbound traffic to its owner — a provider-level
  webhook could never say whose customer wrote in.
- `OutboundMessage`: drafts and sends. A draft never leaves the platform; a
  send writes the provider id back, or the reason it could not.
- `InboundMessage`: what customers and teammates wrote in. The only
  searchable store for WhatsApp and SMS, whose providers keep no history API
  worth using. Purged after `MESSAGING_RETENTION_DAYS` (default 90).
"""
from __future__ import annotations

import secrets

from django.conf import settings
from django.db import models


class MessagingAccount(models.Model):
    """One user's presence on one channel."""

    CHANNEL_CHOICES = [
        ('slack', 'Slack'),
        ('whatsapp', 'WhatsApp'),
        ('teams', 'Teams'),
        ('sms', 'SMS'),
        ('telegram', 'Telegram'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='messaging_accounts',
    )
    channel = models.CharField(max_length=12, choices=CHANNEL_CHOICES)
    label = models.CharField(
        max_length=120, blank=True, default='',
        help_text='Workspace, number or team name, for the picker',
    )
    credential_slug = models.CharField(
        max_length=100, blank=True, default='',
        help_text='Vault credential type holding this channel\'s tokens',
    )
    verified = models.BooleanField(
        default=False,
        help_text='The channel handshake completed (Slack OAuth, WhatsApp '
                  'verification, Telegram webhook)',
    )
    #: The webhook credential. In the path, like every other receiver here.
    secret = models.CharField(max_length=64, unique=True, default=secrets.token_urlsafe)
    config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['channel', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'channel', 'label'],
                name='unique_messaging_account_per_label',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'channel']),
            models.Index(fields=['secret']),
        ]

    def __str__(self):
        return f'{self.user_id}/{self.channel} ({self.label or "default"})'


class OutboundMessage(models.Model):
    """Something drafted or sent on a channel."""

    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('queued', 'Queued'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='outbound_messages',
    )
    account = models.ForeignKey(
        MessagingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='outbound',
    )
    channel = models.CharField(max_length=12)
    to = models.CharField(
        max_length=255, help_text='Channel id, phone number or handle sent to',
    )
    body = models.TextField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='draft')
    provider_message_id = models.CharField(max_length=255, blank=True, default='')
    error = models.TextField(blank=True)
    #: What the send cost, in rupees — WhatsApp and SMS only; Slack/Teams
    #: reads and posts are free at our scale.
    cost_inr = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'channel', '-created_at']),
            models.Index(fields=['user', 'status']),
        ]

    def __str__(self):
        return f'{self.channel} → {self.to} ({self.status})'


class InboundMessage(models.Model):
    """Something written in on a channel."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='inbound_messages',
        help_text='Null when the sender could not be attributed to an account',
    )
    account = models.ForeignKey(
        MessagingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='inbound',
    )
    channel = models.CharField(max_length=12)
    sender = models.CharField(max_length=255, blank=True, default='')
    thread_id = models.CharField(max_length=255, blank=True, default='')
    body = models.TextField(blank=True)
    raw = models.JSONField(default=dict, blank=True)
    #: The provider's id for this message (Slack `event_id`, Telegram
    #: `update_id`, WhatsApp/SMS message ids). A provider retry or replay
    #: carries the same id, so the unique constraint below stores it once (T5).
    provider_id = models.CharField(max_length=255, blank=True, default='')
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_at']
        indexes = [
            models.Index(fields=['user', 'channel', '-received_at']),
            models.Index(fields=['account', '-received_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['account', 'channel', 'provider_id'],
                condition=models.Q(provider_id__gt=''),
                name='uniq_inbound_provider_message',
            ),
        ]

    def __str__(self):
        return f'{self.channel} from {self.sender or "?"}'


class PendingSend(models.Model):
    """An outgoing message waiting for its send time (docs/UNDO_PLAN.md §5).

    A send made while a person is watching waits `OUTBOUND_HOLD_SECONDS` so
    they can cancel it. Only `messaging/holds.py` moves a row between states.
    """

    STATUS_CHOICES = [
        ('held', 'Waiting'),          # can be cancelled
        ('sending', 'Sending'),       # claimed by deliver(); cannot be cancelled
        ('sent', 'Sent'),
        ('cancelled', 'Cancelled'),
        ('failed', 'Failed'),         # the provider refused; nothing went out
        ('unknown', 'Unknown'),       # stuck in `sending`; may or may not have gone (D14)
    ]
    TOOL_CHOICES = [
        ('message_send', 'Message'),
        ('gmail_send_message', 'Email'),
        ('calendar_create_event', 'Calendar invite'),
        ('calendar_update_event', 'Calendar change'),
        ('calendar_delete_event', 'Calendar cancellation'),
        ('calendar_respond_to_event', 'Calendar reply'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='pending_sends',
    )
    tool = models.CharField(max_length=32, choices=TOOL_CHOICES)
    #: Everything deliver() needs, already checked and with the AI line added.
    #: For message_send: {channel, to, body, draft_id|None}.
    #: For gmail_send_message: the tool's args after `outbound.disclose`.
    #: Never a token or a secret: credentials are looked up at send time.
    payload = models.JSONField()
    #: Short words for the bar: "Email to sam@example.com", "Slack #general".
    label = models.CharField(max_length=200)
    send_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='held')
    #: What the tool would have returned on success, kept for the UI.
    result = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True, default='')
    chat_session_id = models.CharField(max_length=100, blank=True, default='')
    execution_id = models.CharField(max_length=64, blank=True, default='')
    #: When the send tool began queueing this send, captured before any of the
    #: database work that precedes the insert. `created_at` is when the row
    #: landed, which can be after a Stop pressed in between; the stop check
    #: at delivery compares against this moment instead (sprint follow-up 3).
    #: Null on rows queued before the column existed: those read created_at.
    queued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['status', 'send_at']),
            models.Index(fields=['user', 'status']),
        ]

    def __str__(self):
        return f'{self.tool} for {self.user_id} ({self.status})'
