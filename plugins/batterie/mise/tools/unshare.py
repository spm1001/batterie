"""
Unshare operation — revoke Drive permissions behind the confirm gate (Promise 7 / mise-luvoli).

Supports revoking:
- Specific email addresses (comma-separated)
- Public link shares: to="anyone"
- Domain-wide shares: to="domain" or to="domain:example.com"
- Raw Drive permission IDs

Honest about inherited permissions (Quirk 11): Drive returns HTTP 403 when
deleting an inherited grant on a child file. We detect inheritance up front,
name the ancestor folder that owns the direct grant, and refuse cleanly rather
than letting a blind DELETE fail mysteriously.
"""

from __future__ import annotations

from typing import Any

from mcp.server.elicitation import ElicitationResult

from adapters.drive_permissions import delete_file_permission, list_file_permissions
from adapters.http_client import get_sync_client
from cues_util import with_identity
from models import DoResult, MiseError
from retry import with_retry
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
from validation import validate_drive_id

_DRIVE_API = "https://www.googleapis.com/drive/v3/files"


def _parse_unshare_inputs(
    file_id: Any, to: Any,
) -> tuple[str, list[str]] | dict[str, Any]:
    if not file_id or not to:
        missing = [k for k, v in (("file_id", file_id), ("to (email, 'anyone', 'domain', or permission id)", to)) if not v]
        return {"error": True, "kind": "invalid_input", "message": f"unshare requires {' and '.join(missing)}"}

    targets = [t.strip() for t in str(to).split(",") if t.strip()]
    if not targets:
        return {"error": True, "kind": "invalid_input", "message": "No valid target in 'to'"}

    try:
        validate_drive_id(file_id, "file_id")
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}

    return file_id, targets


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _unshare_target(file_id: str) -> dict[str, Any]:
    client = get_sync_client()
    return client.get_json(
        f"{_DRIVE_API}/{file_id}",
        params={"fields": "id,name,webViewLink,parents", "supportsAllDrives": "true"},
    )


