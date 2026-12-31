"""
Deposit unextracted Gmail attachments — .eml rendering (mise-darawa) and
raw=True byte deposits including .zip member listing (mise-helobe).

Split from tools/fetch/gmail.py, which sits at its legacy size baseline.
"""

import io
import zipfile
from email import message_from_bytes
from email.policy import default as default_policy
from pathlib import Path
from typing import Any

from html_convert import html_to_text_with_links
from models import FetchError, FetchResult
from workspace import get_deposit_folder, raw_filename, write_content, write_manifest, write_raw

from .common import _build_cues

_ZIP_MIMES = frozenset({"application/zip", "application/x-zip-compressed", "application/x-zip"})
_ZIP_LIST_CAP = 50


def _render_eml(data: bytes) -> str:
    """Render an attached .eml (message/rfc822) as readable markdown."""
    parsed = message_from_bytes(data, policy=default_policy)
    lines: list[str] = []
    for hdr in ("From", "To", "Cc", "Date", "Subject"):
        val = parsed.get(hdr)
        if val:
            lines.append(f"**{hdr}:** {val}")
    body = ""
    plain_part = parsed.get_body(preferencelist=("plain",))
    if plain_part is not None:
        try:
            body = plain_part.get_content()
        except Exception:
            body = ""
    if not body:
        html_part = parsed.get_body(preferencelist=("html",))
        if html_part is not None:
            try:
                body = html_to_text_with_links(html_part.get_content())
            except Exception:
                body = ""
    if not body and not parsed.is_multipart():
        try:
            body = str(parsed.get_content())
        except Exception:
            body = ""
    header_block = "\n".join(lines)
    return f"{header_block}\n\n{body.strip()}".strip() if header_block else body.strip()


def _zip_members(data: bytes) -> list[str] | None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return zf.namelist()
    except zipfile.BadZipFile:
        return None


def deposit_unextracted_attachment(
    *,
    thread_id: str,
    title: str,
    attachment_name: str,
    mime_type: str,
    data: bytes,
    source_label: str,
    base_path: Path | None,
    raw: bool,
    warnings: list[str],
) -> FetchResult | FetchError:
    """Handle .eml rendering (darawa) and raw=True binary deposits including .zip (helobe)."""
    is_eml = mime_type == "message/rfc822" or attachment_name.lower().endswith(".eml")
    if is_eml:
        folder = get_deposit_folder("eml", title, thread_id, base_path=base_path)
        content_path = write_content(folder, _render_eml(data))
        extra: dict[str, Any] = {"source": source_label, "gmail_thread_id": thread_id, "mime_type": mime_type}
        if raw:
            extra["raw_file"] = write_raw(folder, data, raw_filename(attachment_name)).name
        if warnings:
            extra["warnings"] = warnings
        write_manifest(folder, "eml", title, thread_id, extra=extra)
        cues = _build_cues(folder, warnings=warnings if warnings else None)
        return FetchResult(
            path=str(folder), content_file=str(content_path), format="markdown", type="eml",
            metadata={"title": attachment_name, "source": source_label, "gmail_thread_id": thread_id, "mime_type": mime_type},
            cues=cues,
        )

    if not raw:
        return FetchError(
            kind="extraction_failed",
            message=(
                f"Cannot extract attachment with MIME type: {mime_type}. "
                f"Pass raw=True to deposit the original bytes of '{attachment_name}'."
            ),
        )

    folder = get_deposit_folder("file", title, thread_id, base_path=base_path)
    raw_path = write_raw(folder, data, raw_filename(attachment_name))
    extra = {"source": source_label, "gmail_thread_id": thread_id, "mime_type": mime_type, "raw_file": raw_path.name}
    content_path = raw_path
    is_zip = mime_type.lower() in _ZIP_MIMES or attachment_name.lower().endswith(".zip")
    members = _zip_members(data) if is_zip else None
    if members is not None:
        shown = members[:_ZIP_LIST_CAP]
        listing = "\n".join(f"- {m}" for m in shown)
        if len(members) > _ZIP_LIST_CAP:
            listing += f"\n- ... and {len(members) - _ZIP_LIST_CAP} more"
        content_path = write_content(folder, f"# {attachment_name} ({len(members)} entries)\n\n{listing}\n")
        extra["zip_members"] = shown
    if warnings:
        extra["warnings"] = warnings
    write_manifest(folder, "file", title, thread_id, extra=extra)
    cues = _build_cues(folder, warnings=warnings if warnings else None)
    if members is not None:
        cues["zip_members"] = members[:_ZIP_LIST_CAP]
    return FetchResult(
        path=str(folder), content_file=str(content_path), format="raw", type="file",
        metadata={"title": attachment_name, "source": source_label, "gmail_thread_id": thread_id, "mime_type": mime_type},
        cues=cues,
    )
