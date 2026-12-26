#!/bin/bash
# Consolidated context gathering for /close
# Outputs structured sections for Claude to parse

set -euo pipefail

# === SELF-VALIDATION ===
# Check critical dependencies before running. Fail fast with clear messages.
validate_dependencies() {
    local missing=""

    # python3: required for JSON parsing
    if ! command -v python3 &>/dev/null; then
        missing="$missing python3"
    fi

    if [ -n "$missing" ]; then
        echo "=== SCRIPT_ERROR ==="
        echo "ERROR: close-context.sh missing dependencies:$missing"
        echo "Install missing tools and retry."
        echo "SCRIPT_FAILED=true"
        exit 1
    fi
}

validate_dependencies

# Shared handoff/understanding.md resolution — keeps this WRITER and the
# /open READER (open-context.sh) in lockstep on the same convention.
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib-handoff.sh"

# === BOARD MOTION (bon-racafo) ===
# Cards closed versus cards minted since the previous close. Sessions file
# discoveries rather than chase them — correctly — so a productive session
# quietly replenishes the board, and that residue has to be SEEN rather than
# left implicit in the per-item notes.
#
# The counts are DERIVED here, never narrated by the closing Claude. That is
# the point: this card's falsifier is evasive behaviour when nobody is
# watching, whose scoreboard face is pressure to close rather than file
# honestly, and an agent cannot inflate a count it did not compute. Two more
# properties earn their keep for the same reason — every id is NAMED, so a
# suppressed filing is visible to anyone who scrolls; and CARRIED (minted in
# the window and still open) sits beside the totals so a card minted and
# closed within the session cannot read as board growth.
#
# Callable twice on purpose. The full script runs at Orient, but /close mints
# new bons and closes knocked-out ones later, in Act — so an Orient-time tally
# would undercount exactly the filings this exists to surface, and in the one
# direction the falsifier cares about. `--motion-only <since>` re-derives it
# at summary time from one source of truth rather than a copy in skill prose.
emit_board_motion() {
    local since="$1" root="$2" cmd="$3"
    # `|| true` inside the subshell, for the second time in this file and the
    # same reason: if `bon log` exits 1,
    # pipefail lifts that to the pipeline, and `set -e` then kills the whole
    # script HERE — losing every section after BOARD MOTION, including the
    # migration-bridge block below. The bon-cuvice death again, and the
    # comment forty lines up guards a different pipeline against exactly it.
    # Found by bon-kefoba's essayeur in code this session had already shipped.
    (cd "$root" && { "$cmd" log -n 500 --json 2>/dev/null || true; }) \
        | MOTION_SINCE="$since" python3 -c '
import json, os, sys

since = os.environ["MOTION_SINCE"]
try:
    events = json.load(sys.stdin)
except Exception:
    print("MOTION_ERROR=could not read bon log — state the tally as unavailable")
    sys.exit(0)

# bon log stamps UTC with a trailing Z, and `since` is UTC too — the caller
# converts, because handoff filenames carry LOCAL time. Both sides UTC means
# the string compare is a real instant comparison rather than a coincidence.
window = [e for e in events if (e.get("time") or "").rstrip("Z") >= since]
closed = sorted({e["id"] for e in window if e.get("verb") == "completed"})
minted = sorted({e["id"] for e in window if e.get("verb") == "created"})
carried = sorted(set(minted) - set(closed))

print(f"MOTION_CLOSED={len(closed)}" + (" " + ", ".join(closed) if closed else ""))
print(f"MOTION_MINTED={len(minted)}" + (" " + ", ".join(minted) if minted else ""))
print(f"MOTION_CARRIED={len(carried)}" + (" " + ", ".join(carried) if carried else ""))
# The cap only hides something if the OLDEST event returned is still inside
# the window; otherwise the log reached past it and the counts are exact.
# A cap that cannot have trimmed anything must not cry wolf.
if len(events) >= 500 and events and (events[-1].get("time") or "").rstrip("Z") >= since:
    print("MOTION_TRUNCATED=true — the log cap was reached and the oldest "
          "event is still inside the window, so these counts are floors")
'
}

# Handoff FILENAMES carry local time (`date +%H%M`); `bon log` stamps UTC with
# a trailing Z. Comparing them as one clock silently drops the first hour of
# every window under BST, and double-counts under GMT — measured live on
# 2026-08-31, when an item minted half an hour after the previous close
# reported MOTION_MINTED=0. Worse, at-close filings land minutes after Orient,
# so their UTC stamps sit up to an hour BEFORE the next window's local-time
# boundary: they would have been invisible to both tallies, which is exactly
# the filing this feature exists to make visible.
#
# Input "YYYY-MM-DD HH:MM:SS" in LOCAL time; output the same instant in UTC.
# Two-step via epoch because BSD `date -u -j -f` reads its INPUT as UTC too,
# so the one-liner that works on tube would be wrong on the Macs this ships to.
_local_to_utc() {
    local epoch
    epoch=$(date -d "$1" +%s 2>/dev/null) \
        || epoch=$(date -j -f '%Y-%m-%d %H:%M:%S' "$1" +%s 2>/dev/null) \
        || return 1
    date -u -d "@$epoch" '+%Y-%m-%dT%H:%M:%S' 2>/dev/null \
        || date -u -r "$epoch" '+%Y-%m-%dT%H:%M:%S' 2>/dev/null
}

