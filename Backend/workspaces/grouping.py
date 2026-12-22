"""Sort diff hunks into review groups, so that no hunk is ever hidden.

A model proposes the groups; `check_groups` keeps what is sound and puts every
hunk it left out into a last group called "Ungrouped". `group_by_folder` is the
version with no model. Both return the same shape, and in both every hunk is in
exactly one group.

A model's text over its cap is replaced, never cut short.
"""
from __future__ import annotations

import posixpath

#: Column sizes of `ReviewGroup` (docs/CODE_FEATURE_PR_PLAN.md §4.3).
MAX_TITLE = 200
MAX_PLAN_REF = 120
#: Over this many changed lines the model is not asked to group.
MAX_MODEL_CHANGED_LINES = 3000
#: A quote with fewer non-space characters than this proves nothing.
MIN_QUOTE_CHARS = 12

UNGROUPED = 'Ungrouped'
UNTITLED = 'Untitled group'


def _hunk_ids(hunks: list[dict]) -> list[str]:
    return list(dict.fromkeys(hunk['id'] for hunk in hunks))


def _text(value, cap: int | None = None) -> str:
    """A model's string, or '' when it is not one or is over the cap."""
    if not isinstance(value, str):
        return ''
    value = value.replace('\x00', '').strip()
    return '' if cap is not None and len(value) > cap else value


def _group(order: int, title: str, hunk_ids: list[str], summary: str = '',
           plan_ref: str = '') -> dict:
    return {'order': order, 'title': title, 'intent_summary': summary,
            'plan_ref': plan_ref, 'hunk_ids': hunk_ids}


def check_groups(hunks: list[dict], proposed) -> list[dict]:
    """A model's proposal made safe. `proposed` may be anything at all."""
    every = _hunk_ids(hunks)
    unclaimed = dict.fromkeys(every)
    groups: list[dict] = []
    for item in proposed if isinstance(proposed, (list, tuple)) else []:
        if not isinstance(item, dict):
            continue
        claimed = item.get('hunk_ids')
        if not isinstance(claimed, (list, tuple)):
            continue
        ids = []
        for hunk_id in claimed:
            if isinstance(hunk_id, str) and hunk_id in unclaimed:
                del unclaimed[hunk_id]
                ids.append(hunk_id)
        if not ids:
            continue
        groups.append(_group(
            len(groups) + 1,
            _text(item.get('title'), MAX_TITLE) or UNTITLED,
            ids,
            _text(item.get('intent_summary')),
            _text(item.get('plan_ref'), MAX_PLAN_REF)))
    if unclaimed:
        groups.append(_group(len(groups) + 1, UNGROUPED, list(unclaimed)))
    return groups


def group_by_folder(hunks: list[dict]) -> list[dict]:
    """One group per folder, folders in name order. No model."""
    folders: dict[str, dict] = {}
    seen = set()
    for hunk in hunks:
        if hunk['id'] in seen:
            continue
        seen.add(hunk['id'])
        folder = posixpath.dirname(hunk.get('path') or '')
        folders.setdefault(folder, {})[hunk['id']] = None
    groups = []
    for order, folder in enumerate(sorted(folders), start=1):
        name = folder or '(repository root)'
        # Our own label, not a model's: a very long path keeps its end.
        title = name if len(name) <= MAX_TITLE else '...' + name[-(MAX_TITLE - 3):]
        groups.append(_group(
            order, title, list(folders[folder]),
            f'Changes in {name}, grouped by folder.'))
    return groups


def too_large_for_model(hunks: list[dict]) -> bool:
    changed = sum(hunk.get('added', 0) + hunk.get('removed', 0) for hunk in hunks)
    return changed > MAX_MODEL_CHANGED_LINES


def verify_citation(quote, content) -> bool:
    """Is `quote` really in `content`, ignoring how whitespace is laid out?"""
    if not isinstance(quote, str) or not isinstance(content, str):
        return False
    words = quote.split()
    if sum(len(word) for word in words) < MIN_QUOTE_CHARS:
        return False
    return ' '.join(words) in ' '.join(content.split())
