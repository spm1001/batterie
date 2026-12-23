"""
Retry decorator with exponential backoff.

Used by adapters to handle transient API failures.
"""

import asyncio
import contextlib
import random
import time
from collections.abc import Iterator
from contextvars import ContextVar
from functools import wraps
from typing import TypeVar, Callable, Any, ParamSpec, Awaitable, cast

import httpx
from google.auth.exceptions import RefreshError as GoogleRefreshError
from google.auth.exceptions import TransportError as GoogleTransportError

from logging_config import logger, log_retry
from models import MiseError, ErrorKind
from adapters.http_client import clear_sync_client
from token_store import CredentialsUnavailable

T = TypeVar("T")
P = ParamSpec("P")


# Exceptions that should trigger retry
RETRYABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    ConnectionError,
    TimeoutError,
    # google-auth's "couldn't reach the token endpoint" — raised by our own
    # refreshes and, since jeton 1.5, by load_credentials (jeton-vajiro)
    GoogleTransportError,
    # httpx's timeouts, connect and protocol errors. They do NOT subclass the
    # builtins above (ReadTimeout is not a TimeoutError), so until mise-nivode
    # a timeout on a read was neither retried nor called a network error.
    httpx.TransportError,
)

# Failures after which a write's request may have reached Google: no answer
# came back (a timeout, a dropped connection) or the answer was a 5xx. The
# google-auth faults are absent on purpose — they fire before the request
# is sent.
_AMBIGUOUS_EXCEPTIONS: tuple[type[Exception], ...] = (
    ConnectionError, TimeoutError, httpx.TransportError,
)

# HTTP status codes that should trigger retry
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({
    429,  # Rate limited
    500,  # Internal server error
    502,  # Bad gateway
    503,  # Service unavailable
    504,  # Gateway timeout
})


def _get_http_status(exception: Exception) -> int | None:
    """
    Extract HTTP status code from exception if available.

    Works with httpx.HTTPStatusError (response.status_code).
    """
    if hasattr(exception, "response") and hasattr(exception.response, "status_code"):
        status = exception.response.status_code
        if isinstance(status, int):
            return status

    return None


# Google refuses an over-quota Gmail (and sometimes Drive) call with a 403, not
# a 429. A daily limit is deliberately absent: no wait we could offer fixes it.
_QUOTA_REASONS = frozenset({"rateLimitExceeded", "userRateLimitExceeded"})
# The live 2026 shape often carries no reason, only this message.
_QUOTA_MESSAGE = "Quota exceeded for quota metric"
# Google's window is a minute, so the ordinary 1s-then-2s cannot outlast it.
_QUOTA_DELAY_MS = 8000


def is_quota_refusal(exception: Exception) -> bool:
    """A 403 that means 'too fast', not 'not allowed' (mise-en-space-jemaki)."""
    if _get_http_status(exception) != 403:
        return False
    try:
        error = exception.response.json()["error"]  # type: ignore[attr-defined]
        reasons = {e.get("reason") for e in error.get("errors") or []}
        message = error.get("message") or ""
    except (ValueError, KeyError, TypeError, AttributeError, httpx.StreamError):
        # Not Google's error shape, or a streamed body nobody read: nothing
        # here says it is a quota.
        return False
    if not isinstance(message, str) or "per day" in message:
        return False
    return bool(reasons & _QUOTA_REASONS) or message.startswith(_QUOTA_MESSAGE)


def google_status(exception: httpx.HTTPStatusError) -> int:
    """The status an adapter should act on: a quota 403 answers 429.

    For adapters that build their own MiseError from the status, so "too fast"
    never gets their "no permission" wording. It labels only; an adapter under
    with_retry that wants the wait too calls status_or_wait instead.
    """
    return 429 if is_quota_refusal(exception) else exception.response.status_code


