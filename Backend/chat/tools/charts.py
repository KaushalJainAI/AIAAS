"""
The `render_chart` tool: a chart in the conversation.

The spec itself (kinds, limits, validation) lives in `office/charts.py`, where
decks and Word files use the very same validator for a chart on a slide. This
module only declares the tool and hands a validated spec to the client, which
owns every visual decision (`components/chat/ChartArtifact.tsx`).
"""
from __future__ import annotations

import json
from typing import Dict

from office.charts import KINDS, ChartError, build_spec
from workflow_backend.thresholds import CHART_MAX_SERIES, CHART_MAX_SERIES_ALL_PAIRS

from .registry import tool


@tool({
    "type": "function",
    "function": {
        "name": "render_chart",
        "description": (
            "Draw a chart from data: give the kind and the numbers and the "
            "app draws it, in the conversation and the same way inside decks "
            "and dashboards. Kinds: bar (horizontal bars), column (vertical "
            "bars), line, area, scatter (x/y points), pie (slices of one "
            "series)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": list(KINDS),
                    "description": (
                        "bar = horizontal bars, column = vertical bars, "
                        "line, area, scatter = x/y points, pie = slices of "
                        "one series."
                    ),
                },
                "title": {
                    "type": "string",
                    "description": "Shown above the chart.",
                },
                "series": {
                    "type": "array",
                    "description": (
                        "One entry per line/group. A pie takes exactly one. "
                        f"At most {CHART_MAX_SERIES} "
                        f"({CHART_MAX_SERIES_ALL_PAIRS} for scatter)."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "What this series is. Shown in the legend.",
                            },
                            "points": {
                                "type": "array",
                                "description": "The data, in the order it should be read.",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "x": {
                                            "type": "string",
                                            "description": "Category or time label for this point.",
                                        },
                                        "y": {
                                            "type": "number",
                                            "description": "The value. Omit the point entirely if unknown.",
                                        },
                                    },
                                    "required": ["x", "y"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["name", "points"],
                        "additionalProperties": False,
                    },
                },
                "x_label": {"type": "string", "description": "What the x axis measures."},
                "y_label": {"type": "string", "description": "What the y axis measures, with its unit."},
                "stacked": {
                    "type": "boolean",
                    "description": (
                        "Bar/column/area only: stack series into a total "
                        "instead of drawing them side by side."
                    ),
                },
                "note": {
                    "type": "string",
                    "description": "One line shown under the chart.",
                },
            },
            "required": ["kind", "title", "series"],
            "additionalProperties": False,
        },
    },
}, effect="read", parallel=True, trusted_output=True)
async def render_chart(args: Dict, context: Dict) -> str:
    """Validate a chart spec and hand it to the client to draw.

    Nothing is rendered here, exactly as `render_html_artifact` renders nothing:
    the server's job is to bound and validate, the frontend's is to draw. The
    difference is what crosses the boundary — markup there, data here — and
    that is the whole reason this tool exists.

    Errors come back as a readable `error` rather than an exception, because
    every one of them is something the model can fix on its next turn: fold a
    series into "Other", aggregate the points, pick a different kind.
    """
    try:
        spec = build_spec(args)
    except ChartError as exc:
        return json.dumps({'error': str(exc)})

    kind, title, series = spec['kind'], spec['title'], spec['series']
    points = sum(len(s['points']) for s in series)
    return json.dumps({
        **spec,
        'rendered': (
            f'{kind} chart "{title}" with {len(series)} series and {points} '
            f'points is now shown to the user. Do not describe it point by '
            f'point; say what it shows.'
        ),
    })
