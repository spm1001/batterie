"""
create_event operation — book a calendar event via do() (mise-rijeco).

Invite-first ergonomics (Sameer's steer, 2026-08-19): the invite IS the
proposal — email ping-pong is the enemy — so the gate makes send-immediately
the smooth path: one preview naming who gets invited plus a clash check
against the user's own diary, then confirm=True books and sends in a single
call. Gate grain is blast radius: attendees present → gated (other people's
diaries and inboxes); no attendees → executes directly, the same judgement
that lets Doc creation run ungated.

Where the connected client declared MCP elicitation, the preview's
`message` rides a dialog the client renders (do()'s one confirm resolver,
tools/confirm_gate.py, asks with `create_event_confirm_message`), and the
event books only on an accepted yes (mise-pukiri, after share's pilot in
mise-jonoha). A pre-supplied confirm=True still books without a dialog —
Sameer's policy A, 2026-09-06.

Deliberately NOT in remote mode's allowed ops — booking meetings is
organiser-visible mutation.
"""

import logging
from dataclasses import dataclass
from typing import Any

from mcp.server.elicitation import ElicitationResult

from adapters.calendar_insert import INSERT_RECOVERED_KEY, insert_event
from cues_util import current_user_email, with_identity
from models import DoResult, ErrorKind, MiseError
from tools.elicit import ConfirmAnswer, GateQuestion, dialog_lines, settle_gate
from tools.event_clock import describe_when, zoned_datetime
from tools.event_seen import remember_description
from tools.events_util import (
    EVENT_COLORS,
    description_lines,
    REAUTH_ADVICE,
    build_attachments,
    build_event_times,
    byday_mismatch_warning,
    clash_summaries,
    error,
    extract_meet_link,
    meet_request,
    normalise_recurrence,
    optional_readback,
    readback_field,
    split_attendees,
    validate_color,
    validate_properties,
    validate_send_updates,
    validate_transparency,
    validate_visibility,
)

logger = logging.getLogger(__name__)


@dataclass
class _Plan:
    """Validated inputs, shared by the preview, the dialog and the booking."""

    emails: list[str]  # everyone invited: required then optional
    optional: list[str]
    meet_defaulted: bool
    recurrence_lines: list[str]
    effective_updates: str
    programme_keys: dict[str, str]
    color_id: str | None
    vis: str | None
    transp: str | None
    start: dict[str, Any]
    end: dict[str, Any]
    warnings: list[str]


def _plan(
    time_min: str, time_max: str, attendees: list[str] | str | None,
    optional_attendees: list[str] | str | None, meet: bool | None,
    recurrence: str | list[str] | None, send_updates: str | None,
    properties: dict[str, str] | None, color: str | None,
    visibility: str | None, transparency: str | None,
) -> _Plan | dict[str, Any]:
    """Validate once for every path; an error dict on bad input."""
    warnings: list[str] = []
    try:
        required, optional = split_attendees(attendees, optional_attendees)
        emails = required + optional
        recurrence_lines = normalise_recurrence(recurrence) if recurrence else []
        effective_updates = validate_send_updates(send_updates) or "all"
        programme_keys = validate_properties(properties) if properties else {}
        color_id = validate_color(color) if color is not None else None
        vis = validate_visibility(visibility) if visibility is not None else None
        transp = validate_transparency(transparency) if transparency is not None else None
        start, end = build_event_times(
            time_min, time_max, recurring=bool(recurrence_lines),
            warnings=warnings,
        )
    except ValueError as e:
        return error("invalid_input", str(e))

    byday_warning = byday_mismatch_warning(start, recurrence_lines)
    if byday_warning:
        warnings.append(byday_warning)
    return _Plan(emails, optional, meet is None and bool(emails), recurrence_lines, effective_updates, programme_keys,
                 color_id, vis, transp, start, end, warnings)


_MEET_DEFAULT_CUE = (
    "A Meet link is added because the event has guests (the Calendar UI's "
    "default); pass meet=False for an event without one."
)