# The window the closer passes back to `--motion-only` arrives in whatever
# shape they copied from the full run, and the full run prints TWO stamps in
# two zones: `NOW=YYYY-MM-DD HH:MM` (local) and `MOTION_SINCE=YYYY-MM-DDTHH:MM:SS`
# (UTC). On 2026-09-13 a BST close passed NOW, re-typed into the T shape, and
# an item minted five minutes later read MOTION_MINTED=0 — the local hour sat
# an hour in the future once read as UTC (bon-huzuhi). Passed exactly as
# printed, the space shape sorted before every 'T' of that day and counted the
# whole day instead. So: the space shape is LOCAL and converted; the T shape is
# UTC as MOTION_SINCE prints it (a trailing Z is stripped); anything else is
# refused by name. Output is the UTC instant, plus what it was converted from.
_motion_arg_to_utc() {
    local arg="$1" d='[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' hm='[0-9][0-9]:[0-9][0-9]'
    case "$arg" in
        $d\ $hm)                _local_to_utc "$arg:00" ;;
        $d\ $hm:[0-9][0-9])     _local_to_utc "$arg" ;;
        ${d}T$hm)               echo "$arg:00" ;;
        ${d}T$hm:[0-9][0-9])    echo "$arg" ;;
        ${d}T$hm:[0-9][0-9]Z)   echo "${arg%Z}" ;;
        *)                      return 1 ;;
    esac
}

# UTC "YYYY-MM-DDTHH:MM:SS" -> epoch. GNU first; the BSD form reads its input
# as UTC under -u, which is exactly right here (and exactly wrong in
# _local_to_utc above — same flag, opposite need).
_utc_to_epoch() {
    date -u -d "$1" +%s 2>/dev/null \
        || date -u -j -f '%Y-%m-%dT%H:%M:%S' "$1" +%s 2>/dev/null
}

if [ "${1:-}" = "--motion-only" ]; then
    MOTION_SINCE_ARG="${2:-}"
    if [ -z "$MOTION_SINCE_ARG" ]; then
        echo "MOTION_ERROR=--motion-only needs the MOTION_SINCE value the full run printed"
        exit 2
    fi
    MOTION_SINCE_UTC=$(_motion_arg_to_utc "$MOTION_SINCE_ARG") || {
        echo "MOTION_ERROR=cannot read '$MOTION_SINCE_ARG' as a window start — pass the MOTION_SINCE value the full run printed (UTC, 2026-08-31T11:48:00) or its NOW line exactly as printed (local, 2026-08-31 12:48)"
        exit 2
    }
    # A window that starts in the future can only be a local time read as
    # UTC (or a typo); its counts would be zeroes that read as a quiet
    # session, so refuse with the reason instead of printing them.
    NOW_EPOCH=$(date -u +%s)
    FUTURE_CHECK=""
    SINCE_EPOCH=$(_utc_to_epoch "$MOTION_SINCE_UTC") || {
        SINCE_EPOCH="$NOW_EPOCH"; FUTURE_CHECK="; future check skipped: date could not parse the window"
    }
    if [ "$SINCE_EPOCH" -gt $((NOW_EPOCH + 60)) ]; then
        echo "MOTION_ERROR=window start ${MOTION_SINCE_UTC}Z is in the future (now $(date -u '+%Y-%m-%dT%H:%M:%S')Z) — a local time passed as UTC? Pass the MOTION_SINCE value the full run printed, or its NOW line exactly as printed"
        exit 2
    fi
    MROOT=$(board_root "$(pwd -P)") || {
        echo "MOTION_ERROR=no board found from $(pwd -P)"; exit 0
    }
    MCMD=$(command -v bon 2>/dev/null || echo "$HOME/repos/spm1001/bon/.venv/bin/bon")
    if [ ! -x "$MCMD" ]; then
        echo "MOTION_ERROR=bon CLI not found"; exit 0
    fi
    echo "=== BOARD MOTION ==="
    if [ "$MOTION_SINCE_UTC" = "$MOTION_SINCE_ARG" ]; then
        echo "MOTION_SINCE=$MOTION_SINCE_UTC (re-derived at summary time$FUTURE_CHECK)"
    else
        echo "MOTION_SINCE=$MOTION_SINCE_UTC (re-derived at summary time; UTC, converted from '$MOTION_SINCE_ARG'$FUTURE_CHECK)"
    fi
    emit_board_motion "$MOTION_SINCE_UTC" "$MROOT" "$MCMD"
    exit 0
fi

# === LEDGER APPEND (bon-koduwi) ===
# `--ledger-append <handoff-dir> <handoff-filename> <purpose>` adds this
# close's unticked line to the ledger that indexes the handoff. It was
# model-followed prose until 2026-09-25, when a close in ~/.claude/handoffs
# spliced its line into the middle of the header sentence: the prescribed
# header carries the literal backticked '- [ ]', so "insert before the first
# - [ ]" matched the header.
#
# Placement: immediately before the first ENTRY line at column 0 (newest
# first); only a ledger with no entries yet takes the line after its header.
# "After the first header paragraph" was the first version, and it landed
# inside the multi-paragraph headers of ~/knowledge/sameer-home-kg and mit-kg (essayeur, against
# copies of all 64 ledgers on tube).
#
# Which ledger: the handoff dir's own LEDGER.md; else the nearest ancestor
# `handoffs/LEDGER.md` inside the same repo AND board — the walk stops at a
# .git or a .bon/prefix, where lib-handoff's reader stops (~/knowledge/sameer-home-kg keeps ONE ledger for
# every room, and says per-room ledgers would recreate the discovery problem),
# written with the room label and a path relative to that ledger, the shape
# its lines already use; else a new LEDGER.md in the handoff dir, created with
# the prescribed header and every other .md backfilled TICKED so adoption
# does not flood the next /open.
#
# Refusals (LEDGER_ERROR, file untouched): a header saying the ledger is
# generated or never appended (mit-kg's `kg gen ledger` owns its file); no H1;
# a header that looks spliced (odd backticks, or a list-shaped non-entry line
# before the first entry, or a `- [ ]` glued to text anywhere). Newline style
# (LF/CRLF) is preserved.
if [ "${1:-}" = "--ledger-append" ]; then
    if [ "$#" -ne 4 ]; then
        echo "LEDGER_ERROR=usage: close-context.sh --ledger-append <handoff-dir> <handoff-filename> <purpose>"
        exit 2
    fi
    python3 - "$2" "$3" "$4" <<'PYEOF'
