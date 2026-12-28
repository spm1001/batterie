"""
The calendar leg of search: result formatting, Drive cross-referencing,
and the time-window cues (mise-riduka).

Split from tools/search.py when the explicit time-window params arrived —
that module sits at the 500-line ratchet, and the calendar-specific logic
is the cohesive slice that funds the new capability (the "which unfrozen
sibling owns this logic?" move, .bon/understanding.md).
"""

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from adapters.calendar import lookup_calendar_timezone
from html_convert import html_to_text_with_links
from models import CalendarAttendee, CalendarEvent
from tools.events_util import validate_properties

# httpx's own message quotes the status: "Client error '404 Not Found' for url '…'"
_HTTPX_STATUS = re.compile(r"'(\d{3} [^']*)' for url")
# A raw response body past this is HTML noise; the cue is prose, not a dump.
_REASON_CAP = 160

# A resource calendar's address — the organiser of a room hold, not a person.
_ROOM_SUFFIX = "@resource.calendar.google.com"


def validate_calendar_id(
    calendar_id: str, folder_id: str | None, raw_query: str | None
) -> None:
    """The colleague-diary lane's boundary checks (mise-wavotu). Raises ValueError."""
    if "@" not in calendar_id and calendar_id != "primary":
        raise ValueError(
            f"calendar_id {calendar_id!r} doesn't look like a calendar — pass a "
            "colleague's email address (or 'primary' for your own diary)."
        )
    if folder_id is not None or raw_query:
        raise ValueError(
            "calendar_id cannot combine with folder_id or raw_query — those scope "
            "the search to Drive, which would silently drop the calendar lane."
        )


def calendar_acl_note(calendar_id: str) -> str:
    """Honest next-move text when a colleague's calendar detail is refused."""
    return (
        f"{calendar_id}'s event detail is not visible to your account — their "
        "sharing is likely free/busy-only, which hides titles while "
        "do(operation='freebusy') still answers busy/free for them. This is "
        "their sharing setting, not an error."
    )


_DESCRIPTION_CAP = 500  # agenda-check length; the full text is one get_event away
_HTML_TAG = re.compile(r'<[a-zA-Z/][^>]*>')


def calendar_property_filter(
    properties: dict[str, str] | None, calendar_id: str | None,
    folder_id: str | None, raw_query: str | None,
) -> list[str]:
    """search's properties= → privateExtendedProperty 'k=v' terms (all must match).

    A private key lives on ONE calendar's copy of an event — yours, where
    create_event's properties= wrote it — so the filter reads primary; any
    other calendar would match nothing, which is refused rather than
    answered with a misleading zero (mise-en-space-naseto). [] = no filter.
    """
    if properties is None:
        return []
    if calendar_id not in (None, "primary"):
        raise ValueError("properties= filters YOUR primary calendar's private keys — drop calendar_id.")
    if folder_id or raw_query:
        raise ValueError("properties= is a calendar filter — drop folder_id/raw_query.")
    cleaned = validate_properties(properties)
    if not cleaned:
        raise ValueError("properties= needs at least one key:value pair.")
    return [f"{k}={v}" for k, v in cleaned.items()]


_GUESTS_SHOWN = 10  # for token efficiency; the row says when there are more
# Shared by strangers, so "same domain" says nothing about who is a colleague.
_PUBLIC_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "icloud.com", "yahoo.com"}


def _is_you(guest: CalendarAttendee, my_email: str | None) -> bool:
    """Google's own mark means the calendar it was read from, which may not be you."""
    return guest.is_self or bool(my_email) and guest.email.lower() == str(my_email).lower()


def _aware(stamp: str | None) -> datetime | None:
    """A timed bound as an instant; None for an all-day date or nothing."""
    try:
        moment = datetime.fromisoformat(stamp or "")
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def show_in_zone(event: CalendarEvent, zone: tzinfo | None) -> None:
    """Put an event's times on the user's clock. Google sends them on the calendar's
    own: a 10:00 London meeting on a UTC calendar arrives as 09:00Z."""
    if zone is None:
        return
    for name in ("start_time", "end_time", "original_start"):
        if moment := _aware(getattr(event, name)):
            setattr(event, name, moment.astimezone(zone).isoformat())


