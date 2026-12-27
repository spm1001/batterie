"""
Gmail Extractor — Pure functions for converting Gmail data to text.

Receives GmailThreadData/EmailMessage dataclasses, returns text output.
No API calls, no MCP awareness.
"""

import base64
import re
from datetime import datetime, timezone
from typing import Any

from models import GmailThreadData, EmailMessage, ForwardedMessage
from html_convert import clean_html_for_conversion as _clean_html_for_conversion, strip_html_tags

from extractors.gmail_audience import (
    display_names_by_email,
    find_dropped_participants,
    format_dropped_list,
    format_recipient_parts,
    message_status_tag,
    subjects_differ,
)
from extractors.inline_images import display_sizes
from extractors.inline_replies import ThreadQuotes
from extractors.quote_html import unquote_indented
from .talon_signature import strip_signature_and_quotes


def _convert_html_to_markdown(html: str) -> tuple[str, bool]:
    """
    Pure HTML-to-text fallback — html_convert.strip_html_tags, which decodes
    entities and keeps line breaks (mise-miceru).

    The high-quality markitdown conversion (which requires temp file I/O)
    now lives in html_convert.py and is called by the adapter layer before
    data reaches the extractor. This pure fallback only fires if the adapter
    didn't pre-convert (e.g., in unit tests with hand-built EmailMessages).

    Args:
        html: HTML content to convert

    Returns:
        Tuple of (text_string, used_fallback)
        used_fallback is always True since this is the fallback path
    """
    if not html or not html.strip():
        return '', False

    return strip_html_tags(html), True


# =============================================================================
# MESSAGE EXTRACTION
# =============================================================================


def extract_message_content(
    message: EmailMessage,
    strip_signature: bool = True,
) -> tuple[str, list[str]]:
    """
    Extract clean text content from a single email message.

    Args:
        message: EmailMessage with body_text and/or body_html
        strip_signature: Whether to strip signatures and quoted replies

    Returns:
        Tuple of (clean_text_content, warnings_list)
        Prefers plain text over HTML conversion.
    """
    # Adapter-layer notes ride in on the message (e.g. body swapped to the
    # HTML part because the plain alternative flattened a table).
    warnings: list[str] = list(message.warnings)

    # Prefer plain text if available
    if message.body_text:
        body = message.body_text
    elif message.body_html:
        # Clean and convert HTML
        cleaned_html = _clean_html_for_conversion(message.body_html)
        body, used_fallback = _convert_html_to_markdown(cleaned_html)
        if used_fallback:
            warnings.append("HTML conversion failed, used basic tag stripping")
    else:
        body = ''  # forwarded-only (forward-as-attachment, nothing typed): the blocks below carry it
        if not message.forwarded_messages:
            warnings.append("Message has no body content")
            return '', warnings

    # Strip signatures and quoted replies if requested
    if strip_signature and body:
        body = unquote_indented(body, message.body_html)
        body, strip_warnings = strip_signature_and_quotes(body, automated=bool(message.automated))
        warnings.extend(strip_warnings)

    # Append MIME-forwarded messages (message/rfc822 parts)
    # These are invisible to the plain text parser — they're binary MIME parts,
    # not inline text. We append them with clear attribution so the content
    # from the forwarded message is visible in the extraction.
    if message.forwarded_messages:
        parts = [body.rstrip()] if body.strip() else []
        for fwd in message.forwarded_messages:
            fwd_block = ['\n--- Forwarded message ---']
            attr_parts = []
            if fwd.from_address:
                attr_parts.append(f'From: {fwd.from_address}')
            if fwd.date:
                attr_parts.append(f'Date: {fwd.date}')
            if fwd.subject:
                attr_parts.append(f'Subject: {fwd.subject}')
            if attr_parts:
                fwd_block.append('\n'.join(attr_parts))
            if fwd.body_text:
                fwd_block.append('')
                fwd_block.append(fwd.body_text)
            parts.append('\n'.join(fwd_block))
        body = '\n'.join(parts)

    return body.strip(), warnings