def status_or_wait(exception: httpx.HTTPStatusError) -> int:
    """The status, except that a quota refusal is re-raised for with_retry to
    wait out: it never retries an error an adapter has already converted."""
    if is_quota_refusal(exception):
        raise exception
    return exception.response.status_code


# How much longer calls in this context may wait on a quota, in seconds. None:
# no cap beyond each call's own attempts.
_patience: ContextVar[list[float] | None] = ContextVar("quota_patience", default=None)


@contextlib.contextmanager
def quota_patience(seconds: float) -> Iterator[None]:
    """Cap the total quota waiting done inside the block.

    Each call's waits are reasonable alone and add up in a loop: ten
    attachments under quota once slept 227 s (cold review, 23 Dec 2026).
    """
    token = _patience.set([seconds])
    try:
        yield
    finally:
        _patience.reset(token)


def spend_patience(seconds: float) -> bool:
    """Take a wait out of the block's allowance; False when there isn't enough."""
    left = _patience.get()
    if left is None:
        return True
    if left[0] < seconds:
        return False
    left[0] -= seconds
    return True


_BODY_TRUNCATE_AT = 500


def _format_http_error(exception: Exception) -> str:
    """
    Build error message including the response body when available.

    httpx.HTTPStatusError stringifies to URL + status only, dropping the body
    that carries the actual reason (e.g. Google's "Invalid field selection: …").
    Surface the body so failures are diagnosable without a debugger.
    """
    base = str(exception)
    response = getattr(exception, "response", None)
    if response is None:
        return base

    # Prefer Google-style structured error: {"error": {"message": "...", "status": "..."}}
    try:
        body = response.json()
    except Exception:
        body = None

    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        err = body["error"]
        msg = err.get("message")
        status_text = err.get("status")
        if msg:
            detail = msg + (f" ({status_text})" if status_text else "")
            return f"{base} | API: {detail}"

    # Fall back to raw text body
    try:
        text = response.text
    except Exception:
        text = ""
    # isinstance check guards against Mock auto-magic in tests and any
    # response stand-ins where .text isn't a real string
    if isinstance(text, str) and text:
        if len(text) > _BODY_TRUNCATE_AT:
            text = text[:_BODY_TRUNCATE_AT] + "…"
        return f"{base} | Body: {text}"

    return base


def is_network_fault(exception: BaseException) -> bool:
    """Connection trouble, google-auth's included: a token endpoint that can't
    be reached (TransportError) or answers 5xx/429 (a retryable RefreshError).
    Neither is a dead grant, so neither should send anyone to re-authenticate."""
    return isinstance(exception, RETRYABLE_EXCEPTIONS) or (
        isinstance(exception, GoogleRefreshError) and exception.retryable
    )


def _should_retry(exception: Exception, idempotent: bool = True) -> bool:
    """Determine if an exception is retryable.

    A non-idempotent write retries only a 429 or a quota 403: Google refused,
    so nothing landed. A 5xx or a dropped connection can arrive after Google committed
    the write, and a retry would book a second event or append text twice
    (mise-rujopa).
    """
    if is_quota_refusal(exception):
        return True
    status = _get_http_status(exception)
    if not idempotent:
        return status == 429

    # Check if it's a known retryable exception type
    if is_network_fault(exception):
        return True

    # Check for HTTP status code
    if status is not None and status in RETRYABLE_STATUS_CODES:
        return True

    return False


