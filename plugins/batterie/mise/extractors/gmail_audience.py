"""
Gmail thread audience analysis — pure helpers for per-message recipients,
subject shifts, narrowed audiences (internal asides), and safe reply anchors.

Shared by extractors/gmail.py (Promise 5: reading) and tools/reply_draft.py
(Promises 12 & 13: replying without misaddressing or quoting an aside).
"""

import re
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from email.utils import formataddr, getaddresses

from models import EmailMessage

_NOT_LIVE = frozenset({"TRASH", "DRAFT"})
_RE_PREFIX = re.compile(r"^(?:re:\s*)+", re.IGNORECASE)
_REACTION_MIME = "text/vnd.google.email-reaction+json"
_REACTION_BODY = re.compile(r"\breacted\b.{0,40}\bvia gmail\b", re.IGNORECASE)


def payload_has_reaction_part(payload: dict[str, object]) -> bool:
    """True when a Gmail API message payload carries an emoji-reaction MIME part (mise-zeravu)."""
    if str(payload.get("mimeType") or "").lower() == _REACTION_MIME:
        return True
    parts = payload.get("parts")
    if isinstance(parts, list):
        return any(payload_has_reaction_part(p) for p in parts if isinstance(p, dict))
    return False


def is_reaction_message(msg: EmailMessage) -> bool:
    """True when `msg` is a Gmail emoji reaction rather than a real reply (mise-zeravu)."""
    if msg.is_reaction:
        return True
    body = (msg.body_text or "").strip()
    return bool(body and len(body.split()) <= 15 and _REACTION_BODY.search(body))


def extract_email(address: str) -> str:
    """Return the lowercased bare email address, or '' if unparseable."""
    if not address:
        return ""
    for _, addr in getaddresses([address]):
        if addr and "@" in addr:
            return addr.strip().lower()
    return ""


def extract_emails(addresses: Iterable[str]) -> set[str]:
    """Return all lowercased bare email addresses parsed from header strings."""
    out: set[str] = set()
    for raw in addresses:
        if not raw:
            continue
        for _, addr in getaddresses([raw]):
            if addr and "@" in addr:
                out.add(addr.strip().lower())
    return out


def message_audience(msg: EmailMessage) -> set[str]:
    """All lowercased email addresses on a message (From, To, Cc, Bcc)."""
    return extract_emails([msg.from_address, *msg.to_addresses, *msg.cc_addresses, *msg.bcc_addresses])


def subjects_differ(msg_subject: str, thread_subject: str) -> bool:
    """True when a message's subject differs from the thread subject (beyond Re:)."""
    if not msg_subject or not msg_subject.strip():
        return False
    a = _RE_PREFIX.sub("", msg_subject.strip()).strip().lower()
    b = _RE_PREFIX.sub("", (thread_subject or "").strip()).strip().lower()
    return a != b


def display_names_by_email(messages: Sequence[EmailMessage]) -> dict[str, str]:
    """Best display form ('Name <addr>' over bare 'addr') for each email in the thread."""
    entries: dict[str, tuple[str, str]] = {}
    for msg in messages:
        for raw in (msg.from_address, *msg.to_addresses, *msg.cc_addresses, *msg.bcc_addresses):
            if not raw:
                continue
            for display, addr in getaddresses([raw]):
                if not addr or "@" not in addr:
                    continue
                key = addr.strip().lower()
                clean_display = "" if display.strip().lower() == key else display.strip()
                if key not in entries or len(clean_display) > len(entries[key][1]):
                    entries[key] = (addr.strip(), clean_display)
    return {
        k: (formataddr((disp, addr)) if disp else addr)
        for k, (addr, disp) in entries.items()
    }


def _live_indices(messages: Sequence[EmailMessage]) -> list[int]:
    return [
        i for i, m in enumerate(messages)
        if not _NOT_LIVE.intersection(m.label_ids) and not is_reaction_message(m)
    ]


