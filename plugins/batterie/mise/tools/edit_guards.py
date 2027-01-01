"""
Shared edit guards — count=N verification and restore_comment= handling (mise-en-space-kidama).

Separated from tools/edit.py to keep edit.py within the 500-line module cap.

Docs count=N semantics (probed live 31 Dec 2026; see
docs/research/2026-12-31-kidama-docs-replace-all-text-probe/NOTES.md):
- documents.get with includeTabsContent=true, suggestionsViewMode=PREVIEW_SUGGESTIONS_ACCEPTED,
  and fields="documentId,title,revisionId,tabs" returns revisionId alongside every tab
  (including nested childTabs) in the exact text view replaceAllText matches against.
- replaceAllText never matches across paragraph breaks (\n) or non-textRun elements
  (inline objects, footnote references, chips), and searches body, headers, footers,
  and footnotes across all tabs.
- writeControl accepts requiredRevisionId alongside writeMode=SUGGEST so count=N and
  suggest=True compose atomically.
"""

import functools
import inspect
from typing import Any, Callable

from models import DoResult, MiseError
from retry import with_retry
from tools.common import markdown_marker_hint
from tools.doc_control_chars import find_string_warning
from tools.suggestions import NBSP, _DIRECT

_DOCS_API = "https://docs.googleapis.com/v1/documents"


def validate_count(count: Any) -> dict[str, Any] | None:
    """Validate optional count=N guard. None is unguarded; otherwise int >= 1."""
    if count is None:
        return None
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        return {
            "error": True,
            "kind": "invalid_input",
            "message": (
                f"count= must be a whole number of 1 or more (got {count!r}); "
                "it is how many times find must match, or nothing is written."
            ),
        }
    return None


def validate_restore_comment(restore_comment: Any, op: str) -> dict[str, Any] | None:
    """Allow restore_comment=None/False on surgical edits; refuse explicit True."""
    if restore_comment is None or restore_comment is False:
        return None
    if restore_comment is True:
        return {
            "error": True,
            "kind": "invalid_input",
            "message": (
                f"restore_comment=True applies only to overwrite on a Google Doc — "
                f"{op} never posts a restore comment (Google Doc edits return "
                f"cues.restore_point instead). Drop restore_comment= or pass "
                f"restore_comment=False to proceed. Nothing was written."
            ),
        }
    return {
        "error": True,
        "kind": "invalid_input",
        "message": f"restore_comment= must be True or False (got {restore_comment!r}).",
    }


def apply_restore_comment_note(
    result: DoResult | dict[str, Any],
    op: str,
    restore_comment: bool | None,
) -> DoResult | dict[str, Any]:
    """Attach a non-clobbering note cue when restore_comment=False was passed."""
    if restore_comment is False and isinstance(result, DoResult):
        result.cues["restore_comment_note"] = (
            f"restore_comment=False noted — {op} never posts a restore comment "
            "(only overwrite on a Google Doc does)."
        )
    return result


