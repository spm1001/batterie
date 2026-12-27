"""
Reply draft operation — create threaded Gmail reply drafts via do() verb.

Fetches the thread, infers recipients from the last message, builds
threading headers, and creates a draft that appears in the correct
Gmail conversation. Draft-only: user reviews and sends from Gmail.
"""

import logging
import re
from email.utils import formataddr, getaddresses
from typing import Any

from adapters.gmail import (
    IncludedLink,
    fetch_thread,
    create_reply_draft,
    delete_draft,
    list_thread_drafts,
    _build_references,
    _ensure_re_prefix,
)
from cues_util import current_user_email
from extractors.gmail_audience import (
    display_names_by_email,
    extract_emails,
    find_dropped_participants,
    format_dropped_list,
    is_reaction_message,
    message_audience,
    select_safe_anchor,
)
from models import DoResult, EmailMessage, MiseError
from tools.reply_quote import build_quote, validate_quote
from tools.draft import (
    _content_to_html,
    _fetch_signature,
    _format_links_text,
    _format_links_html,
    _resolve_include,
    remember_write,
)
from validation import validate_gmail_id

logger = logging.getLogger(__name__)

# Regex to extract bare email from "Display Name <email@example.com>" format
_EMAIL_PATTERN = re.compile(r"<([^>]+)>")


def _extract_email(address: str) -> str:
    """Extract bare email from an address that may include a display name."""
    match = _EMAIL_PATTERN.search(address)
    return match.group(1).lower() if match else address.strip().lower()


def _infer_recipients(
    last_message: "EmailMessage",
    authenticated_email: str | None = None,
) -> tuple[str, str | None]:
    """
    Infer simple-reply recipients from the anchor message.

    When the authenticated user sent the anchor message (chasing a quiet
    correspondent, mise-hosiwu), reply to that message's To recipients
    (falling back to Cc) rather than to the user themselves — matching
    Gmail's Reply on a sent message. Returns ("", None) for a self-only
    message so do_reply_draft can refuse and ask for to=.
    """
    me = (authenticated_email or "").lower()
    if me and _extract_email(last_message.from_address) == me:
        to_others = [a for a in last_message.to_addresses if _extract_email(a) != me]
        if to_others:
            return ", ".join(to_others), None
        cc_others = [a for a in last_message.cc_addresses if _extract_email(a) != me]
        if cc_others:
            return ", ".join(cc_others), None
        return "", None
    return last_message.from_address, None


def _infer_recipients_all(
    last_message: "EmailMessage",
    authenticated_email: str | None = None,
) -> tuple[str, str | None]:
    """
    Infer reply-all recipients from the anchor message.

    When someone else sent it: To = sender, Cc = original To + Cc minus sender
    and self. When the authenticated user sent it (mise-hosiwu): To = original
    To minus self, Cc = original Cc minus self (or To = Cc if To was only self).
    """
    me = (authenticated_email or "").lower()
    sender = last_message.from_address
    sender_email = _extract_email(sender)

    if me and sender_email == me:
        to_others = [a for a in last_message.to_addresses if _extract_email(a) != me]
        to_emails = {_extract_email(a) for a in to_others}
        cc_others = [
            a for a in last_message.cc_addresses
            if _extract_email(a) not in to_emails | {me}
        ]
        if to_others:
            return ", ".join(to_others), (", ".join(cc_others) or None)
        if cc_others:
            return ", ".join(cc_others), None
        return "", None

    # Collect all addresses from To + Cc, excluding sender and self
    exclude = {sender_email}
    if me:
        exclude.add(me)

    all_addresses: list[str] = []
    for addr in last_message.to_addresses + last_message.cc_addresses:
        if _extract_email(addr) not in exclude:
            all_addresses.append(addr)

    cc = ", ".join(all_addresses) if all_addresses else None
    return sender, cc


def _parse_cc(cc: str) -> list[tuple[str, str]]:
    """The caller's cc as (name, address) pairs; ValueError if it won't parse.

    getaddresses, not split(","): a display name like "Smith, Jo" carries a
    comma. But on Pythons carrying the CVE-2023-27043 fix, ONE malformed
    element makes getaddresses return [('', '')] for the whole list — so a
    trailing comma once wiped the entire reply-all audience to no Cc at all
    (caught by the essayeur before release). Trailing separators and bare
    semicolons are normalised first; anything still unparseable refuses,
    because merging a half-parsed list is the silent drop this replaced.
    """
    cleaned = cc.strip().strip(",;").strip()
    if '"' not in cleaned:
        cleaned = ", ".join(p.strip() for p in re.split(r"[;,]", cleaned) if p.strip())
    pairs = getaddresses([cleaned]) if cleaned else []
    if not pairs or any("@" not in addr for _, addr in pairs):
        raise ValueError(
            f"cc={cc!r} doesn't parse as an address list — nothing was drafted. "
            "Separate addresses with commas: cc='a@example.com, B <b@example.com>'.")
    return pairs