def _time_facts(event: CalendarEvent) -> dict[str, Any]:
    facts: dict[str, Any] = {}
    start = _aware(event.start_time)
    if start is None:
        try:  # Google's all-day end is the day after the last one
            last = date.fromisoformat(event.end_time) - timedelta(days=1)
        except ValueError:
            return facts
        facts = {"all_day": True, "last_day": max(last.isoformat(), event.start_time)}
    elif event.time_zone:
        try:
            if start.utcoffset() != start.astimezone(ZoneInfo(event.time_zone)).utcoffset():
                facts["made_in_zone"] = event.time_zone
        except (ZoneInfoNotFoundError, ValueError):
            pass
    if event.original_start and event.original_start != event.start_time and (
            start is None or _aware(event.original_start) != start):
        facts["moved_from"] = event.original_start  # this week only; the series stays put
    return facts


def format_calendar_result(
    event: CalendarEvent, with_properties: bool = False, my_email: str | None = None,
) -> dict[str, Any]:
    """Convert CalendarEvent to JSON-serializable dict for search results."""
    human_attendees = [a for a in event.attendees if not a.is_resource]
    result: dict[str, Any] = {
        "event_id": event.event_id,
        "summary": event.summary,
        "start_time": event.start_time,
        "end_time": event.end_time,
        "html_link": event.html_link,
        "organizer": event.organizer_email,
        "attendee_count": len(human_attendees),
        "attendees": [
            {"email": a.email, "name": a.display_name, "status": a.response_status,
             **({"optional": True} if a.optional else {}), **({"you": True} if _is_you(a, my_email) else {})}
            # Yours comes first when the list is cut, so your own answer always shows.
            for a in (human_attendees if len(human_attendees) <= _GUESTS_SHOWN
                      else sorted(human_attendees, key=lambda a: not _is_you(a, my_email))[:_GUESTS_SHOWN])
        ],
    }
    if len(human_attendees) > _GUESTS_SHOWN:
        result["attendees_shown"] = f"{_GUESTS_SHOWN} of {len(human_attendees)}; fetch html_link for all"
    # Enough to judge the event by without opening it (workspace-suite promise 4).
    for key, value in (("calendar", event.calendar), ("created", event.created), ("updated", event.updated),
                       ("series_id", event.series_id)):
        if value:
            result[key] = value
    result.update(_time_facts(event))
    if event.creator_email and event.creator_email != event.organizer_email:
        result["put_in_by"] = event.creator_email
    if event.visibility in ("private", "confidential"):
        result["visibility"] = "private"
    home = (my_email or "").rpartition("@")[2].lower()
    if home and home not in _PUBLIC_MAIL:
        outside = [a for a in human_attendees if a.email and not a.is_self
                   and a.email.rpartition("@")[2].lower() not in (home, "group.calendar.google.com")]
        if outside:
            result["guests_from_outside"] = len(outside)
    # Detail lane (mise-wavotu): emit only when informative, judge nothing —
    # soft-vs-hard is the READER's call; these are the facts that inform it.
    if event.transparency == "transparent":
        result["transparency"] = "transparent"  # shows free to freebusy
    if event.event_type and event.event_type != "default":
        result["event_type"] = event.event_type
    if event.organizer_email and event.organizer_email.endswith(_ROOM_SUFFIX):
        result["room_hold"] = True  # organiser is a resource calendar — a room, not a person
    if event.attachments:
        result["attachments"] = [
            {"file_id": a.file_id, "title": a.title}
            for a in event.attachments
        ]
        result["attachment_count"] = len(event.attachments)
    if event.location:  # as typed; a booked room's own answer is under resources
        result["location"] = event.location
    if event.meet_link:
        result["meet_link"] = event.meet_link
    # Private keys (create_event's properties=, plus mise's mint stamps) — so a
    # keyed sweep sees every tag on what it found (mise-en-space-naseto). Only
    # on a properties= read, which is primary-only: a colleague's calendar
    # read through calendar_id could otherwise surface THEIR private keys.
    if with_properties and event.extended_properties:
        result["properties"] = dict(event.extended_properties)
    # Agenda-check reads had no route to the description without mutating the
    # event (mise-bonezo): an absent key read as an empty agenda.
    if event.description:
        # Half of real descriptions are HTML (Teams/Zoom boilerplate); capping the
        # markup left 500 chars of <div> instead of the agenda (essayeur, 2026-09-23).
        text = html_to_text_with_links(event.description) if _HTML_TAG.search(event.description) else event.description
        result["description"] = text[:_DESCRIPTION_CAP]
        if len(text) > _DESCRIPTION_CAP:
            result["description_truncated"] = len(text)
    # Rooms were filtered out with nothing in their place, so a room that had
    # accepted read as a room that was missing (mise-bonezo, second shape).
    rooms = [a for a in event.attendees if a.is_resource]
    if rooms:
        result["resources"] = [
            {"email": a.email, "name": a.display_name, "status": a.response_status}
            for a in rooms
        ]
    # A 1:1 whose only guest declined looked live (mise-dodapa).
    guests = [a for a in human_attendees if not a.is_self]
    if guests and all(a.response_status == "declined" for a in guests):
        result["all_guests_declined"] = True
    if guests or event.guests_can_modify:  # can they move it themselves? (mise-en-space-lolilo)
        result["guests_can_modify"] = event.guests_can_modify
    return result


