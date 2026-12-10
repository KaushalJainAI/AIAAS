"""
Google Calendar, over `calendar/v3`.

Every write here is declared `irreversible` even though an event can be edited
back: creating, moving, cancelling or answering an event **notifies its
attendees**, and an email already delivered to a colleague is not undone by
deleting the event. That is the question `effect` answers — what happens if
nobody was asked — so `auto` autonomy still stops before any of them.

**Invites are sends** (sprint follow-up 1, owner's decision 2026-12-10). A
write that emails attendees (`send_updates` other than `none`) goes through
the same floor as a message: `core/safety/outbound.py`'s content/daily-cap
check and the eval recipient allowlist, and — while a person is watching —
the 20-second send window in `messaging/holds.py`, so an invite can be
cancelled before it leaves. An eval that cannot name every recipient (an
update or cancellation notifies whoever is on the event, which the args do
not say) is refused, as an email reply with no `to` is. An event with no
attendees, or `send_updates: 'none'`, notifies nobody and is not a send.

Times are passed through as the model gives them (RFC 3339, or `YYYY-MM-DD` for
an all-day event) rather than parsed here. Google's parser is the one whose
answer counts, and a second one in front of it can only disagree.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict
from urllib.parse import quote

from asgiref.sync import sync_to_async

from workflow_backend.background import spawn

from tools_config.overlay import alimit

from ..registry import tool
from .client import GoogleAPIError, get_json, handles_google_errors, send_json

API = "https://www.googleapis.com/calendar/v3"
CONNECTOR = "google-calendar"

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_SEND_UPDATES = {
    "type": "string", "enum": ["all", "externalOnly", "none"],
    "description": "Who Google emails about this change (default 'all').",
}


def _calendar_id(args: Dict) -> str:
    return quote((args.get("calendar_id") or "primary").strip() or "primary", safe="@.")


def _when(value: str, time_zone: str | None) -> dict[str, str]:
    value = (value or "").strip()
    if _DATE_ONLY.match(value):
        return {"date": value}
    when = {"dateTime": value}
    if time_zone:
        when["timeZone"] = time_zone
    return when


def _event_summary(e: dict) -> dict[str, Any]:
    start = e.get("start") or {}
    end = e.get("end") or {}
    return {
        "event_id": e.get("id"),
        "summary": e.get("summary", ""),
        "start": start.get("dateTime") or start.get("date"),
        "end": end.get("dateTime") or end.get("date"),
        "all_day": "date" in start,
        "location": e.get("location", ""),
        "description": (e.get("description") or "")[:2000],
        "status": e.get("status"),
        "organizer": (e.get("organizer") or {}).get("email"),
        "attendees": [
            {"email": a.get("email"), "response": a.get("responseStatus"), "self": bool(a.get("self"))}
            for a in e.get("attendees") or []
        ],
        "meet_link": e.get("hangoutLink"),
        "link": e.get("htmlLink"),
    }


@tool({
    "type": "function",
    "function": {
        "name": "calendar_list_calendars",
        "description": "[Google Calendar] List the calendars the user can see, with ids and time zones.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}, parallel=True, effect="read", connector=CONNECTOR)
@handles_google_errors
async def calendar_list_calendars(args: Dict, context: Dict) -> str:
    data = await get_json(context, f"{API}/users/me/calendarList")
    calendars = [
        {
            "calendar_id": c.get("id"),
            "name": c.get("summaryOverride") or c.get("summary"),
            "primary": bool(c.get("primary")),
            "time_zone": c.get("timeZone"),
            "access": c.get("accessRole"),
        }
        for c in data.get("items") or []
    ]
    return json.dumps({"type": "calendars", "calendars": calendars})


@tool({
    "type": "function",
    "function": {
        "name": "calendar_list_events",
        "description": (
            "[Google Calendar] List events in a time window, soonest first. Times "
            "are RFC 3339 (e.g. '2026-09-18T00:00:00+05:30'); time_min defaults to "
            "now. 'query' filters by text. Recurring events are expanded."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "calendar_id": {"type": "string", "description": "Defaults to the primary calendar."},
                "time_min": {"type": "string"},
                "time_max": {"type": "string"},
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "additionalProperties": False,
        },
    },
}, parallel=True, effect="read", connector=CONNECTOR)
@handles_google_errors
async def calendar_list_events(args: Dict, context: Dict) -> str:
    cap = await alimit(context, "calendar_list_events", "maxResults")
    requested = args.get("max_results")
    limit = min(int(requested), cap) if isinstance(requested, int) and requested > 0 else cap
    params: dict[str, Any] = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": limit,
        "timeMin": (args.get("time_min") or "").strip()
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if (args.get("time_max") or "").strip():
        params["timeMax"] = args["time_max"].strip()
    if (args.get("query") or "").strip():
        params["q"] = args["query"].strip()
    data = await get_json(context, f"{API}/calendars/{_calendar_id(args)}/events", params=params)
    events = [_event_summary(e) for e in data.get("items") or []]
    return json.dumps({
        "type": "calendar_events",
        "time_zone": data.get("timeZone"),
        "count": len(events),
        "events": events,
    })


@tool({
    "type": "function",
    "function": {
        "name": "calendar_get_event",
        "description": "[Google Calendar] Get one event's full details, including attendees and their responses.",
        "parameters": {
            "type": "object",
            "properties": {"event_id": {"type": "string"}, "calendar_id": {"type": "string"}},
            "required": ["event_id"],
            "additionalProperties": False,
        },
    },
}, parallel=True, effect="read", connector=CONNECTOR)
@handles_google_errors
async def calendar_get_event(args: Dict, context: Dict) -> str:
    event_id = (args.get("event_id") or "").strip()
    if not event_id:
        return "Error: 'event_id' is required."
    e = await get_json(context, f"{API}/calendars/{_calendar_id(args)}/events/{quote(event_id)}")
    return json.dumps({"type": "calendar_event", **_event_summary(e)})


@tool({
    "type": "function",
    "function": {
        "name": "calendar_find_free_time",
        "description": (
            "[Google Calendar] Show the busy intervals of one or more calendars "
            "in a window, to find a free slot. Times are RFC 3339."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "time_min": {"type": "string"},
                "time_max": {"type": "string"},
                "calendar_ids": {
                    "type": "array", "items": {"type": "string"},
                    "description": "Calendar ids or attendee emails; defaults to the primary calendar.",
                },
                "time_zone": {"type": "string"},
            },
            "required": ["time_min", "time_max"],
            "additionalProperties": False,
        },
    },
}, parallel=True, effect="read", connector=CONNECTOR)
@handles_google_errors
async def calendar_find_free_time(args: Dict, context: Dict) -> str:
    ids = [str(i) for i in args.get("calendar_ids") or [] if str(i).strip()] or ["primary"]
    body: dict[str, Any] = {
        "timeMin": args.get("time_min"),
        "timeMax": args.get("time_max"),
        "items": [{"id": i} for i in ids[:20]],
    }
    if args.get("time_zone"):
        body["timeZone"] = args["time_zone"]
    data = await send_json(context, "POST", f"{API}/freeBusy", json=body)
    calendars = {
        cid: {
            "busy": info.get("busy") or [],
            "errors": [e.get("reason") for e in info.get("errors") or []],
        }
        for cid, info in (data.get("calendars") or {}).items()
    }
    return json.dumps({"type": "calendar_free_busy", "calendars": calendars})


_EVENT_FIELDS = {
    "summary": {"type": "string"},
    "start": {"type": "string", "description": "RFC 3339 date-time, or YYYY-MM-DD for all-day."},
    "end": {"type": "string", "description": "RFC 3339 date-time, or YYYY-MM-DD (exclusive) for all-day."},
    "time_zone": {"type": "string", "description": "IANA zone, e.g. 'Asia/Kolkata'."},
    "description": {"type": "string"},
    "location": {"type": "string"},
    "attendees": {"type": "array", "items": {"type": "string"}, "description": "Attendee emails."},
}


def _send_updates(args: Dict) -> str:
    return str(args.get("send_updates") or "all").strip().lower()


def _attendees(args: Dict) -> list[str]:
    return [str(a).strip() for a in args.get("attendees") or [] if str(a).strip()]


def _begin(context: Dict) -> None:
    """Stamp when this write began, for the send window's stop check."""
    from django.utils import timezone

    context['queued_at'] = timezone.now()