_INVITE_EMAILS = {
    "all": "invites emailed",
    "externalOnly": "only external guests emailed",
    "none": "no emails sent",
}


def _preview_message(
    title: str, plan: _Plan, meet: bool, location: str | None,
    include: list[str] | None, clashes: list[str], clash_note: str | None,
    content: str | None = None, guests_can_modify: bool | None = None,
) -> str:
    """Everything the preview shows, in words — this IS the dialog's text.

    Short lines, most decisive first: a client dialog shows it only if the
    whole message fits (tools/elicit.py), and otherwise the confirm= path
    shows it in full. The attendee list, the clash check and its caveat, and
    every warning are in it: the human must never approve less than the
    preview shows. Every warning create_event can raise today is longer than
    a dialog line, so a warned booking takes the confirm= path. So does one
    with a description: guests are emailed it, so the human sees it first
    (mise-en-space-wolece), and a dialog has no room for it.
    """
    what = f"Book '{title}'"
    if location:
        what += f" at {location}"
    if meet:
        what += " + Meet"
    if include:
        what += f" + {len(include)} Drive attachment(s)"
    when = f"When: {describe_when(plan.start, plan.end)}"
    if plan.recurrence_lines:
        when += f"; {'; '.join(plan.recurrence_lines)}"
    clash_line = f"Clashes: {'; '.join(clashes)}." if clashes else "Clashes: none."
    if clash_note:
        clash_line += f" {clash_note}"
    optional = {e.lower() for e in plan.optional}
    required = [e for e in plan.emails if e.lower() not in optional]
    invite = ", ".join(required) or "nobody required"
    if plan.optional:
        invite += f"; optional: {', '.join(plan.optional)}"
    lines = [
        what,
        when,
        f"Invite: {invite} ({_INVITE_EMAILS[plan.effective_updates]})"
        + ("; guests can change it" if guests_can_modify else ""),
        clash_line,
    ]
    lines.extend(description_lines("Description", content))
    lines.extend(f"Warning: {w}" for w in plan.warnings)
    return dialog_lines(lines)


def _preview(
    title: str, plan: _Plan, meet: bool, location: str | None,
    include: list[str] | None, content: str | None = None,
    guests_can_modify: bool | None = None,
) -> dict[str, Any]:
    """The gated preview: nothing booked, nobody emailed, clash check included."""
    clashes = clash_summaries(zoned_datetime(plan.start), zoned_datetime(plan.end))
    clash_note = (
        "Clash check covers the FIRST instance only."
        if plan.recurrence_lines else None
    )
    preview: dict[str, Any] = {
        "preview": True,
        "operation": "create_event",
        "title": title,
        "start": plan.start,
        "end": plan.end,
        "attendees": plan.emails,
        "optional_attendees": plan.optional,
        "send_updates": plan.effective_updates,
        "meet": meet,
        "clashes": clashes,
        "message": _preview_message(
            title, plan, meet, location, include, clashes, clash_note, content,
            guests_can_modify,
        ),
        "cues": with_identity({
            "confirm_required": (
                "This is a preview — nothing is booked and nobody has "
                "been emailed. Show it to the user; to book and send "
                "invites, call again with confirm=True."
            ),
            "warnings": plan.warnings,
            **({"meet_default": _MEET_DEFAULT_CUE} if meet and plan.meet_defaulted else {}),
        }),
    }
    if plan.recurrence_lines:
        preview["recurrence"] = plan.recurrence_lines
        preview["clash_note"] = clash_note
    if location:
        preview["location"] = location
    return preview


