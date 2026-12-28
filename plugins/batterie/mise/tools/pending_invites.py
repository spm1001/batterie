"""Invites the user hasn't answered: Google's free/busy leaves them out (mise-en-space-sicena)."""

from datetime import datetime, time, tzinfo
from typing import Any

from adapters.calendar import list_events
from models import CalendarEvent, MiseError

NOTE = (
    "You haven't answered {n} invite(s) in this window. Google counts that time as free, so they are in "
    "your_unanswered_invites, and any slot they land on names them. Other people's unanswered invites can't be seen."
)


def _bounds(event: CalendarEvent, tz: tzinfo) -> tuple[datetime, datetime] | None:
    try:
        start, end = (datetime.fromisoformat(t) for t in (event.start_time, event.end_time))
    except ValueError:
        return None
    # An all-day event carries bare dates, whose end is already the day after.
    return tuple(t if t.tzinfo else datetime.combine(t.date(), time(0), tzinfo=tz) for t in (start, end))  # type: ignore[return-value]


def unanswered_invites(
    window_min: datetime, window_max: datetime, tz: tzinfo,
) -> tuple[list[dict[str, Any]], list[tuple[datetime, datetime, str]], str | None]:
    """(rows to show, spans for slot checks, a warning or None) for the user's own calendar."""
    try:
        found = list_events(time_min=window_min, time_max=window_max, max_results=500)
    except MiseError as e:
        return [], [], f"Couldn't check for invites you haven't answered ({e.message}); Google counts them as free time."
    rows, spans = [], []
    for event in found.events:
        if not any(a.is_self and a.response_status == "needsAction" for a in event.attendees):
            continue
        rows.append({"summary": event.summary, "start": event.start_time, "end": event.end_time,
                     "organizer": event.organizer_email, "event_id": event.event_id})
        if bounds := _bounds(event, tz):
            spans.append((*bounds, event.summary))
    warning = NOTE.format(n=len(rows)) if rows else None
    if found.truncated:
        warning = (warning or "") + " This window holds too many events to check them all for unanswered invites."
    return rows, spans, warning.strip() if warning else None


def landing_on(start: datetime, end: datetime, spans: list[tuple[datetime, datetime, str]]) -> list[str]:
    return [title for s, e, title in spans if s < end and e > start]
