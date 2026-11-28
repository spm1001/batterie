"""
Move operation — move files between Drive folders.

Uses Drive API's addParents/removeParents on files().update().
Single-parent enforcement: removes existing parents, adds destination.
Supports batch: pass a list of file_ids to move multiple files in one call.

Uses httpx via MiseSyncClient (Phase 1 migration).
"""

from typing import Any

from adapters.http_client import get_sync_client
from models import DoResult, MiseError, ErrorKind
from retry import with_retry
from validation import validate_drive_id


# Drive API v3 base URL
_DRIVE_API = "https://www.googleapis.com/drive/v3/files"


def do_move(
    file_id: str | list[str] | None = None,
    folder_id: str | None = None,
    destination_folder_id: str | None = None,
) -> DoResult | dict[str, Any]:
    """
    Move file(s) to a different Drive folder.

    Enforces single-parent: removes all current parents, adds destination.
    Works with Shared Drives.

    When file_id is a list, moves each file sequentially and returns a
    batch summary with per-file results.

    Args:
        file_id: The file(s) to move — single ID or list of IDs
        folder_id: Target folder ID — the canonical name, shared with do(create)
        destination_folder_id: Deprecated alias for folder_id; still accepted

    Returns:
        DoResult on single success, batch summary dict on list input,
        error dict on failure
    """
    # folder_id is canonical; destination_folder_id is the kept-working alias.
    # Both given and different is ambiguous — refuse rather than let one win
    # silently (mise-tijeko: 8/8 callers preferred refusal, and all 8 said
    # either silent winner would cost the tool their trust).
    if folder_id and destination_folder_id and folder_id != destination_folder_id:
        return {"error": True, "kind": "invalid_input",
                "message": f"folder_id='{folder_id}' and destination_folder_id="
                           f"'{destination_folder_id}' name different folders — "
                           "nothing was moved. Pass folder_id alone "
                           "(destination_folder_id is its deprecated alias)."}
    folder_id = folder_id or destination_folder_id
    if not file_id or not folder_id:
        missing = []
        if not file_id:
            missing.append("file_id")
        if not folder_id:
            missing.append("folder_id")
        return {"error": True, "kind": "invalid_input",
                "message": f"move requires {' and '.join(missing)}"}

    # Validate the destination once, under the canonical name, for both paths
    try:
        validate_drive_id(folder_id, "folder_id")
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}

    # Batch path
    if isinstance(file_id, list):
        return _do_batch_move(file_id, folder_id)

    # Single path
    try:
        validate_drive_id(file_id, "file_id")
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}
    try:
        return _move_file(file_id, folder_id)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}


def _get_dest_meta(destination_folder_id: str) -> dict[str, Any]:
    """Fetch destination metadata and assert it is a folder. Raises MiseError if not."""
    client = get_sync_client()
    dest_meta = client.get_json(
        f"{_DRIVE_API}/{destination_folder_id}",
        params={"fields": "mimeType,name,driveId", "supportsAllDrives": "true"},
    )
    if dest_meta.get("mimeType") != "application/vnd.google-apps.folder":
        dest_name = dest_meta.get("name", destination_folder_id)
        raise MiseError(
            ErrorKind.INVALID_INPUT,
            f"Destination '{dest_name}' ({destination_folder_id}) is not a folder "
            f"(type: {dest_meta.get('mimeType', 'unknown')})",
        )
    return dest_meta


def _do_batch_move(
    file_ids: list[str], destination_folder_id: str,
) -> dict[str, Any]:
    """Move multiple files, collecting per-file results."""
    # Validate all IDs upfront
    try:
        validate_drive_id(destination_folder_id, "destination_folder_id")
        for i, fid in enumerate(file_ids):
            validate_drive_id(fid, f"file_id[{i}]")
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}

    # Validate destination is a folder once — not per file
    try:
        dest_meta = with_retry(idempotent=True)(_get_dest_meta)(destination_folder_id)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}

    results: list[dict[str, Any]] = []
    succeeded = 0
    failed = 0

    for fid in file_ids:
        try:
            r = _move_file(fid, destination_folder_id, dest_meta)
            results.append({"file_id": r.file_id, "title": r.title, "ok": True})
            succeeded += 1
        except MiseError as e:
            results.append({"file_id": fid, "ok": False, "error": e.message})
            failed += 1

    return {
        "operation": "move",
        "batch": True,
        "total": len(file_ids),
        "succeeded": succeeded,
        "failed": failed,
        "destination_folder_id": destination_folder_id,
        "results": results,
    }


