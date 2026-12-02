#!/bin/bash
# Bon tactical step reminder — UserPromptSubmit hook
# Injects current tactical step into every prompt so Claude stays on track.
# Silent when: no .bon/, no active tactical, python3 not available.

command -v python3 &>/dev/null || exit 0

# Read hook stdin once (consumed on first read) and cd to session CWD
HOOK_INPUT=$(cat)
CWD=$(python3 -c "import json,sys; print(json.loads(sys.stdin.read()).get('cwd',''))" <<< "$HOOK_INPUT" 2>/dev/null || true)
[ -n "$CWD" ] && cd "$CWD" 2>/dev/null || true

# Detect backend
BON_BACKEND="none"
if [ -f .bon/backend ] && [ "$(tr -d '[:space:]' < .bon/backend 2>/dev/null | tr '[:upper:]' '[:lower:]')" = "dolt" ]; then
    exit 0  # a clone that hasn't pulled since Dolt retired (2026-10-24): bon itself says pull
elif [ -f .bon/items.jsonl ]; then
    BON_BACKEND="jsonl"
elif [ -f .arc/items.jsonl ]; then
    BON_BACKEND="jsonl"
fi
[ "$BON_BACKEND" = "none" ] && exit 0

# Parse the JSONL directly (faster, no CLI dependency)
    ITEMS_FILE=".bon/items.jsonl"
    [ -f .arc/items.jsonl ] && [ ! -f .bon/items.jsonl ] && ITEMS_FILE=".arc/items.jsonl"

    tactical=$(python3 - "$ITEMS_FILE" << 'PYEOF'
import json, sys

# The file comes from the shell, which already chose .arc for a legacy board;
# the Python used to hardcode .bon and so stayed silent there (bon-veneta).
items_file = sys.argv[1]
lines = []
unreadable = 0
try:
    with open(items_file) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                unreadable += 1
                continue
            # A released tactical keeps its progress but nobody holds the
            # claim — injecting it would nag about work deliberately parked
            # (bon-kewimu). Mirrors _tactical_is_active() in storage.py.
            if (item.get("tactical") and item.get("status") == "open"
                    and not item["tactical"].get("released")):
                t = item["tactical"]
                lines.append(f'Working: {item["title"]} ({item["id"]})')
                for idx, step in enumerate(t.get("steps", [])):
                    current = t.get("current", 0)
                    if idx < current:
                        mark = "\u2713"
                    elif idx == current:
                        mark = "\u2192"
                    else:
                        mark = " "
                    suffix = " [current]" if idx == current else ""
                    lines.append(f"{mark} {idx + 1}. {step}{suffix}")
                cur = t.get("current", 0)
                if cur < len(t.get("steps", [])):
                    # Mirrors format_tactical's CAS recipe (bon-tedabo)
                    lines.append(f"When complete: bon step --expect {cur + 1}")
                break
except OSError:
    pass  # designed: the board vanished between the shell's -f test and here
except Exception as e:
    # Undesigned: say so in the reminder rather than dropping it (bon-veneta).
    lines.append(f"(bon's tactical hook could not read {items_file}: "
                 f"{type(e).__name__}: {e}; the active step, if any, is not shown)")

if unreadable:
    lines.append(f"({unreadable} line(s) of {items_file} would not parse as JSON, "
                 f"so an active step may be missing; `bon list` will say more)")
if lines:
    print("\n".join(lines))
PYEOF
    )

[ -z "$tactical" ] && exit 0

escaped=$(echo "$tactical" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n' ' ')

cat <<EOF
{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "🎯 Active bon tactical:\n${escaped}\n\nWork on the CURRENT step. When it's complete, run the shown 'bon step --expect N' — the guard refuses the write if another session moved the board."}}
EOF
