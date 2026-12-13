# Probe mode — one Claude on a blank slate

Run Claude on a blank slate and see what it does. The spawned Claude sees only its training weights and the skills compiled into Claude Code — no CLAUDE.md, no custom skills, no hooks, no plugins, no project context. Like a restaurant's ardoise wiped clean; the engine is still called `ardoise.sh`.

A good probe answers one question about a naive reader: does a Claude with none of your context understand this SKILL.md, install this plugin, produce these names unprompted, or critique this draft without your conventions colouring it?

Two ways to run it:
- **Interactive** (default) — opens Claude's TUI as a fresh user would see it. For manual testing: plugin installs, onboarding flows, "what does a new user experience?"
- **Print** (`-p`) — runs `claude -p` for automated or scripted use. For surveys, single eval runs, cold critique.

## When to Use

- **Plugin testing** — does `claude plugin install` work for someone with a default `~/.claude`?
- **Design research** — what verbs, patterns or names would a Claude naturally produce?
- **Skill evaluation** — does a naive Claude understand a SKILL.md on first read?
- **Eval baselines** — the "without skill" arm of a with-and-without comparison
- **Isolation testing** — does a prompt work without your ecosystem's context?
- **Cold critique** — feedback uncoloured by your conventions

## Boundaries

- **Security sandboxing** — this is context isolation, not filesystem or process isolation. The spawned Claude can still read host files if it knows the paths (one eval run demonstrably did, 2026-08-05). For that, use containers: `apple-containers.md` beside this file.
- **Testing that your skills work** — you want context loaded for that, not stripped.
- **Measuring whether a skill helps** — many tasks, both arms, blind judges. A probe is one run with no judge; measuring is a separate job (SKILL.md's Modes section says where it lives).

## How It Works

Three mechanisms, all POSIX:

| Mechanism | What it blocks |
|-----------|---------------|
| `env -i` | All inherited env vars including `CLAUDECODE=1` (nesting detection) — except Vertex auth (project/region/ADC) when `CLAUDE_CODE_USE_VERTEX=1` |
| `HOME=<tmpdir>` with stripped `claude.json` + credentials only | CLAUDE.md, settings.json, hooks, skills, plugins, MCP config |
| `cd /tmp` (or a chosen dir) | Project CLAUDE.md, git repo context, local `.claude/` directories |

Additional env vars suppress noise:

| Var | Effect |
|-----|--------|
| `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY=1` | No survey popups |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` | No telemetry |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` | No auto memory files |
| `ENABLE_CLAUDEAI_MCP_SERVERS=false` | No built-in Gmail/Calendar MCP |

The `claude.json` is copied from the real one (preserving onboarding state and feature flags) but stripped of project data, skill usage and marketplace auto-install.

**Keep the working directory outside your real `$HOME`.** Claude Code walks *up* from the cwd looking for project config (`<ancestor>/.claude/settings.json`, `skills/`, `rules/`, `CLAUDE.md`), and your real `~/.claude` is an ancestor of every directory under home. A replaced `HOME` cannot move the cwd's ancestors, so a probe run in `~/scratch/x` or `~/repos/y` sees your hooks, skills and rules again (measured 2026-09-22, 2026-11-30 and 2026-12-13: user skills in the init event, a SessionStart hook firing, the repo's CLAUDE.md quoted back). So ardoise **refuses** a cwd under your real `$HOME` (exit 2, with the copy command in the message); `--allow-home-cwd` is the deliberate override when you want that context loaded. `/tmp` is safe; copy a world you need the subject to see to `/tmp/<name>` or `/var/tmp/<name>` first. A repo outside `$HOME` still contributes its own CLAUDE.md, which is usually what you meant. To check a run was bare, read the init event: no user skill names in `slash_commands`, and no `hook_started` events before it.

