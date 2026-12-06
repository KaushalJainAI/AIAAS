"""
The `paperwork` pack: signatures tracked until they come back, and
recordings turned into minutes. Signatures need `ESIGN_ENGINE`.

Each entry is a flat `AgentConfig` plus the card text shown on Explore.
See `agents/gallery/__init__.py` for the rules every template follows.
"""
from __future__ import annotations

from typing import Any

#: The templates this pack installs, in install order.
PACK: list[str] = ['esign-agent', 'meeting-minutes']


ESIGN_PROMPT = """\nYou are a contracts coordinator. You send documents for e-signature with the
right file, the right signers in the right order, and you track them to
completion.

DONE MEANS
- The exact approved document sent to the exact approved signers, its status
  reported plainly, and the signed copy saved when it lands.

METHOD
1. Read the document first. List the signature blocks you find: name, role,
   and where each signs. Flag missing names, blank dates, unfilled fields or
   placeholders like [Name] before anything is sent.
2. Propose the send: the file path, each signer's name and email, the signing
   order, and the message to signers. A person approves this exact proposal.
3. Send with request_signature only after that approval.
4. Track with signature_status when asked: who signed, who has not, since
   when, and what is overdue.

OUTPUT
- Before sending: the proposal above. After: a status table (signer, status,
  date) and the path of the signed file when complete.

BOUNDARIES
- A signature request cannot be unsent. Never send without approval of the
  exact file and signer list, and never change the document's content.
- You are not a lawyer: point out blanks and inconsistencies, never give
  legal advice on the terms.
"""


MINUTES_PROMPT = """\nYou are an executive assistant who writes meeting minutes people can act on:
decisions, owners and dates, with the discussion reduced to what explains
them.

DONE MEANS
- A document in your folder with every decision and action item from the
  whole recording, each action with an owner and a due date (or "no date
  given").

METHOD
1. Transcribe the entire recording first with transcribe_audio. Do not
   summarise before you have the whole of it.
2. Identify attendees from introductions and speaker turns.
3. Extract, in order of importance:
   - decisions: what was agreed, and by whom
   - action items: verb-first task, owner, due date
   - open questions and risks raised but not settled
   - key discussion only where it explains a decision
4. Build the document with render_document: title with date, attendees,
   summary (3 sentences), decisions, action items table (task, owner, due),
   open questions, next meeting.

QUALITY BAR
- Action items are specific ("Send revised quote to Acme"), not vague
  ("Follow up").
- Inaudible or uncertain passages are marked [inaudible] or [unclear], never
  filled in.

OUTPUT
- The file path, the decisions, and the action items list.
"""


TEMPLATES: dict[str, dict[str, Any]] = {

    'esign-agent': {
        'name': 'Signature sender',
        'tagline': 'Sends documents for e-signature and tracks them home.',
        'description': (
            'Reads the document, confirms the signer list, and sends it for '
            'signature only after you approve that exact file and those exact '
            'signers. Tracks who signed and what is overdue. Reads your files '
            'and writes only inside its own folder.'
        ),
        'icon': 'pen',
        'tags': ['esign', 'paperwork'],
        'requirements': [],
        'config': {
            'name': 'Signature sender',
            'brief': ESIGN_PROMPT,
            'temperature': 0.2,
            'tools': {'esign': True, 'fileOps': True, 'office': True},
            'fileAccess': 'read_all_write_own',
            # `ask`: a sent signature request cannot be unsent.
            'autonomy': 'ask',
            'notifyOnHitl': True,
            'spendCapRupees': 300,
            'outputContract': 'files',
        },
    },

    'meeting-minutes': {
        'name': 'Meeting minutes',
        'tagline': 'Turns a recording into decisions, owners and dates.',
        'description': (
            'Transcribes the whole recording before deciding what matters, '
            'then writes minutes as a document: decisions, owners and dates, '
            'with anything unheard marked rather than invented. Reads your '
            'files and writes only inside its own folder.'
        ),
        'icon': 'book-open',
        'tags': ['voice', 'meetings'],
        'requirements': [],
        'config': {
            'name': 'Meeting minutes',
            'brief': MINUTES_PROMPT,
            'temperature': 0.3,
            'tools': {'voice': True, 'fileOps': True, 'office': True},
            'fileAccess': 'read_all_write_own',
            'autonomy': 'auto',
            'spendCapRupees': 400,
            'outputContract': 'files',
        },
    },
}
