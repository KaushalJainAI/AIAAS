"""The conversation tree: the one writer of `parent`, `active`, `path_version`.

Every message knows its parent, so a chat is a tree; `active` marks the
current path (CONVERSATION_VERSIONS_PLAN §4–§7). On any path a child has a
higher id than its parent, because a message is always created after the
one it follows — so active rows in id order are the path.

Two kinds of row sit outside versions:

- **Pinned records** (`metadata.delegated_run`): an agent result that arrived
  after its turn. Always active, on no version (D6).
- **Upload markers** (`role='system'` with `metadata.attachment_id`): a file
  uploaded for the *next* question. Markers after the last user/assistant
  message stay active through a cut and are reparented to the new end (P8).

Rows are created with no parent. `linearise` fills them in (saved, under the
session lock) from id order on the current path, so no data migration is
needed and the places that create messages need no change. The one explicit
parent is a branch's new user message (`insert_branch`, Phase 3). A
pipeline answer must NOT set `parent`: a marker saved mid-turn then sits
between the question and its answer on the path, and the answer hangs off
that marker, so a switch to the answer keeps the marker too.

Every mutating operation runs in one transaction: lock the session row,
refuse on a stale `path_version` (D9), linearise, set flags with at most
two UPDATEs, withdraw a paused question leaving the path (D8), bump
`path_version`. Liveness (D7) is checked by the *views/routes*, not here:
the Phase 3 branch cut runs inside the live turn itself, so refusing
here would refuse every branch send (plan Phase 0 finding (a)). Callers
that are not the running turn pass `check_live=True`.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.db.models import F

from chat.models import ChatMessage, ChatSession


class PathChanged(Exception):
    """The caller's `path_version` is stale (409 `path_changed`, D9)."""


class TurnInProgress(Exception):
    """Refused while the chat is answering (409 `turn_in_progress`, D7)."""


class VersionActive(Exception):
    """Permanent delete was asked for a version that is still current."""


class NotOnPath(Exception):
    """A branch named a message that is not on the current path (inactive or pinned)."""


@dataclass
class Row:
    id: int
    parent_id: int | None
    role: str
    active: bool
    metadata: dict

    @property
    def pinned(self) -> bool:
        return bool((self.metadata or {}).get('delegated_run'))

    @property
    def is_upload(self) -> bool:
        return self.role == 'system' and bool(
            (self.metadata or {}).get('attachment_id'))


def _load(session) -> list[Row]:
    return [
        Row(id=m['id'], parent_id=m['parent_id'], role=m['role'],
            active=m['active'], metadata=m['metadata'] or {})
        for m in (ChatMessage.all_objects
                  .filter(session=session).order_by('id')
                  .values('id', 'parent_id', 'role', 'active', 'metadata'))
    ]


def _filled(rows: list[Row]) -> dict[int, int | None]:
    """Parent map with legacy gaps filled in memory (plan §7).

    Active, unpinned rows in id order: any row but the first with no
    parent gets the row before it. Pinned rows keep their stored parent
    (usually NULL); they are never part of a version chain.
    """
    parents = {r.id: r.parent_id for r in rows}
    chain = [r for r in rows if r.active and not r.pinned]
    for prev, cur in zip(chain, chain[1:]):
        if parents[cur.id] is None:
            parents[cur.id] = prev.id
    return parents


def tree(session) -> list[Row]:
    """All rows in id order, parents filled in memory. One query."""
    rows = _load(session)
    parents = _filled(rows)
    for r in rows:
        r.parent_id = parents[r.id]
    return rows


def linearise(session) -> None:
    """Persist the in-memory fill. Call inside the session lock."""
    rows = _load(session)
    parents = _filled(rows)
    for r in rows:
        if r.parent_id is None and parents[r.id] is not None:
            ChatMessage.all_objects.filter(id=r.id).update(
                parent_id=parents[r.id])


def _by_id(rows: list[Row]) -> dict[int, Row]:
    return {r.id: r for r in rows}


def _children(rows: list[Row], parents: dict[int, int | None]) -> dict[int, list[int]]:
    children: dict[int, list[int]] = {}
    for r in rows:
        p = parents[r.id]
        if p is not None:
            children.setdefault(p, []).append(r.id)
    return children


