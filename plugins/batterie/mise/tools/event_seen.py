"""Don't replace an event description someone rewrote since mise read it.

Google lets a stale edit land without a word (workspace-suite QUIRKS 20), and
events keep no history, so their words would be gone. Only the description is
compared: an RSVP or a new room changes the event too, and is no reason to refuse.

The record lives in this process, like the one for Docs: an event mise hasn't
read since it started is written unchecked, with the old words in cues.previous.
"""

from typing import Any

from tools.events_util import error

_SEEN: dict[str, str] = {}
_SHOWN = 3000


def remember_description(event_id: str | None, description: str | None) -> None:
    if event_id:
        _SEEN[event_id] = description or ""


def rewritten_since(event: dict[str, Any], new: str | None, supersede: bool) -> dict[str, Any] | None:
    """The refusal, or None when the new description may land."""
    now = event.get("description") or ""
    seen = _SEEN.get(event.get("id", ""))
    if new is None or supersede or seen is None or now in (seen, new):
        return None
    shown = now[:_SHOWN] + (f"\n[… {len(now) - _SHOWN} more characters]" if len(now) > _SHOWN else "")
    return error("invalid_input", (
        f"Nothing was changed: someone rewrote the description of '{event.get('summary', 'untitled')}' since mise "
        "last read it, and events keep no old versions. Work your change into their text and call again with "
        f"supersede=True. It now reads:\n{shown or '(empty: they cleared it)'}"
    ))