async def _send_floor(context: Dict, text: str) -> str | None:
    """`outbound.check`: the content floor and the account's daily cap."""
    from core.safety import outbound

    return await sync_to_async(outbound.check)(context.get("user_id"), text)


async def _queue_invite(tool_name: str, args: Dict, context: Dict, label: str):
    """Queue this invite in the send window. The row, or None when nobody
    is watching (the caller then goes at once)."""
    from messaging import holds

    if not holds.should_hold(context):
        return None
    row = await sync_to_async(holds.create)(
        context["user_id"], tool_name, {'args': args}, label, context)
    spawn(holds.deliver_after(row.id, holds.hold_seconds()), name=f'hold:{row.id}')
    return row


def _queued_json(row, what: str) -> str:
    from messaging import holds

    return json.dumps({
        "status": "queued", "queued": True, "hold_id": row.id,
        "send_at": row.send_at.isoformat(),
        "text": f"{what} will go out in {holds.hold_seconds()} s. "
                "The user can cancel it until then.",
    })


def _event_body(args: Dict, *, partial: bool) -> dict[str, Any]:
    body: dict[str, Any] = {}
    for key in ("summary", "description", "location"):
        if args.get(key) is not None:
            body[key] = args[key]
    tz = args.get("time_zone")
    for key in ("start", "end"):
        if args.get(key):
            body[key] = _when(args[key], tz)
    if args.get("attendees") is not None:
        body["attendees"] = [{"email": a} for a in args["attendees"] if str(a).strip()]
    if not partial and not ("start" in body and "end" in body):
        raise GoogleAPIError("bad_request", "Both 'start' and 'end' are required.")
    return body


