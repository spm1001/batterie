"""
Reading a Gmail search's matches, one thread at a time, inside Google's allowance.

threads.list hands over ids cheaply; each row then costs a threads.get, which is
the dearest read Gmail sells. A large search can therefore spend a minute's
allowance before it finishes. This loop waits that out, and when it can't, it
says how many matches it never read: a thread skipped in silence reads as a
thread that doesn't exist (mise-en-space-funeni).
"""

import html
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from logging_config import logger
from models import ErrorKind, MiseError
from retry import spend_patience, to_mise_error

# The parts tree (for attachment names) without message bodies. Two levels:
# calendar invites nest text/calendar inside multipart/alternative, so a
# one-level mask misses it (mise-pinodi). A metadata read ignores the parts.
ROW_FIELDS = (
    "id,historyId,messages(id,internalDate,labelIds,snippet,"
    "payload(headers,mimeType,parts(filename,mimeType,body(attachmentId,size),"
    "parts(filename,mimeType,body(attachmentId,size)))))"
)
# Searches bigger than this read most rows light: 40 units a thread, not 120.
LIGHT_ABOVE = 50

# Waits after successive refusals of the SAME thread. Google's window is a
# minute, so the first waits are short in case the window is about to turn.
_QUOTA_WAITS_S = (5, 10, 20, 30)
# Total waiting one search may do. Past this a caller is better served by the
# rows in hand and a cue than by a longer silence.
MAX_QUOTA_WAIT_S = 90
_TRANSIENT_WAITS_S = (1, 2)
# Threads lost in a row to the same kind of outage before the search stops asking.
_OUTAGE_AFTER = 3

# Searches run side by side but share one allowance per mailbox. Once refused,
# a search finishes alone: when all of them waited together, all of them came
# back short (modelled in the cold review, 23 Dec 2026).
_REFUSED_TURN = threading.Lock()
# The longest a refused search queues for its turn before returning what it has.
MAX_QUEUE_S = 240
_now = time.monotonic
# When a search last spent its whole turn without one thread getting through.
# One that was queueing at that moment stops too: each relearning it alone,
# eight searches took nine minutes to return the same rows. A turn that did
# read something says nothing, because the allowance is refilling.
_gave_up_at = float("-inf")


# Gmail counts an .ics as an attachment, so invites are listed apart: in one
# 150-row search it flagged 86 threads where 16 had a real file.
_FILES = "has:attachment -filename:ics"
_INVITES = "filename:ics"
# An invite with papers attached is ruled out of _FILES by its own .ics.
_INVITES_WITH_FILES = (
    "filename:ics {filename:pdf filename:doc filename:docx filename:ppt filename:pptx "
    "filename:xls filename:xlsx filename:csv filename:zip}"
)
# Gmail doesn't list in a dependable order (measured 23 Dec 2026), so a flagged
# thread can sit deeper in a side listing than in the search itself.
_EXTRA_PAGES = 4


@dataclass
class ReadPlan:
    """Which threads need the dear read. `full` None means all of them."""
    full: set[str] | None = None
    invites: set[str] = field(default_factory=set)
    failed: str = ""  # why the listings gave nothing, when they did

    def format_for(self, thread_id: str) -> str:
        return "full" if self.full is None or thread_id in self.full else "metadata"


