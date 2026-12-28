"""
Shared machinery for the calendar-write ops (create_event, update_event).

Timezone policy (mise-rijeco): recurring events REQUIRE an IANA zone to
survive DST — a fixed offset turns a 10:00 BST series into 09:00 after the
clock change — and a naive datetime means wall-clock time in the user's
world, not UTC. Both resolve from the user's own diary
(lookup_calendar_timezone); when nothing resolves, the fallback to UTC is
LOUD (warning cue), never silent.
"""

import re
import uuid
from datetime import datetime
from typing import Any

from adapters.calendar import lookup_calendar_timezone
from adapters.drive import get_file_metadata
from models import MiseError
from tools.event_clock import parse_event_time, refuse_unclear_wall_times, zoned_datetime

# Same advice string family as respond.py, for the older failure (pre-2026-08-09
# tokens lack calendar.events entirely).
REAUTH_ADVICE = (
    " If this account authenticated before 2026-08-09 its token predates the "
    "calendar.events scope — run do(operation='setup_oauth', force=True) to "
    "re-authenticate, then retry."
)

_RECURRENCE_PREFIXES = ("RRULE:", "RDATE", "EXDATE")

_WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
_WEEKDAY_NAMES = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
]


def error(kind: str, message: str) -> dict[str, Any]:
    return {"error": True, "kind": kind, "message": message}


def _is_naive(raw: str) -> bool:
    return datetime.fromisoformat(raw.strip()).tzinfo is None


