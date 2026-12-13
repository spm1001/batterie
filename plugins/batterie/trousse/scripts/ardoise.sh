#!/usr/bin/env bash
# ardoise.sh — Run Claude on a blank slate
#
# Creates an isolated HOME with auth + onboarding state but no config,
# skills, hooks, or plugins. Two modes:
#
#   Interactive (default):  Opens Claude TUI as a fresh user would see it.
#   Print (-p):             Runs claude -p for automated/scripted use.
#
# Usage:
#   ardoise.sh                                    # Interactive, CWD=/tmp
#   ardoise.sh /tmp/world                         # Interactive, specific dir (outside HOME)
#   ardoise.sh -p "prompt"                        # Print mode, one-shot (CWD=/tmp)
#   ardoise.sh -p --cwd /tmp/world "prompt"       # Print mode in a chosen dir
#   ardoise.sh -p --max-turns 5 -- "prompt"       # Print mode with flags
#   echo "prompt" | ardoise.sh -p --stdin         # Print mode, stdin
#   ardoise.sh --home /tmp/sbx /tmp/world         # Persistent HOME (multi-step)
#   ardoise.sh --keep -p "prompt"                 # Temp HOME, printed, not deleted
#   ardoise.sh --tools Bash,Read --strict-mcp-config  # Interactive, claude flags pass through
#
# --home DIR : reuse (and keep) a named sandbox HOME across invocations — the
#              recipe for multi-step tests (marketplace add -> install -> verify).
#              Seeded once; reused as-is thereafter (accumulated state survives).
# --keep     : temp HOME as usual, but skip the cleanup trap and print its path.
# --save-transcript DIR : on exit (failure included), copy the sandbox's session
#              transcripts (.claude/projects/) into DIR before any cleanup.
# --cwd DIR  : run the subject with CWD=DIR (both modes; sets START_DIR, so the
#              seeder pre-trusts it). Equivalent to the bare-dir positional, which
#              print mode now honours too. Default stays /tmp. A DIR under your
#              real HOME is refused (the ancestor walk would load ~/.claude);
#              --allow-home-cwd overrides.
#
# Punching named holes in the isolation wall (the Vertex passthrough pattern,
# generalised — for eval harnesses that must hand the inner Claude a fixture):
# --env KEY=VAL      : pass one env var through env -i (repeatable).
# --path-prepend DIR : prepend DIR to the inner PATH (repeatable) — e.g. a
#                      directory holding a fixture shim binary. The inner PATH
#                      is otherwise rebuilt minimal; caller's PATH never leaks.
#
# Vertex: if CLAUDE_CODE_USE_VERTEX=1 in the caller's env, the Vertex config
# (project, region, model ids) and gcloud ADC are passed through the isolation
# wall, so ardoise works on (and bills to) a Vertex setup instead of silently
# falling back to Anthropic-API credentials. Auto-detected; no flag needed.
#
# Cross-platform (Linux + macOS).

set -euo pipefail

# ── Parse args ────────────────────────────────────────────────────────

PRINT_MODE=false
CLAUDE_ARGS=()
PROMPT=""
USE_STDIN=false
START_DIR=""
SANDBOX_HOME_ARG=""
KEEP=false
ALLOW_HOME_CWD=false
SAVE_TRANSCRIPT_DIR=""
EXTRA_ENV=()
PATH_PREPENDS=()

# Which claude flags take a value. Read from claude's own --help, so a flag
# Claude Code adds later passes through with its value without editing this
# file: `<x>` marks a required value, `[x]` an optional one. Before this, an
# unlisted value flag was passed bare and its value became the prompt, silently
# (trousse-hohinu: --max-budget-usd 5; --effort high on 2026-12-12). The
# built-in list is the floor when --help can't be read.
REQ_VALUE_FLAGS=" --max-turns --output-format --system-prompt --tools --model --allowed-tools --allowedTools --append-system-prompt --permission-mode --effort --max-budget-usd --settings --fallback-model --mcp-config --add-dir --setting-sources --json-schema --input-format --session-id "
OPT_VALUE_FLAGS=" --resume -r --debug -d "
BOOL_FLAGS=" "
HELP_READ=false
if _help=$(claude --help 2>/dev/null) && [[ -n "$_help" ]]; then
    HELP_READ=true
    while read -r _line; do
        read -r kind names <<< "${_line//,/ }"
        case "$kind" in
            "<") REQ_VALUE_FLAGS+="$names " ;;
            "[") OPT_VALUE_FLAGS+="$names " ;;
            *)   BOOL_FLAGS+="$kind $names " ;;
        esac
    done < <(printf '%s\n' "$_help" | sed -nE \
        -e 's/^  ((-[a-zA-Z]), )?(--[A-Za-z0-9-]+(, --[A-Za-z0-9-]+)*) ([<[]).*/\5 \2 \3/p' \
        -e 't' \
        -e 's/^  ((-[a-zA-Z]), )?(--[A-Za-z0-9-]+(, --[A-Za-z0-9-]+)*)( {2,}.*)?$/\2 \3/p')
