"""Fetch one Google Calendar event from its pasted link (mise-en-space-reboto)."""

import re
from pathlib import Path
from typing import Any

from adapters.calendar import get_event
from cues_util import current_user_email
from extractors.calendar_event import parse_event_url, render_event
from html_convert import html_to_text_with_links
from models import ErrorKind, FetchError, FetchResult, MiseError
from tools.event_clock import describe_when
from tools.event_seen import remember_description
from tools.events_util import extract_meet_link
from workspace import get_deposit_folder, write_content, write_manifest
from workspace.manager import deposit_lock

_HTML_TAG = re.compile(r"<[a-zA-Z/][^>]*>")
_CANNOT_SEE = (ErrorKind.NOT_FOUND, ErrorKind.PERMISSION_DENIED)


def _read(event_id: str, calendar_id: str | None) -> tuple[dict[str, Any], str]:
    """The event and the calendar it was read from.

    The link names someone's calendar, often not yours. Every guest's copy has
    the same event id, so when that calendar is closed to you, yours is tried.
    """
    if calendar_id is None:
        return get_event(event_id), "primary"
    try:
        return get_event(event_id, calendar_id=calendar_id), calendar_id
    except MiseError as first:
        if first.kind not in _CANNOT_SEE:
            raise
        try:
            return get_event(event_id), "primary"
        except MiseError as second:
            if second.kind not in _CANNOT_SEE:
                raise
            raise MiseError(
                first.kind,
                f"This link names event '{event_id}' on the calendar {calendar_id}. "
                f"{current_user_email() or 'The signed-in account'} can't read it there, and it "
                "isn't on that account's own calendar. The link may belong to a different "
                "account, or the event may have been deleted.",
                details={"diagnosed": True},
            ) from second


def fetch_calendar_event(url: str, base_path: Path | None = None) -> FetchResult | FetchError:
    """Deposit the event a Calendar link names, and return path + cues."""
    ref = parse_event_url(url)
    if ref is None:
        return FetchError(
            kind="invalid_input",
            message=(
                "This Google Calendar link doesn't name one event (it's a calendar view, a new-event "
                "form or a booking page). To list events use search(sources=['calendar'], "
                "time_min='YYYY-MM-DD', time_max='YYYY-MM-DD')."
            ),
        )
    event, calendar = _read(ref.event_id, ref.calendar_id)
    me = (current_user_email() or "").lower()
    mine = calendar == "primary" or calendar.lower() == me

    raw = event.get("description") or ""
    if mine:
        remember_description(event.get("id"), raw)
    description = html_to_text_with_links(raw).strip() if _HTML_TAG.search(raw) else raw
    title = event.get("summary") or "(No title)"
    when = describe_when(event["start"], event["end"]) if event.get("start") and event.get("end") else "not given"
    meet = extract_meet_link(event)
    metadata: dict[str, Any] = {
        "event_id": event.get("id", ref.event_id), "calendar_id": calendar, "title": title,
        "when": when, "web_link": event.get("htmlLink", url),
        "guest_count": len([a for a in event.get("attendees", []) if not a.get("resource")]),
    }
    warnings: list[str] = []
    if event.get("status") == "cancelled":
        warnings.append("This event is CANCELLED.")
    if not event.get("summary") and event.get("visibility") == "private":
        warnings.append("This event is private on that calendar, so Google hides its details.")
    if mine and ref.calendar_id and me and ref.calendar_id.lower() not in ("primary", me):
        warnings.append(
            f"The link names {ref.calendar_id}'s copy, which this account can't read, so this is "
            "your own copy of the same event."
        )
    if not mine:
        warnings.append(
            f"Read from the calendar {calendar}, not your own. update_event, respond and "
            "delete_event act on your own calendar only."
        )

    key = f"{metadata['event_id']}"
    with deposit_lock(key):
        folder = get_deposit_folder("event", title, key, base_path=base_path)
        content_path = write_content(folder, render_event(event, when, description, meet))
        write_manifest(folder, "event", title, key,
                       extra={**metadata, **({"warnings": warnings} if warnings else {})})
    cues: dict[str, Any] = {"files": ["content.md", "manifest.json"]}
    if warnings:
        cues["warnings"] = warnings
    return FetchResult(path=str(folder), content_file=str(content_path), format="markdown",
                       type="event", metadata=metadata, cues=cues)