@tool({
    "type": "function",
    "function": {
        "name": "calendar_create_event",
        "description": (
            "[Google Calendar] Create an event. Attendees are emailed an "
            "invitation unless send_updates is 'none'. Set add_meet_link to "
            "attach a Google Meet."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                **_EVENT_FIELDS,
                "calendar_id": {"type": "string"},
                "add_meet_link": {"type": "boolean"},
                "send_updates": _SEND_UPDATES,
            },
            "required": ["summary", "start", "end"],
            "additionalProperties": False,
        },
    },
}, sensitive=True, effect="irreversible", connector=CONNECTOR)
@handles_google_errors
async def calendar_create_event(args: Dict, context: Dict) -> str:
    _begin(context)
    from core.safety import outbound

    recipients = _attendees(args)
    notifies = bool(recipients) and _send_updates(args) != "none"
    if notifies:
        refused = outbound.eval_refusal(context, recipients)
        if refused:
            return json.dumps({"status": "error", "error": refused})
    refused = await _send_floor(
        context, f"{args.get('summary') or ''} {args.get('description') or ''}".strip())
    if refused:
        return json.dumps({"status": "error", "error": refused})
    if notifies:
        label = "Invite to " + ", ".join(recipients[:3])
        row = await _queue_invite("calendar_create_event", args, context, label)
        if row is not None:
            return _queued_json(row, "The invitation")
    return json.dumps(await _create_event(args, context))


