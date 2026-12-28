"""
Drive permissions adapter — list, resolve inheritance, update, and revoke (mise-luvoli).

Handles Google Drive API v3 permission quirks verified in workspace-suite:
- Default permissions.list mask drops emailAddress, displayName, domain,
  expirationTime, allowFileDiscovery, and permissionDetails (Quirk 1).
- files.get(fields="permissions") omits permissions on Shared Drive files;
  paginated permissions.list(supportsAllDrives=true) works everywhere (Quirk 10).
- On My Drive, inherited child permissions carry permissionDetails[].inherited=true
  WITHOUT inheritedFrom (Shared-Drive-only). We walk parents (bounded) to name
  the ancestor folder that owns the direct grant (Quirk 11).
- expirationTime requires full RFC 3339 with timezone and works only on
  user/group grants (Quirk 13).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import httpx

from adapters.http_client import get_sync_client
from models import ErrorKind, MiseError
from retry import with_retry

_DRIVE_API = "https://www.googleapis.com/drive/v3/files"

PERMISSION_FIELDS = (
    "nextPageToken,"
    "permissions("
    "id,type,role,emailAddress,displayName,domain,"
    "expirationTime,allowFileDiscovery,deleted,"
    "permissionDetails(permissionType,role,inheritedFrom,inherited)"
    ")"
)

_MAX_ANCESTOR_HOPS = 5
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_expiration_time(expires: str) -> str:
    """Validate and normalize an expiry timestamp to RFC 3339 with timezone.

    Accepts full RFC 3339 with timezone (e.g. '2026-12-31T23:59:59Z' or
    '2026-12-31T18:00:00+00:00') or a bare ISO date ('2026-12-31', expanded
    to end-of-day UTC '2026-12-31T23:59:59Z'). Rejects naive datetimes and
    unparseable strings with a clear teaching error.
    """
    raw = expires.strip()
    if not raw:
        raise ValueError("expires must be an ISO date (YYYY-MM-DD) or RFC 3339 timestamp with timezone.")
    if _DATE_ONLY_RE.match(raw):
        # Validate calendar date (e.g. reject 2026-02-30)
        datetime.fromisoformat(raw)
        return f"{raw}T23:59:59Z"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as e:
        raise ValueError(
            f"Invalid expires value {expires!r} — use RFC 3339 with timezone "
            "(e.g. '2026-12-31T23:59:59Z') or a bare date ('2026-12-31')."
        ) from e
    if dt.tzinfo is None:
        raise ValueError(
            f"Naive timestamp {expires!r} rejected by Drive API — include a timezone "
            "(e.g. '{raw}Z' or '{raw}+00:00') or pass a bare date ('YYYY-MM-DD')."
        )
    return raw


def _parse_permission(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Drive API v3 Permission object into a compact dict."""
    details = raw.get("permissionDetails") or []
    inherited = any(bool(d.get("inherited")) for d in details)
    inherited_from = next(
        (d.get("inheritedFrom") for d in details if d.get("inherited") and d.get("inheritedFrom")),
        None,
    )
    entry: dict[str, Any] = {
        "id": raw.get("id", ""),
        "type": raw.get("type", ""),
        "role": raw.get("role", ""),
        "inherited": inherited,
    }
    if raw.get("emailAddress"):
        entry["email"] = raw["emailAddress"]
    if raw.get("displayName"):
        entry["display_name"] = raw["displayName"]
    if raw.get("domain"):
        entry["domain"] = raw["domain"]
    if raw.get("expirationTime"):
        entry["expiration_time"] = raw["expirationTime"]
    if raw.get("type") in ("anyone", "domain") and "allowFileDiscovery" in raw:
        entry["allow_file_discovery"] = bool(raw["allowFileDiscovery"])
    if inherited_from:
        entry["inherited_from"] = inherited_from
    return entry


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _list_raw_permissions(file_id: str) -> list[dict[str, Any]]:
    """Fetch all permission records for a file via paginated permissions.list."""
    client = get_sync_client()
    out: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        params: dict[str, Any] = {
            "fields": PERMISSION_FIELDS,
            "supportsAllDrives": "true",
            "pageSize": "100",
        }
        if page_token:
            params["pageToken"] = page_token
        resp = client.get_json(f"{_DRIVE_API}/{file_id}/permissions", params=params)
        out.extend(resp.get("permissions") or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return out


def _resolve_inherited_ancestors(
    perms: list[dict[str, Any]], parents: list[str] | None,
) -> None:
    """Resolve missing inherited_from on My Drive by walking up ancestor folders.

    Best-effort: never raises if an ancestor is unreadable or outside visibility.
    """
    unresolved = [
        p for p in perms
        if p.get("inherited") and not p.get("inherited_from") and p.get("role") != "owner"
    ]
    known_ids = {p["inherited_from"] for p in perms if p.get("inherited_from")}
    client = get_sync_client()

    # Name already-known Shared Drive inheritedFrom folders
    name_cache: dict[str, str] = {}
    for anc_id in known_ids:
        try:
            meta = client.get_json(
                f"{_DRIVE_API}/{anc_id}",
                params={"fields": "id,name", "supportsAllDrives": "true"},
            )
            if meta.get("name"):
                name_cache[anc_id] = meta["name"]
        except Exception:
            pass
    for p in perms:
        if p.get("inherited_from") and p["inherited_from"] in name_cache:
            p["inherited_from_name"] = name_cache[p["inherited_from"]]

    if not unresolved or not parents:
        return

    needed_ids = {p["id"] for p in unresolved}
    frontier = list(parents)
    visited: set[str] = set()
    hops = 0

    while frontier and needed_ids and hops < _MAX_ANCESTOR_HOPS:
        hops += 1
        next_frontier: list[str] = []
        for anc_id in frontier:
            if anc_id in visited:
                continue
            visited.add(anc_id)
            try:
                anc_meta = client.get_json(
                    f"{_DRIVE_API}/{anc_id}",
                    params={"fields": "id,name,parents", "supportsAllDrives": "true"},
                )
                anc_perms = _list_raw_permissions(anc_id)
            except Exception:
                continue

            anc_name = anc_meta.get("name", "")
            for raw_p in anc_perms:
                pid = raw_p.get("id", "")
                if pid not in needed_ids:
                    continue
                details = raw_p.get("permissionDetails") or []
                is_still_inherited = any(bool(d.get("inherited")) for d in details)
                if not is_still_inherited:
                    for target in unresolved:
                        if target["id"] == pid:
                            target["inherited_from"] = anc_id
                            if anc_name:
                                target["inherited_from_name"] = anc_name
                    needed_ids.discard(pid)

            for parent_id in anc_meta.get("parents") or []:
                if parent_id not in visited:
                    next_frontier.append(parent_id)
        frontier = next_frontier


def list_file_permissions(
    file_id: str,
    *,
    parents: list[str] | None = None,
    resolve_ancestors: bool = True,
) -> tuple[list[dict[str, Any]], str | None]:
    """List normalized permissions on a Drive file, including inheritance source.

    Returns (permissions, unavailable_note). On viewer-only 403, returns
    ([], reason) so callers report honestly instead of claiming an empty list.
    """
    try:
        raw_perms = _list_raw_permissions(file_id)
    except MiseError as e:
        if e.kind is ErrorKind.PERMISSION_DENIED:
            return [], (
                "Permissions could not be listed (your access level on this file "
                "hides the full sharing list)."
            )
        raise

    perms = [_parse_permission(p) for p in raw_perms if not p.get("deleted")]
    if resolve_ancestors and any(p.get("inherited") and p.get("role") != "owner" for p in perms):
        try:
            _resolve_inherited_ancestors(perms, parents)
        except Exception:
            pass
    return perms, None


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def update_file_permission(
    file_id: str,
    permission_id: str,
    *,
    role: str,
    expiration_time: str | None = None,
) -> dict[str, Any]:
    """Update an existing direct permission (upgrade, downgrade, or expiry)."""
    client = get_sync_client()
    body: dict[str, Any] = {"role": role}
    if expiration_time is not None:
        body["expirationTime"] = expiration_time
    return client.patch_json(
        f"{_DRIVE_API}/{file_id}/permissions/{permission_id}",
        json_body=body,
        params={
            "supportsAllDrives": "true",
            "fields": "id,type,role,emailAddress,displayName,domain,expirationTime",
        },
    )


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def delete_file_permission(file_id: str, permission_id: str) -> None:
    """Revoke a direct permission on a Drive file."""
    client = get_sync_client()
    try:
        client.delete(
            f"{_DRIVE_API}/{file_id}/permissions/{permission_id}",
            params={"supportsAllDrives": "true"},
        )
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 403 and "inherited" in e.response.text.lower():
            raise MiseError(
                ErrorKind.PERMISSION_DENIED,
                "Cannot revoke an inherited permission directly on a child file — "
                "revoke it on the parent folder that owns the share, or enable "
                "limited access (inheritedPermissionsDisabled) on the child.",
                details={"file_id": file_id, "permission_id": permission_id, "inherited": True},
            ) from e
        raise
