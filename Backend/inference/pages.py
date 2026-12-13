"""
Publishing a hosted page: the one write path, shared by the API and the tool.

`POST /api/inference/pages/` and the `publish_page` tool used to carry their own
copy of this — slug minting, the file snapshot, the validation — with different
size caps, which is how a page the API refused could still be published by an
agent. One function now, the same rule `AgentSerializer` follows for agents: a
second write path is a second place for a check to be forgotten.

One URL per page. Publishing the same source again (a file, or a report or
html page with the same title) updates that source's one live row in place, so
the link keeps working and always shows the newest snapshot. A withdrawn page is
never reopened: publishing after a withdraw makes a new page with a new link.
"""
from __future__ import annotations

import json
import logging
import secrets

from django.utils.text import slugify

from workflow_backend.thresholds import AGENT_FILE_BINARY_BYTES, PUBLISHED_PAGE_BODY_CHARS

logger = logging.getLogger(__name__)

KINDS = ('report', 'html', 'file')
VISIBILITIES = ('link', 'platform', 'public')


class PublishError(ValueError):
    """Written for whoever asked — a person in the UI or a model in a run."""


def mint_slug(title: str, visibility: str = 'platform') -> str:
    """A new URL for a page.

    A `link` page is reached by its slug alone, so its slug carries a random part
    that cannot be guessed from the title. Public and platform slugs are readable
    by design; they only have to be unique.
    """
    from .models import PublishedPage

    base = slugify(title)[:180] or 'page'
    counter = 1
    while True:
        if visibility == 'link':
            candidate = f'{base}-{secrets.token_urlsafe(16)}'
        else:
            candidate = base if counter == 1 else f'{base}-{counter}'
        if not PublishedPage.objects.filter(slug=candidate).exists():
            return candidate
        counter += 1


def source_key(kind: str, title: str, document_id=None) -> str:
    """What makes two publishes the same page.

    A file is its document, so renaming the file still updates the same link.
    Any other page is its kind and title, so publishing the same report again
    updates it.
    """
    if kind == 'file':
        return f'file:{document_id}'
    return f'{kind}:{title.casefold()}'[:220]


def publish(user, *, title: str, kind: str, body, visibility: str):
    """Freeze a snapshot and return the saved `PublishedPage`.

    A republish replaces the content of the same source's live page and keeps its
    slug. The previous snapshot is not kept as history.
    """
    from django.core.files.base import ContentFile

    from .models import Document, PublishedPage

    title = (title or '').strip()[:200]
    kind = (kind or 'report').strip()
    visibility = (visibility or 'platform').strip()
    if not title:
        raise PublishError('A title is required.')
    if kind not in KINDS:
        raise PublishError(f'Unknown kind "{kind}". Use one of: {", ".join(KINDS)}.')
    if visibility not in VISIBILITIES:
        raise PublishError(f'Unknown visibility "{visibility}". Use one of: {", ".join(VISIBILITIES)}.')
    # U5: reaching outside the platform needs a proven address. REST and the
    # chat tool both come through here, so one check covers both.
    from core.email_verification import outside_refusal

    refused = outside_refusal(getattr(user, 'pk', None), visibility)
    if refused is not None:
        raise PublishError(refused)
    if not isinstance(body, str):
        raise PublishError('Body must be text.')
    if len(body) > PUBLISHED_PAGE_BODY_CHARS:
        raise PublishError(
            f'That is {len(body):,} characters; the limit for one page is '
            f'{PUBLISHED_PAGE_BODY_CHARS:,}. Split it or shorten it.'
        )
    # A page can be public, so the platform's content floor applies to what is
    # published here the same as to what is asked for in chat — for the API
    # and the tool alike, since this is their one write path.
    from core.safety.content_policy import check_text

    refused = check_text(f'{title}\n{body}', where='published page')
    if refused is None:
        # The model second opinion: a page can be public, and patterns miss
        # rewording (`core/safety/moderation.py`).
        from core.safety import moderation

        refused = moderation.check(f'{title}\n{body}', where='published page', user_id=user.id)
    if refused is not None:
        raise PublishError(refused.message)

    document = None
    if kind == 'file':
        try:
            payload = json.loads(body) if body.strip() else {}
        except ValueError as exc:
            raise PublishError('A file page body must be JSON like {"document_id": 12}.') from exc
        document = Document.objects.filter(
            user=user, id=(payload or {}).get('document_id') if isinstance(payload, dict) else None,
        ).first()
        if document is None:
            raise PublishError('No such file in your documents.')

    # Same source, same URL: only a live page is reopened. A withdrawn one is
    # not, so withdrawing still means the old link stops for good.
    key = source_key(kind, title, document.id if document is not None else None)
    page = (
        PublishedPage.objects
        .filter(owner=user, source_key=key, withdrawn_at__isnull=True)
        .order_by('-updated_at')
        .first()
    )
    republishing = page is not None

    if not republishing:
        from workflow_backend.thresholds import MAX_PUBLISHED_PAGES_PER_USER

        # Live pages only: a withdrawn page cannot be removed by its owner, so
        # counting it would be a limit nobody could get back under.
        live = PublishedPage.objects.filter(owner=user, withdrawn_at__isnull=True).count()
        if live >= MAX_PUBLISHED_PAGES_PER_USER:
            raise PublishError(
                f'This account has {MAX_PUBLISHED_PAGES_PER_USER} published pages, '
                f'which is the limit. Stop sharing one you no longer need first.'
            )
        page = PublishedPage(owner=user, slug=mint_slug(title, visibility), source_key=key)

    page.title = title
    page.kind = kind
    page.body = body
    page.visibility = visibility
    page.is_listed = True

    previous_file = ''
    if document is not None:
        # An office autosave may still be a parked draft: the snapshot must be
        # the file the owner sees on screen, not the bytes from before it.
        from .drafts import ensure_rendered

        document = ensure_rendered(document)
        if document.file:
            if (document.file_size or 0) > AGENT_FILE_BINARY_BYTES:
                raise PublishError('That file is too large to publish.')
            with document.file.open('rb') as handle:
                data = handle.read(AGENT_FILE_BINARY_BYTES + 1)
            if len(data) > AGENT_FILE_BINARY_BYTES:
                # `file_size` is a column and can be stale; the read is not.
                raise PublishError('That file is too large to publish.')
        else:
            # A text document an agent wrote has no bytes of its own: the text
            # is the file, so that is what the snapshot keeps.
            data = (document.content_text or '').encode('utf-8')
        # The snapshot is a second copy of the file, so it needs room too. A
        # republish frees the old copy, so only the growth needs room.
        from . import quota

        old_bytes = (page.file_size or 0) if republishing else 0
        growth = len(data) - old_bytes
        try:
            quota.check(user, max(0, growth), new_file=False)
        except quota.QuotaExceeded as exc:
            raise PublishError(str(exc)) from exc
        if republishing and page.file:
            previous_file = page.file.name
        page.file.save(document.name, ContentFile(data), save=False)
        page.file_size = len(data)
        page.file_name = document.name
    page.save()
    if previous_file and previous_file != page.file.name:
        try:
            page.file.storage.delete(previous_file)
        except OSError:
            logger.warning('Could not remove the old snapshot %s', previous_file, exc_info=True)
    return page