def _merge_cc(
    inferred: str | None,
    explicit: list[tuple[str, str]],
    exclude: set[str] | None = None,
) -> str | None:
    """Reply-all's inferred Cc plus the caller's parsed cc, deduped on the address
    and excluding anyone already in To or self.
    """
    blocked = {e.lower() for e in (exclude or set()) if e}
    seen: set[str] = set(blocked)
    merged: list[str] = []
    if inferred:
        for name, addr in getaddresses([inferred]):
            if addr and addr.lower() not in seen:
                seen.add(addr.lower())
                merged.append(formataddr((name, addr)) if name else addr)
    for name, addr in explicit:
        if addr and addr.lower() not in seen:
            seen.add(addr.lower())
            merged.append(formataddr((name, addr)) if name else addr)
    return ", ".join(merged) or None


def _format_existing_drafts(existing: list[dict[str, str]]) -> str:
    """Render existing-draft details for the guard's teaching error."""
    parts = []
    for d in existing:
        snippet = d.get("snippet", "")[:80]
        parts.append(f"{d['draft_id']} ({snippet!r})")
    return "; ".join(parts)


_NOT_LIVE = {"TRASH", "DRAFT"}


def _reply_anchor(messages: list[EmailMessage]) -> tuple[EmailMessage, int]:
    """The last LIVE non-reaction message and how many trashed/draft/reaction messages sat after it.

    Trashed messages stay in the thread from the API's view (mise-newidu,
    mise-womuse), and Gmail emoji reactions arrive as ordinary messages
    (mise-zeravu) that hide a reply draft under the thumbs-up if anchored on.
    """
    for back, msg in enumerate(reversed(messages)):
        if not _NOT_LIVE.intersection(msg.label_ids) and not is_reaction_message(msg):
            return msg, back
    return messages[-1], -1  # every message trashed/draft/reaction: no live anchor exists


def _describe(msg: EmailMessage) -> str:
    when = msg.date.strftime("%Y-%m-%d %H:%MZ") if msg.date else "undated"
    return f"{msg.from_address} ({when})"


