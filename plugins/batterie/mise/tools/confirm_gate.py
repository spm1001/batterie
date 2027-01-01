"""do()'s confirm gate — which ops ask the client, in what words, and what came back.

mcp fills do()'s `confirm_gate` param by running the resolvers below before
the tool body, on EVERY do() call (tools/elicit.py has the mechanism). Three
resolvers, composed so the body learns BOTH what the dialog showed and what
the client answered:

- `gate_question` works out the question: the op's own preview message, or
  why there is none. It asks only for an unconfirmed, gated op on a client
  that declared form elicitation, and checks that capability before any API
  read.
- `confirm_ask` raises the dialog when the question should be asked.
- `gate_result` hands the body both, as a `GateResult`.

mcp runs each resolver once per round, so the message the body receives is
the message the dialog carried (on >= 2026-07-28 an answer to a differently
worded question is discarded and re-asked). That lets the body refuse to
write when the state it is about to write no longer renders to the words the
human approved (mise-pukiri: a re-read event can change while a dialog waits).

Gated ops, and what makes a call gated (the same test the op's body applies):

- share: always, until confirmed.
- create_event: attendees present — other people's diaries and inboxes.
- update_event: a structural change (time, recurrence, attendees, Meet).
- trash: only with range= — deleting rows or columns of a Sheet (other
  people's rows, no Drive trash). A whole-file trash asks nothing.

A pre-supplied confirm=True skips the dialog (Sameer's policy A, 2026-09-06):
headless and interactive Claude Code declare the identical capability, so a
server cannot tell a human's cancel from an auto-cancel, and the confirm=
round-trip stays the fallback everywhere a dialog does not decide.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from mcp.server.elicitation import ElicitationResult
from mcp.server.mcpserver import Context, Elicit, Resolve

from models import MiseError
from token_store import CredentialsUnavailable
from tools.create_event import create_event_confirm_message
from tools.elicit import (
    ORPHANED,
    ORPHANED_UNAVAILABLE,
    TOO_LONG,
    UNAVAILABLE,
    UNSAFE,
    ConfirmAnswer,
    GateQuestion,
    client_supports_elicitation,
    dialog_safe,
    fits_dialog,
)
from tools.remote import REMOTE_ALLOWED_OPS
from tools.share import share_confirm_message
from tools.unshare import unshare_confirm_message
from tools.sheet_delete import sheet_delete_confirm_message
from tools.update_event import update_event_confirm_message

CONFIRM_GATED_OPS = frozenset({"share", "unshare", "create_event", "update_event", "trash"})

# server.py owns _REMOTE_MODE and registers a live reader here so tools/ never
# imports server (layer boundary) while following monkeypatches in tests.
_is_remote: Callable[[], bool] = lambda: False


def set_remote_mode_reader(reader: Callable[[], bool]) -> None:
    """Register a callable returning server._REMOTE_MODE."""
    global _is_remote
    _is_remote = reader


@dataclass(frozen=True)
class GateResult:
    """What the body receives: the question and the client's outcome."""

    question: GateQuestion
    outcome: ElicitationResult[ConfirmAnswer] | None


