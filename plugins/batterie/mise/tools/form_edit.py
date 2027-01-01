"""
Form overwrite — replace an existing Google Form's structure from a spec.

The generic-primitive route to form editing (mise-wemuki): rather than a
bespoke edit DSL, `do(overwrite)` on a form takes the SAME YAML/JSON spec
as `do(create, doc_type='form')`. The edit loop is fetch (structure.json
deposits with every form fetch) → tweak the spec → overwrite. "Append a
checkbox option to Q1" is a one-line spec change.

Mechanics: one atomic forms.batchUpdate — updateFormInfo (title +
description), deleteItem for every existing item (descending index), then
createItem per spec question. Atomic: an invalid spec leaves the form
untouched.

Wholesale-replace caveat (mirrors doc overwrite's "destroys content"): all
existing items are deleted and recreated, so if the form already has
responses, their linkage to the old questions is lost. Fine for the
build-then-send flow; edit response-bearing forms in the Forms UI.
"""

import copy
import logging
from typing import Any

from adapters.forms import fetch_form, list_form_responses
from models import DoResult, MiseError
from tools.common import NO_MATCH_WARNING
from tools.edit_guards import count_mismatch_error
from tools.form_create import (
    _api_batch_update,
    _build_question_item,
    _parse_spec,
    _settings_requests,
    _validate_spec,
)
from validation import sanitize_title

logger = logging.getLogger(__name__)


