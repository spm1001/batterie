"""One signed-in read of any Google API address: `mise get URL`.

Chats that needed something mise has no verb for kept writing this by hand, and
what they wanted from mise was the sign-in (three of three, 23-24 December 2026).
"""

import httpx

from adapters.http_client import get_sync_client
from cues_util import current_user_email
from token_store import CredentialsUnavailable


class RawGetError(Exception):
    """Why the read didn't happen, in words for whoever typed the command."""


def raw_get(url: str) -> tuple[str | None, bytes]:
    """Return (account, body). Refuses anywhere but Google before signing in."""
    # Ask httpx for the host, since httpx is what sends the sign-in there.
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL as e:
        raise RawGetError(f"not a usable URL: {e}") from e
    if parsed.scheme != "https" or parsed.userinfo or not parsed.host.endswith(".googleapis.com"):
        raise RawGetError(
            "get only takes https://….googleapis.com addresses, because it sends "
            "the Google sign-in with the request. For a Docs or Gmail link, use fetch."
        )
    account = None
    try:
        client = get_sync_client()
        account = current_user_email()
        return account, client.get_bytes(url)
    except httpx.HTTPStatusError as e:
        # A 404 is often the wrong account, so name the one that asked.
        raise RawGetError(
            f"Google said {e.response.status_code} to {account or 'unknown'}: {e.response.text[:1000]}"
        ) from e
    except (httpx.HTTPError, CredentialsUnavailable) as e:
        raise RawGetError(str(e) or type(e).__name__) from e