import os, re, sys
from datetime import date

hdir, name, purpose = os.path.abspath(sys.argv[1]), sys.argv[2], " ".join(sys.argv[3].split())
HEADER = ("# Handoffs ledger\n\n"
          "One line per handoff, newest first. `- [ ]` = not yet processed by an /open "
          "sweep; every close appends its line in the same change that writes the handoff.\n")
ENTRY = re.compile(r"^[-*] \[[ xX]\] ")
GLUED = re.compile(r"^[-*] \[[ xX]\]\S")
LISTISH = re.compile(r"^\s*[-*] \[")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}")
GENERATED = re.compile(r"GENERATED|never append|generated by|regenerated by", re.I)

def fail(msg, code=3):
    print(f"LEDGER_ERROR={msg}")
    sys.exit(code)

if "/" in name or not os.path.isfile(os.path.join(hdir, name)):
    fail(f"no handoff file {name!r} in {hdir} — write the handoff first, then pass its bare filename", 2)
if not purpose:
    fail("empty purpose — pass the handoff's one-line purpose", 2)
day = name[:10] if DATED.match(name) else date.today().isoformat()

def write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)

def boundary(d):
    # Where lib-handoff's handoff_read_dirs stops: a repo (.git) or a board
    # root (.bon/prefix). Past it, the next /open here would never read the line.
    return (os.path.exists(os.path.join(d, ".git"))
            or os.path.isfile(os.path.join(d, ".bon", "prefix")))

def ancestor_ledger():
    room = os.path.dirname(hdir)
    if boundary(room):
        return None
    walk = os.path.dirname(room)
    while True:
        cand = os.path.join(walk, "handoffs", "LEDGER.md")
        if os.path.isfile(cand):
            return cand
        if boundary(walk) or walk == os.path.dirname(walk):
            return None
        walk = os.path.dirname(walk)

ledger = os.path.join(hdir, "LEDGER.md")
target, label = name, ""
if not os.path.exists(ledger):
    anc = ancestor_ledger()
    if anc:
        ledger = anc
        target = os.path.relpath(os.path.join(hdir, name), os.path.dirname(anc))
        label = os.path.relpath(os.path.dirname(hdir), os.path.dirname(os.path.dirname(anc))) + " "

if not os.path.exists(ledger):
    stamp = date.today().isoformat()
    history = sorted(
        (f for f in os.listdir(hdir)
         if f not in (name, "LEDGER.md", "README.md") and f.endswith(".md")
         and os.path.isfile(os.path.join(hdir, f))),
        reverse=True)
    backfill = "".join(
        f"- [x] {f[:10] if DATED.match(f) else stamp} [{f}]({f}) — pre-ledger history (processed at adoption {stamp})\n"
        for f in history)
    write(ledger, HEADER + "\n" + f"- [ ] {day} [{name}]({name}) — {purpose}\n" + backfill)
    print(f"LEDGER_CREATED={ledger}")
    print(f"LEDGER_BACKFILLED={len(history)}")
    sys.exit(0)

with open(ledger, encoding="utf-8", newline="") as fh:
    text = fh.read()
nl = "\r\n" if "\r\n" in text else "\n"
lines = text.splitlines(keepends=True)
line = f"- [ ] {day} {label}[{name}]({target}) — {purpose}{nl}"

if f"[{name}](" in text:
    print(f"LEDGER_ALREADY={ledger} already has a line for {name} — nothing written")
    sys.exit(0)
if not lines or not lines[0].startswith("# "):
    fail(f"{ledger} does not open with an H1 header line — cannot tell header from entries; repair it by hand")

first = next((k for k, ln in enumerate(lines) if ENTRY.match(ln)), None)
header = lines[:first] if first is not None else lines
if GENERATED.search("".join(header)):
    fail(f"{ledger} says it is generated / never appended by sessions — leave it to its generator "
         "(mit-kg: stamp the handoff's frontmatter and run its regenerate step)")
for k, ln in enumerate(lines):
    if GLUED.match(ln):
        fail(f"{ledger} line {k + 1} is a checkbox glued to text — the header looks spliced (bon-koduwi); repair it by hand")
for k, ln in enumerate(header):
    if LISTISH.match(ln):
        fail(f"{ledger} line {k + 1} is list-shaped but sits in the header — the header looks spliced (bon-koduwi); repair it by hand")
if "".join(header).count("`") % 2:
    fail(f"{ledger} header (lines 1-{len(header)}) has an unclosed backtick — "
         "a ledger line was likely spliced into it (bon-koduwi); repair it by hand")