def create_event_confirm_message(
    title: Any, time_min: Any, time_max: Any,
    attendees: list[str] | str | None, location: str | None, meet: bool | None,
    recurrence: str | list[str] | None, include: list[str] | None,
    send_updates: str | None, properties: dict[str, str] | None,
    color: str | None, visibility: str | None, transparency: str | None,
    optional_attendees: list[str] | str | None = None,
    content: str | None = None, guests_can_modify: bool | None = None,
) -> str | None:
    """The dialog text for an attendee-bearing booking: the preview's message.

    None — no dialog — when there is nothing to gate (no attendees) or the
    inputs would not reach the preview; the body then books solo, or reports
    the error, exactly as it does without a dialog.
    """
    if not (isinstance(title, str) and isinstance(time_min, str)
            and isinstance(time_max, str) and (attendees or optional_attendees)):
        return None
    plan = _plan(time_min, time_max, attendees, optional_attendees, meet, recurrence,
                 send_updates, properties, color, visibility, transparency)
    if isinstance(plan, dict) or not plan.emails:
        return None
    meet_on = meet if meet is not None else True  # guests present ⇒ Meet by default
    return str(_preview(title, plan, meet_on, location, include, content,
                        guests_can_modify)["message"])


def do_create_event(
    title: str | None = None,
    time_min: str | None = None,
    time_max: str | None = None,
    content: str | None = None,
    attendees: list[str] | str | None = None,
    location: str | None = None,
    meet: bool | None = None,
    recurrence: str | list[str] | None = None,
    include: list[str] | None = None,
    send_updates: str | None = None,
    properties: dict[str, str] | None = None,
    color: str | None = None,
    visibility: str | None = None,
    transparency: str | None = None,
    optional_attendees: list[str] | str | None = None,
    guests_can_modify: bool | None = None,
    confirm: bool = False,
    answer: ElicitationResult[ConfirmAnswer] | None = None,
    question: GateQuestion | None = None,
) -> DoResult | dict[str, Any]:
    """Create an event on the user's primary calendar.

    `answer` is the client-rendered dialog's outcome and `question` what it
    carried (tools/confirm_gate.py); with no dialog, confirm= is the gate.
    """
    assert title is not None and time_min is not None and time_max is not None

    plan = _plan(time_min, time_max, attendees, optional_attendees, meet, recurrence,
                 send_updates, properties, color, visibility, transparency)
    if isinstance(plan, dict):
        return plan
    # Guests present and meet unset ⇒ Meet, as the Calendar UI does (26 Aug 2026).
    meet = plan.meet_defaulted or bool(meet)
    emails, recurrence_lines = plan.emails, plan.recurrence_lines
    effective_updates, programme_keys = plan.effective_updates, plan.programme_keys
    color_id, vis, transp = plan.color_id, plan.vis, plan.transp
    start, end, warnings = plan.start, plan.end, plan.warnings

    # Blast-radius gate: attendees mean other people's diaries and inboxes.
    # The preview carries the clash check so approval is informed; a solo
    # event books directly (own diary, recoverable in the UI). A dialog the
    # client rendered can stand in for confirm=True — only on an accept of
    # exactly what is about to be booked (settle_gate re-checks the clashes).
    gate_cue = None
    if not confirm:
        try:
            stop, gate_cue = settle_gate(
                answer, question, gated=bool(emails),
                preview=lambda: _preview(title, plan, meet, location, include, content, guests_can_modify),
                nothing="Nothing was booked and nobody was emailed", done="booked",
            )
        except MiseError as e:  # clash_summaries: no usable credential, nothing can be booked
            return error(e.kind.value, e.message)
        if stop is not None:
            return stop

    body: dict[str, Any] = {"summary": title, "start": start, "end": end}
    if content:
        body["description"] = content
    if location:
        body["location"] = location
    if programme_keys:
        # The adapter adds the mise:minted_by/minted_at stamps on top.
        body["extendedProperties"] = {"private": programme_keys}
    if color_id:
        body["colorId"] = color_id
    if vis:
        body["visibility"] = vis
    if transp:
        body["transparency"] = transp
    if guests_can_modify is not None:
        body["guestsCanModify"] = guests_can_modify
    if emails:
        optional = {e.lower() for e in plan.optional}
        body["attendees"] = [
            {"email": e, "optional": True} if e.lower() in optional else {"email": e}
            for e in emails
        ]
        # The API does NOT add the organiser to attendees the way the Calendar UI
        # does: every 1:1 booked through here listed only the other person, so
        # the invite showed Sameer as organiser but not as a guest (2026-09-23).
        me = current_user_email()
        if me and me.lower() not in {e.lower() for e in emails}:
            body["attendees"].append({"email": me, "responseStatus": "accepted"})
    if recurrence_lines:
        body["recurrence"] = recurrence_lines
    if meet:
        body["conferenceData"] = meet_request()
    if include:
        try:
            body["attachments"] = build_attachments(include)
        except MiseError as e:
            return error(
                e.kind.value,
                f"Attachment lookup failed before anything was booked: {e.message}",
            )

    try:
        created = insert_event(body, send_updates=effective_updates)
    except MiseError as e:
        if e.kind is ErrorKind.PERMISSION_DENIED:
            failed = error(e.kind.value, e.message + REAUTH_ADVICE)
        elif e.details.get("may_have_landed"):
            failed = error(e.kind.value, (
                f"{e.message} Search the calendar over this event's window and "
                f"look for event id {e.details['event_id']} before trying again: "
                f"each create_event call mints a new id, so a repeat could book "
                f"a second event and send every invite again."
            ))
        else:
            failed = error(e.kind.value, e.message)
        if "event_id" in e.details:
            failed["event_id"] = e.details["event_id"]
        return failed

    remember_description(created.get("id"), created.get("description"))
    cues: dict[str, Any] = {"warnings": warnings}
    recovered = created.pop(INSERT_RECOVERED_KEY, None)
    if recovered:
        cues["insert_recovered"] = recovered
    if gate_cue:
        cues["confirm_gate"] = gate_cue
    if emails:
        cues["attendees_invited"] = emails
        if plan.optional:
            cues["optional_attendees"], drop = optional_readback(created, plan.optional)
            if drop:
                warnings.append(drop)
        cues["attendees_notified"] = (
            f"invites emailed (sendUpdates={effective_updates})"
            if effective_updates != "none"
            else "NO invite emails sent (send_updates='none') — attendees "
                 "see the event only when they look at their calendar"
        )
    meet_link = extract_meet_link(created)
    if meet_link:
        cues["meet_link"] = meet_link
        if plan.meet_defaulted:
            cues["meet_default"] = _MEET_DEFAULT_CUE
    elif meet:
        warnings.append(
            "A Meet link was expected but none came back — check the event "
            "in the Calendar UI."
        )
    if recurrence_lines:
        cues["recurrence"] = created.get("recurrence", recurrence_lines)
    if include:
        cues["attachments"] = [
            a.get("title") for a in created.get("attachments", [])
        ]
    # Read-back, not echo: proves the stamps + programme keys landed
    # (UI-invisible, so this cue is their only disclosure).
    stamped = created.get("extendedProperties", {}).get("private")
    if stamped:
        cues["properties"] = stamped
    if color_id:
        landed = created.get("colorId")
        cues["color"] = (
            f"{EVENT_COLORS.get(landed, '?')} (colorId {landed})"
            if landed else "requested but ABSENT on read-back"
        )
    if vis:
        cues["visibility"] = readback_field(created, "visibility", vis, "default")
    if transp:
        cues["transparency"] = readback_field(created, "transparency", transp, "opaque")
    if guests_can_modify is not None:
        cues["guests_can_modify"] = bool(created.get("guestsCanModify"))  # read back; Google's default is no
    start_tz = start.get("timeZone")
    if start_tz:
        cues["timezone"] = start_tz

    logger.info("create_event: id=%s attendees=%d", created.get("id"), len(emails))
    return DoResult(
        file_id=created.get("id", ""),
        title=created.get("summary", title),
        web_link=created.get("htmlLink", ""),
        operation="create_event",
        cues=cues,
        extras={"type": "calendar_event"},
    )
