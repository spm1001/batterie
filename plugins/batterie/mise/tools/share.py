"""
Share operation — share a Drive file with specific people.

Uses Drive API permissions().create() to grant access.
Default role is reader (least privilege).

Two-step confirm gate: first call returns a preview, second call
with confirm=True executes. This prevents Claude from sharing
files without explicit user approval.

Where the connected client declared MCP elicitation (tools/elicit.py),
the same preview text rides a dialog the client renders — do()'s one
confirm resolver (tools/confirm_gate.py) asks with `share_confirm_message`
— and the share executes only on an accepted yes: the human's yes as a UI event rather
than a confirm=True the model supplies itself (mise-jonoha pilot). A
cancelled dialog returns the preview with confirm= still open as the
fallback; a decline closes it.

Non-Google accounts (iCloud, Outlook, etc.) require a notification
email — the API rejects silent sharing. We handle this automatically:
try silent first, fall back to notification if Google requires it.

Uses httpx via MiseSyncClient (Phase 1 migration).
"""

from typing import Any

import httpx

from cues_util import with_identity

from mcp.server.elicitation import ElicitationResult

from tools.elicit import (
    DIALOG_MAX_COLS,
    ORPHANED,
    ORPHANED_UNAVAILABLE,
    ConfirmAnswer,
    ConfirmVerdict,
    GateQuestion,
    accepted_cue,
    dialog_lines,
    dialog_verdict,
    skipped_preview,
    unaccepted_preview,
)

from adapters.drive_permissions import (
    list_file_permissions,
    normalize_expiration_time,
    update_file_permission,
)
from adapters.http_client import get_sync_client
from models import DoResult, MiseError
from retry import with_retry
from validation import validate_drive_id

VALID_ROLES = frozenset({"reader", "writer", "commenter"})

# Drive API v3 base URL
_DRIVE_API = "https://www.googleapis.com/drive/v3/files"


def _parse_share_inputs(
    file_id: Any, to: Any, role: str | None, expires: str | None = None,
) -> tuple[str, list[str], str, str | None] | dict[str, Any]:
    """Validate share's inputs once, for the body and the confirm resolver."""
    if not file_id or not to:
        missing = []
        if not file_id:
            missing.append("file_id")
        if not to:
            missing.append("to (email address)")
        return {"error": True, "kind": "invalid_input",
                "message": f"share requires {' and '.join(missing)}"}

    effective_role = role or "reader"
    if effective_role not in VALID_ROLES:
        return {"error": True, "kind": "invalid_input",
                "message": f"Invalid role '{effective_role}'. Must be one of: {', '.join(sorted(VALID_ROLES))}"}

    # Parse comma-separated emails
    emails = [e.strip() for e in to.split(",") if e.strip()]
    if not emails:
        return {"error": True, "kind": "invalid_input",
                "message": "No valid email addresses in 'to'"}

    norm_expires: str | None = None
    if expires is not None:
        if any(e.lower() in ("anyone", "domain") or e.lower().startswith("domain:") for e in emails):
            return {"error": True, "kind": "invalid_input",
                    "message": "Google Drive supports expirationTime on user/group shares only — not 'anyone' or 'domain'."}
        try:
            norm_expires = normalize_expiration_time(expires)
        except ValueError as e:
            return {"error": True, "kind": "invalid_input", "message": str(e)}

    try:
        validate_drive_id(file_id, "file_id")
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}

    return file_id, emails, effective_role, norm_expires


def do_share(
    file_id: str | None = None,
    to: str | None = None,
    role: str | None = None,
    confirm: bool = False,
    expires: str | None = None,
    answer: ElicitationResult[ConfirmAnswer] | None = None,
    question: GateQuestion | None = None,
    **_kwargs: Any,
) -> DoResult | dict[str, Any]:
    """
    Share a file with one or more people via email (grant, role change, or timed grant).

    Two-step operation: call once without confirm to preview,
    then again with confirm=True to execute.
    """
    parsed = _parse_share_inputs(file_id, to, role, expires=expires)
    if isinstance(parsed, dict):
        return parsed
    file_id, emails, effective_role, norm_expires = parsed

    orphaned = question is not None and question.skipped in (ORPHANED, ORPHANED_UNAVAILABLE)
    verdict = None if orphaned else dialog_verdict(answer)
    try:
        if confirm or verdict is None:
            result = _share_file(file_id, emails, effective_role, confirm, expires=norm_expires)
            if not confirm and isinstance(result, dict):
                result = skipped_preview(result, question)
            return result
        return _share_after_dialog(file_id, emails, effective_role, verdict, expires=norm_expires)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}


