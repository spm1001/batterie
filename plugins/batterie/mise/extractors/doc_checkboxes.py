"""
Checkbox tick-state alignment helper (mise-kozesa).

Google's text/markdown export drops `- [ ]` / `- [x]` markers inside table cells.
When a Doc has both top-level and table-cell checkboxes, aligning against ALL
paragraphs caused a count mismatch that suppressed every tick in the whole Doc.
This module aligns all paragraphs when counts match, and falls back cleanly to
aligning top-level checkboxes when only table-cell checkboxes were omitted.
"""

from collections.abc import Callable, Iterator
from typing import Any

from models import DocTab


def _iter_body_paragraphs_no_tables(elements: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield paragraphs in reading order, skipping table cells."""
    for el in elements:
        if "paragraph" in el:
            yield el["paragraph"]
        elif "tableOfContents" in el:
            yield from _iter_body_paragraphs_no_tables(el["tableOfContents"].get("content", []))


def align_checkbox_states(
    tabs: list[DocTab],
    states: list[bool],
    iter_all: Callable[[list[dict[str, Any]], dict[str, Any]], Iterator[dict[str, Any]]],
    is_checkbox: Callable[[dict[str, Any], dict[str, Any]], bool],
) -> str | None:
    """Tag checkbox paragraphs with checked states from the markdown export oracle."""
    all_paras: list[dict[str, Any]] = []
    body_paras: list[dict[str, Any]] = []
    for tab in tabs:
        content = tab.body.get("content", [])
        all_paras.extend(iter_all(content, tab.lists))
        body_paras.extend(p for p in _iter_body_paragraphs_no_tables(content) if is_checkbox(p, tab.lists))

    if len(all_paras) == len(states):
        for para, checked in zip(all_paras, states):
            para["_mise_checkbox_checked"] = checked
        return None

    in_tables = len(all_paras) - len(body_paras)
    if in_tables > 0 and len(body_paras) == len(states):
        for para, checked in zip(body_paras, states):
            para["_mise_checkbox_checked"] = checked
        return (
            f"Checkbox tick-state for {in_tables} item(s) inside table cell(s) is "
            "unavailable (Google's markdown export omits checkbox markers inside "
            "tables); those rendered as plain bullets while top-level checkboxes "
            "kept their ticks."
        )

    return (
        f"Checkbox tick-state suppressed: {len(all_paras)} checkbox items "
        f"in the document but {len(states)} in the markdown export — cannot "
        f"align, rendering plain bullets."
    )
