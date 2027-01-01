"""
do() dispatch — the operation table, per-op validation, and execution.

Thirteen-plus operations route through one MCP tool, so the knowledge of
"which params does each op need" lives here (runtime validation) rather
than in the MCP schema — a deliberate token-budget trade-off (the do()
tool description stays compact; see understanding.md "generic primitive").
That trade-off has a cost the schema would otherwise carry: every param
validates for every op, so this module also has to say which params each
op CONSUMES (OP_PARAMS) — anything else is dropped without a word.

server.py's do() wrapper handles logging and the remote-mode gate, then
calls run_operation(). Tests verify OPERATIONS/DISPATCH/REQUIRED_PARAMS
and OP_PARAMS stay in sync automatically (tests/unit/test_dispatch.py).
"""

from typing import Any

from adapters.drive import get_file_metadata
from models import MiseError
from tools.folder_cues import warn_root_landing
from tools.confirm_gate import gate_asked, gate_outcome
from tools.do_descriptions import DO_DESCRIPTION_FULL, DO_DESCRIPTION_REMOTE  # noqa: F401 — server.py imports them from here
from token_store import ambient_mode
from validation import diagnose_sa_quota_403, is_gmail_draft_id
from tools import (
    OPERATIONS,
    do_append,
    do_archive,
    do_comment,
    do_comment_reply,
    do_copy,
    do_create,
    do_draft,
    do_label,
    do_move,
    do_overwrite,
    do_prepend,
    do_rename,
    do_replace_text,
    do_reply_draft,
    do_setup_oauth,
    do_suggest,
    do_share,
    do_unshare,
    do_star,
    do_trash,
    do_respond,
    do_create_event,
    do_update_event,
    do_delete_event,
    do_freebusy,
    do_format,
)

# Required params per operation — validated before dispatch.
# Only lists unconditionally required params (e.g. file_id for move).
# Conditional requirements (create needs content OR source) stay in handlers.
REQUIRED_PARAMS: dict[str, set[str]] = {
    "create": set(),  # content OR source — handler validates
    "copy": {"file_id"},  # folder_id optional — Drive defaults to beside the original
    "move": {"file_id"},  # folder_id OR destination_folder_id (alias) — handler validates
    "rename": {"file_id", "title"},
    "share": {"file_id", "to"},
    "unshare": {"file_id", "to"},
    "overwrite": {"file_id"},  # content OR source — handler validates
    "prepend": {"file_id"},  # content, or on a Sheet count= — handler validates
    "append": {"file_id"},  # content, or on a Sheet count= — handler validates
    "replace_text": {"file_id", "find"},  # content OR remove=True — handler validates
    "draft": {"content"},  # create needs to+subject too; update (file_id) doesn't — handler validates
    "reply_draft": {"file_id", "content"},
    "archive": {"file_id"},
    "star": {"file_id"},
    "label": {"file_id", "label"},
    "comment": {"file_id", "content"},  # anchor= optional; without it the thread is panel-only
    "comment_reply": {"file_id", "comment_id"},  # content OR action — handler validates
    "setup_oauth": set(),  # no required params — force=true is optional
    "trash": {"file_id"},
    "respond": {"file_id", "action"},
    "create_event": {"title", "time_min", "time_max"},
    "update_event": {"file_id"},
    "delete_event": {"file_id"},
    "freebusy": {"attendees", "time_min", "time_max"},
    "suggest": {"file_id", "action", "find"},  # fold a tracked change in or out
    "format": {"file_id", "action"},  # range= optional on a one-tab sheet
}

# Content operations that need mime-type routing (metadata pre-fetched at dispatch)
CONTENT_OPS = {"overwrite", "prepend", "append", "replace_text"}

