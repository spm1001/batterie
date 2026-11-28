"""
A message waiting in Gmail's Scheduled folder, named on the thread fetch
(mise-en-space-redoha).

Measured read-only on the live ITV mailbox, 28 Nov 2026: a scheduled message
carries NO labelIds at all (not DRAFT, not SENT), and its Date header and
internalDate both equal the scheduled send time, which is in the future.
drafts.list q=in:scheduled returned 0 — scheduling takes the message out of
the drafts collection, so do(draft)/replace_text on its old draft id has
nothing to update (a 404, not a silent unschedule).

So the signature is: no labels, and a date still ahead of now. An archived
received message can also be unlabelled, but its date is in the past, which
is why both halves are required.
"""

from datetime import datetime, timezone
from typing import Any, Iterable

from models import EmailMessage


def add_scheduled_send_cues(cues: dict[str, Any], messages: Iterable[EmailMessage]) -> None:
    """Add `cues.scheduled_send` and a warning when the thread holds a scheduled message."""
    now = datetime.now(timezone.utc)
    scheduled = [
        {"message_id": m.message_id, "send_at": m.date.isoformat()}
        for m in messages
        if not m.label_ids and m.date is not None and m.date > now
    ]
    if not scheduled:
        return
    cues["scheduled_send"] = scheduled
    when = ", ".join(s["send_at"] for s in scheduled)
    cues.setdefault("warnings", []).append(
        f"This thread holds {len(scheduled)} message(s) scheduled to send at {when}: "
        f"scheduled, not sent and not a draft. mise cannot edit or unschedule it, "
        f"since scheduling removes it from Drafts; to change it, open Gmail's "
        f"Scheduled folder and use Cancel send, which turns it back into a draft."
    )
