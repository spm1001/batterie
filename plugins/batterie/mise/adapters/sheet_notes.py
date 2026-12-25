"""Notes on cells: the little pop-up text, which the Sheets values API never returns.

Kept apart from comments: a note belongs to one cell, has no author or thread, and Drive's comments API does not list it.
"""

from typing import Any

from models import SheetNote

_SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
# Naming only `note` keeps this cheap: Google sends rows down to the last note and nothing else
# (under 1 KB for a 6,000-row sheet with one note, 25 Dec 2026).
_NOTE_FIELDS = "sheets(properties(title),data(startRow,startColumn,rowData(values(note))))"


def a1(row: int, column: int) -> str:
    """Zero-based row and column to a cell name: (3, 2) is C4."""
    letters = ""
    column += 1
    while column:
        column, rest = divmod(column - 1, 26)
        letters = chr(65 + rest) + letters
    return f"{letters}{row + 1}"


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