def _move_file(
    file_id: str,
    destination_folder_id: str,
    dest_meta: dict[str, Any] | None = None,
) -> DoResult:
    """Move via addParents/removeParents on files().update().

    The parents are read ONCE, outside the PATCH's retries: previous_parents
    is the only undo record, and a re-read after a PATCH that landed before
    its 503 would report the destination itself as the origin (essayeur,
    2026-10-24). With the original parents fixed, a retried PATCH sends the
    same add/remove and lands in the same state.
    """
    dest_meta, current_parents = _read_move_state(file_id, destination_folder_id, dest_meta)
    origin = [p for p in current_parents if p != destination_folder_id]
    try:
        updated = _patch_parents(file_id, destination_folder_id, origin)
    except MiseError as e:
        raise _folder_into_shared_drive(e, file_id, dest_meta) or e

    cues: dict[str, Any] = {
        "destination_folder": dest_meta.get("name", destination_folder_id),
        "destination_folder_id": destination_folder_id,
        "previous_parents": origin,
    }
    if current_parents and not origin:
        cues["already_in_destination"] = (
            "The file was already in the destination before this call — an "
            "earlier attempt likely landed — so its original parents are unknown."
        )
    return DoResult(
        file_id=updated["id"],
        title=updated.get("name", ""),
        web_link=updated.get("webViewLink", ""),
        operation="move",
        cues=cues,
    )


def _folder_into_shared_drive(e: MiseError, file_id: str, dest_meta: dict[str, Any]) -> MiseError | None:
    """Drive's bare 403 for a My Drive FOLDER moved into a Shared Drive, with the recipe that works.

    Translated after Google refuses, not pre-empted, so the day Drive allows
    it this stops firing by itself (mise-en-space-vogoro, 11 Sep 2026).
    """
    source = dest_meta.get("_source", {})
    if (e.kind is not ErrorKind.PERMISSION_DENIED or "shared drive" not in e.message.lower() or not dest_meta.get("driveId")
            or source.get("mimeType") != "application/vnd.google-apps.folder" or source.get("driveId")):
        return None
    dest = dest_meta.get("name", "the destination")
    return MiseError(ErrorKind.PERMISSION_DENIED, (
        f"Drive won't move a My Drive folder ('{source.get('name', file_id)}') into a Shared Drive "
        f"('{dest}'). The recipe that works: do(operation='create', doc_type='folder', title=…, "
        f"folder_id=<the Shared Drive folder>) to rebuild the folder there, then do(operation='move', "
        f"file_id=[…its files…], folder_id=<the new folder>), one level at a time; files move fine. "
        f"(Google said: {e.message})"))


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _read_move_state(
    file_id: str, destination_folder_id: str, dest_meta: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    """Destination check (when not done by the caller) and the file's current parents."""
    if dest_meta is None:
        dest_meta = _get_dest_meta(destination_folder_id)
    current = get_sync_client().get_json(
        f"{_DRIVE_API}/{file_id}",
        params={"fields": "id,name,parents,webViewLink,mimeType,driveId", "supportsAllDrives": "true"},
    )
    parents: list[str] = current.get("parents", [])
    return dest_meta | {"_source": current}, parents


# Idempotent: the parents to remove are fixed before the first attempt, so a
# repeat sends the same add/remove and lands in the same state
@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _patch_parents(file_id: str, destination_folder_id: str, remove: list[str]) -> dict[str, Any]:
    params: dict[str, Any] = {
        "addParents": destination_folder_id,
        "fields": "id,name,parents,webViewLink",
        "supportsAllDrives": "true",
    }
    if remove:
        params["removeParents"] = ",".join(remove)
    updated: dict[str, Any] = get_sync_client().patch_json(f"{_DRIVE_API}/{file_id}", params=params)
    return updated
