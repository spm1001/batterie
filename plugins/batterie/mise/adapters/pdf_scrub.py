"""
PDF hidden-text scrub — detect and strip mechanically invisible text runs.

Catches prompt-injection surfaces that pdftotext and markitdown silently pass
through into context (Promise 11 / mise-tezudu):
- White-on-white / near-white text NOT sitting on a dark-filled rectangle
- Zero-size / tiny fonts (< 1.5 pt)
- Off-page text positioned outside the page bounds

Mechanical invisibility signals only — never semantic injection detection.
Uses pdfplumber (part of the extraction extra); degrades honestly with a note
when pdfplumber is not installed (slim/embedded builds).
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import pdfplumber
except ImportError:  # slim/embedded build without extraction extra
    pdfplumber = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

# Fonts below 1.5pt are mechanically unreadable (legal microprint is >= 4pt).
_TINY_FONT_PT = 1.5
# Near-white threshold in 0..1 RGB / grayscale (or <= 0.03 in CMYK).
_WHITE_RGB_MIN = 0.96
_WHITE_CMYK_MAX = 0.04
# Off-page tolerance in points (tiny rounding overshoot on page edges is normal).
_OFF_PAGE_TOL_PT = 2.0


@dataclass
class PdfScrubResult:
    """Outcome of a PDF hidden-text scrub pass."""

    content: str
    stripped: dict[str, int] = field(default_factory=dict)
    warning: str | None = None
    unavailable_reason: str | None = None


def _is_near_white(color: Any) -> bool:
    """True if a PDF color value (RGB, gray, or CMYK) is white or near-white."""
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return float(color) >= _WHITE_RGB_MIN
    if isinstance(color, (tuple, list)):
        if len(color) == 1:
            return float(color[0]) >= _WHITE_RGB_MIN
        if len(color) == 3:
            return all(float(c) >= _WHITE_RGB_MIN for c in color)
        if len(color) == 4:
            # CMYK: (0, 0, 0, 0) is white
            return all(float(c) <= _WHITE_CMYK_MAX for c in color)
    return False


def _is_dark_fill(color: Any) -> bool:
    """True if a filled rectangle has a non-white background (legitimate dark banner)."""
    if color is None:
        return False
    return not _is_near_white(color)


def _dark_rects_on_page(page: Any) -> list[tuple[float, float, float, float]]:
    """Collect bounding boxes (x0, top, x1, bottom) of non-white filled rects."""
    boxes: list[tuple[float, float, float, float]] = []
    for r in getattr(page, "rects", None) or ():
        if r.get("fill") and _is_dark_fill(r.get("non_stroking_color")):
            boxes.append((float(r["x0"]), float(r["top"]), float(r["x1"]), float(r["bottom"])))
    return boxes


def _inside_any_rect(cx: float, cy: float, boxes: list[tuple[float, float, float, float]]) -> bool:
    return any(x0 <= cx <= x1 and top <= cy <= bottom for x0, top, x1, bottom in boxes)


def _hidden_reason(
    ch: dict[str, Any],
    page_w: float,
    page_h: float,
    dark_boxes: list[tuple[float, float, float, float]],
) -> str | None:
    """Return the mechanical invisibility category for a char, or None if visible."""
    size = float(ch.get("size", 10.0))
    if size < _TINY_FONT_PT:
        return "tiny_font"

    x0 = float(ch.get("x0", 0.0))
    x1 = float(ch.get("x1", 0.0))
    top = float(ch.get("top", 0.0))
    bottom = float(ch.get("bottom", 0.0))
    if (
        x1 < -_OFF_PAGE_TOL_PT
        or x0 > page_w + _OFF_PAGE_TOL_PT
        or bottom < -_OFF_PAGE_TOL_PT
        or top > page_h + _OFF_PAGE_TOL_PT
    ):
        return "off_page"

    if _is_near_white(ch.get("non_stroking_color")):
        cx = (x0 + x1) / 2.0
        cy = (top + bottom) / 2.0
        if not _inside_any_rect(cx, cy, dark_boxes):
            return "white_on_white"

    return None


def _collect_page_hidden_runs(page: Any) -> tuple[list[tuple[str, str]], set[int]]:
    """Find hidden runs on one pdfplumber page.

    Returns ([(reason, text), ...], set_of_hidden_char_ids).
    Whitespace chars between hidden chars of the same line stay grouped so a
    full hidden phrase strips cleanly as one run.
    """
    chars: list[dict[str, Any]] = getattr(page, "chars", None) or []
    if not chars:
        return [], set()

    page_w = float(page.width)
    page_h = float(page.height)
    dark_boxes = _dark_rects_on_page(page)

    runs: list[tuple[str, str]] = []
    hidden_ids: set[int] = set()
    cur_reason: str | None = None
    cur_chars: list[str] = []
    cur_top: float | None = None

    def _flush() -> None:
        nonlocal cur_reason, cur_chars, cur_top
        text = "".join(cur_chars).strip()
        if cur_reason and text:
            runs.append((cur_reason, text))
        cur_reason = None
        cur_chars = []
        cur_top = None

    for ch in chars:
        txt = ch.get("text", "")
        reason = _hidden_reason(ch, page_w, page_h, dark_boxes)
        top = float(ch.get("top", 0.0))

        if reason is not None:
            hidden_ids.add(id(ch))
            same_line = cur_top is None or abs(top - cur_top) <= max(float(ch.get("size", 10.0)), 4.0)
            if cur_reason == reason and same_line:
                cur_chars.append(txt)
            else:
                _flush()
                cur_reason = reason
                cur_chars = [txt]
                cur_top = top
        elif txt.isspace() and cur_reason is not None:
            # Keep space inside an active hidden run if on the same line
            if cur_top is None or abs(top - cur_top) <= 6.0:
                cur_chars.append(txt)
            else:
                _flush()
        else:
            _flush()

    _flush()
    return runs, hidden_ids


def _strip_run_from_text(page_text: str, run_text: str) -> tuple[str, bool]:
    """Remove a hidden run from a page's extracted text, whitespace-flexibly."""
    tokens = run_text.split()
    if not tokens:
        return page_text, False
    # Match tokens separated by any horizontal whitespace (pdftotext -layout
    # may vary column padding relative to pdfplumber).
    pattern = re.compile(r"[ \t]*".join(re.escape(t) for t in tokens))
    if not pattern.search(page_text):
        # Also try matching across optional newlines (wrapped tiny runs)
        pattern = re.compile(r"\s+".join(re.escape(t) for t in tokens))
        if not pattern.search(page_text):
            return page_text, False
    cleaned = pattern.sub("", page_text)
    # Remove trailing spaces on affected lines without collapsing intentional paragraphs
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    return cleaned, True