def _overwrite_requests(
    existing: dict[str, Any], spec: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build the atomic batchUpdate request list for a form overwrite."""
    requests: list[dict[str, Any]] = [{
        "updateFormInfo": {
            # description defaults empty — overwrite is wholesale, so an
            # omitted description clears the old one (documented behaviour).
            "info": {
                "title": spec["title"],
                "description": spec.get("description", ""),
            },
            "updateMask": "title,description",
        }
    }]

    requests.extend(_settings_requests(spec))

    item_count = len(existing.get("items", []))
    for index in range(item_count - 1, -1, -1):
        requests.append({"deleteItem": {"location": {"index": index}}})

    for i, q in enumerate(spec.get("questions", [])):
        requests.append({
            "createItem": {
                "item": _build_question_item(q),
                "location": {"index": i},
            }
        })

    return requests


def form_overwrite(
    file_id: str,
    content: str | None,
    metadata: dict[str, Any],
    *,
    supersede: bool = False,
) -> DoResult | dict[str, Any]:
    """Replace a form's title, description, and questions from a spec.

    Args:
        file_id: The form's Drive file ID (== Forms API formId)
        content: YAML or JSON form spec (same shape as create)
        metadata: Pre-fetched Drive metadata (from dispatch)

    Returns:
        DoResult on success, error dict on failure
    """
    if not content:
        return {"error": True, "kind": "invalid_input",
                "message": "Form overwrite requires 'content' with a YAML or "
                           "JSON form spec (same shape as create: title, "
                           "description, questions). Tip: fetch the form "
                           "first — structure.json shows the current state."}

    try:
        spec = _parse_spec(content)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}

    if spec.get("title"):
        spec["title"] = sanitize_title(spec["title"])
    else:
        # Overwrite may reasonably omit title — keep the form's current one
        spec["title"] = metadata.get("name", "Untitled form")

    errors = _validate_spec(spec)
    if errors:
        return {"error": True, "kind": "invalid_input",
                "message": f"Invalid form spec: {'; '.join(errors)}"}

    try:
        existing = fetch_form(file_id)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value,
                "message": f"Could not load form '{file_id}': {e.message}"}

    if not supersede:
        try:
            responses, truncated = list_form_responses(file_id)
        except MiseError as e:
            return {"error": True, "kind": e.kind.value,
                    "message": f"Could not verify whether form '{file_id}' has live responses before overwriting: {e.message}"}
        if responses:
            n = len(responses)
            count_label = f"{n}+" if truncated else str(n)
            noun = "response" if n == 1 and not truncated else "responses"
            return {
                "error": True,
                "kind": "conflict",
                "message": (
                    f"Refusing to overwrite form '{spec['title']}': it already has "
                    f"{count_label} live {noun}. Overwrite deletes and recreates every "
                    f"question (changing every itemId/questionId), which severs linkage "
                    f"to existing responses. Edit response-bearing forms in the Forms UI "
                    f"instead, or pass supersede=True only if the user explicitly wants "
                    f"to replace all questions anyway."
                ),
                "cues": {"response_count": n, "responses_truncated": truncated},
            }

    requests = _overwrite_requests(existing, spec)
    replaced = len(existing.get("items", []))
    questions = spec.get("questions", [])

    logger.info(
        "form overwrite: form=%s items %d -> %d", file_id, replaced, len(questions)
    )

    write_control = (
        {"requiredRevisionId": existing["revisionId"]}
        if existing.get("revisionId") else None
    )
    try:
        if write_control:
            _api_batch_update(file_id, requests, write_control=write_control)
        else:
            _api_batch_update(file_id, requests)
    except MiseError as e:
        if "revision" in e.message.lower():
            return {
                "error": True,
                "kind": "conflict",
                "message": (
                    f"Form '{spec['title']}' was edited in Google Forms while this overwrite "
                    f"was prepared (revision mismatch). Re-fetch the form, merge any changes, "
                    f"and try again. Google said: {e.message}"
                ),
            }
        return {"error": True, "kind": e.kind.value, "message": e.message}

    return DoResult(
        file_id=file_id,
        title=spec["title"],
        web_link=f"https://docs.google.com/forms/d/{file_id}/edit",
        operation="overwrite",
        cues={
            "question_count": len(questions),
            "items_replaced": replaced,
            "warnings": [
                "Form overwrite replaces ALL questions wholesale — if this "
                "form already has responses, their linkage to the old "
                "questions is lost. Edit response-bearing forms in the "
                "Forms UI instead."
            ],
            "responder_url": existing.get("responderUri", ""),
        },
        extras={"type": "form"},
    )


def _replace_in_item(
    item: dict[str, Any], find: str, replace: str,
) -> tuple[dict[str, Any] | None, list[str], int]:
    """Return (updated_item, update_mask_fields, occurrences) for one Form item, preserving IDs.

    Forms API updateItem requires the item's kind oneof (questionItem, textItem, etc.)
    to remain present on the payload even when updateMask only names 'title' or 'description'.
    """
    count = 0
    masks: list[str] = []
    out = copy.deepcopy(item)

    for field in ("title", "description"):
        val = out.get(field)
        if isinstance(val, str) and find in val:
            n = val.count(find)
            new_val = val.replace(find, replace)
            if field == "title" and "\n" in new_val:
                raise ValueError(
                    "Forms API rejects newlines inside an item title — "
                    "put multi-line text in the item description instead."
                )
            out[field] = new_val
            masks.append(field)
            count += n

    if "questionItem" in out:
        q = out["questionItem"].get("question") or {}
        qi_changed = 0
        for opt in (q.get("choiceQuestion") or {}).get("options") or []:
            val = opt.get("value")
            if isinstance(val, str) and find in val:
                qi_changed += val.count(find)
                opt["value"] = val.replace(find, replace)
        sq = q.get("scaleQuestion") or {}
        for k in ("lowLabel", "highLabel"):
            val = sq.get(k)
            if isinstance(val, str) and find in val:
                qi_changed += val.count(find)
                sq[k] = val.replace(find, replace)
        if qi_changed:
            masks.append("questionItem")
            count += qi_changed

    if "questionGroupItem" in out:
        gi = out["questionGroupItem"]
        gi_changed = 0
        for opt in ((gi.get("grid") or {}).get("columns") or {}).get("options") or []:
            val = opt.get("value")
            if isinstance(val, str) and find in val:
                gi_changed += val.count(find)
                opt["value"] = val.replace(find, replace)
        for q in gi.get("questions") or []:
            rq = q.get("rowQuestion") or {}
            val = rq.get("title")
            if isinstance(val, str) and find in val:
                gi_changed += val.count(find)
                rq["title"] = val.replace(find, replace)
        if gi_changed:
            masks.append("questionGroupItem")
            count += gi_changed

    return (out, masks, count) if count else (None, [], 0)


def form_replace_text(
    file_id: str,
    find: str,
    replace: str,
    metadata: dict[str, Any],
    count: int | None = None,
) -> DoResult | dict[str, Any]:
    """Surgically replace text inside a live Google Form via updateItem/updateFormInfo.

    Preserves every itemId and questionId so existing responses remain linked,
    and passes writeControl.requiredRevisionId against concurrent Forms UI edits.
    """
    try:
        existing = fetch_form(file_id)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value,
                "message": f"Could not load form '{file_id}': {e.message}"}

    requests: list[dict[str, Any]] = []
    occurrences = 0
    items_updated = 0

    info = existing.get("info") or {}
    info_updates: dict[str, str] = {}
    for field in ("title", "description"):
        val = info.get(field)
        if isinstance(val, str) and find in val:
            occurrences += val.count(find)
            info_updates[field] = val.replace(find, replace)
    if info_updates:
        requests.append({
            "updateFormInfo": {
                "info": info_updates,
                "updateMask": ",".join(info_updates),
            }
        })

    for idx, item in enumerate(existing.get("items") or []):
        try:
            updated, masks, n = _replace_in_item(item, find, replace)
        except ValueError as e:
            return {"error": True, "kind": "invalid_input", "message": str(e)}
        if updated:
            requests.append({
                "updateItem": {
                    "item": updated,
                    "location": {"index": idx},
                    "updateMask": ",".join(masks),
                }
            })
            occurrences += n
            items_updated += 1

    if count is not None and occurrences != count:
        return count_mismatch_error(count, occurrences, find, target="Google Form")
    if count is not None and not existing.get("revisionId"):
        return {
            "error": True,
            "kind": "internal",
            "message": (
                "Could not read a form revisionId before guarded replace_text — "
                "refusing rather than writing unguarded. Retry, or drop count=. "
                "Nothing was written."
            ),
        }

    title = info_updates.get("title") or info.get("title") or metadata.get("name", file_id)
    cues: dict[str, Any] = {
        "find": find,
        "replace": replace,
        "occurrences_changed": occurrences,
        "items_updated": items_updated,
        "preserved_item_ids": True,
    }
    if occurrences == 0:
        cues["warnings"] = [NO_MATCH_WARNING]
    else:
        write_control = (
            {"requiredRevisionId": existing["revisionId"]}
            if existing.get("revisionId") else None
        )
        try:
            if write_control:
                _api_batch_update(file_id, requests, write_control=write_control)
            else:
                _api_batch_update(file_id, requests)
        except MiseError as e:
            if "revision" in e.message.lower():
                return {
                    "error": True,
                    "kind": "conflict",
                    "message": (
                        f"Form '{title}' was edited in Google Forms while this replace_text "
                        f"was prepared (revision mismatch). Re-fetch and retry. Google said: {e.message}"
                    ),
                }
            return {"error": True, "kind": e.kind.value, "message": e.message}

    return DoResult(
        file_id=file_id,
        title=title,
        web_link=f"https://docs.google.com/forms/d/{file_id}/edit",
        operation="replace_text",
        cues=cues,
        extras={"type": "form"},
    )