def build_event_times(
    time_min: str,
    time_max: str,
    recurring: bool,
    warnings: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both event bounds, validated as a pair.

    Raises ValueError on: unparseable bound, mixed date/dateTime kinds
    (Google 400s), end not after start, or a recurring event with no
    resolvable zone on a naive time (attached as loud-fallback UTC).
    """
    tz, tz_reason = lookup_calendar_timezone()
    start = parse_event_time(time_min, "time_min", tz, warnings, tz_reason)
    end = parse_event_time(time_max, "time_max", tz, warnings, tz_reason)
    if ("date" in start) != ("date" in end):
        raise ValueError(
            "time_min and time_max must be the same kind — both bare dates "
            "(all-day event) or both datetimes."
        )
    if "dateTime" in start and _is_naive(time_min) != _is_naive(time_max):
        # One bound naive (wall-clock in your zone), the other with an offset:
        # every rendering of the pair then pairs one clock with the other's
        # zone, and the ordering check compares a guess (mise-pukiri). Decided
        # on the raw input: with the zone unresolved a naive bound comes back
        # as +00:00 with no timeZone key, indistinguishable by keys from an
        # offset one (mise-mafori).
        raise ValueError(
            "time_min and time_max must both carry an offset or both omit one — "
            "got one of each. Give both as wall-clock times (e.g. "
            "'2026-09-08T14:00') or both with offsets."
        )
    if "dateTime" in start and _is_naive(time_min):
        refuse_unclear_wall_times(
            [("time_min", time_min.strip()), ("time_max", time_max.strip())], tz, warnings,
        )
    if zoned_datetime(end) <= zoned_datetime(start):
        raise ValueError(
            f"time_max ({time_max}) must be after time_min ({time_min})."
        )
    if recurring and "dateTime" in start:
        # Google requires start/end timeZone on recurring events; an IANA
        # zone is also what makes the series survive DST.
        zone = tz or "UTC"
        start.setdefault("timeZone", zone)
        end.setdefault("timeZone", zone)
        if not tz:
            warnings.append(
                "Recurring event minted in UTC — no timezone found on your "
                f"calendar ({tz_reason or 'reason unknown'}). Across a DST "
                "change the wall-clock time will shift."
            )
    return start, end


def normalise_recurrence(recurrence: str | list[str]) -> list[str]:
    """Recurrence input → Google's recurrence[] lines, validated by prefix.

    Raises ValueError naming the accepted forms on anything else.
    """
    lines = [recurrence] if isinstance(recurrence, str) else list(recurrence)
    cleaned = []
    for line in lines:
        text = line.strip()
        if not text.upper().startswith(_RECURRENCE_PREFIXES):
            raise ValueError(
                f"recurrence lines must be RRULE/RDATE/EXDATE, got {text!r}. "
                "Example: 'RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=TU' (fortnightly "
                "Tuesdays)."
            )
        cleaned.append(text)
    return cleaned


def byday_mismatch_warning(
    start: dict[str, Any], recurrence: list[str],
) -> str | None:
    """Warn when a weekly BYDAY doesn't include the start's own weekday.

    Probed live 2026-08-19: DTSTART always survives as an instance, so a
    Thursday start with BYDAY=WE yields a stray Thursday meeting plus the
    Wednesday series. Only pure weekday codes are checked — monthly forms
    like BYDAY=2TU are skipped.
    """
    raw = start.get("dateTime") or start.get("date")
    try:
        start_day = datetime.fromisoformat(raw).weekday()
    except ValueError:
        return None
    for line in recurrence:
        upper = line.upper()
        if not upper.startswith("RRULE:") or "FREQ=WEEKLY" not in upper:
            continue
        match = re.search(r"BYDAY=([A-Z,]+)", upper)
        if not match:
            continue
        days = match.group(1).split(",")
        if any(d not in _WEEKDAY_CODES for d in days):
            return None  # numeric-prefixed or malformed — not ours to judge
        if _WEEKDAY_CODES[start_day] not in days:
            return (
                f"The start falls on a {_WEEKDAY_NAMES[start_day]} but "
                f"BYDAY={match.group(1)} — Google keeps the start as an EXTRA "
                "instance outside the pattern. Align time_min with BYDAY "
                "unless that stray first meeting is deliberate."
            )
    return None


def build_attachments(
    file_ids: list[str],
) -> list[dict[str, Any]]:
    """Drive file ids → Calendar attachments[] entries.

    One metadata call per file: it validates the id BEFORE the event books
    (a bad id fails here with a clear NOT_FOUND naming it) and supplies the
    title/mimeType Google would otherwise have to enrich.
    """
    attachments = []
    for fid in file_ids:
        meta = get_file_metadata(fid)
        attachments.append({
            "fileUrl": f"https://drive.google.com/open?id={fid}",
            "title": meta.get("name", fid),
            "mimeType": meta.get("mimeType", ""),
        })
    return attachments


_DESCRIPTION_SHOWN = 1000


def description_lines(label: str, text: str | None) -> list[str]:
    """An event description as preview lines, one per line of text, so the human
    reads what guests are sent. A cut is stated, never silent."""
    if not text:
        return []
    shown = [line for line in text[:_DESCRIPTION_SHOWN].splitlines() if line.strip()]
    left = len(text) - _DESCRIPTION_SHOWN
    return [f"{label}:", *shown] + ([f"[… {left} more characters not shown]"] if left > 0 else [])


def meet_request() -> dict[str, Any]:
    """A fresh conferenceData.createRequest — Google's Feb 2026 guidance is a
    new Meet code per event, never reused."""
    return {"createRequest": {"requestId": uuid.uuid4().hex}}


def extract_meet_link(event: dict[str, Any]) -> str | None:
    """Meet link from a raw event — same selection as the read adapter."""
    for entry_point in event.get("conferenceData", {}).get("entryPoints", []):
        if entry_point.get("entryPointType") == "video":
            uri: str | None = entry_point.get("uri")
            return uri
    link: str | None = event.get("hangoutLink")
    return link


def normalise_attendees(attendees: list[str] | str) -> list[str]:
    """Attendee input → clean email list. Raises ValueError on a non-email."""
    if isinstance(attendees, str):
        attendees = [a.strip() for a in attendees.split(",")]
    emails = [a.strip() for a in attendees if a and a.strip()]
    for email in emails:
        if "@" not in email:
            raise ValueError(
                f"attendee {email!r} doesn't look like an email address."
            )
    return emails


def split_attendees(
    attendees: list[str] | str | None, optional_attendees: list[str] | str | None,
) -> tuple[list[str], list[str]]:
    """(required, optional) email lists. Raises ValueError on a non-email or a
    person named in both — guessing which list they meant would be a guess."""
    required = normalise_attendees(attendees) if attendees else []
    optional = normalise_attendees(optional_attendees) if optional_attendees else []
    both = {e.lower() for e in required} & {e.lower() for e in optional}
    if both:
        raise ValueError(
            f"{', '.join(sorted(both))} named in both attendees and "
            "optional_attendees — name each person once."
        )
    return required, optional


def optional_readback(created: dict[str, Any], expected: list[str]) -> tuple[list[str], str | None]:
    """Who Google's response marks optional, and a warning naming anyone asked
    for as optional who came back without the flag — read back, never echoed."""
    landed = [a.get("email", "") for a in created.get("attendees", []) if a.get("optional")]
    missing = sorted({e.lower() for e in expected} - {e.lower() for e in landed})
    warning = (
        f"Asked for as optional but NOT optional on read-back: {', '.join(missing)} — "
        "check the event in the Calendar UI." if missing else None
    )
    return landed, warning


def other_guests(event: dict[str, Any]) -> list[dict[str, Any]]:
    """The people on an event besides you and its organiser: rooms (resource
    attendees) are not guests. The ONE rule for "has guests" — delete_event's
    refusal, the hold-becoming-a-meeting test and the organiser-add all ask
    this question, and three private versions of it disagreed on rooms."""
    organiser = event.get("organizer", {}).get("email", "").lower()
    return [
        a for a in event.get("attendees", [])
        if not a.get("self") and not a.get("resource")
        and a.get("email", "").lower() != organiser
    ]


def is_hold_becoming_meeting(event: dict[str, Any], gaining_guests: bool) -> bool:
    """Guests are joining an event YOU organise that had none and no link yet.

    The Calendar UI adds a Meet link to every event with guests; the API adds
    none, and four in-person 1:1s booked through mise on 26 Aug 2026 went out
    Meet-less because the caller left meet out. So on update, meet unset means
    Meet in exactly this case (a hold being promoted) — never on a meeting
    that already has guests, and never on someone else's event, where a guest
    adding people must stay an attendee-add and nothing more.
    """
    return (gaining_guests and bool(event.get("organizer", {}).get("self"))
            and not other_guests(event) and not event.get("conferenceData"))


# The classic event palette (colors.get 'event' map) — fixed and global, so
# enumerable here without the calendars-resource scope mise doesn't hold.
# Labels (eventLabelId) are deliberately NOT surfaced: the palette lives on
# calendars.get (403 on our scopes) and the write accepts an unknown id and
# enriches it to a UUID — probed 2026-08-19, mise-kawegu.
EVENT_COLORS = {
    "1": "lavender", "2": "sage", "3": "grape", "4": "flamingo",
    "5": "banana", "6": "tangerine", "7": "peacock", "8": "graphite",
    "9": "blueberry", "10": "basil", "11": "tomato",
}
_COLOR_BY_NAME = {name: cid for cid, name in EVENT_COLORS.items()}


def validate_color(color: Any) -> str:
    """Colour input (id or name, either case) → colorId string.

    Raises teaching ValueError naming the whole palette — eleven entries is
    small enough to hand the caller the answer inside the refusal.
    """
    text = str(color).strip().lower()
    if text in EVENT_COLORS:
        return text
    if text in _COLOR_BY_NAME:
        return _COLOR_BY_NAME[text]
    palette = ", ".join(f"{cid}={name}" for cid, name in EVENT_COLORS.items())
    raise ValueError(f"color must be one of the event palette: {palette}.")


_VISIBILITIES = ("default", "public", "private", "confidential")

# The API words are opaque/transparent; the Calendar UI says Busy/Free —
# accept both vocabularies, store the API's (mise-kawegu sweep, 2026-08-20).
_TRANSPARENCIES = {
    "opaque": "opaque", "busy": "opaque",
    "transparent": "transparent", "free": "transparent",
}


def validate_visibility(visibility: Any) -> str:
    """Visibility input → API value. Raises teaching ValueError."""
    text = str(visibility).strip().lower()
    if text not in _VISIBILITIES:
        raise ValueError(
            f"visibility must be default, public or private (confidential is "
            f"a legacy synonym of private) — got {visibility!r}."
        )
    return text


def validate_transparency(transparency: Any) -> str:
    """Transparency input (API or UI vocabulary) → API value."""
    text = str(transparency).strip().lower()
    if text not in _TRANSPARENCIES:
        raise ValueError(
            f"transparency must be opaque/busy (blocks the slot) or "
            f"transparent/free (shows in the diary without eating "
            f"availability) — got {transparency!r}."
        )
    return _TRANSPARENCIES[text]


def readback_field(event: dict[str, Any], field: str, requested: str, default: str) -> str:
    """Honest read-back for fields the API OMITS at their default value.

    Probed 2026-08-20: patching visibility back to 'default' (or transparency
    to 'opaque') returns the field ABSENT — absence there means the default
    LANDED, not that the write was dropped. Only a missing non-default value
    is a real alarm.
    """
    landed = event.get(field)
    if landed:
        return str(landed)
    if requested == default:
        return f"{default} (the default — the API omits it on read-back)"
    return "requested but ABSENT on read-back"


def validate_properties(properties: Any) -> dict[str, str]:
    """Caller programme keys → a clean extendedProperties.private dict.

    Values are coerced to str (a programme year arriving as an int is not an
    error); keys must be non-empty strings WITHOUT '=' — the equals sign is
    the privateExtendedProperty filter's own key/value separator, so a key
    containing one can never be queried back. Raises teaching ValueError.
    """
    if not isinstance(properties, dict):
        raise ValueError(
            "properties must be an object of key:value pairs, e.g. "
            "{'mise:programme': '1to1-2026'}."
        )
    cleaned: dict[str, str] = {}
    for key, value in properties.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"properties keys must be non-empty strings, got {key!r}.")
        if "=" in key:
            raise ValueError(
                f"properties key {key!r} contains '=' — that is the "
                "privateExtendedProperty filter's separator, so the key could "
                "never be queried. Use ':' or '.' instead."
            )
        cleaned[key.strip()] = str(value)
    return cleaned


def validate_send_updates(send_updates: str | None) -> str | None:
    """Pass through a valid sendUpdates value; raise teaching ValueError else."""
    if send_updates is None:
        return None
    if send_updates not in ("all", "externalOnly", "none"):
        raise ValueError(
            f"send_updates must be all, externalOnly or none — got "
            f"{send_updates!r}."
        )
    return send_updates


def clash_summaries(start_dt: datetime, end_dt: datetime) -> list[str]:
    """The user's own events overlapping [start, end) — the preview's clash
    check. Events the user has DECLINED are excluded (declined slots are
    free in intent). Best-effort on Google's failures: a read that fails
    returns a marker string rather than blocking the preview. NOT on a missing
    or unusable credential, which is re-raised: the booking cannot happen, so
    the preview must not be dressed as a dialog over it (mise-pukiri x
    mise-nodavu seam). list_events converts every failure to MiseError
    (with_retry), so that is the one type caught."""
    from adapters.calendar import list_events

    try:
        result = list_events(time_min=start_dt, time_max=end_dt, max_results=10)
    except MiseError as e:
        if e.details.get("credentials_unavailable"):
            raise
        return ["(clash check unavailable — calendar read failed)"]
    clashes = []
    for event in result.events:
        declined = any(
            a.is_self and a.response_status == "declined"
            for a in event.attendees
        )
        if declined:
            continue
        clashes.append(f"{event.summary} ({event.start_time} – {event.end_time})")
    return clashes
