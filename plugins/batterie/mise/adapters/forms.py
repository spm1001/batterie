"""
Forms adapter — Google Forms API v1 wrapper.

Fetches form structure (questions, sections, options) via Forms REST API.
"""

from typing import Any

from retry import with_retry
from adapters.http_client import get_sync_client


_FORMS_API = "https://forms.googleapis.com/v1/forms"


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def fetch_form(form_id: str) -> dict[str, Any]:
    """Fetch form structure from the Forms API."""
    client = get_sync_client()
    return client.get_json(f"{_FORMS_API}/{form_id}")


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def list_form_responses(
    form_id: str, *, max_responses: int = 500,
) -> tuple[list[dict[str, Any]], bool]:
    """List submitted form responses via forms.responses.list (works with drive scope).

    Google returns 200 {} when a form has zero responses. Returns (responses, truncated).
    """
    client = get_sync_client()
    out: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(10):
        params: dict[str, str] = {"pageSize": str(min(500, max(1, max_responses - len(out))))}
        if token:
            params["pageToken"] = token
        data = client.get_json(f"{_FORMS_API}/{form_id}/responses", params=params)
        out.extend(data.get("responses") or [])
        token = data.get("nextPageToken")
        if not token or len(out) >= max_responses:
            break
    return out[:max_responses], bool(token) or len(out) > max_responses