def _share_after_dialog(
    file_id: str, emails: list[str], role: str, verdict: ConfirmVerdict,
    *, expires: str | None = None,
) -> DoResult | dict[str, Any]:
    """Act on the client-rendered dialog's answer; share only on an accepted yes."""
    action, detail = verdict
    if action == "accept":
        result = _share_file(file_id, emails, role, True, expires=expires)
        if isinstance(result, DoResult):
            result.cues["confirm_gate"] = accepted_cue(detail, "shared")
        return result
    preview = _share_file(file_id, emails, role, False, expires=expires)
    if not isinstance(preview, dict):  # confirm=False always previews; keeps mypy honest
        return preview
    return unaccepted_preview(preview, verdict, "Nothing was shared")


def share_confirm_message(
    file_id: Any, to: Any, role: str | None, expires: str | None = None,
) -> str | None:
    """The dialog text for an unconfirmed share: the preview's own message."""
    if not isinstance(file_id, str) or not isinstance(to, str):
        return None
    parsed = _parse_share_inputs(file_id, to, role, expires=expires)
    if isinstance(parsed, dict):
        return None
    file_id, emails, effective_role, norm_expires = parsed
    preview = _share_file(file_id, emails, effective_role, False, expires=norm_expires)
    return preview["message"] if isinstance(preview, dict) else None


def share_preview_message(
    file_name: str, emails: list[str], role: str, *, expires: str | None = None,
    role_changes: list[str] | None = None,
) -> str:
    """The preview's words, which are also the dialog's: file, role, recipients, and any role changes."""
    exp_part = f" until {expires}" if expires else ""
    lines = [f"Share '{file_name}' as {role}{exp_part} with:"]
    current = ""
    for email in emails:
        joined = f"{current}, {email}" if current else email
        if current and len(joined) + len(",") > DIALOG_MAX_COLS:  # room for the comma a broken line ends with
            lines.append(current + ",")
            current = email
        else:
            current = joined
    lines.append(current)
    lines.extend(role_changes or ())
    return dialog_lines(lines)


def _existing_permissions_by_email(file_id: str, parents: list[str] | None) -> dict[str, dict[str, Any]]:
    """Best-effort map of lowercase email -> existing permission for role-update/downgrade detection."""
    try:
        perms, _ = list_file_permissions(file_id, parents=parents, resolve_ancestors=False)
    except Exception:
        return {}
    by_email: dict[str, dict[str, Any]] = {}
    for p in perms:
        em = (p.get("email") or "").lower()
        if em and (em not in by_email or not p.get("inherited")):
            by_email[em] = p
    return by_email


_ROLE_RANK = {"reader": 1, "commenter": 2, "writer": 3, "fileOrganizer": 4, "organizer": 5, "owner": 6}


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _share_target(file_id: str) -> tuple[Any, dict[str, Any]]:
    """The client and the file's metadata; a missing login surfaces here as an auth error."""
    client = get_sync_client()
    meta: dict[str, Any] = client.get_json(
        f"{_DRIVE_API}/{file_id}",
        params={"fields": "id,name,webViewLink,parents", "supportsAllDrives": "true"},
    )
    return client, meta