def _nearest_non_upload_ancestor(row_id, rows_by_id, parents) -> int | None:
    """Walk parents past upload markers; return the first real ancestor."""
    seen = set()
    cur = parents.get(row_id)
    while cur is not None and cur not in seen:
        seen.add(cur)
        row = rows_by_id.get(cur)
        if row is None:
            return None
        if not row.is_upload:
            return cur
        cur = parents.get(cur)
    return None


def versions_of(rows: list[Row], message_id: int) -> list[int]:
    """Ids of the user messages that are versions of `message_id`, oldest first.

    Two user messages are versions of each other when their nearest
    ancestor that is not an upload marker is the same (plan §7) — comparing
    raw parents fails when a kept upload sits between fork and new message.
    """
    by_id = _by_id(rows)
    target = by_id.get(message_id)
    if target is None or target.role != 'user':
        return [message_id] if target is not None else []
    fork = _nearest_non_upload_ancestor(message_id, by_id,
                                        {r.id: r.parent_id for r in rows})
    return [
        r.id for r in rows
        if r.role == 'user' and not r.pinned
        and _nearest_non_upload_ancestor(
            r.id, by_id, {x.id: x.parent_id for x in rows}) == fork
    ]


def current_path_version(session) -> int:
    return (ChatSession.objects.filter(id=session.id)
            .values_list('path_version', flat=True).first() or 0)


def _lock_and_check(session, path_version, check_live) -> int:
    """Lock the session row; return its current path_version."""
    locked = (ChatSession.objects.select_for_update()
              .filter(id=session.id).values_list('path_version', flat=True)
              .first())
    if locked is None:
        raise ChatSession.DoesNotExist(session.id)
    if path_version is not None and locked != path_version:
        raise PathChanged(f'path_version is {locked}, caller saw {path_version}')
    if check_live:
        from chat.turn import runs
        run = runs.get(str(session.id))
        if run is not None and run.status == 'running':
            raise TurnInProgress(str(session.id))
    return locked


def _bump(session, expected: int | None) -> int:
    qs = ChatSession.objects.filter(id=session.id)
    if expected is not None:
        qs = qs.filter(path_version=expected)
    if not qs.update(path_version=F('path_version') + 1):
        raise PathChanged('path_version moved under the lock')
    return current_path_version(session)


def _withdraw_pauses(session, rows: list[Row]) -> None:
    """D8: a paused question leaving the path loses its thread and stamp."""
    withdrew = False
    for r in rows:
        meta = r.metadata or {}
        if meta.get('paused_thread_id') or meta.get('pending_pause'):
            meta = {k: v for k, v in meta.items()
                    if k not in ('paused_thread_id', 'pending_pause')}
            meta['pause_withdrawn'] = True
            ChatMessage.all_objects.filter(id=r.id).update(metadata=meta)
            withdrew = True
    if withdrew:
        ChatSession.objects.filter(id=session.id).update(awaiting_approval=False)


def _set_active(ids_to_deactivate: list[int], ids_to_activate: list[int]) -> None:
    if ids_to_deactivate:
        ChatMessage.all_objects.filter(id__in=ids_to_deactivate).update(active=False)
    if ids_to_activate:
        ChatMessage.all_objects.filter(id__in=ids_to_activate).update(active=True)


def _trailing_uploads(path: list[Row]) -> list[Row]:
    """Upload markers after the last user/assistant row on the path."""
    last_conv = -1
    for i, r in enumerate(path):
        if r.role in ('user', 'assistant'):
            last_conv = i
    return [r for r in path[last_conv + 1:] if r.is_upload]


