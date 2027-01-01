"""
DOCX markup counter — pure functions detecting flattened Word markup.

No I/O, no API calls. Takes raw XML bytes from a .docx archive and counts
the markup that Drive's markdown export silently flattens: tracked changes
(a tracked-DELETED clause reads as ordinary present text) and comments.
The counts feed cue warnings so the reader knows to go to
the source document rather than trusting a clean-looking extraction.

Deliberately regex-on-bytes, not an XML parse: .docx arrives from email
attachments (untrusted input), defusedxml is not a dependency, and counting
element occurrences doesn't need a tree. Regex can't be entity-bombed.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

# Element-start patterns. The [ >/] tail excludes prefix collisions:
# <w:ins matches <w:instrText without it; <w:del matches <w:delText.
_INS_PATTERN = re.compile(rb"<w:ins[ >/]")
_DEL_PATTERN = re.compile(rb"<w:del[ >/]")
_MOVE_PATTERN = re.compile(rb"<w:move(?:From|To)[ >/]")
_AUTHOR_PATTERN = re.compile(rb'w:author="([^"]*)"')
_COMMENT_PATTERN = re.compile(rb"<w:comment[ >/]")


@dataclass
class DocxMarkupCounts:
    """Markup present in a .docx that flattened extraction won't show."""

    insertions: int = 0
    deletions: int = 0
    moves: int = 0
    authors: list[str] = field(default_factory=list)  # distinct, sorted
    comments: int = 0

    @property
    def tracked_changes(self) -> int:
        return self.insertions + self.deletions + self.moves

    @property
    def has_flattened_content(self) -> bool:
        return bool(self.tracked_changes or self.comments)


def count_docx_markup(
    document_xml: bytes,
    comments_xml: bytes | None = None,
) -> DocxMarkupCounts:
    """
    Count flattened-markup occurrences in a .docx's XML members.

    Args:
        document_xml: Raw bytes of word/document.xml
        comments_xml: Raw bytes of word/comments.xml, if present

    Returns:
        DocxMarkupCounts with element counts and distinct revision authors
    """
    authors = {
        m.group(1).decode("utf-8", errors="replace")
        for m in _AUTHOR_PATTERN.finditer(document_xml)
    }
    return DocxMarkupCounts(
        insertions=len(_INS_PATTERN.findall(document_xml)),
        deletions=len(_DEL_PATTERN.findall(document_xml)),
        moves=len(_MOVE_PATTERN.findall(document_xml)),
        authors=sorted(a for a in authors if a),
        comments=len(_COMMENT_PATTERN.findall(comments_xml or b"")),
    )


def format_markup_warnings(counts: DocxMarkupCounts) -> list[str]:
    """
    Render counts as cue warnings naming the trap and the remedy.

    Empty list when nothing was flattened — a clean docx adds no noise.
    """
    warnings: list[str] = []
    if counts.tracked_changes:
        parts = []
        if counts.insertions:
            parts.append(f"{counts.insertions} insertion(s)")
        if counts.deletions:
            parts.append(f"{counts.deletions} deletion(s)")
        if counts.moves:
            parts.append(f"{counts.moves} move(s)")
        by = f" by {', '.join(counts.authors)}" if counts.authors else ""
        warnings.append(
            f"Word doc has {counts.tracked_changes} tracked change(s) "
            f"({', '.join(parts)}){by} — FLATTENED here: deleted text reads "
            "as present, insertions are unmarked. Inspect the raw .docx for "
            "redlines before relying on this extraction."
        )
    if counts.comments:
        warnings.append(
            f"{counts.comments} Word comment(s) were not extracted — "
            "discussion context is missing from this content."
        )
    # Images are handled by the office adapter (extractors/markdown_images.py
    # + _process_docx_figures, mise-gerefe) — extracted to sidecar files with
    # a reconciled warning, replacing the old source-side <w:drawing> count
    # that was measured 0-for-3 inverted on a real doc (2026-08-13).
    return warnings