# The whole do() param surface with its defaults — one flat list serving all
# 22 operations, mirroring server.py's do() signature. This is the single
# source of truth for it: mise_en_space imports it as _DO_DEFAULTS to build a
# complete params dict, and run_operation reads it to tell "the caller passed
# this" from "the signature default arrived", which it otherwise cannot —
# server.py's do() sends every key on every call, most of them None.
# tests/unit/test_facade.py::test_do_defaults_mirror_servers_signature pins it
# against the real signature, so a param added there without an entry here
# fails loudly.
DO_PARAM_DEFAULTS: dict[str, Any] = {
    "content": None, "title": None, "doc_type": "doc", "folder_id": None,
    "page_setup": None, "file_id": None, "destination_folder_id": None,
    "source": None, "base_path": None, "file_path": None, "find": None,
    "to": None, "subject": None, "cc": None, "include": None,
    "reply_all": False, "role": None, "expires": None, "confirm": False, "label": None,
    "remove": False, "comment_id": None, "action": None, "force": False,
    "restore_comment": None, "supersede": False, "range": None, "tab": None,
    "anchor": None, "suggest": False, "quote": None,
    "attendees": None, "time_min": None, "time_max": None, "location": None,
    "meet": None, "recurrence": None, "send_updates": None, "duration": None,
    "properties": None, "color": None, "visibility": None, "transparency": None,
    "optional_attendees": None, "count": None, "guests_can_modify": None,
}

# Which params each op actually CONSUMES — read straight off the DISPATCH
# lambdas below, in the same order, so the two can be diffed by eye.
#
# Why this exists: do() is one tool with one flat param list, so the MCP schema
# accepts every param name for every operation. A param an op's lambda doesn't
# pass is dropped on the floor — the handler never sees it, nothing warns, and
# the operation succeeds having ignored what the caller asked for. That is this
# codebase's characteristic bug (mise-fumuda). The tab= rail shipped for
# mise-wisuzu was the one-param version of this map.
#
# The map records what the lambda PASSES, not what the handler goes on to use,
# and that direction is deliberate: erring wide can only leave the gate too
# permissive (which is the status quo), never refuse a call that would have
# worked. tests/unit/test_dispatch.py::TestOpParamsMatchDispatch pins it
# against the lambdas by parsing them, so drift fails there rather than in
# production — in BOTH directions: under-claiming here makes the gate refuse a
# param the op really does take (mutation-controlled, 2026-08-24).
OP_PARAMS: dict[str, frozenset[str]] = {
    "create": frozenset({"content", "title", "doc_type", "folder_id", "source",
                         "base_path", "file_path", "page_setup", "properties"}),
    "copy": frozenset({"file_id", "folder_id", "title"}),
    "move": frozenset({"file_id", "folder_id", "destination_folder_id"}),
    "rename": frozenset({"file_id", "title"}),
    "share": frozenset({"file_id", "to", "role", "expires", "confirm"}),
    "unshare": frozenset({"file_id", "to", "confirm"}),
    "overwrite": frozenset({"file_id", "content", "source", "base_path",
                            "file_path", "restore_comment", "range", "supersede"}),
    "prepend": frozenset({"file_id", "content", "suggest", "range", "count", "restore_comment"}),
    "append": frozenset({"file_id", "content", "tab", "suggest", "range", "count", "restore_comment"}),
    "replace_text": frozenset({"file_id", "find", "content", "suggest", "remove",
                               "count", "restore_comment"}),
    "draft": frozenset({"to", "subject", "content", "cc", "include", "file_id", "quote",
                        "supersede"}),
    "reply_draft": frozenset({"file_id", "content", "cc", "include",
                              "reply_all", "supersede", "to", "quote"}),
    "archive": frozenset({"file_id"}),
    "star": frozenset({"file_id"}),
    "label": frozenset({"file_id", "label", "remove"}),
    "comment": frozenset({"file_id", "content", "anchor", "to"}),
    "comment_reply": frozenset({"file_id", "comment_id", "content", "action"}),
    "setup_oauth": frozenset({"force"}),
    "trash": frozenset({"file_id", "range", "confirm"}),
    "respond": frozenset({"file_id", "action"}),
    "create_event": frozenset({"title", "time_min", "time_max", "content",
                               "attendees", "location", "meet", "recurrence",
                               "include", "send_updates", "properties", "color",
                               "visibility", "transparency", "confirm",
                               "optional_attendees", "guests_can_modify"}),
    "update_event": frozenset({"file_id", "title", "content", "location",
                               "time_min", "time_max", "attendees", "recurrence",
                               "include", "meet", "send_updates", "properties",
                               "color", "visibility", "transparency", "confirm",
                               "optional_attendees", "guests_can_modify", "supersede"}),
    "delete_event": frozenset({"file_id", "confirm"}),
    "freebusy": frozenset({"attendees", "time_min", "time_max", "duration"}),
    "suggest": frozenset({"file_id", "action", "find"}),
    "format": frozenset({"file_id", "range", "action"}),
}