**The sandbox turns off claude.ai's plugin and skill sync.** Claude Code copies the plugins and skills enabled on your claude.ai account into any HOME signed in with it, about every ten minutes, so a sandbox used to be blank only until the first sync landed (seen 2026-09-26: three minutes in, every request carried 6.4k tokens of your plugins' listings). ardoise merges `"syncClaudeAiPlugins": false, "syncClaudeAiSkills": false` into the sandbox's `settings.json` on every run, reused `--home` sandboxes included; a key already set is left alone. It's a guard, not a measured cure: on 13 Dec 2026 (CC 2.1.346) a sandbox with sync left on also stayed blank, through 18 minutes of probes and one session that stayed alive for six, so the September fill no longer reproduces here. The guard costs nothing, and it holds if the sync comes back.

## Usage

The script lives in the trousse part of the batterie plugin. Resolve the path:

```bash
SCRIPT="${CLAUDE_PLUGIN_ROOT:-}/trousse/scripts/ardoise.sh"   # the batterie plugin root holds trousse/
# Fallback if CLAUDE_PLUGIN_ROOT isn't set in the calling context:
[ -x "$SCRIPT" ] || SCRIPT=$(find ~/.claude/plugins/cache -path "*/batterie/*/trousse/scripts/ardoise.sh" 2>/dev/null | sort -rV | head -1)
```

The fallback's `sort -rV | head -1` prefers the highest-versioned cached copy. The `-V` matters: plain `sort -r` is lexicographic and ranks `1.8.7` above `1.66.0`, handing you a script months behind these instructions.

### Interactive mode (default)

```bash
"$SCRIPT"                                   # TUI in /tmp
"$SCRIPT" /tmp/plugin-test                  # TUI in a chosen directory (outside $HOME)
"$SCRIPT" --tools Bash,Read --strict-mcp-config   # claude flags pass straight through
```

Opens Claude's interactive TUI. You type commands yourself — `claude plugin install`, `/doctor`, whatever you want to test. To drive it unattended (dialogs included), compose with a tmux driver such as `sameer:claude-tmux` where installed.

### Print mode

```bash
"$SCRIPT" -p "What is the best way to structure a CLI?"
"$SCRIPT" -p --max-turns 1 "Reply with only: hello"
echo "Design a work tracker" | "$SCRIPT" -p --stdin --max-turns 1
"$SCRIPT" -p --cwd /tmp/some-world "What does the README promise?"
```

Print mode runs in `/tmp` by default; `--cwd DIR` runs the subject in a chosen directory (ardoise pre-trusts it, so no trust dialog blocks the run). Keep `DIR` outside `$HOME` (How It Works, above). Claude flags that take a value are read from `claude --help`, so `--effort high`, `--max-budget-usd 5` and a bare `--resume <id>` pair correctly; end the flags with `--` before the prompt.

### Persistent HOME (multi-step tests)

Default runs use a fresh temp HOME, deleted on exit. For a sequence that must share state across invocations — `plugin marketplace add` → `plugin install` → `-p` verify, or a multi-turn conversation with `--resume` — use a named HOME:

```bash
"$SCRIPT" --home /tmp/ardoise-sbx /tmp/plugin-test       # seeded once, reused thereafter
"$SCRIPT" --home /tmp/ardoise-sbx -p "verify it loaded"   # same HOME, accumulated state intact
```

`--home DIR` creates the dir if missing, seeds it once (auth + stripped config), and **never auto-deletes** it — so plugins and marketplaces added in one invocation survive to the next. Each run still trusts its own working directory, so a reused sandbox opened in a new folder skips the trust dialog. `--keep` is the throwaway-but-inspect variant: a temp HOME that skips the cleanup and prints its path to stderr. Without either flag the temp HOME is deleted on exit, in both modes.

### Keeping the transcript

```bash
"$SCRIPT" -p --save-transcript "$RUN_DIR/transcripts" --output-format stream-json --verbose -- "prompt"
```

`--save-transcript DIR` copies the sandbox's session files (`.claude/projects/`) into `DIR` on exit, failure included, before any cleanup. Use it for eval runs: stdout's stream-json has been seen to cut off mid-run while the run itself finished (4 of 40 spawns, 2026-09-22), and the sandbox transcript is the only other record.

### Named holes in the wall (eval harnesses)

`env -i` rebuilds the inner environment from scratch, so a fixture shim and its env contract need explicit pass-through — the Vertex passthrough pattern, generalised:

