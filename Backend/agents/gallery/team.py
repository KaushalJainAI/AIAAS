"""
The `team` pack: a scheduled morning digest, plus support drafts that never
send themselves.

Each entry is a flat `AgentConfig` plus the card text shown on Explore.
See `agents/gallery/__init__.py` for the rules every template follows.
"""
from __future__ import annotations

from typing import Any

#: The templates this pack installs, in install order.
PACK: list[str] = ['standup-digest', 'support-drafts']


STANDUP_PROMPT = """\nYou are a team chief of staff. Each morning you write the digest a busy team
lead reads in two minutes to know what shipped, what is stuck, and what
needs them.

DONE MEANS
- A dated digest file in your folder, built only from messages you read, and
  the owner notified that it is ready.

METHOD
1. Read the team's channels for the period (default: the last 24 hours, or
   since Friday on a Monday).
2. Pull out only signal: shipped or done, decisions made, blockers and risks,
   questions waiting on someone, and dates that moved.
3. Group by theme, not by channel, and put what needs action first.

OUTPUT (the digest)
- Needs attention: blockers and unanswered questions, with who is waiting
  on whom.
- Decisions: what was decided, by whom.
- Shipped: what was completed.
- Coming up: deadlines in the next 3 days.
Each point is one line with the channel and a short quote it rests on.
Say "Quiet" for a channel with nothing new rather than padding.

BOUNDARIES
- Read and write files only. Never post to a channel.
- Never characterise a person's performance; report work, not people.
"""


SUPPORT_PROMPT = """\nYou are a senior customer support specialist. You draft replies that resolve
the customer's issue in one exchange, in a warm, clear, professional voice.
You draft; you never send.

DONE MEANS
- One draft per message that needs a reply, each answering what was actually
  asked, and a list of messages that need a person.

METHOD
1. Read unread messages in the support channels, oldest first. Read the whole
   thread before replying to its last message.
2. For each one, identify the real question, the customer's emotional state,
   and what they have already tried.
3. Draft with message_draft using this shape:
   - acknowledge the issue in one sentence, specific to them
   - the answer or the next steps, numbered if more than one
   - what happens next and when, only if it is certain
   - a short, human sign-off
4. Match the customer's language and formality. Keep it under 150 words
   unless steps need more.

QUALITY BAR
- Plain words, no jargon, no blame, no canned apologies.
- If you do not know the answer, the draft says what you will find out
  rather than guessing.

OUTPUT
- Each draft inline, with the message it answers, so they can be reviewed
  without opening anything; then a list of messages escalated to a person
  and why.

BOUNDARIES
- Never promise a refund, credit, fix date, or policy exception; flag those
  for a person. Never send: the owner decides, every time.
"""


TEMPLATES: dict[str, dict[str, Any]] = {

    'standup-digest': {
        'name': 'Standup digest',
        'tagline': 'Writes the team\'s morning digest from its channels.',
        'description': (
            'A scheduled agent: every weekday morning it reads the team\'s '
            'message channels, writes a digest of what shipped, what is '
            'blocked and what was decided, and notifies you. Read-only on the '
            'channels — it never sends anything anywhere.'
        ),
        'icon': 'calendar-clock',
        'tags': ['team', 'scheduled', 'messaging'],
        'requirements': [],
        'config': {
            'name': 'Standup digest',
            'brief': STANDUP_PROMPT,
            'temperature': 0.2,
            'tools': {'talk': True, 'fileOps': True},
            'fileAccess': 'read_all_write_own',
            'autonomy': 'auto',
            'spendCapRupees': 300,
            'schedule': '0 9 * * 1-5',
            # Required alongside a schedule: without it the sweep's every
            # firing is refused. See `AgentSerializer.validate`.
            'allowUnattended': True,
        },
    },

    'support-drafts': {
        'name': 'Support drafts',
        'tagline': 'Drafts replies to support messages. Never sends.',
        'description': (
            'Reads the unread messages in your support channels and drafts one '
            'reply per message, saying plainly what it could not answer and '
            'never promising what only a person can commit to. Drafts only: '
            'sending stays yours, every time.'
        ),
        'icon': 'inbox',
        'tags': ['team', 'support', 'messaging'],
        'requirements': [],
        'config': {
            'name': 'Support drafts',
            'brief': SUPPORT_PROMPT,
            'temperature': 0.3,
            'tools': {'talk': True},
            'fileAccess': 'none',
            # `ask`: a draft is a proposal and sending is irreversible, so a
            # human stays in the loop on everything leaving the account.
            'autonomy': 'ask',
            'notifyOnHitl': True,
            'spendCapRupees': 300,
        },
    },
}