if first is not None:
    lines.insert(first, line)
else:
    if not lines[-1].endswith(("\n", "\r")):
        lines[-1] += nl
    if lines[-1].strip():
        lines.append(nl)
    lines.append(line)
write(ledger, "".join(lines))
print(f"LEDGER_APPENDED={ledger}")
print(f"LEDGER_LINE={line.rstrip()}")
PYEOF
    exit $?
fi

# === TIME ===
echo "=== TIME ==="
CURRENT_HOUR=$(date +%H)
CURRENT_DATE=$(date '+%Y-%m-%d')
CURRENT_TIME=$(date '+%H:%M')

if [ "$CURRENT_HOUR" -lt 12 ]; then
    TIME_OF_DAY="morning"
elif [ "$CURRENT_HOUR" -lt 17 ]; then
    TIME_OF_DAY="afternoon"
elif [ "$CURRENT_HOUR" -lt 21 ]; then
    TIME_OF_DAY="evening"
else
    TIME_OF_DAY="night"
fi

echo "NOW=$CURRENT_DATE $CURRENT_TIME"
echo "TIME_OF_DAY=$TIME_OF_DAY"
echo "YEAR=$(date +%Y)"
echo ""

# === GIT STATUS ===
echo "=== GIT ==="
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    DIRTY=$(git status --porcelain 2>/dev/null || true)
    UNPUSHED=$(git rev-list --count @{u}..HEAD 2>/dev/null || echo "0")
    LAST_MSG=$(git log -1 --format='%s' 2>/dev/null || echo "")

    if [ -n "$DIRTY" ]; then
        FILE_COUNT=$(echo "$DIRTY" | wc -l | tr -d ' ')
        echo "UNCOMMITTED=$FILE_COUNT"
        echo "FILES:"
        echo "$DIRTY" | head -10
    else
        echo "UNCOMMITTED=0"
    fi

    echo "UNPUSHED=$UNPUSHED"
    [ -n "$LAST_MSG" ] && echo "LAST_COMMIT=$LAST_MSG"
    echo "GIT_EXISTS=true"
    # A worktree session's branch (commits AND handoffs) vanishes with the
    # worktree — surface it so /close escapes before declaring done
    case "$(pwd -P)" in
        *"/.claude/worktrees/"*)
            echo "WORKTREE_SESSION=true"
            echo "WORKTREE_RESCUE=push, merge, or PR this branch before ending the session — commits and handoffs here are deleted with the worktree"
            ;;
    esac
else
    echo "GIT_EXISTS=false"
fi

# === BON STATUS (default tracker) ===
echo ""
echo "=== BON ==="
# Board root via lib-handoff's shared resolver: at CWD any .bon counts;
# above it only one with a prefix file (skips bare handoff stashes like
# ~/.bon); a .git boundary stops the walk so a nested repo never adopts an
# outer repo's board. This file used to carry its own byte-alike copy of that
# walk, and bon-racafo briefly added a third — one rule, one reader.
BON_ROOT=$(board_root "$(pwd -P)" || true)

if [ -n "$BON_ROOT" ]; then
    # Find bon CLI - check PATH first, then known location
    BON_CMD=$(command -v bon 2>/dev/null || echo "$HOME/repos/spm1001/bon/.venv/bin/bon")

    if [ -x "$BON_CMD" ]; then
        # Bon doesn't track in_progress, but we can show open and waiting items
        # (run from the board root: the current CLI walks up itself, older ones don't)
        OPEN_OUTPUT=$(cd "$BON_ROOT" && "$BON_CMD" list 2>/dev/null || true)
        OPEN_COUNT=$(echo "$OPEN_OUTPUT" | grep -c "^○" 2>/dev/null) || OPEN_COUNT=0
        # ⏳ is a mid-line suffix on waiting items (never line-start),
        # on outcomes and actions alike — count lines containing it
        WAITING_COUNT=$(echo "$OPEN_OUTPUT" | grep -c "⏳" 2>/dev/null) || WAITING_COUNT=0

        echo "OPEN_COUNT=$OPEN_COUNT"
        echo "WAITING_COUNT=$WAITING_COUNT"
        if [ -n "$OPEN_OUTPUT" ]; then
            echo "ITEMS:"
            echo "$OPEN_OUTPUT"
        fi
        echo "BON_EXISTS=true"
    else
        echo "BON_EXISTS=false"
        echo "BON_ERROR=cli_not_found"
    fi
else
    echo "BON_EXISTS=false"
fi

# === WORK LOCATION DETECTION ===
echo ""
echo "=== LOCATION ==="
CWD=$(pwd -P)  # -P resolves symlinks for consistent encoding

# Check if cwd is a container directory
# Uses [[ ]] for glob pattern matching (case doesn't expand globs)
is_container() {
    [[ "$1" == "$HOME/Repos" ]] && return 0
    [[ "$1" == "$HOME/.claude" ]] && return 0
    [[ "$1" == "$HOME/Library/CloudStorage/GoogleDrive-"*"/My Drive/Work" ]] && return 0
    return 1
}

# Converge any legacy .bon/handoffs pile onto the visible convention before
# resolving (bon-sedoze). /open does the same on the way in; doing it here too
# covers the repo whose next contact with bon is a close rather than an open.
# The scan-down branch below migrates again, for the case this call cannot
# reach — the two are mutually exclusive, so the keys emitted after the
# resolution block always describe whichever one actually ran.
handoff_migrate_legacy "$CWD"