else
    echo "ardoise: warning: could not read 'claude --help'; using the built-in list of value flags" >&2
fi

while [[ $# -gt 0 ]]; do
    case "$1" in
        -p|--print)
            PRINT_MODE=true
            shift
            ;;
        --home)
            if [[ $# -lt 2 ]]; then
                echo "Error: --home requires a directory path" >&2
                exit 1
            fi
            SANDBOX_HOME_ARG="$2"
            shift 2
            ;;
        --keep)
            KEEP=true
            shift
            ;;
        --allow-home-cwd)
            ALLOW_HOME_CWD=true
            shift
            ;;
        --save-transcript)
            if [[ $# -lt 2 ]]; then
                echo "Error: --save-transcript requires a directory path" >&2
                exit 1
            fi
            mkdir -p "$2"
            SAVE_TRANSCRIPT_DIR="$(cd "$2" && pwd)"
            shift 2
            ;;
        --cwd)
            if [[ $# -lt 2 || ! -d "$2" ]]; then
                echo "Error: --cwd requires an existing directory" >&2
                exit 1
            fi
            START_DIR="$(cd "$2" && pwd)"
            shift 2
            ;;
        --env)
            if [[ $# -lt 2 || "$2" != *=* ]]; then
                echo "Error: --env requires KEY=VAL" >&2
                exit 1
            fi
            EXTRA_ENV+=("$2")
            shift 2
            ;;
        --path-prepend)
            if [[ $# -lt 2 ]]; then
                echo "Error: --path-prepend requires a directory path" >&2
                exit 1
            fi
            if [[ ! -d "$2" ]]; then
                echo "Error: --path-prepend directory does not exist: $2" >&2
                exit 1
            fi
            PATH_PREPENDS+=("$(cd "$2" && pwd)")
            shift 2
            ;;
        --)
            shift
            PROMPT="${1:-}"
            [[ -n "$PROMPT" ]] && shift
            break
            ;;
        --stdin)
            USE_STDIN=true
            shift
            ;;
        -*)
            if [[ "$1" == --*=* ]]; then
                CLAUDE_ARGS+=("$1"); shift
            elif [[ "$REQ_VALUE_FLAGS" == *" $1 "* ]]; then
                if [[ $# -lt 2 ]]; then
                    echo "Error: $1 requires a value" >&2
                    exit 1
                fi
                CLAUDE_ARGS+=("$1" "$2"); shift 2
            elif [[ "$OPT_VALUE_FLAGS" == *" $1 "* && $# -ge 2 && "$2" != -* && "$2" != *" "* ]]; then
                # Optional value (--resume ID, --debug FILTER): take the next
                # token only if it looks like a value, not a prompt (no spaces).
                CLAUDE_ARGS+=("$1" "$2"); shift 2
            else
                if [[ "$HELP_READ" == true && "$OPT_VALUE_FLAGS$BOOL_FLAGS" != *" $1 "* ]]; then
                    echo "ardoise: warning: '$1' is not in 'claude --help'; passing it through with no value" >&2
                fi
                CLAUDE_ARGS+=("$1"); shift
            fi
            ;;
        *)
            if [[ "$PRINT_MODE" == true && -z "$PROMPT" ]]; then
                PROMPT="$1"
            elif [[ "$PRINT_MODE" == false && -z "$START_DIR" ]]; then
                START_DIR="$1"
            else
                PROMPT="$1"
            fi
            shift
            ;;
    esac
done

START_DIR="${START_DIR:-/tmp}"
# Absolute from here on: the seeder writes it into claude.json as a trust key,
# and a relative key trusts nothing (cold review, 2026-12-13).
if [[ ! -d "$START_DIR" ]]; then
    echo "Error: working directory does not exist: $START_DIR" >&2
    exit 1
fi
START_DIR="$(cd "$START_DIR" && pwd)"

# Refuse a working directory under the caller's real HOME. Claude Code walks UP
# from the cwd for project config (<ancestor>/.claude/settings.json, skills/,
# rules/, CLAUDE.md), and the real ~/.claude is an ancestor of every directory
# under HOME; replacing HOME cannot move the cwd's ancestors. Measured
# 2026-12-13 (CC 2.1.346): --cwd ~/scratch/x listed the user's own skills in
# the init event (54 slash commands against 47 from /tmp); 2026-09-22 the same
# walk fired a SessionStart hook (trousse-jomivu). The run looks blank and
# isn't, so refuse rather than warn. --allow-home-cwd is the deliberate escape.
if [[ "$ALLOW_HOME_CWD" == false ]]; then
    _real_home=$(cd "$HOME" 2>/dev/null && pwd -P) || _real_home="$HOME"
    _real_start=$(cd "$START_DIR" 2>/dev/null && pwd -P) || _real_start="$START_DIR"
    if [[ "$_real_start/" == "$_real_home/"* ]]; then
        echo "ardoise: refusing to run in $START_DIR: it is under your real HOME ($_real_home)," >&2
        echo "  so Claude Code's walk up from the cwd would load your own ~/.claude (skills, rules, hooks)" >&2
        echo "  and any repo CLAUDE.md on the way. Copy what the subject needs to see outside HOME, e.g." >&2
        _hint_root=/tmp; [[ "/tmp/" == "$_real_home/"* ]] && _hint_root=/var/tmp
        echo "    cp -r \"$START_DIR\" $_hint_root/ardoise-world && ardoise.sh ... --cwd $_hint_root/ardoise-world" >&2
        echo "  or pass --allow-home-cwd if you want that context loaded." >&2
        exit 2
    fi
fi

# Warn: in print mode nobody answers a permission prompt, so tools that --tools
# makes visible but nothing permits are refused, and the run still exits 0. On
# 2026-12-12 54 search-eval runs had every WebSearch refused this way and
# answered from memory. Only print mode: interactively the user can answer.
if [[ "$PRINT_MODE" == true ]]; then
    _tools_listed=false; _tools_permitted=false
    for ((i = 0; i < ${#CLAUDE_ARGS[@]}; i++)); do
        case "${CLAUDE_ARGS[$i]}" in
            --tools) [[ -n "${CLAUDE_ARGS[$((i+1))]:-}" ]] && _tools_listed=true ;;
            --tools=?*) _tools_listed=true ;;
            --allowedTools|--allowed-tools|--allowedTools=*|--allowed-tools=*|--permission-mode|--permission-mode=*|--dangerously-skip-permissions)
                _tools_permitted=true ;;
        esac
    done
    if [[ "$_tools_listed" == true && "$_tools_permitted" == false ]]; then
        echo "ardoise: warning: --tools without --allowedTools (or --permission-mode): in print mode nobody answers the permission prompt, so those tools will be refused" >&2
    fi
fi

# Validate: print mode needs a prompt or stdin
if [[ "$PRINT_MODE" == true && "$USE_STDIN" == false && -z "$PROMPT" ]]; then
    echo "Usage: ardoise.sh -p [claude-flags] [--] \"prompt\"" >&2
    echo "       echo \"prompt\" | ardoise.sh -p --stdin [claude-flags]" >&2
    exit 1
fi

# ── Find claude binary ───────────────────────────────────────────────

CLAUDE_BIN=$(command -v claude 2>/dev/null) || {
    echo "Error: claude not found in PATH" >&2
    exit 1
}

CLAUDE_REAL=$(readlink -f "$CLAUDE_BIN")

# ── Detect Vertex (before the env -i wall scrubs it) ─────────────────

ON_VERTEX=false
VERTEX_VARS=()
if [[ -n "${CLAUDE_CODE_USE_VERTEX:-}" ]]; then
    ON_VERTEX=true
    for v in CLAUDE_CODE_USE_VERTEX ANTHROPIC_VERTEX_PROJECT_ID CLOUD_ML_REGION \
             ANTHROPIC_MODEL ANTHROPIC_DEFAULT_OPUS_MODEL \
             ANTHROPIC_DEFAULT_SONNET_MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL; do
        [[ -n "${!v:-}" ]] && VERTEX_VARS+=("$v=${!v}")
    done
    # Per-model region pins (VERTEX_REGION_<MODEL>) must survive the wall
    # too: without them the sandboxed claude falls back to the default
    # region for that base model, which can be a different QUOTA POOL than
    # the caller's session is using. Measured 2026-08-28 (mit-garni eval
    # gate): the caller ran Fable on `global` all afternoon while the
    # ardoise judge 429'd twice on the starved `eu` multi-region — an
    # instrument failure indistinguishable from quota exhaustion until the
    # region mismatch was spotted in the caller's env.
    while IFS='=' read -r rk rv; do
        VERTEX_VARS+=("$rk=$rv")
    done < <(env | grep '^VERTEX_REGION_')
    # Vertex auth is gcloud ADC. env -i + a fresh HOME hides the default
    # ~/.config/gcloud path, so pin GOOGLE_APPLICATION_CREDENTIALS to the real ADC.
    ADC="${GOOGLE_APPLICATION_CREDENTIALS:-$HOME/.config/gcloud/application_default_credentials.json}"
    [[ -f "$ADC" ]] && VERTEX_VARS+=("GOOGLE_APPLICATION_CREDENTIALS=$ADC")
fi

# ── Find credentials ─────────────────────────────────────────────────

REAL_CLAUDE_DIR="$HOME/.claude"
REAL_CREDS="$REAL_CLAUDE_DIR/.credentials.json"
# Anthropic-API creds are required UNLESS we're on Vertex (which auths via ADC).
if [[ "$ON_VERTEX" == false && ! -f "$REAL_CREDS" ]]; then
    echo "Error: No credentials at $REAL_CREDS" >&2
    echo "Run: claude login   (or set CLAUDE_CODE_USE_VERTEX=1 for a Vertex setup)" >&2
    exit 1
fi

# Real CC config: $HOME/.claude.json (home dir). Fall back to the legacy
# ~/.claude/claude.json seen on some setups.
REAL_CLAUDE_JSON=""
for candidate in "$HOME/.claude.json" "$REAL_CLAUDE_DIR/claude.json"; do
    [[ -f "$candidate" ]] && { REAL_CLAUDE_JSON="$candidate"; break; }
done

# ── Build isolated HOME ──────────────────────────────────────────────

DELETE_SANDBOX=false
if [[ -n "$SANDBOX_HOME_ARG" ]]; then
    # Persistent, named HOME — reused across invocations, never auto-deleted.
    SANDBOX_HOME="$SANDBOX_HOME_ARG"
    mkdir -p "$SANDBOX_HOME"
else
    SANDBOX_HOME=$(mktemp -d)
    if [[ "$KEEP" == true ]]; then
        echo "ardoise: sandbox HOME kept at $SANDBOX_HOME" >&2
    else
        DELETE_SANDBOX=true
    fi
fi

# On exit: copy the session transcripts out if asked, then delete a temp HOME.
# --save-transcript exists because stdout stream-json truncated mid-run on 4 of
# 40 spawns in the 2026-09-22 mise pilot while the runs completed, and the
# sandbox transcript was the only other record (trousse-rojiji). The trap runs
# on failure too, which is when the transcript matters most.
on_exit() {
    if [[ -n "$SAVE_TRANSCRIPT_DIR" && -d "$SANDBOX_HOME/.claude/projects" ]]; then
        cp -R "$SANDBOX_HOME/.claude/projects/." "$SAVE_TRANSCRIPT_DIR/" \
            && echo "ardoise: transcripts saved to $SAVE_TRANSCRIPT_DIR" >&2
    fi
    if [[ "$DELETE_SANDBOX" == true ]]; then
        rm -rf "$SANDBOX_HOME"
    fi
}
trap on_exit EXIT

# Seed only a fresh sandbox. A reused --home that's already been seeded keeps
# its accumulated state (installed plugins, added marketplaces) — that's the point.
if [[ -e "$SANDBOX_HOME/.claude.json" || -f "$SANDBOX_HOME/.claude/.credentials.json" ]]; then
    :  # already seeded — reuse as-is
else
    mkdir -p "$SANDBOX_HOME/.claude"

    # Auth (Anthropic API): copy the creds file if present. On Vertex-only setups
    # there's none, and ADC (passed through below) does the auth instead.
    [[ -f "$REAL_CREDS" ]] && cp "$REAL_CREDS" "$SANDBOX_HOME/.claude/.credentials.json"

    # claude.json — copy real one (onboarding state + feature flags), strip project data
    if [[ -n "$REAL_CLAUDE_JSON" ]]; then
        cp "$REAL_CLAUDE_JSON" "$SANDBOX_HOME/.claude/claude.json"
        python3 - "$SANDBOX_HOME/.claude/claude.json" "$START_DIR" << 'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    cfg = json.load(f)
# mcpServers here is the USER-scope server list (claude mcp add --scope user): it leaked
# every such server, with its tools, into the blank slate until 2026-09-27.
for key in ["projects", "githubRepoPaths", "skillUsage", "clientDataCache",
            "groveConfigCache", "mcpServers"]:
    cfg.pop(key, None)
cfg["officialMarketplaceAutoInstallAttempted"] = True
cfg["officialMarketplaceAutoInstalled"] = False
start_dir = sys.argv[2] if len(sys.argv) > 2 else "/tmp"
cfg["projects"] = {
    start_dir: {
        "allowedTools": [],
        "mcpContextUris": [],
        "mcpServers": {},
        "enabledMcpjsonServers": [],
        "disabledMcpjsonServers": [],
        "hasTrustDialogAccepted": True,
        "hasCompletedProjectOnboarding": True,
        "projectOnboardingSeenCount": 0,
        "hasClaudeMdExternalIncludesApproved": False,
        "hasClaudeMdExternalIncludesWarningShown": False,
    }
}
with open(sys.argv[1], "w") as f:
    json.dump(cfg, f, indent=2)
PYEOF

        # Claude reads config from $HOME/.claude.json (symlink), not .claude/claude.json
        ln -s "$SANDBOX_HOME/.claude/claude.json" "$SANDBOX_HOME/.claude.json"
    fi
fi

# Trust this run's START_DIR even in a reused --home: the seeder above runs
# once, so a later run in a different directory found no trust entry and an
# interactive session hit the trust dialog (print mode skips it; measured
# 2026-12-13, trousse-jomidi). Adds an entry only when it is missing.
if [[ -f "$SANDBOX_HOME/.claude/claude.json" ]]; then
    python3 - "$SANDBOX_HOME/.claude/claude.json" "$START_DIR" << 'PYEOF'
import json, sys
path, start_dir = sys.argv[1], sys.argv[2]
with open(path) as f:
    cfg = json.load(f)
projects = cfg.setdefault("projects", {})
if start_dir not in projects:
    projects[start_dir] = {
        "allowedTools": [], "mcpContextUris": [], "mcpServers": {},
        "enabledMcpjsonServers": [], "disabledMcpjsonServers": [],
        "hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True,
        "projectOnboardingSeenCount": 0,
        "hasClaudeMdExternalIncludesApproved": False,
        "hasClaudeMdExternalIncludesWarningShown": False,
    }
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2)
PYEOF
fi

# Stop claude.ai's plugin and skill sync filling the sandbox. CC syncs the
# plugins and skills enabled on claude.ai into any HOME signed in with the
# account, about every 10 minutes, so a sandbox was blank only until the first
# sync landed: seen 2026-09-26, ~3 min in, +6.4k tokens of listings per request
# (trousse-badevi). Only `false` is honoured. MERGED into any settings.json
# already there, because `claude plugin install` writes enabledPlugins into it
# and plugin testing is what --home sandboxes are for; a key already set is
# left alone, so a deliberate `true` survives.
mkdir -p "$SANDBOX_HOME/.claude"
python3 - "$SANDBOX_HOME/.claude/settings.json" << 'PYEOF'
import json, os, sys
path = sys.argv[1]
cfg = {}
if os.path.exists(path):
    with open(path) as f:
        cfg = json.load(f)
changed = False
for key in ("syncClaudeAiPlugins", "syncClaudeAiSkills"):
    if key not in cfg:
        cfg[key] = False
        changed = True
if changed:
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2)
PYEOF

# ── Construct minimal PATH ───────────────────────────────────────────

CLAUDE_DIR=$(dirname "$CLAUDE_REAL")
CLEAN_PATH="${CLAUDE_DIR}:/usr/local/bin:/usr/bin:/bin"

SYMLINK_DIR=$(dirname "$CLAUDE_BIN")
if [[ "$SYMLINK_DIR" != "$CLAUDE_DIR" ]]; then
    CLEAN_PATH="${SYMLINK_DIR}:${CLEAN_PATH}"
fi

# Caller-requested prepends go first, in the order given (last flag wins the
# front slot by iterating in reverse).
if [[ ${#PATH_PREPENDS[@]} -gt 0 ]]; then
    for ((i=${#PATH_PREPENDS[@]}-1; i>=0; i--)); do
        CLEAN_PATH="${PATH_PREPENDS[$i]}:${CLEAN_PATH}"
    done
fi

# ── Env vars ──────────────────────────────────────────────────────────

ENV_VARS=(
    HOME="$SANDBOX_HOME"
    PATH="$CLEAN_PATH"
    CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY=1
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
    CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
    ENABLE_CLAUDEAI_MCP_SERVERS=false
)
# Pass Vertex config + ADC through the isolation wall (auth only, like the creds copy).
[[ ${#VERTEX_VARS[@]} -gt 0 ]] && ENV_VARS+=("${VERTEX_VARS[@]}")
# Model selection passes the wall on EVERY lane (trousse-finane, 2026-08-29):
# a model id is engine choice, not estate context — the wall isolates
# knowledge, not horsepower. Before this, a non-Vertex caller running Fable
# silently spawned a sandbox on the fresh-config default (measured:
# opus[1m]) — a verifier downshift nobody chose, caught only when the human
# asked which model the cold reader had been.
[[ "$ON_VERTEX" == false && -n "${ANTHROPIC_MODEL:-}" ]] && ENV_VARS+=("ANTHROPIC_MODEL=$ANTHROPIC_MODEL")
# Caller-requested --env passthroughs (explicit, named holes only; a --env
# ANTHROPIC_MODEL=... lands later in env -i's list, so it overrides the inherit).
[[ ${#EXTRA_ENV[@]} -gt 0 ]] && ENV_VARS+=("${EXTRA_ENV[@]}")
# Announce the effective model either way, so an unpinned run is visible
# rather than a silent downshift.
_eff_model=""
for _kv in "${ENV_VARS[@]}"; do [[ "$_kv" == ANTHROPIC_MODEL=* ]] && _eff_model="${_kv#ANTHROPIC_MODEL=}"; done
# A --model flag beats ANTHROPIC_MODEL inside claude, so it must win here too.
# Before this, `-p --model claude-fable-5-1[1m]` announced the inherited
# Opus 5.5 while the run itself used Fable (measured 2026-09-22 from
# modelUsage), so the one line meant to expose the engine named the wrong one.
_model_src="env"
for ((i=0; i<${#CLAUDE_ARGS[@]}; i++)); do
    if [[ "${CLAUDE_ARGS[$i]}" == "--model" ]]; then
        _eff_model="${CLAUDE_ARGS[$((i+1))]}"; _model_src="--model"
    fi
done
if [[ -n "$_eff_model" ]]; then
    echo "ardoise: model=$_eff_model (from $_model_src)" >&2
else
    echo "ardoise: model=<sandbox config default> (no pin)" >&2
fi

# ── Run ───────────────────────────────────────────────────────────────

if [[ "$PRINT_MODE" == true ]]; then
    # Print mode: claude -p, TERM=dumb, CWD=$START_DIR (default /tmp)
    CMD_PARTS=(claude -p)
    if [[ ${#CLAUDE_ARGS[@]} -gt 0 ]]; then
        CMD_PARTS+=("${CLAUDE_ARGS[@]}")
    fi

    if [[ "$USE_STDIN" == true ]]; then
        env -i "${ENV_VARS[@]}" TERM="${TERM:-dumb}" \
            bash -c 'cd "$1" && shift && exec "$@"' _ "$START_DIR" "${CMD_PARTS[@]}"
    else
        # "--" ends claude's option parsing: variadic flags (--allowed-tools,
        # --tools) would otherwise swallow the positional prompt.
        env -i "${ENV_VARS[@]}" TERM="${TERM:-dumb}" \
            bash -c 'cd "$1" && shift && exec "$@"' _ "$START_DIR" "${CMD_PARTS[@]}" -- "$PROMPT"
    fi
else
    # Interactive mode: claude TUI, real TERM, chosen CWD. Claude flags pass through
    # too (--model, --tools, --system-prompt, --strict-mcp-config ...), so a stripped
    # sandbox can be talked to, not only scripted. The ${...+...} form keeps bash 3.2
    # (stock macOS) quiet under set -u when no flags were given.
    # No exec here: the EXIT trap must outlive claude to save transcripts and
    # delete a temp HOME. Until 2026-12-13 this line exec'd, so the trap never
    # ran and every interactive temp sandbox was left behind in /tmp.
    env -i "${ENV_VARS[@]}" TERM="${TERM:-xterm-256color}" \
        bash -c 'cd "$1" && shift && exec claude "$@"' _ "$START_DIR" ${CLAUDE_ARGS[@]+"${CLAUDE_ARGS[@]}"}
fi
