---
name: transcripts
description: >
  Reads past Claude Code sessions with the `deglacer` CLI and the JSONL schema — required
  BEFORE running jq on any .jsonl under ~/.claude/ or searching session history. Triggers
  on 'what happened last session', 'find when we discussed', 'parse session', 'token
  usage', 'resume a teleport session', 'not in the --resume list'. Not for git history.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Déglacer — CC Session JSONL Reference

*Deglazing the pan to lift the fond — extracting the good bits from past sessions.*

## When to Use This Skill

You are working with Claude Code session data. This includes:

- **Introspecting past conversations** — "what did we discuss last session?", "when did we first talk about X?"
- **Searching session history** — finding sessions that mention a topic, tool, or file
- **Parsing JSONL transcripts** — extracting human messages, tool calls, thinking blocks, token usage, cost, errors and refusals
- **Building tooling** — anything that reads `~/.claude/projects/` session data
- **Debugging session format** — understanding why a jq query returns nothing

**Reach for the command before the schema.** Most questions people bring to a transcript are one `deglacer` call (the table below); the schema and jq are for what it doesn't answer. When you do read the raw file, **don't guess at the schema.** It has many entry types, triple-duty `user` entries, streaming-duplicated `message.id`s, and fields that come and go between versions. This reference is the best record we have, and deliberately not called complete: on 2026-08-22 a session trusted it as exhaustive and found **six** live entry types it did not list, and a survey on 2026-12-13 found sixteen more. New types arrive with CC releases and nothing announces them. Cost one command to discover:

```bash
deglacer --meta SESSION.jsonl                              # identity, span, models, and a census of kinds and tools
jq -r '.type' SESSION.jsonl | sort | uniq -c | sort -rn   # the raw census, if deglacer isn't installed
```

Anything the table below doesn't name is new, not impossible. Sample its keys (`jq -c 'select(.type=="x") | [keys[]]'`) rather than assuming a shape, and add the row.

## When NOT to Use

- **Git history** — use `git log` / `git blame` for code change history
- **Current conversation state** — you already have context, no need to parse your own session
- **Non-CC JSONL files** — this schema is specific to Claude Code sessions. OpenAI Codex sessions have their own format (see "Cross-session search")
- **Why a usage limit was hit** — where the tokens went is the `tare` skill's job where installed; this one documents the records it reads

---

## Which command for which question

Every `--entries` row carries `i` (the raw line number, so `sed -n "${i}p" FILE` shows the original), `ts`, `kind` (`human` / `tool_result` / `meta` / `assistant` / `system:<subtype>` / `attachment:<type>` / the raw type), and every other top-level key of the raw entry passed through flat, so a jq written for the raw file keeps working minus the `.message` wrapper. Commands verified against deglacer 0.7.0–0.8.1 on 13 Dec 2026.

| Question | Command |
|---|---|
| Have we discussed X before? (all history) | `deglacer --search TERMS` (see "Cross-session search") |
| What was discussed in this session? | `deglacer --summary FILE` |
| The whole conversation, or the assistant's text | `deglacer FILE`, or `--json` |
| Which tool calls, with what arguments? | `deglacer --entries --tool Bash FILE \| jq -r .input.command` (or `--kind tool_use`) |
| Did a tool call fail, and what did it say? | `deglacer --entries --tool Bash FILE \| jq 'select(.result.isError) \| {i, ts, cmd: .input.command, err: .result.text}'` (call and result already paired) |
| What's in this file? | `deglacer --meta FILE`; per kind: `deglacer --entries FILE \| jq -r .kind \| sort \| uniq -c \| sort -rn` |
| Which model, which request? | `deglacer --entries --kind assistant FILE \| jq '{ts, model, requestId}'` |
| Tokens, billing lane, and what it cost | `deglacer --stats FILE`: per-request tokens, the lane, and CC's own `cost-state` total with its scope. Never sum `.message.usage` off the raw file (2.3× overcount); summing `--entries` `usage` is safe. Totalling across sessions? A continuation replays its parent's lines and carries its cost forward: `references/schema.md` "Resumed, continued and forked sessions" |
| Did we hit a usage limit? | `deglacer --entries --kind assistant FILE \| jq 'select(.isApiErrorMessage) \| {ts, error, apiErrorStatus, text}'`; across history, `references/schema.md` "API errors and usage-limit hits" |
| Was anything refused? Give me the ids | `deglacer --entries FILE \| jq -c 'select((.kind \| startswith("system:model_refusal")) or .refusedMessageId or .stop_reason == "refusal")'` (the third catches mid-response stops); across history, `references/schema.md` "Refusal records" |
| Which cache TTL did requests run on? | `references/schema.md` "Which cache TTL a request ran on" |
| Which instruction files was it given, with what system prompt? | `references/schema.md` "The request log" (CC 2.1.30x+) |
| What did a hook print? | `deglacer --entries --kind attachment FILE \| jq 'select(.kind=="attachment:hook_success") \| .attachment.stdout'` |
| Find a term inside one session, classified | `deglacer --entries FILE \| jq -c 'select(tostring \| test("term")) \| {i, kind, ts}'` |
| Where did it compact? | `deglacer --entries FILE \| jq 'select(.isCompactSummary) \| .ts'` |
| What is this session called? Recent ones? | `deglacer --recent` (title column), `--today`, `--since DATE` |
| A phone, Remote Control or teleport session | `references/remote-sessions.md` |