async def _create_event(args: Dict, context: Dict) -> dict[str, Any]:
    body = _event_body(args, partial=False)
    params: dict[str, Any] = {"sendUpdates": args.get("send_updates") or "all"}
    if args.get("add_meet_link"):
        import uuid

        body["conferenceData"] = {"createRequest": {
            "requestId": uuid.uuid4().hex,
            "conferenceSolutionKey": {"type": "hangoutsMeet"},
        }}
        params["conferenceDataVersion"] = 1
    e = await send_json(
        context, "POST", f"{API}/calendars/{_calendar_id(args)}/events",
        params=params, json=body,
    )
    return {"status": "success", **_event_summary(e)}


@tool({
    "type": "function",
    "function": {
        "name": "calendar_update_event",
        "description": (
            "[Google Calendar] Change an existing event. Only the fields given "
            "are changed; 'attendees' replaces the whole attendee list."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "calendar_id": {"type": "string"},
                **_EVENT_FIELDS,
                "send_updates": _SEND_UPDATES,
            },
            "required": ["event_id"],
            "additionalProperties": False,
        },
    },
}, sensitive=True, effect="irreversible", connector=CONNECTOR)
@handles_google_errors
async def calendar_update_event(args: Dict, context: Dict) -> str:
    _begin(context)
    event_id = (args.get("event_id") or "").strip()
    if not event_id:
        return "Error: 'event_id' is required."
    if not _event_body(args, partial=True):
        return "Error: give at least one field to change."
    from core.safety import outbound

    notifies = _send_updates(args) != "none"
    if notifies:
        # Who is notified is who is on the event, which the args may not say:
        # an eval must name them (an update naming attendees must name only
        # allowlisted ones), exactly as an email's recipients must be named.
        refused = outbound.eval_refusal(context, _attendees(args))
        if refused:
            return json.dumps({"status": "error", "error": refused})
    refused = await _send_floor(
        context, f"{args.get('summary') or ''} {args.get('description') or ''}".strip())
    if refused:
        return json.dumps({"status": "error", "error": refused})
    if notifies:
        label = f"Calendar update to {event_id}"
        row = await _queue_invite("calendar_update_event", args, context, label)
        if row is not None:
            return _queued_json(row, "The update notice")
    return json.dumps(await _update_event(args, context))


async def _update_event(args: Dict, context: Dict) -> dict[str, Any]:
    event_id = (args.get("event_id") or "").strip()
    body = _event_body(args, partial=True)
    e = await send_json(
        context, "PATCH", f"{API}/calendars/{_calendar_id(args)}/events/{quote(event_id)}",
        params={"sendUpdates": args.get("send_updates") or "all"}, json=body,
    )
    return {"status": "success", **_event_summary(e)}


@tool({
    "type": "function",
    "function": {
        "name": "calendar_respond_to_event",
        "description": "[Google Calendar] Accept, decline or tentatively accept an invitation on the user's behalf.",
        "parameters": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "calendar_id": {"type": "string"},
                "response": {"type": "string", "enum": ["accepted", "declined", "tentative"]},
            },
            "required": ["event_id", "response"],
            "additionalProperties": False,
        },
    },
}, sensitive=True, effect="irreversible", connector=CONNECTOR)
@handles_google_errors
async def calendar_respond_to_event(args: Dict, context: Dict) -> str:
    _begin(context)
    event_id = (args.get("event_id") or "").strip()
    response = args.get("response")
    if not event_id or response not in ("accepted", "declined", "tentative"):
        return "Error: 'event_id' and a 'response' of accepted, declined or tentative are required."
    # An RSVP always notifies the organizer: a send, held while watched.
    # The eval allowlist is checked in the core, once the event names who
    # else is on it.
    refused = await _send_floor(context, f"Calendar response: {response}")
    if refused:
        return json.dumps({"status": "error", "error": refused})
    row = await _queue_invite(
        "calendar_respond_to_event", args, context, f"Calendar reply to {event_id}")
    if row is not None:
        return _queued_json(row, "Your reply")
    return json.dumps(await _respond_to_event(args, context))


