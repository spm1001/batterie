"""People's working hours beside freebusy's answer (mise-en-space-tofage).

Facts, never a filter: whether a slot outside someone's hours is worth
offering is the caller's call. Google shares the hours even with someone who
only has free/busy access (seen live 27 Dec 2026).
"""

from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from adapters.calendar_list import get_calendar
from models import ErrorKind, MiseError

NOT_SET = "not set in their Calendar"
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

Hours = tuple[dict[str, list[tuple[int, int]]], ZoneInfo]


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def read_working_hours(email: str, fallback: ZoneInfo) -> tuple[Any, Hours | None]:
    """(what to show for this person, the hours for slot checks or None)."""
    try:
        calendar = get_calendar(email)
    except MiseError as e:
        if e.kind in (ErrorKind.NOT_FOUND, ErrorKind.PERMISSION_DENIED):
            return "not visible to your account", None
        return f"unavailable — the lookup failed ({e.message})", None
    setting = calendar.get("workingHours") or {}
    if not setting.get("workingHoursEnabled") or not setting.get("availableTimes"):
        return NOT_SET, None
    days: dict[str, list[tuple[int, int]]] = {}
    for period in setting["availableTimes"]:
        days.setdefault(period["dayOfWeek"], []).append((period["periodStart"], period["periodEnd"]))
    try:
        zone = ZoneInfo(calendar["timeZone"])
    except (KeyError, ZoneInfoNotFoundError, ValueError):
        zone = fallback
    shown: dict[str, str] = {
        day: ", ".join(f"{_clock(a)}–{_clock(b)}" for a, b in sorted(days[day])) if day in days else "not working"
        for day in _DAYS
    }
    shown["timezone"] = zone.key
    return shown, (days, zone)


def outside_hours(start: datetime, end: datetime, minutes: int, hours: dict[str, Hours]) -> list[str]:
    """Who has no stretch of `minutes` inside their working hours in this slot."""
    return [email for email, h in hours.items() if not _has_room(start, end, minutes, h)]


def _has_room(start: datetime, end: datetime, minutes: int, hours: Hours) -> bool:
    periods, zone = hours
    day, last = start.astimezone(zone).date(), end.astimezone(zone).date()
    while day <= last:
        midnight = datetime.combine(day, time(0), tzinfo=zone)
        for a, b in periods.get(_DAYS[day.weekday()], []):
            # Wall-clock arithmetic within one zone, so a clock change keeps 09:00 at 09:00.
            opens, closes = midnight + timedelta(minutes=a), midnight + timedelta(minutes=b)
            if min(end, closes) - max(start, opens) >= timedelta(minutes=minutes):
                return True
        day += timedelta(days=1)
    return False