## deglacer — The CLI Tool

`deglacer` is the CC JSONL extraction CLI, installed as a uv tool. Use it instead of raw jq for structured extraction.

```bash
# Install (once) — from the wheel trousse ships, two levels above this skill's
# base directory (the path the harness prints when the skill loads):
uv tool install <skill-base-dir>/../../wheels/deglacer-*.whl
# Maintainer fallback (private repo, needs GitHub credentials): ~/repos/spm1001/trousse/deglacer
```

### Commands

```bash
deglacer SESSION.jsonl                  # conversation text (human + assistant)
deglacer --summary SESSION.jsonl        # human messages only (what was discussed)
deglacer --with-tools SESSION.jsonl     # include tool call summaries
deglacer --with-thinking SESSION.jsonl  # include thinking blocks
deglacer --last 5 SESSION.jsonl         # last 5 turns only
deglacer --json SESSION.jsonl           # structured JSON output
deglacer --markdown SESSION.jsonl       # claude.ai-export-style markdown
deglacer --entries SESSION.jsonl        # one classified JSON line per entry (--kind K, --tool NAME)
deglacer --meta SESSION.jsonl           # one JSON object describing the session
deglacer --stats SESSION.jsonl          # tokens, models, lane, route, CC's own cost, tools
deglacer --stats --tools SESSION.jsonl  # + which file/command/host each call went to
deglacer --doctor SESSION.jsonl         # does the parser still fit the format? exits 1 if flagged
deglacer --timeline SESSION.jsonl       # timestamped turn log
deglacer --index                        # build or refresh the whole-history search index
deglacer --search TERMS                 # ranked search over every indexed session
deglacer --find "search term"           # substring search over the recent window
deglacer --recent [N] | --today | --since 2026-03-25   # list sessions
```

One file per run: for a glob, loop (`for f in …; do deglacer --summary "$f"; done`).

---

## Cross-session search — "have we discussed X before?"

**Start with `deglacer --search`.** It is a ranked search over the human and assistant text of every indexed session (SQLite FTS5 at `~/.cache/deglacer/index.db`, 0600, because it holds conversation text). Terms are OR-ed and bm25-ranked, so a whole question works as well as a rare fragment; a double-quoted phrase is a phrase; `--since DATE` narrows and `--limit N` caps (default 20). It prints its scope ("searched N indexed sessions, indexed as of <ts>") — read that line before reading a null as an absence. `deglacer --index` builds it once (about 2 minutes over 11k sessions). After that `--search` keeps it fresh itself: an index over a day old gets an incremental refresh before the search (seconds; `--no-refresh` skips it), and one over two days old is named in a WARNING line.