def _build_meeting_context_index(
    calendar_events: list[CalendarEvent],
) -> dict[str, list[dict[str, Any]]]:
    """Build file_id → meeting context lookup from calendar events.

    Returns a dict mapping Drive file IDs to lists of meeting context dicts.
    A file may appear in multiple meetings.
    """
    index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in calendar_events:
        if not event.attachments:
            continue
        human_attendees = [a for a in event.attendees if not a.is_resource]
        context = {
            "summary": event.summary,
            "start_time": event.start_time,
            "attendee_count": len(human_attendees),
            "html_link": event.html_link,
        }
        if event.meet_link:
            context["meet_link"] = event.meet_link
        for att in event.attachments:
            index[att.file_id].append(context)
    return dict(index)


def _enrich_drive_results_with_meetings(
    drive_results: list[dict[str, Any]],
    meeting_index: dict[str, list[dict[str, Any]]],
) -> None:
    """Annotate Drive results with meeting context (mutates in place)."""
    for dr in drive_results:
        file_id = dr.get("id")
        if file_id and file_id in meeting_index:
            dr["meeting_context"] = meeting_index[file_id]


def _google_reason(message: str) -> str:
    """The part of an HTTP error message that teaches. retry._format_http_error
    appends Google's structured reason after " | API: " or a raw body after
    " | Body: "; a bare httpx string carries the status in quotes plus an MDN
    footer. The URL teaches nothing in a cue, so it never survives this."""
    for sep in (" | API: ", " | Body: "):
        if sep in message:
            reason = message.split(sep, 1)[1].strip()
            break
    else:
        match = _HTTPX_STATUS.search(message)
        reason = match.group(1) if match else message.splitlines()[0].strip()
    return reason if len(reason) <= _REASON_CAP else reason[:_REASON_CAP] + "…"


def _calendar_label(cal: dict[str, Any]) -> str:
    """A calendar's own summary first; the id in brackets where it differs,
    so a reader can pass it straight back as calendar_id."""
    summary, cal_id = cal.get("summary") or cal["id"], cal["id"]
    label = "primary" if cal.get("primary") else cal_id
    return summary if summary == label else f"{summary} ({label})"