# param -> the ops that consume it. Inverted rather than written out twice.
PARAM_OWNERS: dict[str, frozenset[str]] = {
    param: frozenset(op for op, consumed in OP_PARAMS.items() if param in consumed)
    for param in DO_PARAM_DEFAULTS
}

# Params exempt from the wrong-op gate — policy, deliberately kept apart from
# the consumption record above so neither can be edited by accident.
#
# base_path is the deposit root: create/overwrite are the only ops that read a
# deposit, but mise_en_space's Mise(base_path=...) stamps it onto EVERY do()
# call it makes. Gating it would refuse every facade call from a base_path-
# configured handle — a live break in the library door, not a hypothetical.
UNGATED_PARAMS = frozenset({"base_path"})

# Handler-level tolerances: a param the op consumes on one branch and that is
# deliberately a no-op on another, left SILENT on purpose. The gate above can't
# see these (the op does take the param), and a purity pass would turn them
# into refusals — so each carries its reason. Decided by caller expectation
# (mise-tijeko, docs/research/2026-09-22-tijeko-caller-expectations/): eight
# blank-slate Claudes were put to the measured cases and all eight distrusted
# a refusal. tests/unit/test_dispatch.py pins that every entry names a param
# its op really consumes, and that the measured cases stay non-refusals.
HANDLER_TOLERANCES: dict[tuple[str, str], str] = {
    ("overwrite", "restore_comment"):
        "Docs-only. On a Sheet, Form or plain file no restore comment is ever "
        "posted, so restore_comment=False — asking for no notification — is "
        "already met. Measured: 5/8 wanted silence, 3/8 a note, 0/8 a refusal.",
    ("replace_text", "restore_comment"):
        "Surgical edits never post a restore comment: restore_comment=False proceeds with a note, explicit True refuses (mise-kidama).",
    ("append", "restore_comment"):
        "Surgical edits never post a restore comment: restore_comment=False proceeds with a note, explicit True refuses (mise-kidama).",
    ("prepend", "restore_comment"):
        "Surgical edits never post a restore comment: restore_comment=False proceeds with a note, explicit True refuses (mise-kidama).",
    ("overwrite", "supersede"):
        "Docs-only. Guards against clobbering concurrent human edits to a Doc "
        "since the last fetch; on a Sheet, Form or plain file it is a harmless no-op.",
    ("update_event", "supersede"):
        "Answers the refusal to replace a rewritten description; with none to replace it is already met.",
    ("create_event", "confirm"):
        "Gates attendee invites. With no attendees there is nothing to gate, "
        "so confirm=True books directly. Measured: 6/8 silence, 0/8 refusal.",
    ("create_event", "send_updates"):
        "Same case as confirm: with no attendees nobody can be notified.",
    ("create_event", "meet"):
        "meet=False opts a guest event out of its default Meet link; on a solo "
        "event there is no link to skip, which is what it gets. Inferred from "
        "the same class, not measured.",
    ("trash", "confirm"):
        "Gates range= row/column deletes only. A whole-file Drive trash is "
        "recoverable and ungated, so confirm=True there is already met.",
    ("update_event", "confirm"):
        "Gates structural edits; a cosmetic-only edit has nothing to confirm "
        "and runs directly. Inferred from the same class, not measured.",
}

