"""
Reading a Gmail search's matches, one thread at a time, inside Google's allowance.

threads.list hands over ids cheaply; each row then costs a threads.get, which is
the dearest read Gmail sells. A large search can therefore spend a minute's
allowance before it finishes. This loop waits that out, and when it can't, it
says how many matches it never read: a thread skipped in silence reads as a
thread that doesn't exist (mise-en-space-funeni).
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from logging_config import logger
from models import ErrorKind, MiseError
from retry import spend_patience, to_mise_error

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
