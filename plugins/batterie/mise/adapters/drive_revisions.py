"""
Drive revisions adapter — list revision history & export past revisions (mise-jugise).

Handles Drive API v3 revision quirks (workspace-suite drive/QUIRKS.md):
- Default revisions.list mask drops lastModifyingUser and exportLinks (Quirk 1).
- Native Google Docs/Sheets/Slides merge and skip revision IDs, so an absent
  editor may still have edited; Named Versions have no API and keepForever is
  silently ignored on native Workspace files (Quirk 14).
- Reader-only callers can receive 0 revisions instead of an error; callers cue
  that as requiring edit access rather than claiming no history.
- Consecutive revision exports can hit HTTP 429; backed off explicitly.
"""

from __future__ import annotations

import csv
import io
import time
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

import httpx

from adapters.drive import (
    GOOGLE_DOC_MIME,
    GOOGLE_SHEET_MIME,
    GOOGLE_SLIDES_MIME,
    is_google_workspace_file,
    is_text_mime,
)
from adapters.http_client import get_sync_client
from models import ErrorKind, MiseError
from retry import with_retry

_DRIVE_API = "https://www.googleapis.com/drive/v3/files"

REVISION_FIELDS = (
    "nextPageToken,"
    "revisions("
    "id,mimeType,modifiedTime,keepForever,size,exportLinks,"
    "lastModifyingUser(displayName,emailAddress)"
    ")"
)


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def list_file_revisions(file_id: str) -> list[dict[str, Any]]:
    """List all revisions of a Drive file with author and exportLinks metadata."""
    client = get_sync_client()
    revisions: list[dict[str, Any]] = []
    page_token: str | None = None

    while True:
        params: dict[str, Any] = {
            "fields": REVISION_FIELDS,
            "pageSize": "100",
            "supportsAllDrives": "true",
        }
        if page_token:
            params["pageToken"] = page_token
        resp = client.get_json(f"{_DRIVE_API}/{file_id}/revisions", params=params)
        revisions.extend(resp.get("revisions") or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return revisions


def _follow_google_redirect(location: str, client: Any) -> bytes:
    """Follow a Google exportLink 30x redirect safely (google.com / googleusercontent.com only)."""
    from urllib.parse import urlparse

    host = (urlparse(location).hostname or "").lower()
    if not host.endswith((".google.com", ".googleusercontent.com")):
        raise MiseError(ErrorKind.INVALID_INPUT, f"Refusing unexpected redirect host: {host}")
    r = httpx.get(location, headers=client._auth_headers(), follow_redirects=True, timeout=60)
    r.raise_for_status()
    return r.content


def _get_bytes_with_429_backoff(url: str, *, params: dict[str, Any] | None = None) -> bytes:
    """GET bytes from a revision export link or alt=media with 30x redirect + 429 backoff."""
    client = get_sync_client()
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            return client.get_bytes(url, params=params)
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status in (301, 302, 303, 307, 308) and e.response.headers.get("location"):
                try:
                    return _follow_google_redirect(e.response.headers["location"], client)
                except httpx.HTTPStatusError as r_exc:
                    e = r_exc
                    status = e.response.status_code
            if status == 429 and attempt < 3:
                retry_after = e.response.headers.get("Retry-After")
                wait_s = float(retry_after) if retry_after and retry_after.isdigit() else 5.0 * (attempt + 1)
                time.sleep(min(wait_s, 30.0))
                last_exc = e
                continue
            raise
    raise MiseError(ErrorKind.RATE_LIMITED, f"Revision export rate-limited: {last_exc}")


def _xlsx_bytes_to_csv_sections(xlsx_bytes: bytes) -> str:
    """Pure-stdlib XLSX → multi-sheet CSV converter (no openpyxl dependency)."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        names = set(zf.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("s:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['s']}}}t")))

        # Map sheet titles to worksheet XML paths via workbook.xml + rels
        sheet_entries: list[tuple[str, str]] = []
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rel_map = {
                el.attrib.get("Id", ""): el.attrib.get("Target", "")
                for el in rels_root
            }
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            for sh in wb_root.findall(".//s:sheet", ns):
                title = sh.attrib.get("name", "Sheet")
                rid = sh.attrib.get(f"{{{r_ns}}}id", "")
                target = rel_map.get(rid, "").lstrip("/")
                path = target if target.startswith("xl/") else f"xl/{target}"
                if path in names:
                    sheet_entries.append((title, path))

        if not sheet_entries:
            ws_paths = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            sheet_entries = [(f"Sheet {i + 1}", p) for i, p in enumerate(ws_paths)]

        sections: list[str] = []
        for title, path in sheet_entries:
            ws_root = ET.fromstring(zf.read(path))
            buf = io.StringIO()
            writer = csv.writer(buf, lineterminator="\n")
            for row in ws_root.findall(".//s:sheetData/s:row", ns):
                cells: list[str] = []
                for c in row.findall("s:c", ns):
                    ctype = c.attrib.get("t", "")
                    v_el = c.find("s:v", ns)
                    v_text = v_el.text if v_el is not None and v_el.text is not None else ""
                    if ctype == "s" and v_text.isdigit():
                        idx = int(v_text)
                        cells.append(shared[idx] if idx < len(shared) else "")
                    elif ctype == "inlineStr":
                        cells.append("".join(t.text or "" for t in c.iter(f"{{{ns['s']}}}t")))
                    else:
                        cells.append(v_text)
                writer.writerow(cells)
            sections.append(f"=== Sheet: {title} ===\n{buf.getvalue().rstrip()}")
        return "\n\n".join(sections) + ("\n" if sections else "")


def export_revision_content(
    file_id: str,
    rev: dict[str, Any],
    file_mime_type: str,
) -> tuple[str, str]:
    """Fetch a single past revision's text content. Returns (text, extension)."""
    rev_id = rev["id"]
    links: dict[str, str] = rev.get("exportLinks") or {}

    if file_mime_type == GOOGLE_DOC_MIME:
        for mime, ext in (
            ("text/markdown", "md"),
            ("text/x-markdown", "md"),
            ("text/plain", "txt"),
        ):
            if mime in links:
                data = _get_bytes_with_429_backoff(links[mime])
                return data.decode("utf-8", errors="replace"), ext
        raise MiseError(
            ErrorKind.NOT_FOUND,
            f"Revision {rev_id} has no markdown or plain-text export link.",
        )

    if file_mime_type == GOOGLE_SHEET_MIME:
        xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if xlsx_mime in links:
            data = _get_bytes_with_429_backoff(links[xlsx_mime])
            return _xlsx_bytes_to_csv_sections(data), "csv"
        if "text/csv" in links:
            data = _get_bytes_with_429_backoff(links["text/csv"])
            return data.decode("utf-8", errors="replace"), "csv"
        raise MiseError(ErrorKind.NOT_FOUND, f"Revision {rev_id} has no spreadsheet export link.")

    if file_mime_type == GOOGLE_SLIDES_MIME:
        if "text/plain" in links:
            data = _get_bytes_with_429_backoff(links["text/plain"])
            return data.decode("utf-8", errors="replace"), "txt"
        raise MiseError(ErrorKind.NOT_FOUND, f"Revision {rev_id} has no plain-text export link.")

    if is_google_workspace_file(file_mime_type):
        for mime, ext in (("text/markdown", "md"), ("text/plain", "txt")):
            if mime in links:
                data = _get_bytes_with_429_backoff(links[mime])
                return data.decode("utf-8", errors="replace"), ext
        raise MiseError(
            ErrorKind.INVALID_INPUT,
            f"Revision export is not supported for {file_mime_type}.",
        )

    # Non-native file: download revision bytes directly
    data = _get_bytes_with_429_backoff(
        f"{_DRIVE_API}/{file_id}/revisions/{rev_id}",
        params={"alt": "media", "supportsAllDrives": "true"},
    )
    if is_text_mime(file_mime_type) or file_mime_type in ("application/sql", "application/yaml"):
        return data.decode("utf-8", errors="replace"), "txt"
    return (
        f"(Binary revision {rev_id} — {len(data)} bytes of {file_mime_type}.)",
        "txt",
    )


def format_revisions_markdown(
    title: str,
    file_id: str,
    mime_type: str,
    revisions: list[dict[str, Any]],
    *,
    deposited_files: dict[str, str] | None = None,
) -> str:
    """Render revision history as readable markdown with Google Drive caveats."""
    lines = [f"# Revision History: {title}", "", f"- **File ID:** `{file_id}`", f"- **Type:** `{mime_type}`", f"- **Revisions listed:** {len(revisions)}", ""]

    if not revisions:
        lines.append(
            "> **Note:** Google Drive returned 0 revisions. On Drive this usually means "
            "view-only or comment-only access (revision history requires edit access), "
            "not that the file has no history."
        )
        lines.append("")
        return "\n".join(lines)

    if is_google_workspace_file(mime_type):
        lines.append(
            "> **Drive caveat:** Google merges and skips revision numbers on native "
            "Docs/Sheets/Slides, so an absent editor may still have edited. Named Versions "
            "have no API, and `keepForever` is silently ignored on native files."
        )
        lines.append("")

    header = "| Revision | Modified (UTC) | Editor | Snapshot |"
    sep = "| --- | --- | --- | --- |"
    lines.extend([header, sep])

    dep = deposited_files or {}
    for r in revisions:
        rid = str(r.get("id", ""))
        mod = r.get("modifiedTime", "")
        lmu = r.get("lastModifyingUser") or {}
        name = lmu.get("displayName") or ""
        email = lmu.get("emailAddress") or ""
        who = f"{name} ({email})" if name and email else (name or email or "Unknown")
        snap = f"`{dep[rid]}`" if rid in dep else f"fetch with `revisions='{rid}'`"
        lines.append(f"| `{rid}` | {mod} | {who} | {snap} |")

    lines.append("")
    return "\n".join(lines)
