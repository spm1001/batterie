"""
Drive revision-history fetch handler (Promise 12 / mise-jugise).

Supports both:
- fetch(file_id, revisions=True): lists all revisions (revisions.md + revisions.json)
  and, for compact histories (<= 5 revisions), exports snapshots into revisions/
  so small multi-revision diffs are one call away without risking 429s on huge histories.
- fetch(file_id, revisions="<rev_id>"): fetches that exact past revision's content
  as content.<ext>, alongside revisions.md metadata.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import orjson

from adapters.drive_revisions import (
    export_revision_content,
    format_revisions_markdown,
    list_file_revisions,
)
from models import FetchError, FetchResult
from tools.fetch.common import _build_cues, add_file_provenance
from workspace import get_deposit_folder, write_content, write_manifest

# Auto-export snapshots when revisions=True only for small histories so a
# 200-revision deck never burns rate-limit quota automatically.
_AUTO_EXPORT_MAX_REVISIONS = 5


def _rev_author(rev: dict[str, Any]) -> str:
    lmu = rev.get("lastModifyingUser") or {}
    return lmu.get("displayName") or lmu.get("emailAddress") or "Unknown"


def fetch_drive_revisions(
    file_id: str,
    title: str,
    metadata: dict[str, Any],
    *,
    revisions: bool | str,
    base_path: Path | None = None,
) -> FetchResult | FetchError:
    """List revisions or deposit a specific past revision of a Drive file."""
    mime_type = metadata.get("mimeType", "")
    revs = list_file_revisions(file_id)
    warnings: list[str] = []

    # Compact machine-readable index
    rev_index = [
        {
            "id": str(r.get("id", "")),
            "modified_time": r.get("modifiedTime"),
            "author": _rev_author(r),
            "email": (r.get("lastModifyingUser") or {}).get("emailAddress"),
            "keep_forever": r.get("keepForever"),
            "size": r.get("size"),
            "exportable": bool(r.get("exportLinks")) or not mime_type.startswith("application/vnd.google-apps."),
        }
        for r in revs
    ]

    # Specific revision requested: fetch(file_id, revisions="1")
    if isinstance(revisions, str):
        target_id = revisions.strip()
        target = next((r for r in revs if str(r.get("id")) == target_id), None)
        if target is None:
            avail = ", ".join(str(r.get("id")) for r in revs[:10])
            suffix = f" Available: {avail}" if avail else " (0 revisions visible — edit access is required)."
            return FetchError(
                kind="not_found",
                message=f"Revision '{target_id}' not found on '{title}'.{suffix}",
                file_id=file_id,
                name=title,
            )

        folder = get_deposit_folder("revision", f"{title} rev {target_id}", file_id, base_path=base_path)
        (folder / "revisions.json").write_bytes(orjson.dumps(rev_index, option=orjson.OPT_INDENT_2))
        text, ext = export_revision_content(file_id, target, mime_type)
        content_filename = f"content.{ext}"
        content_path = write_content(folder, text, filename=content_filename)
        rev_md = format_revisions_markdown(
            title, file_id, mime_type, revs, deposited_files={target_id: content_filename},
        )
        write_content(folder, rev_md, filename="revisions.md")

        extra: dict[str, Any] = {
            "revision_id": target_id,
            "revision_modified_time": target.get("modifiedTime"),
            "revision_author": _rev_author(target),
            "revision_count": len(revs),
        }
        add_file_provenance(extra, metadata)
        write_manifest(folder, "revision", title, file_id, extra=extra)

        cues = _build_cues(folder, warnings=warnings)
        cues["revision_id"] = target_id
        cues["revision_modified_time"] = target.get("modifiedTime")
        cues["revision_author"] = _rev_author(target)
        cues["revision_count"] = len(revs)
        out_fmt = "csv" if ext == "csv" else ("markdown" if ext == "md" else "text")
        return FetchResult(
            path=str(folder),
            content_file=str(content_path),
            format=out_fmt,
            type="revision",
            metadata={"title": title, "revision_id": target_id, "revision_count": len(revs)},
            cues=cues,
        )

    # Listing mode: fetch(file_id, revisions=True)
    folder = get_deposit_folder("revisions", title, file_id, base_path=base_path)
    (folder / "revisions.json").write_bytes(orjson.dumps(rev_index, option=orjson.OPT_INDENT_2))
    deposited: dict[str, str] = {}
    if 0 < len(revs) <= _AUTO_EXPORT_MAX_REVISIONS:
        rev_dir = folder / "revisions"
        rev_dir.mkdir(parents=True, exist_ok=True)
        for r in revs:
            rid = str(r.get("id", ""))
            try:
                text, ext = export_revision_content(file_id, r, mime_type)
                rel = f"revisions/rev_{rid}.{ext}"
                (folder / rel).write_text(text, encoding="utf-8")
                deposited[rid] = rel
            except Exception as e:
                warnings.append(f"Could not export revision {rid}: {e}")
    elif not revs:
        warnings.append(
            "0 revisions returned — revision history requires edit access on Drive; "
            "view-only callers receive an empty list rather than an error."
        )

    rev_md = format_revisions_markdown(title, file_id, mime_type, revs, deposited_files=deposited)
    content_path = write_content(folder, rev_md, filename="revisions.md")

    extra = {
        "revision_count": len(revs),
        "revisions_deposited": deposited,
    }
    add_file_provenance(extra, metadata)
    write_manifest(folder, "revisions", title, file_id, extra=extra)

    cues = _build_cues(folder, warnings=warnings)
    cues["revision_count"] = len(revs)
    if deposited:
        cues["revisions_deposited"] = deposited
    if revs:
        cues["revisions_hint"] = (
            "Pass revisions='<id>' to fetch any specific past revision as content.md/csv. "
            "Note: Google merges/skips revision numbers on native Docs/Sheets/Slides."
        )

    return FetchResult(
        path=str(folder),
        content_file=str(content_path),
        format="markdown",
        type="revisions",
        metadata={"title": title, "revision_count": len(revs)},
        cues=cues,
    )
