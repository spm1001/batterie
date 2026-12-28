"""
Google Docs layout & surgical-style helpers — split from tools/create.py and
tools/edit.py so both stay under their module size ceilings.

Covers:
- page_setup='a4' + markdown-import layout cleanup (mise-sikesu)
- prepend style reset so prepended body text never inherits Heading/list styles (mise-soropi)
- trailing list-bullet cleanup after multi-line replace_text inside a list (mise-cejuho)
"""

import re
from typing import Any

from adapters.http_client import get_sync_client

_MD_SYNTAX_RE = re.compile(
    r"(?:^|\n)#{1,6}\s|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?://|(?:^|\n)\s*-\s+\[[ xX]\]\s"
)


def warn_if_markdown(cues: dict[str, Any], text: str, op: str) -> None:
    """Warn when plain-text prepend/append receives markdown syntax (mise-soropi)."""
    if _MD_SYNTAX_RE.search(text):
        cues.setdefault("warnings", []).append(
            f"'{op}' inserts plain text — markdown syntax in your content landed "
            "literally rather than formatted. For formatted markdown, use do(create) "
            "or do(overwrite)."
        )

_DOCS_API = "https://docs.googleapis.com/v1/documents"
# A4 in points (210mm x 297mm) and 2cm margins
_A4_WIDTH_PT = 595.28
_A4_HEIGHT_PT = 841.89
_A4_MARGIN_PT = 56.7


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def prepend_requests(
    first_tab_id: str | None,
    text: str,
    suggest: bool = False,
) -> list[dict[str, Any]]:
    """Build Docs batchUpdate requests for prepend.

    When prepending directly (not suggest=True), ensures a trailing newline so
    the prepended text forms its own paragraph rather than merging into a
    leading Heading, then resets that paragraph to NORMAL_TEXT with no bullet
    (mise-soropi).
    """
    loc: dict[str, Any] = {"index": 1}
    if first_tab_id:
        loc["tabId"] = first_tab_id
    if suggest:
        return [{"insertText": {"location": loc, "text": text}}]
    insert_text = text if text.endswith("\n") else text + "\n"
    # Style range covers the inserted paragraph(s) up to (not past) the last \n,
    # leaving the original first paragraph's Heading style untouched.
    style_end = 1 + max(_utf16_len(insert_text) - 1, 1)
    rng: dict[str, Any] = {"startIndex": 1, "endIndex": style_end}
    if first_tab_id:
        rng["tabId"] = first_tab_id
    return [
        {"insertText": {"location": loc, "text": insert_text}},
        {"deleteParagraphBullets": {"range": rng}},
        {
            "updateParagraphStyle": {
                "range": rng,
                "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                "fields": "namedStyleType",
            }
        },
    ]


def clear_trailing_list_bullets(client: Any, file_id: str, replace_text: str) -> int:
    """Remove inherited list bullets from extra paragraphs added by multi-line
    replace_text inside a list item (mise-cejuho).

    Returns how many trailing paragraphs had their inherited bullet cleared.
    Best-effort: never fails an already-committed replace_text.
    """
    if "\n" not in replace_text:
        return 0
    trailing_lines = [ln.strip() for ln in replace_text.split("\n")[1:] if ln.strip()]
    if not trailing_lines:
        return 0
    try:
        doc = client.get_json(f"{_DOCS_API}/{file_id}", params={"includeTabsContent": "true"})
    except Exception:
        return 0

    requests: list[dict[str, Any]] = []
    for tab in doc.get("tabs") or []:
        tab_id = (tab.get("tabProperties") or {}).get("tabId")
        content = ((tab.get("documentTab") or {}).get("body") or {}).get("content") or []
        paras: list[tuple[int, int, str, bool]] = []
        for el in content:
            if "paragraph" in el:
                p = el["paragraph"]
                txt = "".join((e.get("textRun") or {}).get("content", "") for e in p.get("elements", []))
                paras.append((el.get("startIndex", 0), el.get("endIndex", 0), txt.strip(), p.get("bullet") is not None))
        for i, (start, end, txt, has_bullet) in enumerate(paras):
            if not has_bullet or not txt or txt not in trailing_lines:
                continue
            # Also clear an empty bulleted spacer paragraph immediately above this trailing paragraph
            if i > 0 and paras[i - 1][2] == "" and paras[i - 1][3]:
                s0, e0 = paras[i - 1][0], paras[i - 1][1]
                r0: dict[str, Any] = {"startIndex": s0, "endIndex": e0}
                if tab_id:
                    r0["tabId"] = tab_id
                requests.append({"deleteParagraphBullets": {"range": r0}})
            rng: dict[str, Any] = {"startIndex": start, "endIndex": end}
            if tab_id:
                rng["tabId"] = tab_id
            requests.append({"deleteParagraphBullets": {"range": rng}})
            requests.append({
                "updateParagraphStyle": {
                    "range": rng,
                    "paragraphStyle": {
                        "indentStart": {"magnitude": 0, "unit": "PT"},
                        "indentFirstLine": {"magnitude": 0, "unit": "PT"},
                    },
                    "fields": "indentStart,indentFirstLine",
                }
            })
    if not requests:
        return 0
    try:
        client.post_json(f"{_DOCS_API}/{file_id}:batchUpdate", json_body={"requests": requests})
    except Exception:
        return 0
    return sum(1 for r in requests if "updateParagraphStyle" in r)


