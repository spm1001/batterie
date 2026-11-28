"""
Tell the caller when a deposit now holds a credential (mise-en-space-ruvibu).

The detector (extractors/secrets.py) is pure; this reads the deposit's content
file once, after any fetch, and cues what it found. The cue names kinds and
line numbers, never the matched text: the cue lands in the transcript.
"""

from pathlib import Path

from extractors.secrets import find_secrets
from logging_config import logger
from models import FetchResult

_MAX_SCAN_BYTES = 5 * 1024 * 1024  # bigger is a corpus extraction, not a key email; worst case ~0.4 s per MB, prose ~0.03


def add_secret_cues(result: FetchResult) -> None:
    """Add cues.possible_secrets and a warning when the content file looks credential-bearing."""
    path = Path(result.content_file) if result.content_file else None
    if path is None or not path.is_file():
        return
    try:
        if path.stat().st_size > _MAX_SCAN_BYTES:
            return
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:  # the fetch succeeded; a scan that cannot read must not undo it
        logger.warning("secret scan skipped for %s: %s", path, e)
        return
    findings = find_secrets(text)
    if not findings:
        return
    kinds = sorted({f.kind for f in findings})
    lines = [f.line for f in findings]
    result.cues["possible_secrets"] = {"count": len(findings), "kinds": kinds, "lines": lines[:20]}
    shown = ", ".join(str(n) for n in lines[:5]) + (" …" if len(lines) > 5 else "")
    result.cues.setdefault("warnings", []).append(
        f"{path.name} looks like it holds {len(findings)} credential(s) "
        f"({', '.join(kinds)}; line {shown}). The deposit is now a cleartext "
        f"copy of a secret on disk: don't quote it into the conversation, and "
        f"delete the folder when you're done (rm -r '{result.path}')."
    )