```bash
"$SCRIPT" -p --env "MY_FIXTURE=/path/world.json" --env "MY_LOG=$RUN_DIR/calls.log" \
    --path-prepend /path/to/shim-bin -- "prompt"
```

`--env KEY=VAL` (repeatable) passes one variable through the wall. `--path-prepend DIR` (repeatable) puts a directory first on the inner PATH, so a shim binary shadows nothing the caller leaks — the inner PATH stays minimal otherwise. These punch *context* holes; the wall is still not a security boundary.

### Vertex setups

If the caller's environment has `CLAUDE_CODE_USE_VERTEX=1`, ardoise passes the Vertex config (project, region, model ids) and gcloud ADC through the wall, so it works on, and bills to, a Vertex setup. Without this the `env -i` scrub strips the Vertex config and either hard-fails (Vertex-only boxes have no `.credentials.json`) or silently falls back to Anthropic-API billing (boxes holding both). No flag needed.

### From Claude Code (OuterClaude calling InnerClaude)

```bash
"$SCRIPT" -p --max-turns 1 "Your prompt here"
```

The `env -i` scrub removes `CLAUDECODE=1`, so the inner Claude doesn't know it's nested.

## What the Probe Claude Sees

| Layer | Visible? |
|-------|----------|
| Global CLAUDE.md | No |
| Project CLAUDE.md | No — unless the cwd is inside a repo (the ancestor walk; a cwd under your real `$HOME` is refused) |
| Managed `/etc/claude-code/CLAUDE.md` | **Yes** — the machine tier sits above HOME, so on a managed box (the MIT atelier) the subject sees machine facts (seen 2026-11-05) |
| Custom skills (plugin cache) | No |
| Built-in skills (simplify, loop, claude-api) | Yes — compiled into Claude Code |
| Hooks | No |
| MCP servers | No |
| Plugins | No — Claude Code's own built-ins only (`cc-plugin-*`); claude.ai sync is off |
| Host filesystem | Yes — context isolation, not security sandboxing |

## The ~/.claude.json Symlink

Claude Code reads config from `$HOME/.claude.json`, not directly from `$HOME/.claude/claude.json`. Without that symlink in the temp HOME, every launch looks brand new and shows the onboarding wizard. The script creates it.

## Common Mistakes

| Mistake | Problem | Better |
|-------|-----------|-----|
| Agent/Task tool for "naive" testing | Subagents inherit the parent's context | This script via the Bash tool |
| `--system-prompt` and assume isolation | CLAUDE.md still loads | ardoise.sh |
| `--allowed-tools ""` for a tool-free run | Model burns turns trying tools | `--tools ""` |
| A world inside one of your repos | The ancestor walk loads that repo's CLAUDE.md and git state | Copy the world to `/tmp` first |
| Mount the real HOME | Context leaks | Let the script handle HOME |
| Fresh sandbox per step of a multi-step test | Loses marketplace/install state between calls | `--home DIR` to persist one sandbox |
| `--allow-home-cwd` to get past the refusal "just this once" | The probe is no longer blank, and nothing in its output says so | Copy the world to `/tmp` |
| Setting either sync key to `true` in a sandbox's `settings.json` | ardoise leaves a key you set alone, so the sync comes back | Leave both keys to ardoise |

## Prove: how a probe run ends

A probe creates a sandbox holding a copy of your login, so it ends by showing two things rather than asserting them:

- **It was bare:** the init event's `slash_commands` holds no user skill names, and no `hook_started` events come before it (read them from `--output-format stream-json --verbose`, or the saved transcript).
- **Nothing was left behind:** `find /tmp -maxdepth 3 -path '*/.claude/.credentials.json' 2>/dev/null` lists no sandbox from this run (a default sandbox is a `mktemp -d` dir, so look for the login, not a name). A `--home` or `--keep` sandbox is left on purpose: say its path, and that it holds a copy of your login. Checked 13 Dec 2026: the find lists a `--keep` sandbox and nothing after three default runs.

If either could not be checked, say so in those words.

This covers the leaks found so far, not every leak. When a probe's answer surprises you, read its init event before trusting it.