def to_mise_error(exception: Exception) -> MiseError:
    """Convert an exception to a MiseError if not already one."""
    if isinstance(exception, MiseError):
        return exception

    # No usable credential is an auth kind wherever the client was reached —
    # adapters and the do ops built in tools/ alike (mise-lokowo). Only the
    # subclass: a plain FileNotFoundError (httpx reading a missing
    # SSL_CERT_FILE) is not an auth problem and falls through to UNKNOWN.
    if isinstance(exception, CredentialsUnavailable):
        return MiseError(ErrorKind.AUTH_EXPIRED, str(exception),
                         details={"credentials_unavailable": True})

    # Check HTTP status first (more reliable than string matching)
    status = _get_http_status(exception)
    if status is not None:
        message = _format_http_error(exception)
        if status == 401:
            # Invalidate cached client so next call gets fresh credentials
            clear_sync_client()
            return MiseError(ErrorKind.AUTH_EXPIRED, message)
        elif is_quota_refusal(exception):
            return MiseError(
                ErrorKind.RATE_LIMITED,
                "Google's per-minute limit was reached. This is not a permissions "
                f"problem: wait about a minute and try again. {message}",
                retryable=True,
            )
        elif status == 403:
            return MiseError(ErrorKind.PERMISSION_DENIED, message)
        elif status == 404:
            return MiseError(ErrorKind.NOT_FOUND, message)
        elif status == 429:
            return MiseError(ErrorKind.RATE_LIMITED, message, retryable=True)
        elif status >= 500:
            return MiseError(ErrorKind.NETWORK_ERROR, message, retryable=True)
        else:
            return MiseError(ErrorKind.UNKNOWN, message)

    # Fall back to exception type
    if is_network_fault(exception):
        return MiseError(ErrorKind.NETWORK_ERROR, str(exception), retryable=True)

    return MiseError(ErrorKind.UNKNOWN, str(exception))


_convert_to_mise_error = to_mise_error  # the name its tests and docs use


def _may_have_landed(exception: BaseException) -> bool:
    """Could the failed request have reached Google and committed?

    True for a 5xx or no answer at all. A MiseError a site built for itself
    counts by the http_status it recorded, else by the exception it was
    raised from: drive's comment writes convert a 5xx to a MiseError inside
    the decorated function (wave cold review, 2026-10-24).
    """
    if isinstance(exception, MiseError):
        status = exception.details.get("http_status")
        if isinstance(status, int):
            return status >= 500
        cause = exception.__cause__
        return cause is not None and _may_have_landed(cause)
    status = _get_http_status(exception) if isinstance(exception, Exception) else None
    if status is not None:
        return status >= 500
    return isinstance(exception, _AMBIGUOUS_EXCEPTIONS)


def as_may_have_landed(error: MiseError) -> MiseError:
    """The same error, saying the write may have landed and not retryable.

    A caller who obeys a retryable hint would repeat a write that may have
    landed, which is the duplicate (mise-nivode). Public for write sites
    outside with_retry (adapters/anchored_comments.py).
    """
    if error.details.get("may_have_landed"):
        return error
    return MiseError(
        error.kind,
        f"{error.message} | This write may have landed: the request could have "
        f"reached Google before the failure. Check whether it took effect "
        f"before repeating it.",
        details={**error.details, "may_have_landed": True},
        retryable=False,
    )


def _final_error(exception: Exception, idempotent: bool) -> MiseError:
    """The MiseError raised when retries end; a non-idempotent write that may
    have landed says so (as_may_have_landed)."""
    error = to_mise_error(exception)
    if idempotent or not _may_have_landed(exception):
        return error
    return as_may_have_landed(error)


def _calculate_wait_with_jitter(
    base_delay_ms: int,
    attempt: int,
    backoff_multiplier: float,
    jitter_factor: float,
) -> int:
    """
    Calculate wait time with exponential backoff and random jitter.

    Jitter prevents thundering herd when multiple requests retry together.
    """
    base_wait = base_delay_ms * (backoff_multiplier ** attempt)
    # Add jitter: ±jitter_factor of base wait (e.g., ±25%)
    jitter_range = base_wait * jitter_factor
    jitter = random.uniform(-jitter_range, jitter_range)
    return max(0, int(base_wait + jitter))


def _delay_for(exception: Exception, delay_ms: int) -> int:
    return max(delay_ms, _QUOTA_DELAY_MS) if is_quota_refusal(exception) else delay_ms