def plan_reads(
    list_page: Callable[[str, str | None], dict[str, Any]],
    query: str,
    thread_ids: list[str],
) -> ReadPlan:
    """
    For a big search, ask Gmail which matches carry attachments or invites.

    A listing costs 10 units per 100 threads. Over 7 searches (23 Dec 2026) the
    first of these found 117 of 122 threads with attachments, at 39-60% of the
    price of reading everything in full.

    The plan only saves quota, so its failure must not cost the search: it falls
    back to light rows, the cheaper side to err on when quota is the trouble.
    """
    if len(thread_ids) <= LIGHT_ABOVE:
        return ReadPlan()
    prefix = f"({query}) " if query.strip() else ""
    wanted = set(thread_ids)

    def listed(term: str) -> set[str]:
        found: set[str] = set()
        token: str | None = None
        for _ in range(len(thread_ids) // 100 + 1 + _EXTRA_PAGES):
            page = list_page(prefix + term, token)
            found |= wanted & {t["id"] for t in page.get("threads", [])}
            token = page.get("nextPageToken")
            if not token or found == wanted:
                break
        return found

    try:
        invites = listed(_INVITES)
        files = listed(_FILES)
        return ReadPlan(full=files | (listed(_INVITES_WITH_FILES) if invites else set()), invites=invites)
    except Exception as e:
        error = to_mise_error(e)
        if error.kind == ErrorKind.AUTH_EXPIRED:
            raise error from e
        logger.warning(f"Gmail attachment listing failed, reading rows light: {error.message}")
        return ReadPlan(full=set(), failed=error.kind.value)


@dataclass
class ThreadReads:
    """The matches read, in search order, and a count of the ones that weren't."""
    responses: list[dict[str, Any]] = field(default_factory=list)
    unread: int = 0
    reason: str = ""


def read_threads(
    read_one: Callable[[str], dict[str, Any]],
    thread_ids: list[str],
    sleep: Callable[[float], None] | None = None,
) -> ThreadReads:
    """
    Read each thread, waiting out Gmail's per-minute limit.

    Raises:
        MiseError: when nothing could be read, or the login died part-way.
    """
    holding = [False]
    try:
        return _read(read_one, thread_ids, sleep or time.sleep, holding)
    finally:
        if holding[0]:
            _REFUSED_TURN.release()


def _read(
    read_one: Callable[[str], dict[str, Any]],
    thread_ids: list[str],
    pause: Callable[[float], None],
    holding: list[bool],
) -> ThreadReads:
    reads = ThreadReads()
    waited = 0.0
    lost_in_a_row = 0
    read_at_turn = 0
    last_error: MiseError | None = None

    def give_up(position: int, error: MiseError) -> ThreadReads:
        global _gave_up_at
        if holding[0] and len(reads.responses) == read_at_turn:
            _gave_up_at = _now()
        return stop(position, "Gmail's per-minute limit", error)

    def stop(position: int, reason: str, error: MiseError) -> ThreadReads:
        reads.unread += len(thread_ids) - position
        reads.reason = reason
        return _something_or_raise(reads, error)

    for position, thread_id in enumerate(thread_ids):
        quota_tries = transient_tries = 0
        while True:
            try:
                reads.responses.append(read_one(thread_id))
                lost_in_a_row = 0
                break
            except Exception as e:
                error = to_mise_error(e)
            last_error = error
            if error.kind == ErrorKind.AUTH_EXPIRED:
                raise error
            if error.kind == ErrorKind.RATE_LIMITED:
                wait = _QUOTA_WAITS_S[min(quota_tries, len(_QUOTA_WAITS_S) - 1)]
                if waited + wait > MAX_QUOTA_WAIT_S or not spend_patience(wait):
                    # Asking for the rest would only be refused again.
                    return give_up(position, error)
                if not holding[0]:
                    queued_at = _now()
                    holding[0] = _REFUSED_TURN.acquire(timeout=MAX_QUEUE_S)
                    if not holding[0] or _gave_up_at >= queued_at:
                        return stop(position, "Gmail's per-minute limit", error)
                    read_at_turn = len(reads.responses)
                quota_tries += 1
                waited += wait
                pause(wait)
            elif error.retryable and transient_tries < len(_TRANSIENT_WAITS_S):
                pause(_TRANSIENT_WAITS_S[transient_tries])
                transient_tries += 1
            else:
                logger.warning(f"Gmail search could not read a matching thread: {error.message}")
                reads.unread += 1
                reads.reason = f"last failure: {error.kind.value}"
                lost_in_a_row += error.retryable
                if lost_in_a_row >= _OUTAGE_AFTER:
                    return stop(position + 1, reads.reason, error)
                break

    return _something_or_raise(reads, last_error)


def _something_or_raise(reads: ThreadReads, error: MiseError | None) -> ThreadReads:
    """Matches existed and none could be read: that is a failure, not zero results."""
    if reads.unread and not reads.responses and error is not None:
        raise error
    return reads


_OP_TOKEN = re.compile(r'-?\b[a-z_]+:(?:"[^"]*"|\S+)', re.IGNORECASE)
_NEG_TOKEN = re.compile(r'(?:^|\s)-\S+')
_QUOTED_PHRASE = re.compile(r'"([^"]+)"')


def find_matched_message(messages: list[dict[str, Any]], query: str) -> tuple[int | None, str | None]:
    """Identify which message (1-based) in a multi-message thread matched `query`.

    Uses the per-message snippets already returned by ROW_FIELDS — zero extra API
    calls. Returns (index, snippet) for the latest matching message when a match
    is found; (None, None) when the query has no free-text terms or no snippet
    matched (honest absence rather than guessing).
    """
    if not query or not messages:
        return None, None
    cleaned = _NEG_TOKEN.sub(" ", _OP_TOKEN.sub(" ", query))
    phrases = [p.strip().lower() for p in _QUOTED_PHRASE.findall(cleaned) if p.strip()]
    bare = _QUOTED_PHRASE.sub(" ", cleaned)
    words = [w.lower() for w in re.findall(r"[a-z0-9]+", bare, re.IGNORECASE)
             if len(w) >= 2 and w.lower() not in ("or", "and")]
    needles = phrases + words
    if not needles:
        return None, None

    best_idx: int | None = None
    best_score = 0
    best_snippet: str | None = None
    for idx, msg in enumerate(messages, start=1):
        raw_snip = html.unescape(msg.get("snippet") or "")
        low = raw_snip.lower()
        if phrases and not all(p in low for p in phrases):
            continue
        score = sum(3 for p in phrases if p in low) + sum(1 for w in words if w in low)
        if score > 0 and score >= best_score:
            best_score = score
            best_idx = idx
            best_snippet = raw_snip
    return best_idx, best_snippet
