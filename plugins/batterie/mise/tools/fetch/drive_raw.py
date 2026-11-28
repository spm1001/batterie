"""
raw=True on a Drive file — the original bytes, deposited (mise-en-space-lasali).

Until this module raw= was Gmail-only, so a Drive binary mise cannot extract
(an SPSS .sav, a zip, an .ipynb) had no supported route to its bytes: fetch
said `unsupported_type` and sessions hand-rolled files.get_media with mise's
token. The same gap blocked a video's frames (mise-en-space-zohifi) and a
.docx's redlines (the tracked-changes warning said "inspect the raw .docx",
which mise then could not supply for a Drive file).

One rule, the same as Gmail's: raw=True ALSO deposits the untouched original
beside whatever the ordinary fetch produced. Two edges follow from it:

- **Nothing to extract** (`unsupported_type`): the raw deposit stands alone,
  as type `file`, instead of the refusal.
- **Google-native files** (Docs, Sheets, Slides, Forms, folders) have no
  original bytes, only exports. The ordinary fetch stands and a warning says
  raw= was not applied and why — never a silent drop.

The bytes stream to disk (adapters/drive_raw.py), so size is not a memory
problem; it is disclosed in cues so a caller knows what landed.
"""

from pathlib import Path
from typing import Any

from adapters.drive import GOOGLE_SHORTCUT_MIME, get_file_metadata
from adapters.drive_raw import download_file_to_path
from models import FetchError, FetchResult
from workspace import get_deposit_folder, write_content, write_manifest
from workspace.manager import enrich_manifest

from .common import _build_cues, add_file_provenance

_GOOGLE_NATIVE_PREFIX = "application/vnd.google-apps."
_RESERVED_NAMES = {"content.md", "manifest.json", "comments.md"}


_MAX_NAME_BYTES = 200  # filesystems cap a name at 255 bytes; 85 emoji or CJK characters reach it


def raw_filename(name: str) -> str:
    """The deposit filename for a Drive file's original: its own name, made safe and short enough."""
    safe = name.replace("/", "_").replace("\\", "_").strip().lstrip(".") or "original"
    if len(safe.encode()) > _MAX_NAME_BYTES:
        stem, dot, ext = safe.rpartition(".")
        ext = f".{ext}" if dot and len(ext) <= 10 else ""
        stem = stem if ext else safe
        while len((stem + ext).encode()) > _MAX_NAME_BYTES:
            stem = stem[:-1]
        safe = stem + ext
    return f"original-{safe}" if safe in _RESERVED_NAMES else safe


def _resolve(file_id: str) -> tuple[str, dict[str, Any]]:
    """The id and metadata whose bytes raw= means: a shortcut's target, one hop."""
    meta = get_file_metadata(file_id)
    if meta.get("mimeType") == GOOGLE_SHORTCUT_MIME:
        target = (meta.get("shortcutDetails") or {}).get("targetId")
        if target:
            return target, get_file_metadata(target)
    return file_id, meta


def _human_size(n: int) -> str:
    if n < 1024:
        return f"{n} bytes"
    size = float(n)
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            break
    return f"{size:.1f} {unit}"


def _video_hint(mime_type: str) -> str | None:
    # The filename stays out of the command: it is whatever the sharer named
    # the file, and a name with a quote in it would make a ready-made injection.
    if not mime_type.startswith("video/"):
        return None
    return (
        "To see inside the video, sample frames from the file named in "
        "cues.raw_file with `ffmpeg -ss <seconds> -i <file> -frames:v 1 frame.jpg` "
        "(quote the path) and Read each jpg; 5-8 frames across the relevant "
        "minute is usually enough."
    )


def apply_raw(file_id: str, result: FetchResult | FetchError, base_path: Path | None) -> FetchResult | FetchError:
    """Deposit the original bytes beside `result`, or in place of an unsupported_type refusal."""
    if isinstance(result, FetchError) and result.kind != "unsupported_type":
        return result
    target_id, meta = _resolve(file_id)
    mime_type = meta.get("mimeType", "")
    title = meta.get("name", "untitled")

    if mime_type.startswith(_GOOGLE_NATIVE_PREFIX):
        if isinstance(result, FetchResult):
            result.cues.setdefault("warnings", []).append(
                f"raw=True was not applied: '{title}' is a Google-native file "
                f"({mime_type}), which has no original bytes, only exports. The "
                f"deposit above is the extraction; for a .docx/.xlsx/.pptx copy, "
                f"open it in Drive and use File > Download."
            )
        return result

    filename = raw_filename(title)
    if isinstance(result, FetchResult):
        folder = Path(result.path)
        if (folder / filename).exists():  # never clobber what the fetch wrote (image.png's resized copy)
            filename = f"original-{filename}"
        try:
            size = download_file_to_path(target_id, folder / filename)
        except Exception as e:  # the extraction already landed: keep it, say why raw didn't
            result.cues.setdefault("warnings", []).append(
                f"raw=True: the original bytes could not be deposited ({e}); the extraction above is intact.")
            return result
        enrich_manifest(folder, {"raw_file": filename, "raw_size_bytes": size})
        result.cues.setdefault("files", []).append(filename)
        result.cues["raw_file"] = filename
        hint = _video_hint(mime_type)
        if hint:
            result.cues.setdefault("warnings", []).append(hint)
        return result

    # unsupported_type: nothing to extract, so the original IS the deposit.
    folder = get_deposit_folder("file", title, target_id, base_path=base_path)
    size = download_file_to_path(target_id, folder / filename)
    lines = [
        f"# {title}",
        "",
        f"mise has no text extractor for {mime_type or 'this file type'}, so "
        f"raw=True deposited the original bytes unchanged:",
        "",
        f"- **File:** {filename} ({_human_size(size)})",
        f"- **Type:** {mime_type or 'unknown'}",
        f"- **Link:** {meta.get('webViewLink', '')}",
        "",
        "Open it with a tool that reads this format (pyreadstat for SPSS .sav, "
        "unzip for an archive, json for a notebook).",
    ]
    content_path = write_content(folder, "\n".join(lines))
    extra: dict[str, Any] = {"mime_type": mime_type, "raw_file": filename, "raw_size_bytes": size}
    add_file_provenance(extra, meta)
    write_manifest(folder, "file", title, target_id, extra=extra)
    cues = _build_cues(folder)
    cues["raw_file"] = filename
    if target_id != file_id:
        cues["warnings"].append(
            f"'{file_id}' is a Drive shortcut; raw=True deposited its target "
            f"'{target_id}' ('{title}')."
        )
    return FetchResult(
        path=str(folder),
        content_file=str(content_path),
        format="markdown",
        type="file",
        metadata={"title": title, "mime_type": mime_type, "raw_file": filename, "raw_size_bytes": size},
        cues=cues,
    )