# Resolve where this session's handoff is written. The shared resolver walks
# up to the board root and picks the nearest visible handoffs/, defaulting to
# the board root's — the SAME resolution /open reads from, so a handoff is
# read from exactly where it was written.
HANDOFF_DIR=""
HANDOFF_DIR_SOURCE=""

# The session's own declaration outranks where it launched (bon-babano). /open
# writes ~/.claude/state/oriented/<session id> as "<pid> <path>" for the board
# it oriented on, and rewrites it on every roam and draw-down — but nothing here
# read it, so a session launched at ~ that spent itself on one subject filed
# into the office diary anyway. Three home handoffs in the week to 24 Oct
# (GCP separation, the Lantern email check, mise) belonged to a subject's room.
# Keyed on the harness's session id, never inferred from the newest file (the
# bon-casovo lesson). The PID is not checked: a resumed session keeps its id but
# not its PID, and its declaration is still its own. A missing, unreadable or
# boardless declaration falls through to the cwd walk below, unchanged.
#
# Only for a launch with NO real board of its own (~, an owner bucket,
# scratch). Inside a board the cwd walk already knows the room: step 3 has the
# session declare its repo ROOT, so letting the breadcrumb win there moved a
# room-launched session's handoff out of its room (~/knowledge/sameer-home-kg/practices... ->
# ~/knowledge/sameer-home-kg/handoffs), and a repo launch that drew down a card elsewhere would
# file there while BOARD MOTION still tallied the launch board against the
# other dir's last handoff (essayeur, 2026-10-24). Roaming from a repo stays
# the closer's judgement, per the skill's placement table.
ORIENTED_PATH=""
ORIENTED_FILE="$HOME/.claude/state/oriented/${CLAUDE_CODE_SESSION_ID:-}"
CWD_BOARD=$(board_root "$CWD" || true)
if [ -n "$CWD_BOARD" ] && [ ! -f "$CWD_BOARD/.bon/prefix" ]; then CWD_BOARD=""; fi
if [ -z "$CWD_BOARD" ] && [ -n "${CLAUDE_CODE_SESSION_ID:-}" ] && [ -f "$ORIENTED_FILE" ]; then
    read -r _ ORIENTED_PATH < "$ORIENTED_FILE" || true
fi
if [ -n "$ORIENTED_PATH" ] && [ -d "$ORIENTED_PATH" ]; then
    ORIENTED_PATH=$(cd "$ORIENTED_PATH" && pwd -P)
    if [ "$ORIENTED_PATH" != "$CWD" ]; then
        # Converge a legacy .bon/handoffs pile at the declared site before
        # resolving into it, as the scan-down branch does for its child; the
        # cwd call above found no board, so its report keys are still empty.
        handoff_migrate_legacy "$ORIENTED_PATH"
        ORIENTED_DIR=$(handoff_write_dir "$ORIENTED_PATH")
        if [ "$ORIENTED_DIR" != "$HOME/.bon/handoffs" ]; then
            HANDOFF_DIR="$ORIENTED_DIR"
            HANDOFF_DIR_SOURCE="oriented:$ORIENTED_PATH"
        fi
    fi
fi

if [ -z "$HANDOFF_DIR" ] && board_root "$CWD" >/dev/null 2>&1; then
    HANDOFF_DIR=$(handoff_write_dir "$CWD")
    HANDOFF_DIR_SOURCE="board-walkup"
    # At ~ the walk adopts the bare ~/.bon stash and handoff_write_dir sends the
    # write to the office diary (bon-desasi). Name that for what it is, so the
    # skill's global-fallback row ("it won't sync — say so") fires at home too.
    if [ "$HANDOFF_DIR" = "$HOME/.bon/handoffs" ]; then HANDOFF_DIR_SOURCE="global-fallback"; fi
fi

# No board, but the launch dir has visible handoffs/ of its own (four estate
# repos keep handoffs/ with no board). /open reads only those there and shuts
# the office diary out, so the writer must agree or the session's own close is
# never read back (essayeur, 2026-10-24: the reader changed first and split
# them). handoff_write_dir walks to the nearest handoffs/, same as the reader.
CWD_OWN_HANDOFFS=$(handoff_read_dirs "$CWD" | awk -v global="$HOME/.bon/handoffs" 'NF && $0 != global')
if [ -z "$HANDOFF_DIR" ] && [ -n "$CWD_OWN_HANDOFFS" ]; then
    HANDOFF_DIR=$(handoff_write_dir "$CWD")
    HANDOFF_DIR_SOURCE="cwd-handoffs"
fi