| Question | Reach for | Cost / caveat |
|---|---|---|
| "have we discussed X?" across all history | `deglacer --search TERMS` | On the 13-task session-search bench (Sep 2026): 13/13 whole-question recall, 12/13 short-fragment, hit@1 54%; about 1 s. Misses a single crowded term (`marmite`): add a second term or ask the whole question |
| the raw bytes, when the index can't see it | `rg -li -F 'fragment' ~/.claude/projects -g '*.jsonl'` | 100% recall, unranked, 7–32 s. Use it for what the index excludes on purpose (tool results and thinking) and for sessions newer than the index stamp. `-F` matters: the raw bytes carry JSON escaping |
| the same, inside the recent window | `deglacer --find "term"` | The 200 most-recent sessions, stops at 10 matches, and PRINTS that scope. `--since DATE` widens it |
| OpenAI Codex sessions | `rg -l -F 'fragment' ~/.codex/sessions ~/.codex/archived_sessions` | Claude-side searches cannot see them. Their rollout files (`rollout-*.jsonl`) are a different schema, so sample the keys before reading one. Where a person uses both tools, a search of `~/.claude/projects` alone misses half the history |
| "what happened in THIS session" | the command table above | |

Two cautions that hold for any search over this corpus:

- **A result list is a candidate set to skim, never an oracle.** hit@1 was 8–15% for every tool measured before deglacer's index, and is 54% with it.
- **Echo hits.** Anything that indexes tool results as well as prose matches the session that *quoted* old content (reading a handoff, grepping a transcript) alongside the original. The index skips tool results for this reason; `rg` doesn't. Use dates to tell originals from echoes.

## File Discovery

Sessions live at:
```
~/.claude/projects/{encoded-cwd}/{session-uuid}.jsonl
```

Where `{encoded-cwd}` replaces `/` with `-` in the project path. **That encoding is
one-way — never decode it back.** Every `/` became a `-`, so a repo whose name
contains a dash is unrecoverable: `-home-user-repos-acme-data-tools` decodes to
`.../acme/data/tools`, which does not exist. A first draft of `teleport-id.sh` printed
exactly that as a `cd` target. Read `.cwd` off the transcript instead — it is on every
`user` and `assistant` entry:

```bash
sed -n '1,60p' SESSION.jsonl | jq -r 'select(.cwd) | .cwd' | head -1
```

Subagent transcripts: `{session-uuid}/subagents/agent-{id}.jsonl`.

**Find recent sessions:**
```bash
ls -lt ~/.claude/projects/*/*.jsonl | head -20
```

**Find sessions for a project:**
```bash
ls -lt ~/.claude/projects/-home-modha-Repos-myproject/*.jsonl
```

**Match session to slug/name:**
```bash
head -1 SESSION.jsonl | jq '{sessionId, slug, version}'
```

---

## The Schema

Each line in a `.jsonl` file is one JSON object. The `.type` field discriminates.

### Entry Types

| Type | Purpose | Has timestamp? |
|------|---------|---------------|
| `assistant` | Claude's response | Yes |
| `user` | Human msg / tool result / skill injection | Yes |
| `progress` | Streaming bash/hook/agent output | Yes |
| `system` | Turn timing, Stop-hook summaries, API retries, slash commands, refusals, compaction points (`.subtype`) | Yes |
| `summary` | Context compaction | **No** |
| `queue-operation` | Input typed while Claude busy | Yes |
| `last-prompt` | Last user prompt: `lastPrompt` text (often absent) plus a `leafUuid` pointer. Measured 2026-12-13 over 600 sessions: text and pointer 6,287, pointer only 1,877, text only 52 | No |
| `custom-title` | User-set session name | No |
| `agent-name` | Session agent name | No |
| `file-history-snapshot` | File backup state | No |
| `pr-link` | Created PR reference | Yes |
| `saved_hook_context` | Persisted hook output | Yes |
| `ai-title` | Auto-generated session title, in `aiTitle`. **This is what `claude --resume` shows you** | No |
| `bridge-session` | Remote Control association: `bridgeSessionId` (a `cse_…` id), `lastSequenceNum`, owner uuids | No |
| `attachment` | Injected context — `.attachment.type` discriminates ~10 subtypes; hook output lives here (see "attachment entries" below) | Yes |
| `permission-mode` | Permission mode in force, in `permissionMode` | No |
| `mode` | Session mode, e.g. `normal`, in `mode` | No |
| `atis-latch` | Purpose not established. Carries an `atis` string, empty in every sample seen | No |
| `cost-state` | CC's own running bill: `totalCostUSD`, `modelUsage` per model, `hasUnknownModelCost`. Whole session including subagents; take the last entry | No |
| `api-request` | One per API request CC sent (CC 2.1.30x+): params, cache control, querySource; delta-coded against the previous request | Yes |
| `api-request-blob` | A message's text by hash: system-prompt blocks and injected instructions | No |
| `api-request-shape` | The system prompt and tool list sent, written when they change | Yes |
| `api-request-route` | Billing route, `provider/credential` (CC ~2.1.327+) | No |
| `session-owner` | `accountUuid`, `organizationUuid` the session ran as | No |
| `tools-used` | Running list of tool names called | No |