def _raw_body(message: EmailMessage) -> str:
    """The unstripped body — what a later reply's quote is compared against."""
    if message.body_text:
        return message.body_text
    if message.body_html:
        return _convert_html_to_markdown(_clean_html_for_conversion(message.body_html))[0]
    return ""


def format_message_date(dt: datetime) -> str:
    """Render a message timestamp in UTC with an explicit Z suffix.

    A Gmail Date header carries the SENDER's offset (Google Cloud Alerting
    stamps -0700), and parsedate_to_datetime keeps it — so a bare
    strftime rendered 08:30 UTC as "01:30" with no zone, 7 hours early to
    any reader taking it as local (mise-hopife, 2026-09-14). Converting to
    UTC and naming the zone makes every Date line in a thread comparable
    and agree with the message's own header to the minute. A naive
    datetime is treated as UTC, matching adapters.gmail._parse_date.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")


def format_message_day(dt: datetime) -> str:
    """The UTC calendar day of a message timestamp (YYYY-MM-DD).

    Same conversion as format_message_date; a sender-zone day can differ
    from the UTC day near midnight, so day strings must not read the
    sender's offset either.
    """
    return format_message_date(dt)[:10]


def _format_message_header(
    message: EmailMessage,
    position: int,
    total: int,
    thread_subject: str = "",
    dropped: str = "",
) -> str:
    """Format message header for thread assembly, including recipients and subject shifts."""
    status = message_status_tag(message)
    pos = f"[{position}/{total}] {status}" if status else f"[{position}/{total}]"
    parts = [pos, f"From: {message.from_address}", *format_recipient_parts(message)]
    if message.date:
        when = format_message_date(message.date) if isinstance(message.date, datetime) else str(message.date)
        parts.append(f"Date: {when}")
    if message.subject and (position == 1 or subjects_differ(message.subject, thread_subject)):
        parts.append(f"Subject: {message.subject}")
    line = " | ".join(parts)
    return f"{line}\n[Not on this message: {dropped}]" if dropped else line


# =============================================================================
# THREAD EXTRACTION
# =============================================================================


def extract_thread_content(
    data: GmailThreadData,
    max_length: int | None = None,
    strip_signatures: bool = True,
) -> str:
    """
    Convert Gmail thread data to markdown text.

    Populates data.warnings with extraction issues encountered.

    Args:
        data: GmailThreadData with subject and messages
        max_length: Optional character limit. Truncates if exceeded.
        strip_signatures: Whether to strip signatures from each message

    Returns:
        Formatted thread content with message headers and clean body text.
        Format:
            # Subject Line

            [1/3] From: alice@example.com | Date: 2024-01-15 10:30Z | Subject: Re: Meeting

            Message body here...

            ---

            [2/3] From: bob@example.com | Date: 2024-01-15 11:45Z

        Date lines are UTC with a Z suffix (format_message_date) — never the
        sender's offset rendered bare.

            Reply body here...
    """
    content_parts: list[str] = []
    total_length = 0
    total_messages = len(data.messages)

    # Clear any existing warnings
    data.warnings = []

    # Thread header
    header = f"# {data.subject}\n\n"
    content_parts.append(header)
    total_length += len(header)

    # Process each message
    quotes = ThreadQuotes(data, _raw_body)
    dropped_map = find_dropped_participants(data.messages)
    display_map = display_names_by_email(data.messages) if dropped_map else {}
    for i, message in enumerate(data.messages, start=1):
        sep = "\n---\n\n" if i > 1 else ""
        dropped_str = format_dropped_list(dropped_map[i - 1], display_map) if (i - 1) in dropped_map else ""
        msg_header_block = f"{_format_message_header(message, i, total_messages, data.subject, dropped_str)}\n\n"
        if max_length and (total_length + len(sep) + len(msg_header_block)) > max_length:
            content_parts.append(f"\n\n[... TRUNCATED: showing {i - 1} of {total_messages} messages ...]")
            data.warnings.append(f"Content truncated at {max_length:,} characters")
            break
        if dropped_str:
            data.warnings.append(f"Message {i} has a narrower audience (not on this message: {dropped_str})")
        content_parts.append(sep + msg_header_block)
        total_length += len(sep) + len(msg_header_block)

        # Message body
        body, msg_warnings = extract_message_content(message, strip_signature=strip_signatures)
        for w in msg_warnings:
            data.warnings.append(f"Message {i}: {w}")
        if strip_signatures:
            body = quotes.keep(i, body)

        if max_length:
            remaining = max_length - total_length
            if len(body) > remaining:
                if remaining > 100:
                    content_parts.append(body[:remaining])
                content_parts.append(f"\n\n[... TRUNCATED at {max_length:,} chars ...]")
                data.warnings.append(f"Content truncated at {max_length:,} characters")
                break

        content_parts.append(body + "\n")
        total_length += len(body) + 1

        artifacts_summary = _format_artifacts_summary(message)
        if artifacts_summary:
            content_parts.append(artifacts_summary)
            total_length += len(artifacts_summary)

    return "".join(content_parts).strip()


def _format_artifacts_summary(message: EmailMessage) -> str:
    """Format attachments and drive links as a summary block."""
    parts: list[str] = []

    # Attachments
    if message.attachments:
        # Named by sender: the body above may quote another sender's text, so
        # "this section" does not say whose the part is (mise-en-space-juduve).
        att_lines = [f"**Attachments** (sent with this message by {message.from_address}):"]
        for att in message.attachments:
            size_kb = att.size / 1024
            if size_kb >= 1024:
                size_str = f"{size_kb/1024:.1f} MB"
            else:
                size_str = f"{size_kb:.0f} KB"
            att_lines.append(f"- {att.filename}{att.ref_note()} ({att.mime_type}, {size_str})")
        parts.append("\n".join(att_lines))

    # Drive links (extracted from body)
    if message.drive_links:
        link_lines = ["**Linked files:**"]
        for link in message.drive_links:
            link_lines.append(f"- [{link.get('file_id', 'file')}]({link.get('url', '')})")
        parts.append("\n".join(link_lines))

    if parts:
        return "\n\n" + "\n\n".join(parts) + "\n"
    return ""


# =============================================================================
# PAYLOAD PARSING (for adapter use)
# =============================================================================


def parse_message_payload(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    """
    Extract body text from Gmail API message payload.

    This is a utility for adapters - extracts text/plain and text/html
    from the MIME structure.

    Args:
        payload: The 'payload' field from Gmail API message

    Returns:
        Tuple of (plain_text, html) - either may be None
    """
    plain_text = _extract_body_by_mime_type(payload, 'text/plain')
    html = _extract_body_by_mime_type(payload, 'text/html')
    return plain_text, html


def _extract_body_by_mime_type(payload: dict[str, Any], mime_type: str) -> str | None:
    """
    Extract body content by MIME type from message payload.

    Handles both simple and multipart messages recursively.
    """
    # Simple message - check if it matches mime type
    if payload.get('mimeType') == mime_type:
        body_data = payload.get('body', {}).get('data')
        if body_data:
            return base64.urlsafe_b64decode(body_data).decode('utf-8', errors='ignore')

    # Multipart message - search parts
    if 'parts' in payload:
        for part in payload['parts']:
            # Direct match
            if part.get('mimeType') == mime_type:
                body_data = part.get('body', {}).get('data')
                if body_data:
                    return base64.urlsafe_b64decode(body_data).decode('utf-8', errors='ignore')

            # Never into a forwarded message — its HTML became the outer sender's quoted words (mise-wujuza)
            if 'parts' in part and part.get('mimeType') != 'message/rfc822':
                result = _extract_body_by_mime_type(part, mime_type)
                if result:
                    return result

    return None


def parse_forwarded_messages(payload: dict[str, Any]) -> list[ForwardedMessage]:
    """
    Extract forwarded messages from MIME message/rfc822 parts.

    Gmail represents forwarded emails as message/rfc822 MIME parts with their
    own nested payload (headers + body). These are invisible to the plain text
    parser — they're binary attachments, not inline text.

    Args:
        payload: The 'payload' field from Gmail API message

    Returns:
        List of ForwardedMessage with headers and body text extracted
    """
    messages: list[ForwardedMessage] = []

    def scan_parts(parts: list[dict[str, Any]]) -> None:
        for part in parts:
            if part.get('mimeType') == 'message/rfc822':
                # The nested message is in this part's parts
                nested_parts = part.get('parts', [])
                if nested_parts:
                    # First nested part is the actual forwarded message
                    nested = nested_parts[0]
                    msg = _parse_rfc822_part(nested)
                    if msg:
                        messages.append(msg)
            # Recurse into nested parts (but not into rfc822 — handled above)
            elif 'parts' in part:
                scan_parts(part['parts'])

    if 'parts' in payload:
        scan_parts(payload['parts'])

    return messages


def _parse_rfc822_part(part: dict[str, Any]) -> ForwardedMessage | None:
    """
    Parse a nested message/rfc822 part into a ForwardedMessage.

    Extracts From/Date/Subject headers and body text (plain preferred).
    When only HTML is available, stores it as body_html for the adapter
    to convert via markitdown (keeps this function pure — no I/O).
    """
    headers = part.get('headers', [])
    header_dict = {h['name']: h['value'] for h in headers if 'name' in h and 'value' in h}

    # Extract body text (reuse existing MIME walker)
    body_text = _extract_body_by_mime_type(part, 'text/plain')
    body_html: str | None = None
    if not body_text:
        body_html = _extract_body_by_mime_type(part, 'text/html')

    if not body_text and not body_html and not header_dict:
        return None

    return ForwardedMessage(
        from_address=header_dict.get('From', ''),
        date=header_dict.get('Date', ''),
        subject=header_dict.get('Subject', ''),
        body_text=body_text or '',
        body_html=body_html,
    )


def parse_ics_uid(ics_text: str) -> str | None:
    """Extract the UID from an ICS (iCalendar) blob. Pure — no I/O.

    The UID is the join key to the live Calendar event (mise-pinodi). Handles
    RFC 5545 line folding: a long value is split across lines with the
    continuation line prefixed by a single space or tab. Returns the first
    UID found, stripped, or None.
    """
    # Unfold continuation lines before matching (CRLF/LF + space/tab).
    unfolded = re.sub(r'\r?\n[ \t]', '', ics_text)
    match = re.search(r'^UID:(.+)$', unfolded, re.MULTILINE)
    return match.group(1).strip() if match else None


def parse_attachments_from_payload(payload: dict[str, Any], html: str | None = None) -> list[dict[str, Any]]:
    """
    Extract attachment metadata from Gmail API message payload.

    This is a utility for adapters - returns metadata without downloading.

    Args:
        payload: The 'payload' field from Gmail API message
        html: The message's HTML part, if any: an inline image it shows with a
            stated width and height gets 'display_size' (mise-tenega)

    Returns:
        List of attachment dicts with: filename, mimeType, size, attachment_id,
        and display_size when the HTML states one
    """
    attachments: list[dict[str, Any]] = []
    shown = display_sizes(html)

    def add(part: dict[str, Any]) -> None:
        body = part.get('body', {})
        if not (body.get('attachmentId') and part.get('filename')):
            return
        row: dict[str, Any] = {
            'filename': part['filename'],
            'mimeType': part.get('mimeType', 'application/octet-stream'),
            'size': body.get('size', 0),
            'attachment_id': body['attachmentId'],
        }
        cid = next((h.get('value', '') for h in part.get('headers', [])
                    if h.get('name', '').lower() == 'content-id'), '').strip().strip('<>').strip()
        if cid in shown:
            row['display_size'] = shown[cid]
        attachments.append(row)

    def scan_parts(parts: list[dict[str, Any]]) -> None:
        for part in parts:
            add(part)
            if 'parts' in part:
                scan_parts(part['parts'])

    if 'parts' in payload:
        scan_parts(payload['parts'])
    else:
        add(payload)  # single-part message whose body is the attachment

    return attachments