# Walk-up missed — cwd is not in a board repo (an owner bucket like
# ~/repos/spm1001, or ~/.claude). Scan down for child board repos via the
# shared helper (prune rules live there). The rule (bon-gojeni): exactly ONE
# candidate resolves silently; two or more is AMBIGUOUS — an owner bucket's
# siblings give no basis for choosing, and most-recent-commit is estate
# noise, not session identity (the live repro resolved to whichever repo the
# last publish had touched). In the ambiguous case HANDOFF_DIR is
# deliberately NOT emitted: the /close skill uses it verbatim, so a
# plausible-looking wrong path would relocate the trap, not close it.
SCAN_CANDIDATES=""
if [ -z "$HANDOFF_DIR" ]; then
    SCAN_CANDIDATES=$(scan_down_candidates "$CWD")
    if [ -n "$SCAN_CANDIDATES" ]; then
        if [ "$(printf '%s\n' "$SCAN_CANDIDATES" | wc -l)" -eq 1 ]; then
            # cwd sits ABOVE this board, so the migration call earlier — which
            # walks UP from cwd — never saw it. Converge the child we are about
            # to write into, BEFORE resolving where that write lands, or the new
            # handoff joins a visible dir while the old pile stays stranded in a
            # location nothing reads any more (bon-sedoze).
            handoff_migrate_legacy "$SCAN_CANDIDATES"
            HANDOFF_DIR=$(handoff_write_dir "$SCAN_CANDIDATES")
            HANDOFF_DIR_SOURCE="scan-down:$SCAN_CANDIDATES"
        else
            # Ambiguous: we refuse to pick a repo, so we refuse to migrate one
            # too. Each converges on its own next open or close.
            HANDOFF_DIR_SOURCE="ambiguous"
        fi
    fi
fi

# Report the convergence (whichever call above ran — they are exclusive).
if [ "${HANDOFF_MIGRATED_N:-0}" -gt 0 ]; then
    echo "HANDOFF_MIGRATED=$HANDOFF_MIGRATED_N"
    echo "HANDOFF_MIGRATED_DEST=$HANDOFF_MIGRATED_DEST"
fi
if [ "${HANDOFF_MIGRATED_FAILED:-0}" -eq 1 ]; then
    echo "HANDOFF_MIGRATE_INCOMPLETE=true"
fi

# A git repo with no board and no handoffs/ yet: start one at its root, which is
# where the next session in this repo looks. It used to go to ~/.bon/handoffs,
# which a session here reads only as other people's news, so "carry on tomorrow"
# was lost (measured on a stranger's machine, Dec 2026).
if [ -z "$HANDOFF_DIR" ] && [ "$HANDOFF_DIR_SOURCE" != "ambiguous" ] \
    && REPO_ROOT=$(git -C "$CWD" rev-parse --show-toplevel 2>/dev/null) && [ "$REPO_ROOT" != "$(cd "$HOME" && pwd -P)" ] \
    && [ "$REPO_ROOT" != "$(cd "$HOME/.claude" 2>/dev/null && pwd -P)" ]; then
    HANDOFF_DIR="$REPO_ROOT/handoffs"
    HANDOFF_DIR_SOURCE="repo-root"
fi

# Fallback: global bon handoffs (never legacy ~/.claude/handoffs/). Named
# rather than silent — a handoff landing outside every repo never syncs, so
# /close has to know it took this branch. (Not on the ambiguous branch: that
# one HAS candidates; it refuses to pick among them.)
if [ -z "$HANDOFF_DIR" ] && [ "$HANDOFF_DIR_SOURCE" != "ambiguous" ]; then
    HANDOFF_DIR="$HOME/.bon/handoffs"
    HANDOFF_DIR_SOURCE="global-fallback"
fi

# Always output HANDOFF_DIR and SESSION_ID - even containers need handoffs.
# Except ambiguous: no dir is chosen, the candidate list IS the output.
if [ "$HANDOFF_DIR_SOURCE" = "ambiguous" ]; then
    echo "HANDOFF_DIR_SOURCE=ambiguous"
    while IFS= read -r cand; do
        echo "HANDOFF_CANDIDATE=$cand"
    done <<< "$SCAN_CANDIDATES"
    echo "HANDOFF_HINT=multiple sibling board repos under cwd and no basis to choose between them. Placement is WORK-based: pick the repo this session actually worked, then write into its visible handoffs/ (at the room you worked, else the repo root)."
else
    echo "HANDOFF_DIR=$HANDOFF_DIR"
    echo "HANDOFF_DIR_SOURCE=$HANDOFF_DIR_SOURCE"
    case "$HANDOFF_DIR_SOURCE" in
        oriented:*) echo "ORIENTED_CUE=the GIT, BON and BOARD MOTION sections describe the launch dir ($CWD), not the declared site; run the site's board and git steps with cd ${HANDOFF_DIR_SOURCE#oriented:}" ;;
    esac
fi

# === SESSION IDENTITY ===
# The harness hands every session its own id. Ambient state does not.
#
# This was `ls -t` over the project's JSONL dir, which returns whoever WROTE
# most recently — a race readout, not an identity. Under concurrent sessions
# it handed four sessions a stranger's id in nine days (bon-casovo) and
# escaped destroying a completed handoff three times by luck. The id suffix
# exists FOR transcript linkage, so a wrong id is strictly worse than no id:
# it sends a future deglacer lookup confidently into the wrong conversation.
#
# CLAUDE_CODE_SESSION_ID is the caller's own id, verified present and correct
# on the interactive `cli` surface from a clean parent environment (hublot,
# 2026-08-03 — the value matched the session's own transcript filename, on
# both a polluted and a scrubbed parent). The absent branch is therefore
# vestigial, and it FAILS LOUD rather than guessing.
SESSION_ID="${CLAUDE_CODE_SESSION_ID:-}"
if [ -n "$SESSION_ID" ]; then
    SESSION_ID_SOURCE="env:CLAUDE_CODE_SESSION_ID"
else
    SESSION_ID_SOURCE="unavailable"
fi
echo "SESSION_ID=${SESSION_ID}"
echo "SESSION_ID_SOURCE=${SESSION_ID_SOURCE}"