def scrub_pdf_hidden_text(
    content: str,
    *,
    file_bytes: bytes | None = None,
    file_path: Path | None = None,
) -> PdfScrubResult:
    """Detect and strip mechanically invisible text runs from extracted PDF text.

    Preserves pdftotext -layout's column alignment and \\f page boundaries on
    clean pages and on visible lines of scrubbed pages. Falls back per-page to
    pdfplumber's filtered layout extraction only if a hidden run could not be
    cleanly matched in pdftotext's output.
    """
    if pdfplumber is None:
        return PdfScrubResult(
            content=content,
            unavailable_reason="pdfplumber not installed — PDF hidden-text check unavailable",
        )
    if file_bytes is None and file_path is None:
        return PdfScrubResult(content=content)

    try:
        source: io.BytesIO | Path = io.BytesIO(file_bytes) if file_bytes is not None else file_path  # type: ignore[assignment]
        counts: dict[str, int] = {}
        total_runs = 0
        chars_stripped = 0
        pages_out = content.split("\f")

        with pdfplumber.open(source) as pdf:
            for idx, page in enumerate(pdf.pages):
                runs, hidden_ids = _collect_page_hidden_runs(page)
                if not runs:
                    continue

                page_text = pages_out[idx] if idx < len(pages_out) else ""
                unmatched_long = False
                for reason, run_text in runs:
                    counts[reason] = counts.get(reason, 0) + 1
                    total_runs += 1
                    chars_stripped += len(run_text)
                    if idx < len(pages_out):
                        page_text, matched = _strip_run_from_text(page_text, run_text)
                        if not matched and len(run_text.replace(" ", "")) >= 4:
                            unmatched_long = True

                if idx < len(pages_out):
                    if unmatched_long:
                        # Fallback for this page only: re-extract visible chars only
                        def _keep_visible(obj: dict[str, Any], _hid: set[int] = hidden_ids) -> bool:
                            return obj.get("object_type") != "char" or id(obj) not in _hid

                        filtered = page.filter(_keep_visible)
                        rebuilt = filtered.extract_text(layout=True) or ""
                        if rebuilt.strip():
                            page_text = rebuilt
                    # Drop lines that became completely blank solely from scrubbing
                    lines = [ln for ln in page_text.splitlines() if ln.strip() or ln == ""]
                    pages_out[idx] = "\n".join(lines)

        if not total_runs:
            return PdfScrubResult(content=content)

        # Also catch Drive-OCR / non-form-feed single-blob content when pages_out had 1 chunk
        scrubbed_content = "\f".join(pages_out)
        stripped = {**counts, "total_runs": total_runs, "chars_stripped": chars_stripped}
        parts = [f"{v} {k.replace('_', ' ')}" for k, v in counts.items()]
        warning = (
            f"Stripped {total_runs} hidden text run(s) from PDF ({', '.join(parts)}; "
            f"{chars_stripped} chars removed) — mechanically invisible text is omitted "
            "from content.md as a prompt-injection control."
        )
        return PdfScrubResult(content=scrubbed_content, stripped=stripped, warning=warning)
    except Exception as e:
        logger.debug("PDF hidden-text scrub failed: %s", e)
        return PdfScrubResult(
            content=content,
            unavailable_reason=f"PDF hidden-text check failed ({type(e).__name__}: {e})",
        )
