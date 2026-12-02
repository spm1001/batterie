#!/bin/bash
#
# Session Start Hook
# Outputs session context to stdout (Claude sees this automatically).
# Instruction shard symlink is handled by ensure-bon.sh (runs first).
#
# Finds scripts relative to this hook's location (works in plugin cache).
# No set -euo pipefail — individual failures must not kill the whole hook.

HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(dirname "$HOOK_DIR")"

# Read hook stdin (JSON with session metadata)
INPUT=$(cat)
SOURCE=$(echo "$INPUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('source',''))" 2>/dev/null || echo "")

# On resume, skip the full briefing — it's already in context.
# (A resume-time rm of the session's auto-handoff used to live here. Auto-handoffs
# were retired 2026-04-05 (2d451fe), so the only files the rm could still match
# were deliberate /close handoffs — and harness bridge-syncs fire SessionStart
# with source=resume on *closed* sessions, silently deleting committed handoffs.
# Never delete handoffs on resume.)

if [ "$SOURCE" != "resume" ]; then
    PLUGIN_SCRIPTS="$PLUGIN_ROOT/scripts"

    if [ -x "$PLUGIN_SCRIPTS/open-context.sh" ]; then
        # Its stderr was thrown away until Dec 2026 (bon-veneta), so a briefing
        # that died part-way looked like a short board. Keep stderr; on success
        # drop it as before, on failure say so in the briefing and log it. The
        # hook still exits 0: a broken briefing never blocks a session.
        OC_ERR=$(mktemp "${TMPDIR:-/tmp}/bon-open-context.XXXXXX" 2>/dev/null) || OC_ERR=""
        "$PLUGIN_SCRIPTS/open-context.sh" 2>"${OC_ERR:-/dev/null}"
        OC_RC=$?
        if [ "$OC_RC" -ne 0 ]; then
            OC_WHY=""
            if [ -n "$OC_ERR" ]; then
                OC_WHY=$(grep 'open-context.sh stopped at line' "$OC_ERR" | tail -1)
                [ -z "$OC_WHY" ] && OC_WHY=$(grep -v '^[[:space:]]*$' "$OC_ERR" | tail -1)
            fi
            OC_LOG="${XDG_STATE_HOME:-$HOME/.local/state}/bon/hook-errors.log"
            { mkdir -p "${OC_LOG%/*}" && printf '%s session-start.sh open-context.sh exit %s: %s\n' \
                "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$OC_RC" "${OC_WHY:-no message}" >> "$OC_LOG"; } 2>/dev/null
            echo ""
            echo "⚠️ bon: the session briefing stopped early (exit $OC_RC): ${OC_WHY:-it printed no reason}."
            echo "   Anything above is partial; run /open to orient by hand. Logged to $OC_LOG."
        fi
        [ -n "$OC_ERR" ] && rm -f "$OC_ERR"
    fi
fi

# Check for incomplete /close from previous session
CHECKPOINT_FILE="$HOME/.claude/.close-checkpoint"
if [ -f "$CHECKPOINT_FILE" ]; then
    echo ""
    echo "=== INCOMPLETE CLOSE ==="
    echo "WARNING: Last session's /close was interrupted."
    echo ""
    cat "$CHECKPOINT_FILE"
    echo ""
    echo "Run '/close --resume' to complete, or delete checkpoint to ignore."
fi

exit 0