# Extra teaching for params whose owner list alone doesn't explain the miss.
# The tab= text is the wisuzu rail's, kept verbatim.
PARAM_HINTS: dict[str, str] = {
    "tab": "do(append, file_id=…, content=…, tab='Title') places content in a "
           "NEW tab of an existing Google Doc. Writing INTO an existing tab "
           "isn't supported — prepend/append address the first tab, "
           "replace_text applies across ALL tabs, and rich overwrite cannot "
           "target a tab.",
    "file_path": "file_path= reads a file from the SERVER's disk as the whole "
                 "new body; the surgical edits take the text itself as content=.",
    "source": "source= replays a previously fetched .mise deposit as the whole "
              "new body; the surgical edits take the text itself as content=.",
    "range": "range= is Sheets A1 notation. format: 'Tab' or 'Tab!A1:H20'. overwrite: 'Tab' or 'Tab!F9:F15' scopes "
             "what a replace writes. append/prepend: 'Tab!33' inserts rows after/"
             "before row 33. trash: 'Tab!34:36' deletes rows (previews first; confirm=True on the user's yes).",
    "count": "count= guards replace_text on a Google Doc, Form, plain file or Gmail draft "
             "(exact match count, or nothing is written), or inserts blank rows on Sheet append/prepend.",
    "file_id": "file_id= names an artefact that already exists; to change one, "
               "reach for overwrite/prepend/append/replace_text.",
}


# Dispatch table for do() operations.
# Each handler receives the full params dict and handles its own validation.
DISPATCH: dict[str, Any] = {
    "create": lambda p: warn_root_landing(do_create(
        content=p["content"], title=p["title"], doc_type=p["doc_type"],
        folder_id=p["folder_id"], source=p["source"], base_path=p["base_path"],
        file_path=p.get("file_path"), page_setup=p.get("page_setup"),
        properties=p.get("properties"),
    ), p["folder_id"]),
    "copy": lambda p: do_copy(
        file_id=p["file_id"], folder_id=p["folder_id"], title=p["title"],
    ),
    "move": lambda p: do_move(
        file_id=p["file_id"], folder_id=p["folder_id"],
        destination_folder_id=p["destination_folder_id"],
    ),
    "rename": lambda p: do_rename(
        file_id=p["file_id"], title=p["title"],
    ),
    "share": lambda p: do_share(
        file_id=p["file_id"], to=p["to"], role=p.get("role"),
        confirm=p.get("confirm", False), expires=p.get("expires"),
        answer=gate_outcome(p.get("_elicit")), question=gate_asked(p.get("_elicit")),
    ),
    "unshare": lambda p: do_unshare(
        file_id=p["file_id"], to=p["to"], confirm=p.get("confirm", False),
        answer=gate_outcome(p.get("_elicit")), question=gate_asked(p.get("_elicit")),
    ),
    "overwrite": lambda p: do_overwrite(
        file_id=p["file_id"], content=p["content"],
        source=p["source"], base_path=p["base_path"],
        metadata=p.get("_metadata"),
        file_path=p.get("file_path"),
        restore_comment=p.get("restore_comment"),
        range_=p.get("range"),
        supersede=p.get("supersede", False),
    ),
    "prepend": lambda p: do_prepend(file_id=p["file_id"], content=p["content"],
                                    metadata=p.get("_metadata"), suggest=p.get("suggest", False),
                                    range_=p.get("range"), count=p.get("count"),
                                    restore_comment=p.get("restore_comment")),
    "append": lambda p: do_append(
        file_id=p["file_id"], content=p["content"],
        metadata=p.get("_metadata"), tab=p.get("tab"), suggest=p.get("suggest", False),
        range_=p.get("range"), count=p.get("count"),
        restore_comment=p.get("restore_comment"),
    ),
    "replace_text": lambda p: do_replace_text(
        file_id=p["file_id"], find=p["find"], content=p["content"],
        metadata=p.get("_metadata"), suggest=p.get("suggest", False),
        remove=p.get("remove", False), count=p.get("count"),
        restore_comment=p.get("restore_comment"),
    ),
    "draft": lambda p: do_draft(
        to=p["to"], subject=p["subject"], content=p["content"],
        cc=p["cc"], include=p["include"], file_id=p["file_id"],
        quote=p.get("quote"), supersede=p.get("supersede", False),
    ),
    "reply_draft": lambda p: do_reply_draft(
        file_id=p["file_id"], content=p["content"],
        cc=p["cc"], include=p["include"], reply_all=p.get("reply_all", False),
        supersede=p.get("supersede", False), to=p.get("to"),
        quote=p.get("quote"),
    ),
    "archive": lambda p: do_archive(file_id=p["file_id"]),
    "star": lambda p: do_star(file_id=p["file_id"]),
    "label": lambda p: do_label(
        file_id=p["file_id"], label=p.get("label"),
        remove=p.get("remove", False),
    ),
    "comment": lambda p: do_comment(
        file_id=p["file_id"], content=p.get("content"),
        anchor=p.get("anchor"), to=p.get("to"),
    ),
    "comment_reply": lambda p: do_comment_reply(
        file_id=p["file_id"], comment_id=p.get("comment_id"),
        content=p.get("content"), action=p.get("action"),
    ),
    "suggest": lambda p: do_suggest(
        file_id=p["file_id"], action=p.get("action"), find=p.get("find"),
    ),
    "format": lambda p: do_format(
        file_id=p["file_id"], range_=p.get("range"), action=p.get("action"),
    ),
    "setup_oauth": lambda p: do_setup_oauth(force=p.get("force", False)),
    "trash": lambda p: do_trash(
        file_id=p["file_id"], range_=p.get("range"), confirm=p.get("confirm", False),
        answer=gate_outcome(p.get("_elicit")), question=gate_asked(p.get("_elicit")),
    ),
    "respond": lambda p: do_respond(file_id=p["file_id"], action=p["action"]),
    "create_event": lambda p: do_create_event(
        title=p["title"], time_min=p.get("time_min"), time_max=p.get("time_max"),
        content=p["content"], attendees=p.get("attendees"),
        location=p.get("location"), meet=p.get("meet"),
        recurrence=p.get("recurrence"), include=p["include"],
        send_updates=p.get("send_updates"), properties=p.get("properties"),
        color=p.get("color"), visibility=p.get("visibility"),
        transparency=p.get("transparency"), confirm=p.get("confirm", False),
        optional_attendees=p.get("optional_attendees"), guests_can_modify=p.get("guests_can_modify"),
        answer=gate_outcome(p.get("_elicit")), question=gate_asked(p.get("_elicit")),
    ),
    "update_event": lambda p: do_update_event(
        file_id=p["file_id"], title=p["title"], content=p["content"],
        location=p.get("location"), time_min=p.get("time_min"),
        time_max=p.get("time_max"), attendees=p.get("attendees"),
        recurrence=p.get("recurrence"), include=p["include"],
        meet=p.get("meet"), send_updates=p.get("send_updates"),
        properties=p.get("properties"), color=p.get("color"),
        visibility=p.get("visibility"), transparency=p.get("transparency"),
        optional_attendees=p.get("optional_attendees"), guests_can_modify=p.get("guests_can_modify"),
        supersede=p.get("supersede", False), confirm=p.get("confirm", False), answer=gate_outcome(p.get("_elicit")),
        question=gate_asked(p.get("_elicit")),
    ),
    "delete_event": lambda p: do_delete_event(
        file_id=p["file_id"], confirm=p.get("confirm", False),
    ),
    "freebusy": lambda p: do_freebusy(
        attendees=p.get("attendees"), time_min=p.get("time_min"),
        time_max=p.get("time_max"), duration=p.get("duration"),
    ),
}


