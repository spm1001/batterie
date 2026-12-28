"""Weeks of a series that someone changed or cancelled one at a time.

Moving a series, or changing how it repeats, makes Google drop those changes:
the cancelled week comes back and the edited one returns to normal, under an
HTTP 200 (measured on invented events, 27 Dec 2026). A new title or guest
leaves them alone.
"""

from typing import Any

from adapters.calendar_list import list_series_exceptions
from models import MiseError
from tools.event_clock import describe_when

_NAMED = 6


def _week(event: dict[str, Any]) -> str:
    start = event.get("originalStartTime") or event.get("start") or {}
    when = describe_when(start, start).split("–")[0] if start else "an unknown date"
    return " ".join(when.split()[:4])  # 'Mon 18 Oct 2027'


def undone_weeks_warnings(event: dict[str, Any], changes: dict[str, str]) -> list[str]:
    """What moving or re-timing this whole series would undo, in words. [] when nothing."""
    if not event.get("recurrence") or not ({"time", "recurrence"} & set(changes)):
        return []
    try:
        weeks = list_series_exceptions(event)
    except MiseError as e:
        return [f"Couldn't check whether single weeks of this series were changed or cancelled ({e.message}). This edit undoes any that were."]
    back = [_week(w) for w in weeks if w.get("status") == "cancelled"]
    reset = [f"{_week(w)} ('{w.get('summary', 'untitled')}')" for w in weeks if w.get("status") != "cancelled"]
    said = []
    for found, words in ((back, "cancelled week(s) come back"), (reset, "week(s) edited on their own go back to normal")):
        if found:
            more = f" and {len(found) - _NAMED} more" if len(found) > _NAMED else ""
            said.append(f"{len(found)} {words}: {', '.join(found[:_NAMED])}{more}")
    if not said:
        return []
    return [f"Changing the whole series undoes changes to single weeks. {'; '.join(said)}. Redo them afterwards."]