def _share_file(
    file_id: str, emails: list[str], role: str, confirm: bool,
    *, expires: str | None = None,
) -> DoResult | dict[str, Any]:
    """Preview or execute share via permissions create or update (for role changes/downgrades)."""
    client, file_meta = _share_target(file_id)
    file_name = file_meta.get("name", file_id)
    existing = _existing_permissions_by_email(file_id, file_meta.get("parents"))

    if not confirm:
        preview_cues: dict[str, Any] = {
            "confirm_required": (
                "This is a preview. To execute, call again with confirm=True. "
                "Show this to the user and get their approval first."
            ),
        }
        changes: list[str] = []
        dialog_changes: list[str] = []
        for em in emails:
            cur = existing.get(em.lower())
            if cur and cur.get("inherited") and _ROLE_RANK.get(role, 0) < _ROLE_RANK.get(cur.get("role", ""), 0):
                changes.append(
                    f"{em} currently has inherited {cur['role']} access from a parent folder "
                    f"— downgrading to {role} on this child file will not reduce inherited access."
                )
                dialog_changes.append(f"{em} keeps inherited {cur['role']} access from a parent folder.")
            elif cur and not cur.get("inherited") and cur.get("role") != role:
                changes.append(f"{em}: role change {cur['role']} -> {role}")
                dialog_changes.append(f"Changes {em} from {cur['role']} to {role}.")
        if changes:
            preview_cues["role_changes"] = changes
        preview_dict: dict[str, Any] = {
            "preview": True,
            "operation": "share",
            "file_id": file_meta["id"],
            "title": file_name,
            "web_link": file_meta.get("webViewLink", ""),
            "message": share_preview_message(
                file_name, emails, role, expires=expires, role_changes=dialog_changes,
            ),
            "shared_with": emails,
            "role": role,
            "cues": with_identity(preview_cues),
        }
        if expires:
            preview_dict["expires"] = expires
        return preview_dict

    shared_with: list[str] = []
    updated: list[str] = []
    notified: list[str] = []
    for email in emails:
        cur = existing.get(email.lower())
        try:
            if cur and not cur.get("inherited") and cur.get("role") != "owner" and cur.get("id"):
                update_file_permission(file_id, cur["id"], role=role, expiration_time=expires)
                updated.append(f"{email} ({cur.get('role')} -> {role})")
            else:
                _create_permission(client, file_id, email, role, notified, expires=expires)
        except MiseError as e:
            if len(emails) == 1:
                raise
            raise _stopped_part_way(e, email, emails, shared_with, notified) from e
        shared_with.append(email)

    cues: dict[str, Any] = {
        "action": f"Shared with {', '.join(shared_with)} as {role}" + (f" until {expires}" if expires else ""),
        "shared_with": shared_with,
        "role": role,
    }
    if expires:
        cues["expires"] = expires
    if updated:
        cues["updated_permissions"] = updated
    if notified:
        cues["notified"] = notified
        cues["notification_note"] = (
            "Google required a notification email for non-Google accounts. "
            "These recipients received an invite email from Google."
        )

    return DoResult(
        file_id=file_meta["id"],
        title=file_name,
        web_link=file_meta.get("webViewLink", ""),
        operation="share",
        cues=cues,
    )


def _stopped_part_way(
    error: MiseError, email: str, emails: list[str], shared: list[str], notified: list[str],
) -> MiseError:
    """Sort the recipients into done, unsure and untried, so a repeat emails nobody twice."""
    unsure = bool(error.details.get("may_have_landed"))
    untried = emails[len(shared) + 1:]
    parts = [f"Sharing stopped at {email}: {error.message}"]
    if shared:
        parts.append(f"Already shared with {', '.join(shared)}.")
    if notified:
        parts.append(f"Google emailed {', '.join(notified)}.")
    if unsure:
        parts.append(f"{email} may already have access: check the sharing panel before repeating them.")
    if untried:
        parts.append(f"Not tried yet: {', '.join(untried)}.")
    return MiseError(
        error.kind, " | ".join(parts), retryable=False,
        details={**error.details, "shared_with": shared, "not_tried": untried},
    )


@with_retry(max_attempts=3, delay_ms=1000, idempotent=False)
def _create_permission(
    client: Any, file_id: str, email: str, role: str, notified: list[str],
    *, expires: str | None = None,
) -> None:
    """Create a single permission, falling back to notification for non-Google accounts."""
    body: dict[str, Any] = {"type": "user", "role": role, "emailAddress": email}
    if expires:
        body["expirationTime"] = expires
    try:
        client.post_json(
            f"{_DRIVE_API}/{file_id}/permissions",
            json_body=body,
            params={"sendNotificationEmail": "false", "supportsAllDrives": "true"},
        )
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 400 and "invalidSharingRequest" in e.response.text:
            # Non-Google account — requires notification email
            client.post_json(
                f"{_DRIVE_API}/{file_id}/permissions",
                json_body=body,
                params={"sendNotificationEmail": "true", "supportsAllDrives": "true"},
            )
            notified.append(email)
        else:
            raise
