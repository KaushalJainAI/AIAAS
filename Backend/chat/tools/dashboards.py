"""
Agent-built dashboards (P8): `render_dashboard` + `save_dashboard`.

`render_dashboard(title, tiles[])` is in ALWAYS_AVAILABLE, like `render_chart`:
tiles are kpi | chart | table | text, and a chart tile takes exactly
`render_chart`'s spec. Rendered by a DashboardArtifact under the chart design
rules: fixed palette, a gap is not a zero, refuse rather than truncate.

`save_dashboard` creates a live `Dashboard`: a tile binds to a source (a
stored query_sql, a Sheet range, a saved GET API call) instead of inline
data. A schedule refreshes the sources with no LLM call. Shareable with the
published-page visibility levels (link < platform < public, same 404 rule).
"""
from __future__ import annotations

import json
import logging
from typing import Dict

from inference.dashboards import validate_spec

from .registry import tool

logger = logging.getLogger(__name__)

@tool({
    'type': 'function',
    'function': {
        'name': 'render_dashboard',
        'description': (
            'Draw a dashboard from tiles: kpi numbers, charts, tables, text. '
            'A chart tile takes exactly render_chart\'s shape. The app draws '
            'it — never write HTML for a dashboard.'
        ),
        'parameters': {
            'type': 'object',
            'properties': {
                'title': {'type': 'string'},
                'tiles': {'type': 'array', 'items': {'type': 'object'}},
            },
            'required': ['title', 'tiles'],
            'additionalProperties': False,
        },
    },
}, effect='read')
async def render_dashboard(args: Dict, context: Dict) -> str:
    try:
        spec = validate_spec(args)
    except ValueError as exc:
        return json.dumps({'error': str(exc)})
    return json.dumps({'type': 'dashboard', **spec})


@tool({
    'type': 'function',
    'function': {
        'name': 'save_dashboard',
        'description': (
            'Save a live dashboard: tiles bound to sources (a stored query, '
            'a Sheet range, a saved GET call) refreshed on a schedule with no '
            'LLM call. Reads like render_dashboard plus sources and refresh. '
            'visibility public (readable with no account) needs a person to '
            'approve it; a run nobody is watching can only save link or platform.'
        ),
        'parameters': {
            'type': 'object',
            'properties': {
                'title': {'type': 'string'},
                'tiles': {'type': 'array', 'items': {'type': 'object'}},
                'sources': {'type': 'array', 'items': {'type': 'object'}},
                'refresh_cron': {'type': 'string'},
                'visibility': {'type': 'string', 'enum': ['link', 'platform', 'public']},
            },
            'required': ['title', 'tiles'],
            'additionalProperties': False,
        },
    },
}, effect='reversible')
async def save_dashboard(args: Dict, context: Dict) -> str:
    from asgiref.sync import sync_to_async

    user_id = context.get('user_id')
    if not user_id:
        return json.dumps({'error': 'No user context.'})
    try:
        spec = validate_spec(args)
    except ValueError as exc:
        return json.dumps({'error': str(exc)})
    visibility = str(args.get('visibility') or 'platform').strip().lower()
    if visibility not in ('link', 'platform', 'public'):
        return json.dumps({'error': '`visibility` must be link, platform or public.'})
    # Public is readable with no account, so a person must say yes to it. An
    # attended call gets that from the approval policy (`needs_person_for_args`);
    # a run nobody is watching never gets to ask, so it may only save link or
    # platform and is told to hand the decision to a person.
    from agents.grants import UNATTENDED_CALLERS

    if visibility == 'public' and context.get('caller') in UNATTENDED_CALLERS:
        return json.dumps({
            'error': 'Making a dashboard public needs a person to approve it, and '
                     'no one is watching this run. Save it as link or platform, '
                     'and tell the person that making it public needs their approval.',
        })

    from core.email_verification import outside_refusal

    refused = await sync_to_async(outside_refusal)(user_id, visibility)
    if refused is not None:
        return json.dumps({'error': refused})

    def _create():
        from inference.models import Dashboard

        return Dashboard.objects.create(
            user_id=user_id, title=spec['title'], spec=spec,
            sources=args.get('sources') or [],
            refresh_cron=str(args.get('refresh_cron') or ''),
            visibility=visibility,
        )

    try:
        row = await sync_to_async(_create)()
    except Exception:
        logger.exception('[Dashboards] save_dashboard failed')
        return json.dumps({'error': 'The dashboard could not be saved.'})
    return json.dumps({
        'dashboard_id': row.id, 'title': row.title,
        'rendered': f'Saved dashboard "{row.title}".',
    })


DASHBOARD_TOOLS = ('render_dashboard', 'save_dashboard')
