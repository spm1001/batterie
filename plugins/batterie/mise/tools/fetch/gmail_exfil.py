"""
Pre-exfil matching — pair Gmail attachments with their Drive copies.

A background script exfiltrates email attachments to Drive (where fullText
indexing makes PDF content searchable). When fetching, the Drive copy is
preferred — faster, already indexed. These helpers decide which Drive file
corresponds to which attachment.
"""

import re
from typing import Any

from models import EmailAttachment

# resolveNameCollision (apps-script Code.gs) files new content under a taken
# name as YYYY-MM-DD_name, then YYYY-MM-DD_name_<gmail message id>[_N].
_COLLISION_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}_")
_COLLISION_SUFFIX = re.compile(r"_[0-9a-f]{16}(?:_\d)?$")


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else name


def _names_match(att_filename: str, drive_filename: str) -> bool:
    """
    Exact or stem match between an attachment filename and a Drive filename.

    The exfil script may modify filenames:
    - ensureExtension: "report" → "report.pdf"  (stem match catches this)
    - resolveNameCollision: a reused name gets "YYYY-MM-DD_" and maybe
      "_<message id>[_N]" (stripped before the stem match; mise-en-space-kosoto)
    - smartFilename: UUID names get date+sender prefix  (no match — falls to fallback)
    """
    if att_filename == drive_filename:
        return True
    att_stem = _stem(att_filename)
    drive_stem = _stem(drive_filename)
    if att_stem == drive_stem:
        return True
    if _COLLISION_PREFIX.match(drive_stem):
        unwrapped = _COLLISION_SUFFIX.sub("", _COLLISION_PREFIX.sub("", drive_stem, count=1))
        return att_stem == unwrapped
    return False


def _match_exfil_for_message(
    attachments: list[EmailAttachment],
    exfil_files: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """
    Match all attachments for a message to pre-exfil'd Drive files.

    Uses a consumed pool so each exfil file is assigned at most once.
    This prevents the same Drive file matching multiple attachments — the
    original bug that deposited DOCX bytes under PNG filenames.

    Two-pass algorithm:
    1. Name/stem matches consume from pool greedily (deterministic, unambiguous).
    2. 1:1 fallback: if exactly one attachment is still unmatched AND exactly one
       exfil file remains AND their MIME categories agree → assign it.
       This handles UUID-renamed files where name matching fails entirely.

    Returns dict mapping attachment_id → exfil file dict.
    """
    if not exfil_files or not attachments:
        return {}

    pool = list(exfil_files)  # mutable copy — consumed as matches are made
    matched: dict[str, dict[str, Any]] = {}

    # Pass 1: exact and stem matches, consuming from pool
    for att in attachments:
        for i, f in enumerate(pool):
            if _names_match(att.filename, f["name"]):
                matched[att.attachment_id] = f
                pool.pop(i)
                break

    # Pass 2: 1:1 fallback — only when certainty is absolute
    unmatched = [a for a in attachments if a.attachment_id not in matched]
    if len(unmatched) == 1 and len(pool) == 1:
        att, exfil = unmatched[0], pool[0]
        exfil_cat = exfil.get("mimeType", "").split("/")[0]
        att_cat = att.mime_type.split("/")[0]
        if exfil_cat and exfil_cat == att_cat:
            matched[att.attachment_id] = exfil

    return matched
