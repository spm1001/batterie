"""
Calendar event links and events, as text — pure functions (mise-en-space-reboto).

A Calendar link carries base64 of "<event id> <calendar id>". The calendar id
says WHOSE copy the link names; every guest's copy has the same event id.
"""

import base64
import binascii
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

# Event links shorten the calendar's domain. '@g' seen live 27 Dec 2026 (an
# htmlLink from the API); the others are the known pattern, not measured here.
_SHORT_DOMAINS = {
    "@g": "@group.calendar.google.com",
    "@m": "@gmail.com",
    "@v": "@group.v.calendar.google.com",
    "@i": "@import.calendar.google.com",
}
_EVENT_PATH = re.compile(r"/(?:eventedit|event)/([A-Za-z0-9_\-]+={0,2})/?$")


@dataclass(frozen=True)
class EventRef:
    """The event a Calendar link names, and the calendar it names it on."""

    event_id: str
    calendar_id: str | None


def is_calendar_url(text: str) -> bool:
    """Any Google Calendar web address, whether or not it names an event."""
    url = urlparse(text.strip())
    host = (url.hostname or "").lower()
    return url.scheme in ("http", "https") and (
        host == "calendar.google.com"
        or (host in ("www.google.com", "google.com") and url.path.startswith("/calendar"))
    )


def parse_event_url(text: str) -> EventRef | None:
    """The event a Calendar link names, or None when it names none."""
    if not is_calendar_url(text):
        return None
    url = urlparse(text.strip())
    query = parse_qs(url.query)
    in_path = _EVENT_PATH.search(url.path)
    token = in_path.group(1) if in_path else (query.get("eid") or query.get("tmeid") or [""])[0]
    token = token.rstrip("=")
    if not token:
        return None
    try:
        words = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True).decode().split()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    if not words or not re.fullmatch(r"[A-Za-z0-9_\-]{5,1024}", words[0]):
        return None
    calendar = words[1] if len(words) > 1 else None
    if calendar and calendar[-2:] in _SHORT_DOMAINS:
        calendar = calendar[:-2] + _SHORT_DOMAINS[calendar[-2:]]
    return EventRef(words[0], calendar)


def _person(who: dict[str, Any]) -> str:
    name, email = who.get("displayName"), who.get("email", "unknown")
    return f"{name} <{email}>" if name else str(email)


def render_event(event: dict[str, Any], when: str, description: str, meet_link: str | None) -> str:
    """One raw Calendar event as markdown. `when` and `description` arrive as text."""
    lines = [f"# {event.get('summary') or '(No title)'}", ""]
    if event.get("status") == "cancelled":
        lines += ["**CANCELLED — this event is off.**", ""]
    lines.append(f"- **When:** {when}")
    if event.get("recurrence"):
        lines.append(f"- **Repeats:** {'; '.join(event['recurrence'])}")
    elif event.get("recurringEventId"):
        lines.append("- **Repeats:** one meeting of a series")
    if event.get("location"):
        lines.append(f"- **Where:** {event['location']}")
    if meet_link:
        lines.append(f"- **Video:** {meet_link}")
    if event.get("organizer"):
        lines.append(f"- **Organiser:** {_person(event['organizer'])}")
    if event.get("transparency") == "transparent":
        lines.append("- **Shows as:** free")
    if event.get("eventType", "default") != "default":
        lines.append(f"- **Kind:** {event['eventType']}")
    guests = event.get("attendees") or []
    if guests:
        can = "yes" if event.get("guestsCanModify") else "no"
        lines += [f"- **Guests can change it:** {can}", "", "## Guests", ""]
        for g in guests:
            notes = [g.get("responseStatus", "needsAction")]
            notes += [word for key, word in (("optional", "optional"), ("resource", "room"), ("self", "you")) if g.get(key)]
            lines.append(f"- {_person(g)} — {', '.join(notes)}")
    if event.get("attachments"):
        lines += ["", "## Attachments", ""]
        for a in event["attachments"]:
            ref = f"`{a['fileId']}`" if a.get("fileId") else a.get("fileUrl", "")
            lines.append(f"- {a.get('title') or 'Untitled'} — {ref}")
    if description:
        lines += ["", "## Description", "", description]
    return "\n".join(lines) + "\n"