def do_reply_draft(
    file_id: str | None = None,
    content: str | None = None,
    cc: str | None = None,
    include: list[str] | None = None,
    reply_all: bool = False,
    supersede: bool = False,
    to: str | None = None,
    quote: str | None = None,
    **_kwargs: Any,
) -> DoResult | dict[str, Any]:
    """
    Create a threaded reply draft in Gmail.

    Fetches the thread identified by file_id (thread_id), infers recipients
    from the last message, adds threading headers, and creates a draft in
    the correct conversation. Does NOT send.

    Superseded-draft guard (mise-sasivo): Gmail allows N draft objects per
    thread but its conversation view renders only ONE inline — a silently
    created second draft hides exactly where the user would hit Send. So if
    the thread already carries a draft, this refuses with the existing
    draft's id (update it in place via draft(file_id=...), or pass
    supersede=True to discard existing thread drafts and create fresh).

    Args:
        file_id: Gmail thread ID to reply to
        content: Reply body text
        cc: Optional explicit CC override (comma-separated). If not provided
            and reply_all=True, Cc is inferred from the thread.
        include: Optional list of Drive file IDs to include as links
        reply_all: If True, infer Cc from all recipients on the last message
        supersede: If True, discard any existing drafts on this thread before
            creating the new one (drafts.delete is permanent)
        to: Optional explicit To, replacing the inferred sender — for when the
            message being answered is an internal aside (mise-newidu)
        quote: 'last' (default, None means it) quotes the message being answered
            beneath the signature, as Gmail's UI reply does; 'none' leaves it bare
            (mise-wujuza)

    Returns:
        DoResult on success, error dict on failure
    """
    # Validate required params
    if not file_id:
        return {"error": True, "kind": "invalid_input",
                "message": "reply_draft requires 'file_id' (Gmail thread ID to reply to)"}
    if not content:
        return {"error": True, "kind": "invalid_input",
                "message": "reply_draft requires 'content' (reply body)"}
    if bad_quote := validate_quote(quote):
        return {"error": True, "kind": "invalid_input", "message": bad_quote}
    try:
        validate_gmail_id(file_id, "file_id")
        explicit_cc = _parse_cc(cc) if reply_all and cc else []
    except ValueError as e:
        return {"error": True, "kind": "invalid_input", "message": str(e)}

    # Superseded-draft guard — check before creating, fail open with a
    # warning if the check itself fails (the draft is what was asked for;
    # undisclosed ambiguity, not a listing hiccup, is the trap).
    guard_warnings: list[str] = []
    superseded: list[str] = []
    try:
        existing = list_thread_drafts(file_id)
    except Exception as exc:
        existing = []
        guard_warnings.append(
            f"Could not check for existing drafts on this thread ({exc}) — "
            "if you staged a draft here earlier, prefer updating it via "
            "draft(file_id=<draft_id>)."
        )
    if existing and not supersede:
        details = _format_existing_drafts(existing)
        return {
            "error": True, "kind": "invalid_input",
            "message": (
                f"Thread {file_id} already carries {len(existing)} draft(s): "
                f"{details}. Gmail shows only ONE draft inline per "
                "conversation — a second would be hidden exactly where the "
                "user hits Send. Update the existing draft with "
                "do(operation='draft', file_id='<draft_id>', content=...), "
                "or re-run with supersede=True to discard it and create "
                "fresh (permanent)."
            ),
        }
    if existing and supersede:
        for d in existing:
            try:
                delete_draft(d["draft_id"])
                superseded.append(d["draft_id"])
            except MiseError as e:
                return {"error": True, "kind": e.kind.value,
                        "message": f"supersede failed discarding draft {d['draft_id']}: {e.message}"}

    # Fetch the thread to get threading info and recipients
    try:
        thread = fetch_thread(file_id)
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}

    if not thread.messages:
        return {"error": True, "kind": "invalid_input",
                "message": f"Thread {file_id} has no messages"}

    tail, skipped = _reply_anchor(thread.messages)
    me = (current_user_email() or "").lower()
    tail_idx = len(thread.messages) - 1 - max(skipped, 0)
    dropped_by_idx = find_dropped_participants(thread.messages, exclude={me} if me else None)
    display_map = display_names_by_email(thread.messages)
    tail_dropped = dropped_by_idx.get(tail_idx, []) if skipped >= 0 else []

    # Guard against misaddressing or quoting an internal aside (Promises 12 & 13;
    # mise-newidu, mise-pupiho). Without an explicit to=, refuse when the tail
    # dropped earlier participants instead of guessing which branch to answer.
    # With to=, anchor on the latest live message all known targets were on so
    # an aside is never quoted to someone who wasn't on it.
    skipped_asides = 0
    if not to:
        if tail_dropped:
            dropped_str = format_dropped_list(tail_dropped, display_map)
            on_tail = ", ".join(a for a in [tail.from_address, *tail.to_addresses, *tail.cc_addresses] if a)
            return {
                "error": True,
                "kind": "invalid_input",
                "message": (
                    f"This thread split into different audiences — the last live message "
                    f"({_describe(tail)}; on it: {on_tail}) leaves off earlier participant(s): "
                    f"{dropped_str}. Nothing was drafted so the reply doesn't go to the wrong "
                    "branch or quote an internal aside. Re-run with to='<address>' naming "
                    "who you want to reply to (mise will anchor on and quote the last "
                    "message they were on)."
                ),
            }
        anchor, anchor_idx = tail, tail_idx
    else:
        target_emails = (extract_emails([to]) | (extract_emails([cc]) if cc else set())) - ({me} if me else set())
        if skipped >= 0:
            found_idx, skipped_asides = select_safe_anchor(thread.messages, target_emails, me=me)
            if found_idx is None:
                if quote != "none":
                    return {
                        "error": True,
                        "kind": "invalid_input",
                        "message": (
                            "No single message in this thread included all of your recipients "
                            f"({', '.join(sorted(target_emails))}), so quoting any message could "
                            "expose an aside to someone who wasn't on it. Nothing was drafted. "
                            "Re-run with quote='none' for a bare reply, or narrow to=/cc= to one branch."
                        ),
                    }
                anchor, anchor_idx, skipped_asides = tail, tail_idx, 0
            else:
                anchor, anchor_idx = thread.messages[found_idx], found_idx
                new_to_anchor = target_emails - message_audience(anchor)
                anchor_dropped = dropped_by_idx.get(anchor_idx, [])
                if new_to_anchor and anchor_dropped and quote != "none":
                    return {
                        "error": True,
                        "kind": "invalid_input",
                        "message": (
                            f"The message being answered ({_describe(anchor)}) is an internal aside "
                            f"that left off {format_dropped_list(anchor_dropped, display_map)}, and "
                            f"recipient(s) {', '.join(sorted(new_to_anchor))} were not on it. "
                            "Nothing was drafted so the aside isn't quoted to them. Re-run with "
                            "quote='none', or address a participant from the main thread."
                        ),
                    }
        else:
            anchor, anchor_idx = tail, tail_idx

    # Infer recipients from the chosen anchor
    if reply_all:
        inferred_to, inferred_cc = _infer_recipients_all(anchor, current_user_email())
    else:
        inferred_to, inferred_cc = _infer_recipients(anchor, current_user_email())

    if not to and not inferred_to:
        return {
            "error": True,
            "kind": "invalid_input",
            "message": (
                f"The last message ({_describe(anchor)}) was sent by you to yourself "
                "with no other recipients — nothing was drafted. Pass to='<address>' "
                "to say who the reply should go to."
            ),
        }

    if to and reply_all and inferred_to:
        explicit_to_set = extract_emails([to])
        for name, addr in getaddresses([inferred_to]):
            if addr and addr.lower() not in explicit_to_set and addr.lower() != me:
                explicit_cc = [*explicit_cc, (name, addr)]
    to = to or inferred_to

    # Explicit cc ADDS to reply-all's inferred Cc rather than replacing it
    # (mise-tijeko), while excluding addresses already in To or self.
    cc_exclude = extract_emails([to]) | ({me} if me else set())
    final_cc = _merge_cc(inferred_cc, explicit_cc, exclude=cc_exclude) if reply_all else (cc if cc is not None else inferred_cc)

    # Build threading headers from the anchor
    in_reply_to, references = _build_references(anchor)

    # Subject with Re: prefix from the anchor (never carrying an aside's '(internal)' or 'Fwd:')
    base_subject = (thread.subject or anchor.subject) if anchor_idx == 0 else (anchor.subject or thread.subject)
    subject = _ensure_re_prefix(base_subject)

    # Resolve included Drive links
    included_links: list[IncludedLink] = []
    include_warnings: list[str] = []
    if include:
        included_links, include_warnings = _resolve_include(include)

    # Build body: content, then included links, then the Gmail signature, then
    # the quoted original — Gmail's own order. The quote comes from the anchor's
    # raw parts, never fetch's quote-stripped view (tools/reply_quote.py).
    sig_html, sig_text, sig_warnings = _fetch_signature()
    body_text = content + _format_links_text(included_links) + sig_text
    body_html = _content_to_html(content) + _format_links_html(included_links) + sig_html
    quoted = None
    if quote != "none":
        earlier = sum(1 for m in thread.messages[:anchor_idx] if not _NOT_LIVE.intersection(m.label_ids))
        quoted = build_quote(anchor, earlier)
        body_text += quoted.text
        body_html += quoted.html

    try:
        result = create_reply_draft(
            thread_id=file_id,
            to=to,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            in_reply_to=in_reply_to,
            references=references,
            cc=final_cc,
            included_links=included_links,
        )
    except MiseError as e:
        return {"error": True, "kind": e.kind.value, "message": e.message}

    # The draft's resolved addressing, stated: a fetch of the draft link renders
    # the THREAD, so without this nothing can confirm who it goes to (mise-cesico).
    cues: dict[str, Any] = {
        "action": "Reply draft created \u2014 review and send from Gmail",
        "thread_id": file_id,
        "replying_to": anchor.from_address,
        "reply_anchor": _describe(anchor),
        "to": to,
    }
    warnings: list[str] = []
    if skipped > 0:
        warnings.append(
            f"Skipped {skipped} trashed/draft message(s) at the end of the thread; "
            f"replying to the last live one, from {_describe(tail)}.")
    elif skipped < 0:
        warnings.append(
            "Every message in this thread is in the trash, so the draft answers a "
            "trashed message; Gmail may show it only in Drafts, not in the conversation.")
    if skipped_asides > 0:
        warnings.append(
            f"Skipped {skipped_asides} later message(s) that excluded recipient(s) on this "
            f"draft; anchored on and quoted {_describe(anchor)} so no aside is quoted.")
    if quoted:
        cues.update(quoted.cues)
        warnings.extend(quoted.warnings)
    if warnings:
        cues.setdefault("warnings", []).extend(warnings)
    if sig_html:
        cues["signature"] = "Gmail signature appended automatically"
    if superseded:
        cues["superseded_drafts"] = superseded
    if guard_warnings:
        cues.setdefault("warnings", []).extend(guard_warnings)
    if final_cc:
        cues["cc"] = final_cc
    if included_links:
        cues["included_links"] = [
            {"title": l.title, "url": l.web_link} for l in included_links
        ]
    if include_warnings:
        cues["include_warnings"] = include_warnings
    if sig_warnings:
        cues["signature_warnings"] = sig_warnings

    remember_write(result.draft_id, result.message_id)
    return DoResult(
        file_id=result.draft_id,
        title=subject,
        web_link=result.web_link,
        operation="reply_draft",
        cues=cues,
    )