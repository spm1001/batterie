"""
Copies of Gmail threads already read, so an unchanged one isn't paid for twice.

Google allows 6,000 units a minute per person and charges 120 for a full thread, so
fifty threads use up a minute (Sameer, 26 Dec 2026: "that really really bugs me").
threads.list costs 10 for a hundred threads and names each one's historyId, which
moves whenever the thread does: starring, and adding, editing or deleting a draft all
moved it at once, in the list too (tried live that day). So a copy is used only when
its historyId is the thread's current one, never because it is recent.

Off unless MISE_GMAIL_SAVED is "on": the command line sets it, the server doesn't, so
nobody using a kit has mail kept on their machine without choosing it. One folder per
account, readable by its owner only, and nothing is kept past KEEP_DAYS.
"""

import gzip
import hashlib
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import orjson

from cues_util import current_user_email
from logging_config import logger

KEEP_DAYS = 30
_LOG_PAGES = 10  # past this a full read is as cheap
ENV = "MISE_GMAIL_SAVED"
_swept: set[Path] = set()

# What each reading can stand in for: a whole thread holds everything a search row needs.
WHOLE, ROW, LIGHT = "whole", "row", "light"
_SERVES = {WHOLE: (WHOLE,), ROW: (WHOLE, ROW), LIGHT: (WHOLE, ROW, LIGHT)}


def _folder() -> Path | None:
    """This account's folder, or None when saving is off or the account isn't known."""
    account = current_user_email()
    if os.environ.get(ENV) != "on" or not account:
        return None
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mise-en-space" / "gmail"
    folder = base / hashlib.sha256(account.lower().encode()).hexdigest()[:16]
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if folder not in _swept:
            _swept.add(folder)
            _sweep(base)
    except OSError as e:
        logger.warning(f"Saved Gmail threads unavailable: {e}")
        return None
    return folder


def _sweep(base: Path) -> None:
    """Delete every copy past its time, whichever account it belongs to."""
    # Backup tools that honour this tag leave the folder out, so copies don't outlive KEEP_DAYS there.
    (base / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n# Gmail threads saved by mise\n")
    too_old = time.time() - KEEP_DAYS * 86400
    for path in base.glob("*/*"):
        try:
            if path.stat().st_mtime < too_old:
                path.unlink()
        except OSError:
            continue  # another process got there first


def _load(folder: Path, thread_id: str) -> dict[str, Any] | None:
    try:
        path = folder / f"{thread_id}.gz"
        if path.stat().st_mtime < time.time() - KEEP_DAYS * 86400:
            return None
        saved = orjson.loads(gzip.decompress(path.read_bytes()))
        return saved if isinstance(saved, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, EOFError, ValueError) as e:  # a damaged copy is no copy
        logger.warning(f"Saved copy of a Gmail thread could not be read: {e}")
        return None


def saved(thread_id: str, history_id: str | None, reading: str) -> tuple[str, dict[str, Any]] | None:
    """(which reading, the response), if the thread hasn't changed since. history_id: the current one."""
    folder = _folder()
    if folder is None or not history_id:
        return None
    copy = _load(folder, thread_id)
    if not copy or copy.get("historyId") != history_id:
        return None
    return next(((r, copy[r]) for r in _SERVES[reading] if r in copy), None)


def save(thread_id: str, reading: str, response: dict[str, Any], looked: str | None = None) -> None:
    """Keep a response under the historyId it was read at. Never raises.

    looked: the whole mailbox's marker from just before the read, for a later "what has changed since?"
    """
    folder, history_id = _folder(), response.get("historyId")
    if folder is None or not history_id:
        return
    copy = _load(folder, thread_id)
    if not copy or copy.get("historyId") != history_id:
        copy = {"historyId": history_id}
    copy[reading] = response
    if looked:
        copy["looked"] = looked
    _write(folder, thread_id, copy)


def _write(folder: Path, thread_id: str, copy: dict[str, Any], saved_at: float | None = None) -> None:
    try:
        # mkstemp makes it 0600; the rename keeps two processes from mixing halves.
        fd, name = tempfile.mkstemp(dir=folder, suffix=".part")
        with os.fdopen(fd, "wb") as f:
            f.write(gzip.compress(orjson.dumps(copy), 5))
        if saved_at:  # looking again doesn't make a copy younger
            os.utime(name, (saved_at, saved_at))
        os.replace(name, folder / f"{thread_id}.gz")
    except OSError as e:
        logger.warning(f"Could not save a copy of a Gmail thread: {e}")


def _still_current(client: Any, api: str, thread_id: str, has_files: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    """The saved whole thread, if Gmail's change log says it is as it was.

    history.list costs 2 units a page against a full read's 120. It is asked what has
    changed since we last LOOKED, not since the thread last moved: for an old thread that
    is weeks of mailbox, which Gmail cuts off. Anything short of a complete, clear answer
    (a marker too old, too many pages) means "read it".
    """
    folder = _folder()
    copy = _load(folder, thread_id) if folder else None
    if folder is None or not copy or WHOLE not in copy or "looked" not in copy:
        return None
    thread: dict[str, Any] = copy[WHOLE]
    # Gmail gives attachments a new id at each read and doesn't say how long the old ones work.
    # Only files the reader will open matter: nearly every signature holds a logo, and
    # counting those sent 10 of 12 real threads back for a full read (26 Dec 2026).
    if has_files(thread):
        return None
    params = {"startHistoryId": copy["looked"], "maxResults": 500,
              "fields": "history(messages/threadId),nextPageToken,historyId"}
    try:
        for _ in range(_LOG_PAGES):
            log = client.get_json(f"{api}/history", params=params)
            if any(m.get("threadId") == thread_id for h in log.get("history", []) for m in h.get("messages", [])):
                return None
            if "nextPageToken" not in log:
                break
            params = {**params, "pageToken": log["nextPageToken"]}
        else:
            return None
    except httpx.HTTPStatusError:
        return None
    if "historyId" not in log:
        return None
    _write(folder, thread_id, {**copy, "looked": log["historyId"]}, (folder / f"{thread_id}.gz").stat().st_mtime)
    return thread


def read_whole(
    client: Any, api: str, thread_id: str, fields: str, has_files: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    """A full thread for reading: the saved copy when nothing has changed, else Gmail's.

    has_files: whether the caller will go on to open attachments from this thread.
    """
    thread = _still_current(client, api, thread_id, has_files)
    if thread is None:
        looked = client.get_json(f"{api}/profile", params={"fields": "historyId"}).get("historyId") if _folder() else None
        thread = client.get_json(f"{api}/threads/{thread_id}", params={"format": "full", "fields": fields})
        save(thread_id, WHOLE, thread, looked)
    return thread


def row_reader(
    client: Any, api: str, listed: list[dict[str, Any]], format_for: Callable[[str], str], fields: str
) -> tuple[Callable[[str], dict[str, Any]], set[str]]:
    """How a search reads one match, and the ids it could only read light.

    listed: threads.list's rows, whose historyId says whether a saved copy still holds.
    """
    now = {t["id"]: t.get("historyId") for t in listed}
    light: set[str] = set()

    def read_one(thread_id: str) -> dict[str, Any]:
        wanted = ROW if format_for(thread_id) == "full" else LIGHT
        got = saved(thread_id, now.get(thread_id), wanted)
        if got is None:
            response = client.get_json(
                f"{api}/threads/{thread_id}", params={"format": format_for(thread_id), "fields": fields})
            save(thread_id, wanted, response)
            got = wanted, response
        if got[0] == LIGHT:
            light.add(thread_id)
        return got[1]

    return read_one, light
