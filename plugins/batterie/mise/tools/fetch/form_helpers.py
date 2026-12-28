"""Form fetch helpers — responses, publish state, and settings cues.

Kept separate from tools/fetch/drive.py so drive.py stays below its size
ratchet while fetch_form_file surfaces settings, publish state, and live
responses cleanly.
"""

from pathlib import Path
from typing import Any

import orjson

from adapters.forms import list_form_responses
from extractors.forms import form_settings_summary
from models import MiseError
from token_store import CredentialsUnavailable


def load_form_responses(file_id: str) -> tuple[list[dict[str, Any]] | None, bool, str | None]:
    """Best-effort forms.responses.list; fails open if unreadable."""
    try:
        responses, truncated = list_form_responses(file_id)
        return responses, truncated, None
    except (MiseError, CredentialsUnavailable) as e:
        return None, False, f"Could not read form responses: {e}"


def enrich_form_deposit(
    folder: Path,
    form_data: dict[str, Any],
    responses: list[dict[str, Any]] | None,
    responses_truncated: bool,
    response_warning: str | None,
    extra: dict[str, Any],
    result_meta: dict[str, Any],
    cues: dict[str, Any],
) -> None:
    """Attach settings, publish state, and response data to manifest, metadata, and cues."""
    summary = form_settings_summary(form_data)
    if summary["email_collection"]:
        extra["email_collection"] = summary["email_collection"]
        result_meta["email_collection"] = summary["email_collection"]
    if summary["has_publish_settings"]:
        extra["is_published"] = summary["is_published"]
        extra["is_accepting_responses"] = summary["is_accepting_responses"]
        result_meta["is_published"] = summary["is_published"]
        result_meta["is_accepting_responses"] = summary["is_accepting_responses"]
        if not summary["is_published"]:
            cues.setdefault("warnings", []).append("This form is UNPUBLISHED and not accepting responses.")
        elif not summary["is_accepting_responses"]:
            cues.setdefault("warnings", []).append("This form is published but NOT currently accepting responses.")
    if form_data.get("responderUri"):
        extra["responder_url"] = form_data["responderUri"]
        result_meta["responder_url"] = form_data["responderUri"]
    if responses is not None:
        extra["response_count"] = len(responses)
        result_meta["response_count"] = len(responses)
        cues["response_count"] = len(responses)
        if responses_truncated:
            cues["responses_truncated"] = True
        if responses:
            (folder / "responses.json").write_bytes(orjson.dumps(responses, option=orjson.OPT_INDENT_2))
    elif response_warning:
        cues.setdefault("warnings", []).append(response_warning)