@transaction.atomic
def cut(session, at_id: int, *, keep_at: str = 'before',
        path_version: int | None = None, check_live: bool = False) -> list[int]:
    """Make messages from a point inactive. Returns the ids cut.

    `keep_at='before'`: `at_id` leaves too. `'through'`: `at_id` stays.
    Pinned records stay active; trailing upload markers stay active and
    are reparented to the new end of the path.
    """
    if keep_at not in ('before', 'through'):
        raise ValueError(f'keep_at must be before|through, got {keep_at!r}')
    expected = _lock_and_check(session, path_version, check_live)
    linearise(session)
    rows = tree(session)
    by_id = _by_id(rows)
    if at_id not in by_id:
        raise ChatMessage.DoesNotExist(at_id)

    path = [r for r in rows if r.active and not r.pinned]
    path_ids = [r.id for r in path]
    if at_id in path_ids:
        idx = path_ids.index(at_id)
        start = idx if keep_at == 'before' else idx + 1
    else:
        # Cutting at an inactive/pinned row: nothing on the path is after
        # it in path terms unless a descendant is active — fall back to
        # id order among active rows.
        after = [r for r in path if r.id > at_id] if keep_at == 'before' \
            else [r for r in path if r.id > at_id]
        start = path_ids.index(after[0].id) if after else len(path)

    trailing = {r.id for r in _trailing_uploads(
        [r for r in rows if r.active])}
    # Only uploads that are trailing on the whole path stay; uploads in
    # the cut range that precede later conversation rows leave with it.
    to_cut = [r for r in path[start:] if r.id not in trailing]
    cut_ids = [r.id for r in to_cut]

    new_end = path[start - 1] if start > 0 else None
    kept_uploads = [r for r in path[start:] if r.id in trailing]
    for r in kept_uploads:
        ChatMessage.all_objects.filter(id=r.id).update(
            parent_id=new_end.id if new_end else None)

    _withdraw_pauses(session, to_cut)
    _set_active(cut_ids, [])
    _bump(session, expected)
    return cut_ids


@transaction.atomic
def switch(session, to_id: int, path_version: int | None = None,
           check_live: bool = True) -> int:
    """Make the path through `to_id` current. Returns the new path_version.

    The path is `to_id`, its ancestors, then the newest child at each
    step down to an end. Pinned records stay active throughout.
    """
    expected = _lock_and_check(session, path_version, check_live)
    linearise(session)
    rows = tree(session)
    by_id = _by_id(rows)
    if to_id not in by_id:
        raise ChatMessage.DoesNotExist(to_id)
    parents = {r.id: r.parent_id for r in rows}
    children = _children(rows, parents)

    wanted: set[int] = set()
    cur: int | None = to_id
    while cur is not None and cur not in wanted:
        wanted.add(cur)
        cur = parents.get(cur)
    cur = to_id
    while children.get(cur):
        nxt = max(children[cur])
        if nxt in wanted:
            break
        wanted.add(nxt)
        cur = nxt

    to_deactivate = []
    to_activate = []
    leaving = []
    for r in rows:
        if r.pinned:
            continue
        if r.id in wanted:
            if not r.active:
                to_activate.append(r.id)
        elif r.active:
            to_deactivate.append(r.id)
            leaving.append(r)
    _withdraw_pauses(session, leaving)
    _set_active(to_deactivate, to_activate)
    return _bump(session, expected)


def _subtree_ids(rows: list[Row], root_id: int) -> list[int]:
    parents = {r.id: r.parent_id for r in rows}
    children = _children(rows, parents)
    out, stack = [], [root_id]
    while stack:
        cur = stack.pop()
        out.append(cur)
        stack.extend(children.get(cur, []))
    return out


def resolve_fork_user(rows: list[Row], message_id: int) -> Row | None:
    """The user message a branch forks from.

    `branch.message_id` names the forking user message for both kinds
    (plan Phase 0 finding (b)); an assistant id is resolved up its
    parent chain to its user message, for clients that retry by answer.
    """
    by_id = _by_id(rows)
    cur = by_id.get(message_id)
    seen = set()
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        if cur.role == 'user':
            return cur
        cur = by_id.get(cur.parent_id) if cur.parent_id else None
    return None