def with_retry(
    max_attempts: int = 3,
    delay_ms: int = 1000,
    backoff_multiplier: float = 2.0,
    jitter_factor: float = 0.25,
    convert_errors: bool = True,
    *,
    idempotent: bool,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """
    Retry decorator with exponential backoff and jitter.

    Args:
        max_attempts: Maximum number of retry attempts
        delay_ms: Initial delay in milliseconds
        backoff_multiplier: Multiplier for exponential backoff
        jitter_factor: Random jitter as fraction of wait (0.25 = ±25%)
        convert_errors: Convert exceptions to MiseError on final failure
        idempotent: REQUIRED, no default (mise-covubi). True for reads and
            for writes a repeat leaves in the same state; False for writes
            that duplicate when repeated (inserts, appends, creates, shares,
            comments) — then only a 429 is retried. Required so a new write
            cannot inherit blind retries by forgetting the keyword;
            tests/unit/test_retry_idempotent_declared.py finds every site

    Returns:
        Decorated function with retry logic

    Example:
        @with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
        def fetch_file(file_id: str):
            return service.files().get(fileId=file_id).execute()
    """

    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> T:
            last_exception: Exception | None = None

            for attempt in range(max_attempts):
                try:
                    # Cast needed because mypy can't verify async at runtime
                    coro = cast(Awaitable[T], func(*args, **kwargs))
                    return await coro
                except Exception as e:
                    last_exception = e

                    # Check if we should retry
                    if not _should_retry(e, idempotent) or attempt == max_attempts - 1:
                        logger.error(
                            f"{func.__name__} failed after {attempt + 1} attempts: {e}"
                        )
                        if convert_errors:
                            raise _final_error(e, idempotent) from e
                        raise

                    # Calculate wait time with exponential backoff + jitter
                    wait_ms = _calculate_wait_with_jitter(
                        _delay_for(e, delay_ms), attempt, backoff_multiplier, jitter_factor
                    )
                    if is_quota_refusal(e) and not spend_patience(wait_ms / 1000):
                        if convert_errors:
                            raise _final_error(e, idempotent) from e
                        raise
                    log_retry(attempt + 1, max_attempts, wait_ms, str(e))
                    await asyncio.sleep(wait_ms / 1000)

            # Should never reach here, but satisfy type checker
            assert last_exception is not None
            if convert_errors:
                raise _final_error(last_exception, idempotent) from last_exception
            raise last_exception

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> T:
            last_exception: Exception | None = None

            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e

                    if not _should_retry(e, idempotent) or attempt == max_attempts - 1:
                        logger.error(
                            f"{func.__name__} failed after {attempt + 1} attempts: {e}"
                        )
                        if convert_errors:
                            raise _final_error(e, idempotent) from e
                        raise

                    wait_ms = _calculate_wait_with_jitter(
                        _delay_for(e, delay_ms), attempt, backoff_multiplier, jitter_factor
                    )
                    if is_quota_refusal(e) and not spend_patience(wait_ms / 1000):
                        if convert_errors:
                            raise _final_error(e, idempotent) from e
                        raise
                    log_retry(attempt + 1, max_attempts, wait_ms, str(e))
                    time.sleep(wait_ms / 1000)

            # Should never reach here, but satisfy type checker
            assert last_exception is not None
            if convert_errors:
                raise _final_error(last_exception, idempotent) from last_exception
            raise last_exception

        # Marks the wiring so tests can check every write opted out of blind retries
        async_wrapper.__mise_idempotent__ = idempotent  # type: ignore[attr-defined]
        sync_wrapper.__mise_idempotent__ = idempotent  # type: ignore[attr-defined]

        # Return appropriate wrapper based on whether function is async
        if asyncio.iscoroutinefunction(func):
            return cast(Callable[P, T], async_wrapper)
        else:
            return cast(Callable[P, T], sync_wrapper)

    return decorator
