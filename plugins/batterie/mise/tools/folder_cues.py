"""What a folder create ignores, said out loud (mise-tijeko).

A folder holds no content, so content=/source=/file_path= and the Docs-only
page_setup= have nothing to act on. They used to vanish in silence. Put to
blank-slate callers, 5 of 8 wanted the folder made WITH a warning (3 wanted a
refusal; nobody wanted silence to go on, and 7 of 8 would distrust a tool that
quietly minted a doc inside the folder for them) — so the folder is created
and the result says what was ignored and where the text could go instead.
"""

from typing import Any

from models import DoResult


def warn_folder_ignored(
    result: DoResult | dict[str, Any],
    *,
    content: str | None,
    source: str | None,
    file_path: str | None,
    page_setup: str | None,
) -> DoResult | dict[str, Any]:
    """Append an ignored-params warning to a successful folder create."""
    if not isinstance(result, DoResult):
        return result
    warnings: list[str] = []
    body = [name for name, value in
            (("content", content), ("source", source), ("file_path", file_path)) if value]
    if body:
        warnings.append(
            f"{', '.join(n + '=' for n in body)} ignored — a folder holds no "
            f"content. To put it in a doc inside this folder: do(create, "
            f"doc_type='doc', folder_id='{result.file_id}', …).")
    if page_setup:
        warnings.append("page_setup= applies only to doc_type='doc' — ignored for this folder.")
    if warnings:
        result.cues.setdefault("warnings", []).extend(warnings)
    return result


def warn_root_landing(result: DoResult | dict[str, Any], folder_id: str | None) -> DoResult | dict[str, Any]:
    """Say loudly when a create landed loose in My Drive root (mise-en-space-vivilu).

    The 17 Aug 2026 census found 210 loose files in My Drive root, a visible
    slice of them agent probe docs, while every one of those creates had
    returned a quiet cues.folder 'My Drive'. A named flag and an instruction
    are what get a session to file or trash what it made before it closes.
    """
    if not isinstance(result, DoResult) or folder_id:
        return result
    result.cues["root_landing"] = True
    result.cues.setdefault("warnings", []).append(
        f"'{result.title}' landed loose in My Drive root (no folder_id), where "
        f"nothing sweeps it. If it was a probe or scratch file, do(trash, "
        f"file_id='{result.file_id}') before you finish; otherwise do(move, "
        f"file_id='{result.file_id}', folder_id=…) it into a folder."
    )
    return result


def validate_drive_properties(properties: Any) -> dict[str, str] | None:
    """Validate public Drive file properties (Promise 13 / mise-vehojo).

    Drive allows public properties visible to all OAuth clients (unlike private
    appProperties). Each key + value pair is capped at 124 bytes in UTF-8.
    """
    if properties is None:
        return None
    if not isinstance(properties, dict):
        raise ValueError("properties must be a dict of {key: value} strings.")
    cleaned: dict[str, str] = {}
    for k, v in properties.items():
        if not isinstance(k, str) or not k.strip():
            raise ValueError(f"Drive property key must be a non-empty string, got {k!r}.")
        if not isinstance(v, str):
            raise ValueError(f"Drive property value for {k!r} must be a string, got {type(v).__name__}.")
        if len(k.encode("utf-8")) + len(v.encode("utf-8")) > 124:
            raise ValueError(
                f"Drive property {k!r} exceeds Google's 124-byte UTF-8 limit for key + value."
            )
        cleaned[k] = v
    return cleaned