**The rows above are the index; the detail is in two references.** Read **`references/schema.md`** before reading raw entries: common fields, `assistant` and `user` shapes (the human arrives in more than one form), token counting and the per-request dedupe, cache TTLs, `cost-state`, API errors and usage-limit hits, refusal records, `system` subtypes, attachments and hook output, the request log, the rarer types, and the jq recipes. Read **`references/remote-sessions.md`** for phone, Remote Control, teleport and SDK-spawned sessions: why they vanish from `claude --resume`, translating a `session_…` id to a local UUID, and the v5-UUID tell.

---

## Anti-Patterns (DON'T)

| Don't | Why | Do instead |
|-------|-----|-----------|
| `jq -s '.'` on JSONL | Slurps entire file into memory as array | Stream line-by-line (default jq behaviour) |
| `jq '.[]'` on JSONL | JSONL isn't an array | Each line is already a separate object |
| A path starting with `-` passed to `jq` (e.g. `jq … -home-modha/abc.jsonl`) | Every dir under `projects/` is a cwd with `/`→`-`, so the filename IS an option string. jq prints its usage once per file and the failure reads as a broken filter rather than a bad path | Absolute paths (`/home/…/projects/-home-modha/abc.jsonl`), or prefix `./` |
| `.role` at top level | Role is at `.message.role`, not top-level | Use `.type` for entry type |
| `.type == "message"` | No such type | Types: `user`, `assistant`, `progress`, `system`, etc. |
| `.type == "human"` | No such type | `.type == "user"` + check it's not a tool result |
| `head -1 \| jq .` for discovery | Wastes a turn, first line may be queue-operation | `jq -r '.type' \| sort \| uniq -c` |
| Assume content is string | Assistant content is always array; user content varies | Check type before accessing |
| `2>/dev/null` on everything | Hides real errors | Understand the schema, don't hedge |
| Guess at field names | 39% of jq-on-.claude commands are schema discovery | Read this reference |
| Grep with a space after the colon (`"skill": "x"`) | CC serializes JSONL **compact** — `"skill":"x"` — so the spaced pattern is a false zero that reads like absence | jq on the parsed field, or match the compact form |
| Treat any search result list as exhaustive | Every tool here is capped or scoped — `deglacer --search` at `--limit` and the index date, `--find` at 200 sessions / 10 hits, `rg` at whatever you globbed | Read the scope line, re-probe with a rarer term, and say what you searched before claiming absence |
| Quote `cost-state.totalCostUSD` as the cost of a task | It is the whole session, subagents and side calls included | Say it is the session's total, or work out the task's requests from `usage` |
| Count usage-limit hits as limit events | A retrying loop logs a hit each time (231 hits were 63 episodes) | Group on session and `quotaLimits.resetsAt` (or the text) — `references/schema.md` |
| Glob two Claude homes whose `projects` is a symlink to the other | Every count doubles | `realpath` the files first, or let `rg` walk one root |

---

## This reference is a floor, not a ceiling

It covers the common cases, not every case. The schema moves with CC releases and nothing announces a new entry type, a renamed field, or a shape that changed — the six types added on 2026-08-22 had all been landing in live transcripts for a while before anyone looked. So when something here doesn't match what you are reading, believe the file and reason from the mechanisms above: discriminate on `.type` first, sample keys before assuming a shape, merge assistant content by `message.id`, and check a count against what was matched before reading a zero as an absence. Then add the row you wished had been here. `deglacer --doctor FILE` lists every entry type, `system` subtype and attachment subtype it has never seen, with each one's keys, so run it on an unfamiliar or newly upgraded session: that list is where the next row comes from.