def calendars_read_cue(
    calendars: list[dict[str, Any]], failed: list[dict[str, Any]] | None = None
) -> str:
    """Name every calendar the fan-out read (mise-cegeva) — a null on the
    calendar lane is a statement about THESE calendars, not about every diary
    the account can name. When some of the list could not be read, the count
    is "N of M" and the misses are named here, in the headline (mise-gudeci):
    six 'from your calendar list' once read as complete when the list held
    eight, and an event on the two that 404'd was absent with no other sign."""
    names = [_calendar_label(c) for c in calendars]
    n, total = len(calendars), len(calendars) + len(failed or [])
    if failed:
        misses = "; ".join(
            f"{_calendar_label(f)}: {f['kind'].replace('_', ' ')} ({_google_reason(f['error'])})"
            for f in failed
        )
        coverage = (
            f"{n} of {total} calendars in your calendar list. {len(failed)} could not be "
            f"read — {misses} — so an event on those is absent here with no other sign."
        )
    else:
        coverage = f"{n} calendar{'s' if n != 1 else ''} from your calendar list."
    return (
        f"calendars read: {', '.join(names) or 'none'} — {coverage} An event absent "
        "here is absent from these; a colleague's diary is a calendar_id= away."
    )


def calendar_list_refused_cue(reason: str) -> str:
    """The re-consent cue (mise-cegeva): fires until the token carries
    calendar.readonly. Says what WAS read, what was not, and the one move
    that fixes it — the freebusy 403 teaching pattern, on a degraded path
    rather than an error."""
    reason = _google_reason(reason)
    return (
        "only 'primary' was read — listing your calendars needs the "
        "calendar.readonly scope, added 2026-09-14, and this token predates it "
        f"(Google said: {reason}). Calendars shared into this account were NOT "
        "searched, so a null here says nothing about them. Run "
        "do(operation='setup_oauth', force=True) to re-consent once, then retry."
    )


_UTC_FALLBACK = (
    " — bare dates and naive times in time_min/time_max were read as UTC "
    "days, which can be an hour or more off your own; pass explicit offsets "
    "('2026-08-03T00:00:00+01:00') to pin the window."
)


def window_timezone() -> tuple[tzinfo, str | None]:
    """The zone an explicit window's bare dates and naive times are read in.

    The user's own diary zone, resolved the way freebusy and create_event
    resolve it, so "3 Aug" means the same day on every calendar surface
    (mise-cujihu). On an anticipated failure: UTC, today's behaviour, plus the
    reason as a cue — a token or network fault never fails the search it serves.
    """
    # The lookup names what it anticipates (credentials, HTTP, network) and
    # returns the reason; anything else is a bug and raises out of the search,
    # loudly, rather than reading as "no zone in your diary" (mise-nodavu).
    name, reason = lookup_calendar_timezone()
    if not name:
        return timezone.utc, f"could not resolve your calendar timezone ({reason})" + _UTC_FALLBACK
    try:
        return ZoneInfo(name), None
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc, f"your diary's timezone {name!r} is unknown to this server" + _UTC_FALLBACK


def own_clock() -> tzinfo | None:
    """The user's zone for showing times, or None to leave them as Google sent them."""
    name, _ = lookup_calendar_timezone()
    try:
        return ZoneInfo(name) if name else None
    except (ZoneInfoNotFoundError, ValueError):
        return None


def calendar_window_cue(
    window_min: datetime | None, window_max: datetime | None
) -> str:
    """Disclose the resolved explicit window — date-only bounds are widened
    to whole days in the user's diary zone (UTC if it could not be resolved;
    see window_timezone), so the caller sees what was actually asked of the
    API rather than what they typed."""
    lo = window_min.isoformat() if window_min else "7 days back (default)"
    hi = window_max.isoformat() if window_max else "7 days forward (default)"
    return f"calendar window: {lo} → {hi}"


def calendar_truncated_cue(count: int, explicit_window: bool) -> str:
    """Truncation cue text — the overflow selection differs by window kind
    (adapters/calendar.py::list_events), so the remedy differs too."""
    if explicit_window:
        return (
            f"Results capped at {count} — more events matched in the window; "
            "the chronological head was kept. Raise max_results, or advance "
            "time_min past the last returned event to continue."
        )
    return (
        f"Results capped at {count} — more events matched "
        "in the ±7-day window; the events nearest to now were kept. "
        "Add a query or raise max_results to see more."
    )