_COMMENT_BLOCK_RE = re.compile(rb"<w:comment\b([^>]*)>(.*?)</w:comment>", re.DOTALL)
_ATTR_AUTHOR_RE = re.compile(rb'w:author="([^"]*)"')
_ATTR_DATE_RE = re.compile(rb'w:date="([^"]*)"')
_TEXT_RUN_RE = re.compile(rb"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.DOTALL)


def extract_docx_comments(comments_xml: bytes | None) -> list[dict[str, str]]:
    """Extract Word XML comments from word/comments.xml without an XML parser.

    Keeps the zero-entity-bomb guarantee of this module while surfacing Word
    comments that Drive's comments.list API cannot see (mise-bozuse).
    """
    if not comments_xml:
        return []
    out: list[dict[str, str]] = []
    for m in _COMMENT_BLOCK_RE.finditer(comments_xml):
        attrs, inner = m.group(1), m.group(2)
        author_m = _ATTR_AUTHOR_RE.search(attrs)
        date_m = _ATTR_DATE_RE.search(attrs)
        author = html.unescape(author_m.group(1).decode("utf-8", errors="replace")) if author_m else ""
        date = date_m.group(1).decode("utf-8", errors="replace") if date_m else ""
        runs = [html.unescape(t.group(1).decode("utf-8", errors="replace")) for t in _TEXT_RUN_RE.finditer(inner)]
        text = "".join(runs).strip()
        if text:
            out.append({"author": author, "date": date, "text": text})
    return out


def format_docx_comments_markdown(comments: list[dict[str, str]]) -> str:
    """Render extracted Word XML comments as a markdown appendix."""
    if not comments:
        return ""
    lines = ["\n\n---\n\n## Word comments (from .docx)\n"]
    for i, cm in enumerate(comments, start=1):
        who = cm.get("author") or "Unknown author"
        when = f" ({cm['date']})" if cm.get("date") else ""
        lines.append(f"- **[{i}] {who}{when}:** {cm['text']}")
    return "\n".join(lines) + "\n"


# Hidden-text detection in word/document.xml (Promise 11 / mise-tezudu).
# Regex-on-bytes keeps the zero-entity-bomb guarantee of this module.
_RUN_BLOCK_RE = re.compile(rb"<w:r\b[^>]*>(.*?)</w:r>", re.DOTALL)
_RPR_BLOCK_RE = re.compile(rb"<w:rPr\b[^>]*>(.*?)</w:rPr>", re.DOTALL)
_VANISH_RE = re.compile(rb'<w:vanish(?:\s[^>]*)?(?:/>|>\s*</w:vanish>)')
_VANISH_FALSE_RE = re.compile(rb'<w:vanish\b[^>]*w:val="(?:false|0)"', re.I)
_COLOR_VAL_RE = re.compile(rb'<w:color\b[^>]*w:val="([0-9A-Fa-f]{6})"')
_SHD_FILL_RE = re.compile(rb'<w:shd\b[^>]*w:fill="([0-9A-Fa-f]{6})"')
_SZ_VAL_RE = re.compile(rb'<w:sz\b[^>]*w:val="(\d+)"')


def _hex_near_white(hex_val: str) -> bool:
    r, g, b = int(hex_val[0:2], 16), int(hex_val[2:4], 16), int(hex_val[4:6], 16)
    return r >= 245 and g >= 245 and b >= 245


def find_docx_hidden_runs(document_xml: bytes) -> list[tuple[str, str]]:
    """Find mechanically invisible text runs in word/document.xml.

    Detects <w:vanish/>, near-white font color (without dark shading), and
    tiny font size (<= 1pt, i.e. w:sz <= 2 half-points).
    """
    found: list[tuple[str, str]] = []
    for rm in _RUN_BLOCK_RE.finditer(document_xml):
        inner = rm.group(1)
        rpr_m = _RPR_BLOCK_RE.search(inner)
        if not rpr_m:
            continue
        rpr = rpr_m.group(1)
        reason: str | None = None
        if _VANISH_RE.search(rpr) and not _VANISH_FALSE_RE.search(rpr):
            reason = "vanish"
        else:
            sz_m = _SZ_VAL_RE.search(rpr)
            if sz_m and int(sz_m.group(1)) <= 2:
                reason = "tiny_font"
            else:
                col_m = _COLOR_VAL_RE.search(rpr)
                if col_m and _hex_near_white(col_m.group(1).decode("ascii")):
                    shd_m = _SHD_FILL_RE.search(rpr)
                    if not shd_m or _hex_near_white(shd_m.group(1).decode("ascii")):
                        reason = "white_on_white"
        if not reason:
            continue
        text = "".join(
            html.unescape(t.group(1).decode("utf-8", errors="replace"))
            for t in _TEXT_RUN_RE.finditer(inner)
        ).strip()
        if text:
            found.append((reason, text))
    return found


def scrub_docx_hidden_text(
    markdown: str, document_xml: bytes,
) -> tuple[str, dict[str, int], str | None]:
    """Flag mechanically invisible Word XML runs without cutting exported markdown.

    Drive's markdown export carries no position mapping back to word/document.xml,
    and table-cell/paragraph/style shading lives outside <w:rPr>, so deleting
    hidden runs by text match corrupts visible numbers and words (e.g. a white
    "1" badge turns "Total 11,210" into "Total ,20"). Keep markdown intact and
    warn loudly with what was found instead.

    Returns (markdown_unchanged, counts, warning_or_none).
    """
    runs = find_docx_hidden_runs(document_xml)
    if not runs:
        return markdown, {}, None

    counts: dict[str, int] = {}
    chars_found = 0
    previews: list[str] = []
    for reason, text in runs:
        counts[reason] = counts.get(reason, 0) + 1
        chars_found += len(text)
        if len(previews) < 3:
            snippet = text if len(text) <= 60 else text[:57] + "..."
            previews.append(f"{reason.replace('_', ' ')}: {snippet!r}")

    found = {**counts, "total_runs": len(runs), "chars_stripped": chars_found}
    parts = [f"{v} {k.replace('_', ' ')}" for k, v in counts.items()]
    extra = f" (+{len(runs) - len(previews)} more)" if len(runs) > len(previews) else ""
    warning = (
        f"Found {len(runs)} hidden text run(s) in .docx ({', '.join(parts)}; "
        f"{chars_found} chars; {', '.join(previews)}{extra}) — left untouched in "
        "content.md rather than deleting by text match (which corrupts visible "
        "numbers and words); treat mechanically hidden text as untrusted."
    )
    return markdown, found, warning
