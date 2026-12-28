"""
Library-level iterate-all helpers for Drive pagination (mise-gajicu).

Agents stay protected by list_folder()'s 300-item and search_files()'s
1,000-item default page budgets and walk further via explicit cursor= tokens.
In-process library callers (e.g. corpus hydration) that genuinely want the whole
population call iter_folder() or iter_search_files() to walk cursors to
exhaustion in one call.
"""

from __future__ import annotations

from adapters.drive import list_folder, search_files
from models import (
    DriveSearchResult,
    DriveSearchResults,
    FolderFile,
    FolderItem,
    FolderListing,
)


def iter_folder(folder_id: str) -> FolderListing:
    """List every direct child of a Drive folder by walking pagination cursors."""
    subfolders: list[FolderItem] = []
    files: list[FolderFile] = []
    cursor: str | None = None

    while True:
        page = list_folder(folder_id, page_token=cursor)
        subfolders.extend(page.subfolders)
        files.extend(page.files)
        if not page.next_page_token:
            break
        cursor = page.next_page_token

    types = sorted({f.mime_type for f in files if f.mime_type})
    return FolderListing(
        subfolders=subfolders,
        files=files,
        file_count=len(files),
        folder_count=len(subfolders),
        item_count=len(subfolders) + len(files),
        types=types,
        truncated=False,
        next_page_token=None,
    )


def iter_search_files(
    query: str,
    *,
    include_shared_drives: bool = True,
    folder_id: str | None = None,
    page_batch: int = 1000,
) -> DriveSearchResults:
    """Walk all pages of a Drive files.list search query with no local cap."""
    all_results: list[DriveSearchResult] = []
    cursor: str | None = None
    incomplete = False

    while True:
        page = search_files(
            query,
            max_results=page_batch,
            include_shared_drives=include_shared_drives,
            folder_id=folder_id,
            page_token=cursor,
        )
        all_results.extend(page.results)
        incomplete = incomplete or page.incomplete
        if not page.next_page_token:
            break
        cursor = page.next_page_token

    return DriveSearchResults(
        results=all_results,
        truncated=False,
        incomplete=incomplete,
        next_page_token=None,
    )