@transaction.atomic
def insert_branch(session, fork_id: int, *, path_version: int,
                  content: str, metadata: dict) -> tuple[int, dict]:
    """Cut at the fork and insert the new user message, in one transaction.

    The pipeline calls this at its insert point — after preflight — so a
    refused send leaves the old path untouched (Phase 3).

    The new message hangs off the row that precedes the fork on the path,
    upload markers included (so a file sent before the question stays
    before the retry). Trailing upload markers (sent for the next question)
    stay active: the first one is reparented to that same row and the rest
    keep their chain, and the new message follows the last of them.

    Refused with `NotOnPath` when `fork_id` is inactive or pinned, and with
    `PathChanged` when `path_version` is stale; nothing is written then.
    Returns (new message id, the fork row's metadata) so the caller can copy
    a slash command off the original (P6).
    """
    expected = _lock_and_check(session, path_version, check_live=False)
    rows = tree(session)
    by_id = _by_id(rows)
    given = by_id.get(fork_id)
    if given is None:
        raise ChatMessage.DoesNotExist(fork_id)
    if not given.active or given.pinned:
        raise NotOnPath("That message is not in the current version.")
    fork = resolve_fork_user(rows, fork_id)
    if fork is None:
        raise ChatMessage.DoesNotExist(fork_id)
    linearise(session)

    active_rows = [r for r in rows if r.active]
    path = [r for r in active_rows if not r.pinned]
    trailing = _trailing_uploads(path)
    trailing_ids = {r.id for r in trailing}
    to_cut = [r for r in path if r.id >= fork.id and r.id not in trailing_ids]

    before_fork = [r for r in path if r.id < fork.id]
    new_end_id = before_fork[-1].id if before_fork else None
    if trailing:
        ChatMessage.all_objects.filter(id=trailing[0].id).update(
            parent_id=new_end_id)
        parent_id = trailing[-1].id
    else:
        parent_id = new_end_id

    _withdraw_pauses(session, to_cut)
    _set_active([r.id for r in to_cut], [])
    new_row = ChatMessage.all_objects.create(
        session=session, role='user', content=content, message_type='chat',
        metadata=metadata or {}, parent_id=parent_id)
    _bump(session, expected)
    return new_row.id, dict(fork.metadata or {})


@transaction.atomic
def note_appended(session) -> int:
    """A send that appends a user message moves the path on (D9).

    Every new message on the current path bumps `path_version`, so a tab
    still showing the old path gets 409 `path_changed` on its next branch
    instead of cutting a message it has not seen. Returns the new value.
    """
    ChatSession.objects.filter(id=session.id).update(
        path_version=F('path_version') + 1)
    return current_path_version(session)


@transaction.atomic
def delete_version(session, message_id: int) -> list[int]:
    """Permanently delete an inactive version and everything under it.

    Attachments are released here and nowhere else (Phase 2) — a cut
    keeps them, because the version may be switched back to. Releases
    each deleted row's own attachment (upload markers and generated
    media carry `attachment_id` in metadata).
    """
    locked = (ChatSession.objects.select_for_update()
              .filter(id=session.id).values_list('id', flat=True).first())
    if locked is None:
        raise ChatSession.DoesNotExist(session.id)
    linearise(session)
    rows = tree(session)
    by_id = _by_id(rows)
    target = by_id.get(message_id)
    if target is None:
        raise ChatMessage.DoesNotExist(message_id)
    if target.active or target.pinned:
        raise VersionActive(message_id)
    doomed = _subtree_ids(rows, message_id)
    from chat.sources.attachments import release_attachment
    for r in rows:
        if r.id in doomed:
            release_attachment(session, ChatMessage.all_objects.get(id=r.id))
    # Pinned descendants (should not exist) are spared, never deleted.
    doomed = [i for i in doomed if not by_id[i].pinned]
    ChatMessage.all_objects.filter(id__in=doomed).delete()
    return doomed


@transaction.atomic
def delete_one(session, message_id: int) -> None:
    """Hard-delete one row; its children take its parent (plan §10).

    Used by the old plain-DELETE route. Releases the row's attachment.
    """
    rows = tree(session)
    by_id = _by_id(rows)
    target = by_id.get(message_id)
    if target is None:
        raise ChatMessage.DoesNotExist(message_id)
    parents = {r.id: r.parent_id for r in rows}
    for child_id, pid in parents.items():
        if pid == message_id:
            ChatMessage.all_objects.filter(id=child_id).update(
                parent_id=target.parent_id)
    from chat.sources.attachments import release_attachment
    release_attachment(session, ChatMessage.all_objects.get(id=message_id))
    ChatMessage.all_objects.filter(id=message_id).delete()