# Ops that need a Gmail mailbox, a personal calendar, or an OAuth flow —
# a service account has none of these, so ambient mode (mise-wasagu)
# refuses up front with the reason rather than leaving Google to answer
# an opaque insufficient-scope 403. trash stays available: it is dual-
# backend and its Drive half works (a Gmail-id trash errors per-call).
AMBIENT_UNAVAILABLE_OPS = {
    "draft", "reply_draft", "archive", "star", "label", "respond", "setup_oauth",
    "create_event", "update_event", "delete_event", "freebusy",
}


def wrong_op_params(operation: str, params: dict[str, Any]) -> list[str]:
    """Params the caller supplied that `operation` will silently ignore.

    "Supplied" means present AND different from do()'s signature default —
    server.py sends every key on every call, so presence alone proves nothing.
    Sorted, so the message is stable.
    """
    return sorted(
        param
        for param, owners in PARAM_OWNERS.items()
        if operation not in owners
        and param not in UNGATED_PARAMS
        and param in params
        and params[param] != DO_PARAM_DEFAULTS[param]
    )


def _wrong_op_message(operation: str, offenders: list[str]) -> str:
    """Teaching text: what was ignored, and which op takes it instead."""
    named = ", ".join(f"{p}=" for p in offenders)
    parts = [
        (
            f"'{operation}' does not take {named} — do()'s param list is flat "
            f"across all {len(DISPATCH)} operations, so what an operation doesn't "
            "consume is dropped in silence rather than refused by the schema."
        )
    ]
    for param in offenders:
        owners = PARAM_OWNERS[param]
        parts.append(
            f"{param}= applies to: {', '.join(sorted(owners))}."
            if owners else
            f"{param}= is consumed by no operation."
        )
        hint = PARAM_HINTS.get(param)
        if hint:
            parts.append(hint)
    return " ".join(parts)