# Generate handoff filename: YYYY-MM-DD-HHMM-{first 8 chars of session ID}.md
# (v4, notes-sovike: HHMM so same-day siblings sort chronologically under a
# plain `ls` — the id8 is random, so without it the SUPERSEDED file could sort
# last. The reader also prefers this filename time over mtime on same-day
# ties, because clones and sync rebases flatten mtimes.)
TODAY=$(date +%Y-%m-%d)
# BON_TEST_NOW_HM: tests pin the minute so expected filenames aren't a race
# against the wall clock (same seam as the HOME isolation they already use).
NOW_HM="${BON_TEST_NOW_HM:-$(date +%H%M)}"
if [ -n "$SESSION_ID" ]; then
    HANDOFF_BASE="${TODAY}-${NOW_HM}-${SESSION_ID:0:8}"
else
    HANDOFF_BASE="${TODAY}-${NOW_HM}"
    echo "SESSION_ID_CUE=could not determine this session's id — the filename carries a timestamp instead of a transcript-linkable id. Do NOT invent one: leave session_id blank in the handoff frontmatter and say so in the close summary."
fi

# Never hand back a path that already holds a handoff. The Write tool refuses
# to clobber a file it has not read — but a session that COMPUTED the path has
# not read it, so that protection does not apply and the guard has to live
# here. With a real session id a collision means this session is closing twice
# in one day, which is legitimate: suffix rather than refuse, and name the
# collision so the other reading (something still deriving ids from ambient
# state) stays visible instead of being silently absorbed.
HANDOFF_FILE="${HANDOFF_BASE}.md"
if [ -e "$HANDOFF_DIR/$HANDOFF_FILE" ]; then
    echo "HANDOFF_FILE_TAKEN=$HANDOFF_FILE"
    SUFFIX=2
    while [ "$SUFFIX" -lt 100 ] && [ -e "$HANDOFF_DIR/${HANDOFF_BASE}-${SUFFIX}.md" ]; do
        SUFFIX=$((SUFFIX + 1))
    done
    HANDOFF_FILE="${HANDOFF_BASE}-${SUFFIX}.md"
fi
echo "HANDOFF_FILE=$HANDOFF_FILE"

# Window for the tally: the newest handoff's filename date prefix. Fixed-width
# and string-sortable across both the dated and the dated+HHMM conventions, and
# deliberately not mtime — clones and sync rebases flatten mtimes (bon-wakaju).
# Note this window is "since the previous close", not "since this session
# started", which is wider on purpose: per-session windows leave gaps that
# nobody counts, and the label says which window it is.
if [ -n "${BON_ROOT:-}" ] && [ -n "${BON_CMD:-}" ] && [ -x "$BON_CMD" ]; then
    MOTION_SINCE=""
    MOTION_SINCE_SRC="fallback"
    if [ -n "${HANDOFF_DIR:-}" ] && [ -d "$HANDOFF_DIR" ]; then
        # Recognisable handoff files only — lib-handoff's previous_handoff
        # carries the rule (bon-cowowu), and handoff_hhmm is the one parser
        # of the name's time, shared with that ranker. `|| true` stays
        # load-bearing under `set -euo pipefail`: the bon-cuvice death took
        # every section after this one with it until a test caught it.
        LAST_HANDOFF=$(previous_handoff "$HANDOFF_DIR" || true)
        if [ -n "$LAST_HANDOFF" ]; then
            MOTION_DATE="${LAST_HANDOFF:0:10}"
            MOTION_HHMM=$(handoff_hhmm "$LAST_HANDOFF")
            if [ -n "$MOTION_HHMM" ]; then
                MOTION_SINCE=$(_local_to_utc \
                    "$MOTION_DATE ${MOTION_HHMM:0:2}:${MOTION_HHMM:2:2}:00") || MOTION_SINCE=""
            else
                MOTION_SINCE=$(_local_to_utc "$MOTION_DATE 00:00:00") || MOTION_SINCE=""
            fi
            MOTION_SINCE_SRC="previous handoff ($LAST_HANDOFF)"
            # bon-bovuzu. The newest handoff may be this session's own, and
            # disk cannot say which kind: an EARLIER close by this session
            # (a same-day second close, a resumed session) is the right
            # anchor; the handoff THIS close already wrote is not (mit-garni,
            # 2026-09-06, under-reported closed 2 for 4 after a post-write
            # re-run). So the window stays put and the label says which case
            # to rule out. No id: say that we cannot tell.
            if [ -z "${SESSION_ID:-}" ]; then
                MOTION_SINCE_SRC="$MOTION_SINCE_SRC; session id unavailable, so cannot tell whether it is this session's own — if this close already wrote it, use the MOTION_SINCE from the run before the handoff"
            elif handoff_is_sessions "$HANDOFF_DIR/$LAST_HANDOFF" "$SESSION_ID"; then
                MOTION_SINCE_SRC="$MOTION_SINCE_SRC — this session's own: right if an earlier close wrote it; if THIS close wrote it, pass the MOTION_SINCE from the run before the handoff to --motion-only instead"
            fi
        fi
    fi
    if [ -z "$MOTION_SINCE" ]; then
        MOTION_SINCE=$(date -u -d '24 hours ago' '+%Y-%m-%dT%H:%M:%S' 2>/dev/null \
            || date -u -v-24H '+%Y-%m-%dT%H:%M:%S' 2>/dev/null || echo "")
        # Two different reasons land here and they want different messages: no
        # dated handoff at all, versus one whose timestamp would not convert
        # (a local time that does not exist on a DST-skip day, or a malformed
        # name). Saying "none found" when one WAS found points a future
        # debugger away from the cause, while the window itself stays honest.
        # A third: dated files exist but none is recognisable as a handoff
        # (bon-cowowu), so this 24h window may be narrower than they suggest.
        DATED_N=0
        if [ -n "${HANDOFF_DIR:-}" ] && [ -d "$HANDOFF_DIR" ]; then
            DATED_N=$(dated_file_count "$HANDOFF_DIR")
        fi
        if [ -n "${LAST_HANDOFF:-}" ]; then
            MOTION_SINCE_SRC="last 24h — $LAST_HANDOFF has an unconvertible timestamp (window is not this session)"
        elif [ "$DATED_N" -gt 0 ]; then
            if [ "$DATED_N" -eq 1 ]; then DATED_WORD="file"; else DATED_WORD="files"; fi
            MOTION_SINCE_SRC="last 24h ($DATED_N dated $DATED_WORD here, none recognisable as a handoff: no -HHMM in the name, no '# Handoff' header or session_id: near the top — window is not this session and may be narrower than the previous close)"
        else
            MOTION_SINCE_SRC="last 24h (no dated handoff found — window is not this session)"
        fi
    fi

    if [ -n "$MOTION_SINCE" ]; then
        echo ""
        echo "=== BOARD MOTION ==="
        echo "MOTION_SINCE=$MOTION_SINCE ($MOTION_SINCE_SRC)"
        emit_board_motion "$MOTION_SINCE" "$BON_ROOT" "$BON_CMD"
    fi

    # An id-migration bridge doc with no dated close-out (bon-kefoba). `bon
    # doctor` reports this, but doctor is opt-in and nothing on the estate runs
    # it unbidden — so the check was a detector nobody consults, which is not
    # what the card promised. Surfaced here because /close is the moment a
    # migration's last pointer usually gets corrected. One line, and silent
    # when there is nothing to say.
    BRIDGE_LINE=$( (cd "$BON_ROOT" && "$BON_CMD" doctor 2>/dev/null) \
        | grep -m1 'bridge doc with no close-out stamp' || true)
    if [ -n "$BRIDGE_LINE" ]; then
        echo ""
        echo "=== MIGRATION BRIDGE ==="
        echo "BRIDGE_UNCLOSED=${BRIDGE_LINE#*: }"
        echo "BRIDGE_CUE=this migration's bridge doc still reads as in-flight. If the migration has landed, append a dated 'Closed out YYYY-MM-DD' section saying what landed — leave the text above it as the record of what was true then."
    fi
