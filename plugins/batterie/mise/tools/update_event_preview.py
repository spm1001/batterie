"""update_event's preview: old → new per field, and the same facts in words.

Split from tools/update_event.py (mise-pukiri) when the dialog text joined
the preview. The words matter twice: `message` is what the confirm= path
shows the model, and it is also the text of the dialog a capable client
renders (tools/confirm_gate.py) — so the human approves exactly what the
preview shows, never less.
"""

from dataclasses import dataclass, field
from typing import Any

from cues_util import with_identity
from tools.elicit import dialog_lines
from tools.event_clock import describe_when
from tools.events_util import description_lines, extract_meet_link

STRUCTURAL = "structural"
COSMETIC = "cosmetic"


@dataclass
class Edit:
    """The event as read plus validated changes, shared by preview, dialog and patch."""

    event: dict[str, Any]
    disclosure: dict[str, Any]
    changes: dict[str, str]  # field -> structural|cosmetic
    emails: list[str]  # only the attendees not already on the event
    recurrence_lines: list[str]
    programme_keys: dict[str, str]
    color_id: str | None
    vis: str | None
    transp: str | None
    warnings: list[str]
    structural: list[str]
    effective_updates: str
    start: dict[str, Any] | None  # the new bounds, resolved (zone attached) — None unless moving
    end: dict[str, Any] | None
    added_optional: list[str] = field(default_factory=list)  # new, invited as optional
    made_optional: list[str] = field(default_factory=list)  # already on it, demoted
    meet: bool | None = None  # effective: True adds, False removes, None leaves alone
    meet_defaulted: bool = False  # meet was None and guests joined a guestless event
    adds_organiser: bool = False  # a hold becoming a meeting: you join it, accepted
    new_text: dict[str, str | None] = field(default_factory=dict)  # title, location, description as they'd become


_UPDATE_EMAILS = {
    "all": "sent to every attendee",
    "externalOnly": "sent only to external attendees",
    "none": "none sent",
}


def _preview_message(edit: Edit, described: dict[str, Any]) -> str:
    """Everything the preview shows, in words — this IS the dialog's text.

    Short lines, most decisive first: a client dialog shows it only if the
    whole message fits (tools/elicit.py), and otherwise the confirm= path
    shows it in full. The event as it stands, every change, the attendees
    being added and who gets emailed are in it: the human must never
    approve less than the preview shows. How the event was found (an invite
    thread) stays in the cues — it is provenance, not something approved;
    the title and current time are what identify the event to a human.
    """
    event = edit.event
    lines = [(
        f"Update '{event.get('summary', 'untitled')}', now "
        f"{describe_when(event.get('start', {}), event.get('end', {}))}"
    )]
    if edit.start is not None and edit.end is not None:
        lines.append(f"Move to: {describe_when(edit.start, edit.end)}")
    if "recurrence" in described:
        rec = described["recurrence"]
        was = "; ".join(rec["from"]) if rec["from"] else "none"
        lines.append(f"Repeat: {was} → {'; '.join(rec['to'])}")
    add = ", ".join(described.get("attendees_to_add", []))
    if described.get("optional_to_add"):
        add += ("; " if add else "") + f"optional: {', '.join(described['optional_to_add'])}"
    if add:
        # A hold being promoted: its default Meet rides this line, not one of
        # its own, so the common promotion still fits the 4-line dialog.
        lines.append(f"Add: {add}" + (" + you" if edit.adds_organiser else "")
                     + (" + Meet" if edit.meet_defaulted else ""))
    if described.get("make_optional"):
        lines.append(f"Make optional: {', '.join(described['make_optional'])}")
    if "meet" in described and not (add and edit.meet_defaulted):
        lines.append(f"Meet: {described['meet']}")
    for name in ("title", "location"):  # the words themselves, not just "title" (mise-en-space-jicoki)
        if edit.new_text.get(name) is not None:
            lines.append(f"New {name}: {edit.new_text[name] or '(blank)'}")
    also = [c for c in described.get("also_cosmetic", []) if edit.new_text.get(c) is None]
    if edit.new_text.get("description") == "":
        also.append("clear the description")
    if also:
        lines.append(f"Also: {', '.join(also)}")
    count = len(event.get("attendees", []))
    lines.append(
        f"Emails: {_UPDATE_EMAILS[edit.effective_updates]} "
        f"({count} attendee(s) on it now)"
    )
    lines.extend(description_lines("New description", edit.new_text.get("description")))
    lines.extend(f"Warning: {w}" for w in edit.warnings)
    return dialog_lines(lines)


def edit_preview(
    edit: Edit, time_min: str | None, time_max: str | None, meet: bool | None,
) -> dict[str, Any]:
    """The gated preview for a structural edit: old → new, nothing changed yet."""
    described = _describe_changes(
        edit.event, edit.changes, time_min, time_max, edit.emails,
        edit.recurrence_lines, meet,
    )
    if "attendees" in edit.changes:
        for key, people in (("optional_to_add", edit.added_optional),
                            ("make_optional", edit.made_optional)):
            if people:
                described[key] = people
        if edit.adds_organiser:
            described["organiser_joins"] = True
    if edit.meet_defaulted:
        described["meet_default"] = (
            "Meet added because guests are joining an event that had none "
            "(the Calendar UI's default); pass meet=False to skip it."
        )
    return {
        "preview": True,
        "operation": "update_event",
        "title": edit.event.get("summary"),
        "event_id": edit.event.get("id"),
        "changes": described,
        "send_updates": edit.effective_updates,
        "attendee_count": len(edit.event.get("attendees", [])),
        "message": _preview_message(edit, described),
        "cues": with_identity({
            "confirm_required": (
                "This is a preview — nothing has changed and nobody has "
                "been emailed. Structural edits (time, recurrence, "
                "attendees, Meet) touch other people's diaries: show this "
                "to the user, then call again with confirm=True."
            ),
            **edit.disclosure,
        }),
    }


def _describe_changes(
    event: dict[str, Any],
    changes: dict[str, str],
    time_min: str | None,
    time_max: str | None,
    emails: list[str],
    recurrence_lines: list[str],
    meet: bool | None,
) -> dict[str, Any]:
    """Old → new, per changed field, for the preview."""
    described: dict[str, Any] = {}
    if "time" in changes:
        described["time"] = {
            "from": {"start": event.get("start"), "end": event.get("end")},
            "to": {"start": time_min, "end": time_max},
        }
    if "recurrence" in changes:
        described["recurrence"] = {
            "from": event.get("recurrence"),
            "to": recurrence_lines,
        }
    if "attendees" in changes:
        existing = {
            a.get("email", "").lower() for a in event.get("attendees", [])
        }
        described["attendees_to_add"] = [
            e for e in emails if e.lower() not in existing
        ]
    if "meet" in changes:
        described["meet"] = "add a Meet link" if meet else (
            f"remove the Meet link ({extract_meet_link(event) or 'conference'})"
        )
    for cosmetic in (
        "description", "title", "location", "attachments",
        "properties", "color", "visibility", "transparency",
        "guests_can_modify",
    ):
        if cosmetic in changes:
            described.setdefault("also_cosmetic", []).append(cosmetic)
    return described