def guard_restore_comment(op: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator: validate restore_comment (positional or keyword) and annotate DoResult on False."""
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                bound = sig.bind_partial(*args, **kwargs)
                rc = bound.arguments.get("restore_comment")
            except TypeError:
                rc = kwargs.get("restore_comment")
            if err := validate_restore_comment(rc, op):
                return err
            return apply_restore_comment_note(fn(*args, **kwargs), op, rc)
        return wrapper
    return decorator


def count_mismatch_error(
    expected: int,
    found: int,
    find: str,
    *,
    target: str,
    per_tab: list[tuple[str, int]] | None = None,
    extra_hint: str = "",
) -> dict[str, Any]:
    """Uniform refusal when count=N does not match the actual occurrence count."""
    if per_tab and len(per_tab) > 1:
        tab_summary = ", ".join(f"{title!r}: {n}" for title, n in per_tab)
        msg = (
            f"replace_text NOT applied — expected count={expected} match(es) of "
            f"{find!r}, found {found} across {len(per_tab)} tabs ({tab_summary}). "
            "Nothing was written."
        )
    else:
        msg = (
            f"replace_text NOT applied — expected count={expected} match(es) of "
            f"{find!r}, found {found} in this {target}. Nothing was written."
        )
    if found > expected:
        msg += (
            f" Add surrounding words to find to make it unique, or pass count={found} "
            f"if all {found} matches are meant."
        )
    elif found == 0 and extra_hint:
        msg += f" {extra_hint.strip()}"
    return {
        "error": True,
        "kind": "invalid_input",
        "message": msg,
        "details": {"expected": expected, "found": found, "written": False},
    }


def _count_in_elements(elements: Any, find: str) -> int:
    """Count non-overlapping case-sensitive occurrences of find in StructuralElements."""
    total = 0
    for elem in elements or []:
        if not isinstance(elem, dict):
            continue
        para = elem.get("paragraph")
        if isinstance(para, dict):
            chunks: list[str] = []
            buf: list[str] = []
            for pe in para.get("elements") or []:
                tr = pe.get("textRun") if isinstance(pe, dict) else None
                if isinstance(tr, dict):
                    buf.append(tr.get("content") or "")
                else:
                    if buf:
                        chunks.append("".join(buf))
                        buf = []
            if buf:
                chunks.append("".join(buf))
            if chunks and chunks[-1].endswith("\n"):
                chunks[-1] = chunks[-1][:-1]
            for chunk in chunks:
                total += chunk.count(find)
        table = elem.get("table")
        if isinstance(table, dict):
            for row in table.get("tableRows") or []:
                for cell in (row or {}).get("tableCells") or []:
                    total += _count_in_elements((cell or {}).get("content"), find)
        toc = elem.get("tableOfContents")
        if isinstance(toc, dict):
            total += _count_in_elements(toc.get("content"), find)
    return total


def _count_in_document_tab(doc_tab: dict[str, Any], find: str) -> int:
    """Count matches in one documentTab (body, headers, footers, footnotes)."""
    total = _count_in_elements((doc_tab.get("body") or {}).get("content"), find)
    for bucket in ("headers", "footers", "footnotes"):
        mapping = doc_tab.get(bucket)
        if isinstance(mapping, dict):
            for entry in mapping.values():
                if isinstance(entry, dict):
                    total += _count_in_elements(entry.get("content"), find)
    return total


def count_doc_matches(doc: dict[str, Any], find: str) -> tuple[int, list[tuple[str, int]]]:
    """Count matches of find across every tab (including nested childTabs).

    Returns (total_matches, [(tab_title, tab_matches), ...]).
    """
    per_tab: list[tuple[str, int]] = []
    tabs = doc.get("tabs")
    if isinstance(tabs, list) and tabs:
        def walk(nodes: Any) -> None:
            for node in nodes or []:
                if not isinstance(node, dict):
                    continue
                title = (node.get("tabProperties") or {}).get("title") or "Untitled"
                n = _count_in_document_tab(node.get("documentTab") or {}, find)
                per_tab.append((title, n))
                walk(node.get("childTabs"))

        walk(tabs)
    else:
        title = doc.get("title") or "Untitled"
        per_tab.append((title, _count_in_document_tab(doc, find)))
    return sum(n for _, n in per_tab), per_tab


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def _fetch_doc_for_count(file_id: str, client_factory: Callable[[], Any]) -> dict[str, Any]:
    client = client_factory()
    return client.get_json(
        f"{_DOCS_API}/{file_id}",
        params={
            "includeTabsContent": "true",
            "suggestionsViewMode": "PREVIEW_SUGGESTIONS_ACCEPTED",
            "fields": "documentId,title,revisionId,tabs",
        },
    )


def _nbsp_hint_from_doc(doc: dict[str, Any], find: str, suggest: bool) -> str:
    """Check the already-fetched Doc for NBSPs (U+00A0) instead of ordinary spaces."""
    if " " not in find:
        return ""
    nbsp_hits, _ = count_doc_matches(doc, find.replace(" ", NBSP))
    if nbsp_hits == 0:
        return ""
    msg = (
        "The document DOES contain that text with non-breaking spaces "
        "(U+00A0) between the words — the signature of a document imported "
        "from Word. Retry with NBSPs in find=, or pick a single word."
    )
    return f"{msg} {_DIRECT}" if suggest else msg


def preflight_doc_count(
    client_factory: Callable[[], Any],
    file_id: str,
    find: str,
    expected: int,
    *,
    suggest: bool = False,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Fetch doc, count matches, and pin revisionId before a guarded Doc replace_text.

    Calls client_factory inside @with_retry so CredentialsUnavailable converts to
    MiseError(AUTH_EXPIRED) consistently with the unguarded path.
    """
    try:
        doc = _fetch_doc_for_count(file_id, client_factory)
    except MiseError as e:
        return None, {"error": True, "kind": e.kind.value, "message": e.message}
    revision_id = doc.get("revisionId")
    if not revision_id:
        return None, {
            "error": True,
            "kind": "internal",
            "message": (
                "Could not read a document revisionId before guarded replace_text — "
                "refusing rather than writing unguarded. Retry, or drop count=. "
                "Nothing was written."
            ),
        }
    found, per_tab = count_doc_matches(doc, find)
    if found != expected:
        hints = [
            h for h in (
                find_string_warning(find),
                markdown_marker_hint(find),
                _nbsp_hint_from_doc(doc, find, suggest) if found == 0 else "",
            ) if h
        ]
        return None, count_mismatch_error(
            expected, found, find,
            target="Google Doc",
            per_tab=per_tab,
            extra_hint=" ".join(hints),
        )
    return {
        "title": doc.get("title", "Untitled"),
        "revision_id": revision_id,
        "tab_titles": [title for title, _ in per_tab],
        "expected": expected,
    }, None


def reconcile_doc_occurrences(
    raw_occurrences: int,
    tab_titles: list[Any],
    preflight: dict[str, Any] | None,
) -> tuple[int, int | None, str | None]:
    """Compare Google's reported occurrencesChanged against the pre-write count= guard.

    Returns (reported_occurrences, api_occurrences_reported_or_none, warning_or_none).
    Any disagreement emits a plain warning; multi-tab over-counts (mise-en-space-lojosi)
    keep the verified count while disclosing Google's raw figure.
    """
    if not preflight or raw_occurrences == preflight["expected"]:
        return raw_occurrences, None, None
    exp = preflight["expected"]
    if len(tab_titles) > 1 and raw_occurrences > exp:
        return (
            exp,
            raw_occurrences,
            f"Google Docs reported occurrencesChanged={raw_occurrences} across "
            f"{len(tab_titles)} tabs (known multi-tab API over-count, mise-en-space-lojosi); "
            f"pre-write count under requiredRevisionId verified {exp} match(es). "
            "Re-fetch to verify if unsure.",
        )
    return (
        raw_occurrences,
        None,
        f"Pre-write count= guard verified {exp} match(es), but Google Docs reported "
        f"occurrencesChanged={raw_occurrences} — re-fetch the document to verify what changed.",
    )


def is_revision_mismatch(err: MiseError) -> bool:
    """True when Docs batchUpdate refused a stale writeControl.requiredRevisionId."""
    return "revision" in (err.message or "").lower()
