"""Cell-level annotations invisible to the Sheets values API: notes, hyperlinks, and fills.

All three ride one targeted spreadsheets.get call (userEnteredFormat.backgroundColorStyle
is sparse — only populated on cells with an explicit fill, keeping the payload under ~1 KB
even on a large sheet).
"""

from dataclasses import dataclass, field
from typing import Any

from models import SheetLink, SheetNote

_SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
_NOTE_FIELDS = "sheets(properties(title),data(startRow,startColumn,rowData(values(note))))"
_ANNOTATION_FIELDS = (
    "sheets(properties(title),"
    "data(startRow,startColumn,"
    "rowData(values(note,hyperlink,textFormatRuns(format(link(uri))),"
    "userEnteredFormat(backgroundColorStyle)))))"
)


@dataclass
class SheetAnnotations:
    notes: list[SheetNote] = field(default_factory=list)
    links: list[SheetLink] = field(default_factory=list)
    color_coded: dict[str, dict[str, Any]] = field(default_factory=dict)


def a1(row: int, column: int) -> str:
    """Zero-based row and column to a cell name: (3, 2) is C4."""
    letters = ""
    column += 1
    while column:
        column, rest = divmod(column - 1, 26)
        letters = chr(65 + rest) + letters
    return f"{letters}{row + 1}"


def _non_white_fill_label(cell: dict[str, Any]) -> str | None:
    """Return a hex/theme label if the cell carries an explicit non-white background fill."""
    style = (cell.get("userEnteredFormat") or {}).get("backgroundColorStyle") or {}
    if not style:
        return None
    if style.get("themeColor"):
        tc = str(style["themeColor"])
        return None if tc in ("BACKGROUND", "THEME_COLOR_TYPE_UNSPECIFIED") else f"theme:{tc}"
    rgb = style.get("rgbColor")
    if not isinstance(rgb, dict) or not rgb:
        return None
    r = float(rgb.get("red", 0.0))
    g = float(rgb.get("green", 0.0))
    b = float(rgb.get("blue", 0.0))
    if r >= 0.98 and g >= 0.98 and b >= 0.98:
        return None
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def fetch_notes(client: Any, spreadsheet_id: str, tabs: list[str]) -> list[SheetNote]:
    """Every note on the named tabs, in sheet order."""
    reply = client.get_json(f"{_SHEETS_API}/{spreadsheet_id}", params={"fields": _NOTE_FIELDS})
    return [
        SheetNote(tab, a1(block.get("startRow", 0) + r, block.get("startColumn", 0) + c), cell["note"])
        for sheet in reply.get("sheets", [])
        if (tab := sheet.get("properties", {}).get("title", "")) in tabs
        for block in sheet.get("data", [])
        for r, row in enumerate(block.get("rowData", []))
        for c, cell in enumerate(row.get("values", []))
        if cell.get("note")
    ]


def fetch_sheet_annotations(client: Any, spreadsheet_id: str, tabs: list[str]) -> SheetAnnotations:
    """Fetch notes, hyperlink targets, and non-default cell fill summary in one sparse read."""
    reply = client.get_json(f"{_SHEETS_API}/{spreadsheet_id}", params={"fields": _ANNOTATION_FIELDS})
    notes: list[SheetNote] = []
    links: list[SheetLink] = []
    seen_links: set[tuple[str, str, str]] = set()
    color_coded: dict[str, dict[str, Any]] = {}

    for sheet in reply.get("sheets", []):
        tab = sheet.get("properties", {}).get("title", "")
        if tab not in tabs:
            continue
        body_coloured = 0
        all_colours: set[str] = set()
        body_colours: set[str] = set()
        for block in sheet.get("data", []):
            sr = block.get("startRow", 0)
            sc = block.get("startColumn", 0)
            for r, row in enumerate(block.get("rowData", [])):
                abs_row = sr + r
                for c, cell in enumerate(row.get("values", [])):
                    ref = a1(abs_row, sc + c)
                    if cell.get("note"):
                        notes.append(SheetNote(tab, ref, cell["note"]))
                    urls: list[str] = []
                    if cell.get("hyperlink"):
                        urls.append(cell["hyperlink"])
                    for run in cell.get("textFormatRuns") or []:
                        uri = ((run.get("format") or {}).get("link") or {}).get("uri")
                        if uri:
                            urls.append(uri)
                    for url in urls:
                        key = (tab, ref, url)
                        if key not in seen_links:
                            seen_links.add(key)
                            links.append(SheetLink(tab, ref, url))
                    fill = _non_white_fill_label(cell)
                    if fill:
                        all_colours.add(fill)
                        if abs_row >= 1:
                            body_coloured += 1
                            body_colours.add(fill)
        # Flag when body rows carry fill colours (status/schedule coding) or multiple colours appear
        if body_coloured > 0 or len(all_colours) >= 2:
            colours = sorted(body_colours or all_colours)
            color_coded[tab] = {
                "coloured_cells": body_coloured if body_coloured > 0 else len(all_colours),
                "distinct_colours": colours[:12],
            }

    return SheetAnnotations(notes=notes, links=links, color_coded=color_coded)