def gate_question(
    operation: str, ctx: Context,
    content: str | None = None, title: Any = None, doc_type: str = "doc",
    folder_id: str | None = None, page_setup: str | None = None,
    file_id: Any = None, destination_folder_id: str | None = None,
    source: str | None = None, base_path: str | None = None,
    file_path: str | None = None, find: str | None = None,
    to: Any = None, subject: str | None = None, cc: str | None = None,
    include: list[str] | None = None, reply_all: bool = False,
    role: str | None = None, expires: str | None = None, confirm: bool = False,
    label: str | None = None, remove: bool = False,
    comment_id: str | None = None, action: str | None = None,
    force: bool = False, restore_comment: bool | None = None, supersede: bool = False,
    range: str | None = None,  # noqa: A002 — bound by name from do()'s own param
    tab: str | None = None, anchor: str | None = None,
    suggest: bool = False, quote: str | None = None,
    attendees: list[str] | str | None = None,
    time_min: Any = None, time_max: Any = None,
    location: str | None = None, meet: bool | None = None,
    recurrence: str | list[str] | None = None,
    send_updates: str | None = None, duration: int | None = None,
    properties: dict[str, str] | None = None, color: str | None = None,
    visibility: str | None = None, transparency: str | None = None,
    optional_attendees: list[str] | str | None = None,
    count: int | None = None, guests_can_modify: bool | None = None,
) -> GateQuestion:
    """Resolver: the confirmation question for this call, or why there is none.

    Parameters are bound by name from the tool's own arguments — declared
    explicitly (all 46 wire params, pinned against DO_PARAM_DEFAULTS) so mcp's
    signature/type-hint inspection sees every param and pre-dispatch refusals
    run before any API read or dialog (mise-en-space-kelira).
    """
    if confirm or operation not in CONFIRM_GATED_OPS or not client_supports_elicitation(ctx):
        return GateQuestion()
    if _is_remote() and operation not in REMOTE_ALLOWED_OPS:
        return GateQuestion()
    from tools.dispatch import pre_dispatch_refusal
    params = {
        "content": content, "title": title, "doc_type": doc_type,
        "folder_id": folder_id, "page_setup": page_setup,
        "file_id": file_id, "destination_folder_id": destination_folder_id,
        "source": source, "base_path": base_path,
        "file_path": file_path, "find": find,
        "to": to, "subject": subject, "cc": cc,
        "include": include, "reply_all": reply_all,
        "role": role, "expires": expires, "confirm": confirm,
        "label": label, "remove": remove,
        "comment_id": comment_id, "action": action,
        "force": force, "restore_comment": restore_comment, "supersede": supersede,
        "range": range, "tab": tab, "anchor": anchor,
        "suggest": suggest, "quote": quote,
        "attendees": attendees, "time_min": time_min, "time_max": time_max,
        "location": location, "meet": meet, "recurrence": recurrence,
        "send_updates": send_updates, "duration": duration,
        "properties": properties, "color": color,
        "visibility": visibility, "transparency": transparency,
        "optional_attendees": optional_attendees, "count": count,
        "guests_can_modify": guests_can_modify,
    }
    if pre_dispatch_refusal(operation, params) is not None:
        return GateQuestion()
    try:
        if operation == "share":
            message = share_confirm_message(file_id=file_id, to=to, role=role, expires=expires)
        elif operation == "unshare":
            message = unshare_confirm_message(file_id=file_id, to=to)
        elif operation == "trash":
            message = (sheet_delete_confirm_message(file_id, range, record=not ctx.input_responses)
                       if range is not None else None)
        elif operation == "create_event":
            message = create_event_confirm_message(
                title=title, time_min=time_min, time_max=time_max,
                attendees=attendees, location=location, meet=meet,
                recurrence=recurrence, include=include, send_updates=send_updates,
                properties=properties, color=color, visibility=visibility,
                transparency=transparency, optional_attendees=optional_attendees,
                content=content, guests_can_modify=guests_can_modify,
            )
        else:
            message = update_event_confirm_message(
                file_id=file_id, title=title, content=content, location=location,
                time_min=time_min, time_max=time_max, attendees=attendees,
                recurrence=recurrence, include=include, meet=meet,
                send_updates=send_updates, properties=properties, color=color,
                visibility=visibility, transparency=transparency,
                optional_attendees=optional_attendees, guests_can_modify=guests_can_modify,
                supersede=supersede,
            )
    except (MiseError, CredentialsUnavailable):  # a Google read failed, or no usable token
        question = GateQuestion(skipped=UNAVAILABLE)
    else:
        if message is None:
            question = GateQuestion()
        elif not dialog_safe(message):
            question = GateQuestion(message=message, skipped=UNSAFE)
        elif not fits_dialog(message):
            question = GateQuestion(message=message, skipped=TOO_LONG)
        else:
            question = GateQuestion(message=message)
    # On >= 2026-07-28 the client retries with its answer and these resolvers
    # re-run. If this round would not ask, that answer would go unread and
    # the body would see "no dialog" — so say it was orphaned, and the body
    # stops. do()'s only elicitation is confirm_ask, so any response is ours.
    if not question.ask and ctx.input_responses:
        skipped = ORPHANED_UNAVAILABLE if question.skipped == UNAVAILABLE else ORPHANED
        return GateQuestion(message=question.message, skipped=skipped)
    return question


def confirm_ask(
    question: Annotated[GateQuestion, Resolve(gate_question)],
) -> Elicit[ConfirmAnswer] | None:
    """Resolver: raise the dialog carrying the question's message, or don't."""
    if not question.ask:
        return None
    assert question.message is not None
    return Elicit(message=question.message, schema=ConfirmAnswer)


def gate_result(
    question: Annotated[GateQuestion, Resolve(gate_question)],
    outcome: Annotated[ElicitationResult[ConfirmAnswer], Resolve(confirm_ask)],
) -> GateResult:
    """Resolver: the question and the outcome together, for the body."""
    return GateResult(question=question, outcome=outcome)


# do()'s injected param (server.py). The union annotation on `outcome` hands
# the body accept/decline/cancel rather than aborting the call on a no.
# Never a wire param.
ConfirmGate = Annotated[GateResult, Resolve(gate_result)]


def gate_outcome(gate: Any) -> ElicitationResult[ConfirmAnswer] | None:
    """The client's outcome from do()'s gate param (None outside a live call)."""
    return gate.outcome if isinstance(gate, GateResult) else None


def gate_asked(gate: Any) -> GateQuestion:
    """The question from do()'s gate param (an empty one outside a live call)."""
    return gate.question if isinstance(gate, GateResult) else GateQuestion()