def apply_a4_and_clean_import(doc_id: str) -> dict[str, Any]:
    """Set A4 page size with 2cm margins and clean Drive markdown-import defects
    (stray indentStart on non-list paragraphs and empty spacer paragraphs — mise-sikesu)."""
    client = get_sync_client()
    doc = client.get_json(f"{_DOCS_API}/{doc_id}", params={"includeTabsContent": "true"})
    tab = (doc.get("tabs") or [{}])[0]
    tab_id = (tab.get("tabProperties") or {}).get("tabId")
    content = ((tab.get("documentTab") or {}).get("body") or {}).get("content") or []

    requests: list[dict[str, Any]] = [{
        "updateDocumentStyle": {
            "documentStyle": {
                "pageSize": {
                    "width": {"magnitude": _A4_WIDTH_PT, "unit": "PT"},
                    "height": {"magnitude": _A4_HEIGHT_PT, "unit": "PT"},
                },
                "marginTop": {"magnitude": _A4_MARGIN_PT, "unit": "PT"},
                "marginBottom": {"magnitude": _A4_MARGIN_PT, "unit": "PT"},
                "marginLeft": {"magnitude": _A4_MARGIN_PT, "unit": "PT"},
                "marginRight": {"magnitude": _A4_MARGIN_PT, "unit": "PT"},
            },
            "fields": "pageSize,marginTop,marginBottom,marginLeft,marginRight",
        }
    }]

    # 1. Reset stray hanging indents (e.g. 11pt indentStart on body paragraphs,
    # mise-sikesu) while preserving intentional >= 24pt blockquote indents.
    indents_fixed = 0
    for el in content:
        if "paragraph" not in el:
            continue
        p = el["paragraph"]
        if p.get("bullet") is not None:
            continue
        ps = p.get("paragraphStyle") or {}
        ind_start = (ps.get("indentStart") or {}).get("magnitude", 0)
        ind_first = (ps.get("indentFirstLine") or {}).get("magnitude", 0)
        is_stray_hanging = (0 < ind_start <= 18) or (ind_first < 0)
        if is_stray_hanging:
            rng: dict[str, Any] = {"startIndex": el["startIndex"], "endIndex": el["endIndex"]}
            if tab_id:
                rng["tabId"] = tab_id
            requests.append({
                "updateParagraphStyle": {
                    "range": rng,
                    "paragraphStyle": {
                        "indentStart": {"magnitude": 0, "unit": "PT"},
                        "indentFirstLine": {"magnitude": 0, "unit": "PT"},
                    },
                    "fields": "indentStart,indentFirstLine",
                }
            })
            indents_fixed += 1

    # 2. Delete empty spacer paragraphs ('\n') sitting directly between two non-empty body paragraphs
    # (walk in reverse index order so earlier offsets stay valid; never touch paragraphs next to tables).
    spacer_ranges: list[tuple[int, int]] = []
    for i in range(1, len(content) - 1):
        prev_el, cur_el, next_el = content[i - 1], content[i], content[i + 1]
        if "paragraph" not in cur_el or "paragraph" not in prev_el or "paragraph" not in next_el:
            continue
        cur_txt = "".join((e.get("textRun") or {}).get("content", "") for e in cur_el["paragraph"].get("elements", []))
        prev_txt = "".join((e.get("textRun") or {}).get("content", "") for e in prev_el["paragraph"].get("elements", []))
        next_txt = "".join((e.get("textRun") or {}).get("content", "") for e in next_el["paragraph"].get("elements", []))
        if cur_txt == "\n" and prev_txt.strip() and next_txt.strip():
            spacer_ranges.append((cur_el["startIndex"], cur_el["endIndex"]))

    for start, end in reversed(spacer_ranges):
        rng = {"startIndex": start, "endIndex": end}
        if tab_id:
            rng["tabId"] = tab_id
        requests.append({"deleteContentRange": {"range": rng}})

    client.post_json(f"{_DOCS_API}/{doc_id}:batchUpdate", json_body={"requests": requests})
    return {"page_setup": "a4", "indents_reset": indents_fixed, "spacers_removed": len(spacer_ranges)}