def _match_permission(target: str, perms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Match a caller target string against normalized Drive permissions."""
    low = target.lower()
    if low in ("anyone", "anyonewithlink", "public"):
        return [p for p in perms if p.get("type") == "anyone"]
    if low == "domain":
        return [p for p in perms if p.get("type") == "domain"]
    if low.startswith("domain:"):
        dom = low.split(":", 1)[1].strip()
        return [p for p in perms if p.get("type") == "domain" and (p.get("domain") or "").lower() == dom]
    matches = [p for p in perms if (p.get("email") or "").lower() == low]
    if matches:
        return matches
    return [p for p in perms if p.get("id") == target]


def _perm_label(p: dict[str, Any]) -> str:
    if p.get("type") == "anyone":
        return f"anyone with the link ({p.get('role')})"
    if p.get("type") == "domain":
        return f"domain:{p.get('domain', '')} ({p.get('role')})"
    who = p.get("email") or p.get("display_name") or p.get("id")
    return f"{who} ({p.get('role')})"


def _ancestor_desc(p: dict[str, Any]) -> str:
    anc_id = p.get("inherited_from")
    anc_name = p.get("inherited_from_name")
    if anc_name and anc_id:
        return f"parent folder '{anc_name}' ({anc_id})"
    if anc_id:
        return f"ancestor folder '{anc_id}'"
    return "an ancestor folder"


def _unshare_preview_message(file_name: str, labels: list[str]) -> str:
    lines = [f"Revoke access to '{file_name}' from:"]
    current = ""
    for lbl in labels:
        joined = f"{current}, {lbl}" if current else lbl
        if current and len(joined) + 1 > DIALOG_MAX_COLS:
            lines.append(current + ",")
            current = lbl
        else:
            current = joined
    lines.append(current)
    return dialog_lines(lines)


def do_unshare(
    file_id: str | None = None,
    to: str | None = None,
    confirm: bool = False,
    answer: ElicitationResult[ConfirmAnswer] | None = None,
    question: GateQuestion | None = None,
    **_kwargs: Any,
) -> DoResult | dict[str, Any]:
    """Revoke one or more Drive permissions (preview first, confirm=True executes)."""
    parsed = _parse_unshare_inputs(file_id, to)
    if isinstance(parsed, dict):
        return parsed
    file_id, targets = parsed

    orphaned = question is not None and question.skipped in (ORPHANED, ORPHANED_UNAVAILABLE)
    verdict = None if orphaned else dialog_verdict(answer)
    try:
        if confirm or verdict is None:
            result = _unshare_file(file_id, targets, confirm)
            if not confirm and isinstance(result, dict):
                result = skipped_preview(result, question)
            return result
        return _unshare_after_dialog(file_id, targets, verdict)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}


def _unshare_after_dialog(
    file_id: str, targets: list[str], verdict: ConfirmVerdict,
) -> DoResult | dict[str, Any]:
    action, detail = verdict
    if action == "accept":
        result = _unshare_file(file_id, targets, True)
        if isinstance(result, DoResult):
            result.cues["confirm_gate"] = accepted_cue(detail, "revoked")
        return result
    preview = _unshare_file(file_id, targets, False)
    if not isinstance(preview, dict):
        return preview
    return unaccepted_preview(preview, verdict, "Nothing was revoked")


def unshare_confirm_message(file_id: Any, to: Any) -> str | None:
    """Dialog text for an unconfirmed unshare."""
    if not isinstance(file_id, str) or not isinstance(to, str):
        return None
    parsed = _parse_unshare_inputs(file_id, to)
    if isinstance(parsed, dict):
        return None
    fid, targets = parsed
    preview = _unshare_file(fid, targets, False)
    if isinstance(preview, dict) and preview.get("preview"):
        return preview["message"]
    return None


def _unshare_file(
    file_id: str, targets: list[str], confirm: bool,
) -> DoResult | dict[str, Any]:
    file_meta = _unshare_target(file_id)
    file_name = file_meta.get("name", file_id)
    perms, unavailable = list_file_permissions(file_id, parents=file_meta.get("parents"))
    if unavailable:
        return {"error": True, "kind": "permission_denied", "message": unavailable}

    removable: list[dict[str, Any]] = []
    inherited_hits: list[dict[str, Any]] = []
    owner_hits: list[str] = []
    not_found: list[str] = []
    seen_ids: set[str] = set()

    for target in targets:
        matches = _match_permission(target, perms)
        if not matches:
            not_found.append(target)
            continue
        for p in matches:
            if p["id"] in seen_ids:
                continue
            seen_ids.add(p["id"])
            if p.get("role") == "owner":
                owner_hits.append(_perm_label(p))
            elif p.get("inherited"):
                inherited_hits.append(p)
            else:
                removable.append(p)

    # Pure refusal cases — explain clearly rather than sending a broken preview/DELETE
    if not removable:
        reasons: list[str] = []
        for p in inherited_hits:
            reasons.append(
                f"{_perm_label(p)} is inherited from {_ancestor_desc(p)} and cannot be "
                "removed on this child file — revoke it on that folder instead."
            )
        if owner_hits:
            reasons.append(f"Cannot remove file owner: {', '.join(owner_hits)}.")
        if not_found:
            reasons.append(f"No matching permission found on '{file_name}' for: {', '.join(not_found)}.")
        return {
            "error": True,
            "kind": "permission_denied" if inherited_hits else "not_found",
            "message": " ".join(reasons) or f"No removable permissions matched on '{file_name}'.",
        }

    labels = [_perm_label(p) for p in removable]
    warnings: list[str] = []
    for p in inherited_hits:
        warnings.append(
            f"Skipped {_perm_label(p)}: inherited from {_ancestor_desc(p)} "
            "(revoke it on that folder instead)."
        )
    if owner_hits:
        warnings.append(f"Skipped owner(s): {', '.join(owner_hits)}.")
    if not_found:
        warnings.append(f"Not currently shared with: {', '.join(not_found)}.")

    if not confirm:
        cues: dict[str, Any] = {
            "confirm_required": (
                "This is a preview. To revoke access, call again with confirm=True "
                "after the user approves."
            ),
        }
        if warnings:
            cues["warnings"] = warnings
        return {
            "preview": True,
            "operation": "unshare",
            "file_id": file_meta["id"],
            "title": file_name,
            "web_link": file_meta.get("webViewLink", ""),
            "message": _unshare_preview_message(file_name, labels),
            "revoking": labels,
            "cues": with_identity(cues),
        }

    revoked: list[str] = []
    for idx, p in enumerate(removable):
        lbl = _perm_label(p)
        try:
            delete_file_permission(file_id, p["id"])
        except MiseError as e:
            if len(removable) == 1:
                raise
            untried = [_perm_label(x) for x in removable[idx + 1:]]
            parts = [f"Revoking stopped at {lbl}: {e.message}"]
            if revoked:
                parts.append(f"Already revoked: {', '.join(revoked)}.")
            if untried:
                parts.append(f"Not tried yet: {', '.join(untried)}.")
            raise MiseError(
                e.kind, " | ".join(parts), retryable=False,
                details={"revoked": revoked, "not_tried": untried},
            ) from e
        revoked.append(lbl)

    res_cues: dict[str, Any] = {
        "action": f"Revoked access from {', '.join(revoked)}",
        "revoked": revoked,
    }
    if warnings:
        res_cues["warnings"] = warnings

    return DoResult(
        file_id=file_meta["id"],
        title=file_name,
        web_link=file_meta.get("webViewLink", ""),
        operation="unshare",
        cues=res_cues,
    )