def find_dropped_participants(
    messages: Sequence[EmailMessage],
    exclude: set[str] | None = None,
) -> dict[int, list[str]]:
    """For each live message whose audience drops someone from its reply chain,
    return {message_index: [dropped_lowercased_emails_in_first_seen_order]}.

    Follows In-Reply-To / References when available so a supplier reply on the
    main branch after an internal aside is NOT flagged for omitting someone who
    appeared only on the aside. Falls back to the latest earlier live message
    that included the sender, then to the immediately preceding live message.
    """
    live = _live_indices(messages)
    if len(live) < 2:
        return {}

    excl = {e.lower() for e in (exclude or set()) if e}
    aud: dict[int, set[str]] = {}
    order: list[str] = []
    seen_order: set[str] = set()
    by_mid: dict[str, int] = {}

    for i in live:
        m = messages[i]
        a = message_audience(m)
        aud[i] = a
        for raw in (m.from_address, *m.to_addresses, *m.cc_addresses, *m.bcc_addresses):
            for _, addr in getaddresses([raw or ""]):
                k = addr.strip().lower()
                if k and "@" in k and k not in seen_order:
                    seen_order.add(k)
                    order.append(k)

    ancestors: dict[int, set[str]] = {}
    dropped: dict[int, list[str]] = {}
    prev_live: list[int] = []

    for i in live:
        m = messages[i]
        parent: int | None = None
        if prev_live:
            irt = (m.in_reply_to or "").strip()
            if irt and irt in by_mid:
                parent = by_mid[irt]
            elif m.references:
                for tok in reversed(m.references.split()):
                    if tok.strip() in by_mid:
                        parent = by_mid[tok.strip()]
                        break
            if parent is None:
                sender = extract_email(m.from_address)
                if sender:
                    for p in reversed(prev_live):
                        if sender in aud[p]:
                            parent = p
                            break
            if parent is None:
                parent = prev_live[-1]

        if parent is not None:
            anc = ancestors[parent] | aud[parent]
            ancestors[i] = anc
            has_rcpts = bool(m.to_addresses or m.cc_addresses or m.bcc_addresses)
            if has_rcpts and not m.automated:
                missing = anc - aud[i] - excl
                if missing:
                    dropped[i] = [e for e in order if e in missing]
        else:
            ancestors[i] = set()

        if m.message_id_header and m.message_id_header.strip():
            by_mid[m.message_id_header.strip()] = i
        prev_live.append(i)

    return dropped


def format_dropped_list(emails: Sequence[str], display: dict[str, str], limit: int = 5) -> str:
    """Format dropped addresses concisely, capping long broadcast lists."""
    shown = [display.get(e, e) for e in emails[:limit]]
    rest = len(emails) - len(shown)
    text = ", ".join(shown)
    return f"{text} and {rest} more" if rest > 0 else text


def format_recipient_parts(message: EmailMessage) -> list[str]:
    """Header segments for To/Cc/Bcc (non-empty fields only)."""
    parts: list[str] = []
    if message.to_addresses:
        parts.append(f"To: {', '.join(message.to_addresses)}")
    if message.cc_addresses:
        parts.append(f"Cc: {', '.join(message.cc_addresses)}")
    if message.bcc_addresses:
        parts.append(f"Bcc: {', '.join(message.bcc_addresses)}")
    return parts


def message_status_tag(message: EmailMessage, now: datetime | None = None) -> str:
    """Per-message status tag for unsent drafts, trash, or scheduled sends (Promise 6 / siwoco)."""
    labels = set(message.label_ids or ())
    if "DRAFT" in labels:
        return "[DRAFT — unsent]"
    if "TRASH" in labels:
        return "[TRASH]"
    if not labels and isinstance(message.date, datetime):
        dt = message.date if message.date.tzinfo is not None else message.date.replace(tzinfo=timezone.utc)
        if dt > (now or datetime.now(timezone.utc)):
            return "[SCHEDULED — not yet sent]"
    return ""


def select_safe_anchor(
    messages: Sequence[EmailMessage],
    target_emails: set[str],
    me: str = "",
) -> tuple[int | None, int]:
    """Find the latest live message whose audience includes every target already
    present in the thread.

    Returns (anchor_index, live_messages_skipped_after_anchor).
    Returns (None, 0) when no single live message included all known targets
    (e.g. combining people from two disjoint branches).
    """
    live = _live_indices(messages)
    if not live:
        return None, 0
    me_l = me.lower()
    targets = {e.lower() for e in target_emails if e} - ({me_l} if me_l else set())
    all_live = set().union(*(message_audience(messages[i]) for i in live))
    known = targets & all_live
    if not known:
        return live[-1], 0
    for skipped, idx in enumerate(reversed(live)):
        if known <= message_audience(messages[idx]):
            return idx, skipped
    return None, 0
