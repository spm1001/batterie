"""
Drive original bytes, streamed straight into a deposit (mise-en-space-lasali).

Split from adapters/drive.py, which sits at its frozen size baseline. One job:
put a non-native Drive file's untouched bytes at a path, streaming so a
multi-gigabyte video never sits in memory.
"""

from pathlib import Path

from adapters.http_client import get_sync_client
from retry import with_retry

_DRIVE_API = "https://www.googleapis.com/drive/v3/files"


@with_retry(max_attempts=3, delay_ms=1000, idempotent=True)
def download_file_to_path(file_id: str, dest: Path) -> int:
    """Stream a Drive file's bytes (alt=media) to dest; return the byte count.

    A failed attempt leaves no partial file behind: the retry rewrites from
    the start, and a final failure removes what the stream had written.
    """
    client = get_sync_client()
    try:
        with open(dest, "wb") as fh:
            client.stream_to_file(
                f"{_DRIVE_API}/{file_id}",
                fh,
                params={"alt": "media", "supportsAllDrives": "true"},
            )
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest.stat().st_size