async def _respond_to_event(args: Dict, context: Dict) -> dict[str, Any]:
    event_id = (args.get("event_id") or "").strip()
    response = args.get("response")
    url = f"{API}/calendars/{_calendar_id(args)}/events/{quote(event_id)}"
    e = await get_json(context, url)
    attendees = e.get("attendees") or []
    mine = [a for a in attendees if a.get("self")]
    if not mine:
        return {
            "error": "The user is not an attendee of that event, so there is nothing to respond to.",
            "code": "bad_request",
        }
    from core.safety import outbound

    others = [str(a.get("email") or "") for a in attendees
              if not a.get("self") and str(a.get("email") or "").strip()]
    refused = outbound.eval_refusal(context, others)
    if refused:
        return {"error": refused, "code": "eval_refusal"}
    for a in mine:
        a["responseStatus"] = response
    e = await send_json(
        context, "PATCH", url, params={"sendUpdates": "all"}, json={"attendees": attendees},
    )
    return {"status": "success", "response": response, **_event_summary(e)}


@tool({
    "type": "function",
    "function": {
        "name": "calendar_delete_event",
        "description": "[Google Calendar] Delete (cancel) an event. Attendees are notified unless send_updates is 'none'.",
        "parameters": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "calendar_id": {"type": "string"},
                "send_updates": _SEND_UPDATES,
            },
            "required": ["event_id"],
            "additionalProperties": False,
        },
    },
}, sensitive=True, effect="irreversible", connector=CONNECTOR)
@handles_google_errors
async def calendar_delete_event(args: Dict, context: Dict) -> str:
    _begin(context)
    event_id = (args.get("event_id") or "").strip()
    if not event_id:
        return "Error: 'event_id' is required."
    from core.safety import outbound

    notifies = _send_updates(args) != "none"
    if notifies:
        # A cancellation notifies whoever was invited; the args do not name
        # them, so an eval cannot check them against its allowlist.
        refused = outbound.eval_refusal(context, [])
        if refused:
            return json.dumps({"status": "error", "error": refused})
    refused = await _send_floor(context, f"Calendar event {event_id} cancellation")
    if refused:
        return json.dumps({"status": "error", "error": refused})
    if notifies:
        row = await _queue_invite(
            "calendar_delete_event", args, context, f"Calendar cancellation of {event_id}")
        if row is not None:
            return _queued_json(row, "The cancellation notice")
    return json.dumps(await _delete_event(args, context))


async def _delete_event(args: Dict, context: Dict) -> dict[str, Any]:
    event_id = (args.get("event_id") or "").strip()
    await send_json(
        context, "DELETE", f"{API}/calendars/{_calendar_id(args)}/events/{quote(event_id)}",
        params={"sendUpdates": args.get("send_updates") or "all"},
    )
    return {"status": "success", "text": "Event deleted."}


#: The write cores the send window delivers (`messaging/holds.py::_send`).
_CALENDAR_CORES = {
    "calendar_create_event": _create_event,
    "calendar_update_event": _update_event,
    "calendar_delete_event": _delete_event,
    "calendar_respond_to_event": _respond_to_event,
}


async def deliver_calendar_event(tool: str, user_id: int, payload: dict) -> dict:
    """Run one held calendar write. Takes no run context: Google calls need
    only the user (`client._request`). Raises `DeliveryError` when the write
    did not go out, so the sweep never retries it."""
    from messaging.holds import DeliveryError

    core = _CALENDAR_CORES.get(tool)
    if core is None:
        raise DeliveryError('This kind of invite can no longer be sent.')
    try:
        result = await core(payload.get('args') or {}, {"user_id": user_id})
    except GoogleAPIError as exc:
        raise DeliveryError(exc.message, code=exc.code) from exc
    if isinstance(result, dict) and result.get('error'):
        raise DeliveryError(str(result['error']), code=str(result.get('code') or ''))
    return result