def pre_dispatch_refusal(operation: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """Checks run before any handler or confirm dialog (mise-en-space-kelira)."""
    if operation not in DISPATCH:
        return {"error": True, "kind": "invalid_input",
                "message": f"Unknown operation: {operation}. Supported: {sorted(OPERATIONS)}"}
    if operation in AMBIENT_UNAVAILABLE_OPS and ambient_mode():
        return {"error": True, "kind": "invalid_input",
                "message": f"'{operation}' is unavailable in ambient (service-account) "
                           "mode — a service account has no Gmail mailbox or personal "
                           "calendar, and its credentials come from the platform, not "
                           "an OAuth flow. Drive-family ops (create, copy, move, "
                           "rename, share, overwrite, prepend, append, replace_text, "
                           "comment, comment_reply, trash) remain available."}
    # Wrong-op runs BEFORE required-params: do(append, file_id=…, file_path='x.md')
    # should name the wrong param, not only say "append requires: content" (mise-fumuda).
    offenders = wrong_op_params(operation, params)
    if offenders:
        return {"error": True, "kind": "invalid_input",
                "message": _wrong_op_message(operation, offenders)}
    missing = {p for p in REQUIRED_PARAMS.get(operation, set()) if params.get(p) is None}
    if missing:
        return {"error": True, "kind": "INVALID_INPUT",
                "message": f"'{operation}' requires: {', '.join(sorted(missing))}"}
    return None


def run_operation(operation: str, params: dict[str, Any]) -> dict[str, Any]:
    """Validate and execute one do() operation; never raises.

    Kind-casing wart preserved for compatibility: unknown-op returns
    "invalid_input" (lowercase), missing-params returns "INVALID_INPUT" (uppercase).
    """
    if refusal := pre_dispatch_refusal(operation, params):
        return refusal
    handler = DISPATCH[operation]

    # A Gmail draft id is not a Drive file: replace_text edits it surgically
    # (mise-en-space-gujuku); the other content ops would 404 at Drive.
    if operation in CONTENT_OPS and is_gmail_draft_id(params.get("file_id")):
        if operation != "replace_text":
            return {"error": True, "kind": "invalid_input", "message": (
                f"'{operation}' works on Drive files; '{params['file_id']}' is a Gmail draft. Edit "
                "its text with do(replace_text, file_id=<draft_id>, find=…, content=…), or "
                "rewrite its body with do(draft, file_id=<draft_id>, content=…).")}
    # Pre-fetch metadata for content operations — one Drive API call shared
    # by routing logic and handler, instead of each handler fetching its own.
    elif operation in CONTENT_OPS and params.get("file_id"):
        try:
            params["_metadata"] = get_file_metadata(params["file_id"])
        except MiseError as e:
            return {"error": True, "kind": e.kind.value, "message": e.message}

    try:
        result = handler(params)
    except Exception as e:
        # The SA-quota 403 carries its cause only in the response BODY,
        # which str(e) drops — surface it with the ownership teaching
        # before the generic INTERNAL swallows it (mise-finupa).
        quota_teaching = diagnose_sa_quota_403(e)
        if quota_teaching:
            return {"error": True, "kind": "permission_denied",
                    "message": quota_teaching, "retryable": False}
        return {"error": True, "kind": "INTERNAL",
                "message": f"Operation '{operation}' failed: {e}", "retryable": False}
    result_dict: dict[str, Any] = result.to_dict() if hasattr(result, "to_dict") else result
    return result_dict