fi

# (The HANDOFF_GITIGNORED / HANDOFF_ADD_CMD force-add probe lived here until
# bon-sedoze. It existed for one shape: a repo gitignoring `.bon/` wholesale,
# which also swallowed the handoff underneath it. Handoffs no longer live
# under `.bon/`, so the shape is gone. `bon doctor`'s sync-hazard advisory
# still covers the artefacts that DO remain there — understanding.md, the
# bottle, and a JSONL board.)

if is_container "$CWD"; then
    echo "IS_CONTAINER=true"
    echo "CWD=$CWD"

    # Find repos with today's commits
    echo "RECENT_WORK:"
    for dir in "$HOME/Repos"/* "$HOME/.claude"; do
        if [ -e "$dir/.git" ]; then
            if git -C "$dir" log --since="midnight" --oneline 2>/dev/null | head -1 | grep -q .; then
                echo "  $dir"
            fi
        fi
    done
else
    echo "IS_CONTAINER=false"
    echo "CWD=$CWD"
    echo "HANDOFF_TARGET=$CWD"
fi

# === ROOMS INDEX (bon-walile) ===
# Eager regen: if the worked repo has ADOPTED a rooms.md (a drift-proof
# existence index of its CLAUDE.md rooms), refresh it so it rides this close's
# commit — same-session freshness. Adoption is opt-in by the file's presence:
# repos without a rooms.md are left untouched (no churn — the trap a
# SessionStart hook would fall into). This eager regen is the ONLY refresh:
# the nightly timer that once ran on hezza went with that host (torn down
# 2 Aug 2026) and nothing on tube replaced it. Fully guarded so a
# generator hiccup can never abort /close (the script runs under `set -e`).
echo ""
echo "=== ROOMS ==="
ROOMS_REPO=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$ROOMS_REPO" ] && [ -f "$ROOMS_REPO/rooms.md" ]; then
    GEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/gen-rooms.py"
    if [ -f "$GEN" ] && command -v python3 &>/dev/null; then
        if python3 "$GEN" "$ROOMS_REPO" >/dev/null 2>&1; then
            echo "ROOMS_REGENERATED=$ROOMS_REPO/rooms.md"
        else
            echo "ROOMS_REGENERATED=false (generator error — non-fatal)"
        fi
    else
        echo "ROOMS_REGENERATED=false (generator unavailable)"
    fi
else
    echo "ROOMS_ADOPTED=false"
fi

# === DATE ===
echo ""
echo "=== META ==="
echo "TODAY=$(date +%Y-%m-%d)"

# === PERSONAL HALF (bon-hedatu) ===
# Emitted only when the operator's accent file exists — an absent accent is
# a complete rite, not a gap (docs/ACCENT.md, law 1). The close skill reads
# its ## close section at the tap slot.
if [ -f "$HOME/.claude/mit-accent.md" ]; then
    echo "ACCENT=$HOME/.claude/mit-accent.md"
fi
