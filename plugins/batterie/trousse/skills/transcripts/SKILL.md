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
- **Parsing JSONL transcripts** — extracting human messages, tool calls, thinking blocks, token usage
- **Building tooling** — anything that reads `~/.claude/projects/` session data
- **Debugging session format** — understanding why a jq query returns nothing

**Do NOT guess at the schema.** The CC JSONL format has multiple entry types, triple-duty `user` entries, streaming-duplicated `message.id`s, and inconsistent field presence across versions. This reference is the best record we have — and deliberately not called complete, because on 2026-08-22 a session trusted it as exhaustive and found **six** live entry types it did not list. New types arrive with CC releases and nothing announces them. Cost one command to discover:

```bash
jq -r '.type' SESSION.jsonl | sort | uniq -c | sort -rn   # run this FIRST on an unfamiliar session
```

Anything the table below doesn't name is new, not impossible. Sample its keys (`jq -c 'select(.type=="x") | [keys[]]'`) rather than assuming a shape, and add the row.

## When NOT to Use

- **Git history** — use `git log` / `git blame` for code change history
- **Current conversation state** — you already have context, no need to parse your own session
- **Non-CC JSONL files** — this schema is specific to Claude Code sessions

---

## deglacer — The CLI Tool

`deglacer` is the CC JSONL extraction CLI, installed as a uv tool. Use it instead of raw jq for structured extraction.

```bash
# Install (once) — from the wheel trousse ships, two levels above this skill's
# base directory (the path the harness prints when the skill loads):
uv tool install <skill-base-dir>/../../wheels/deglacer-*.whl
# Maintainer fallback (private repo, needs GitHub credentials): ~/repos/spm1001/trousse/deglacer

# Use:
deglacer SESSION.jsonl
```

### Commands

```bash
deglacer SESSION.jsonl                  # conversation text (human + assistant)
deglacer --summary SESSION.jsonl        # human messages only (what was discussed)
deglacer --with-tools SESSION.jsonl     # include tool call summaries
deglacer --with-thinking SESSION.jsonl  # include thinking blocks
deglacer --last 5 SESSION.jsonl         # last 5 turns only
deglacer --json SESSION.jsonl           # structured JSON output
deglacer --stats SESSION.jsonl          # session statistics (tokens, models, tools)
deglacer --stats --tools SESSION.jsonl  # + which file/command/host each call went to
deglacer --doctor SESSION.jsonl         # does the parser still fit the format? exits 1 if flagged
deglacer --timeline SESSION.jsonl       # timestamped turn log
deglacer --find "search term"           # search across recent sessions
deglacer --recent                       # list recent sessions (default 20)
deglacer --recent 10                    # list N most recent
deglacer --today                        # list today's sessions
deglacer --since 2026-03-25             # sessions since a date
```

### Combining Flags

```bash
deglacer --with-tools --last 10 SESSION.jsonl    # recent turns with tools
deglacer --with-tools --with-thinking --json ...  # everything, structured
deglacer --summary --last 5 SESSION.jsonl         # quick recap of recent turns
```

---

## Cross-session search — "have we discussed X before?"

**There is no ranked whole-history search on this estate today.** deja, a
third-party Go binary that indexed every session, was dropped on 2026-09-13
after measurement: 52 invocations ever, two genuine searches in the preceding
month, an installed build twelve releases behind an upstream shipping every
two or three days, and an index holding unredacted transcript text. A native
`deglacer --index` / `--search` over conversation text now exists (index built
by 2026-09-13), but nothing refreshes the index automatically — on 2026-10-04 it
still read "indexed as of 2026-09-13". So run `deglacer --index` (incremental)
before trusting a null, and read the "indexed as of" line it prints. Its recall
and ranking have not been measured against the 13-task bench, so `rg` below
stays the recall floor. Route like this:

| Question | Reach for | Cost / caveat |
|---|---|---|
| "have we discussed X?" across all history | `rg -li -F 'fragment' ~/.claude/projects -g '*.jsonl'` | 100% recall on the 13-task bench, but ~120 unranked files per query and ~15s warm. Fixed-string (`-F`) matters: the raw bytes include JSON escaping |
| indexed whole-history search | `deglacer --index && deglacer --search term` | Fast once indexed; refresh first (no cron), and treat a null as "not in the index as of <date>" until measured |
| the same, inside the recent window | `deglacer --find "term"` | Scans the 200 most-recent sessions, stops at 10 matches, and PRINTS that scope — read the scope line before reading a null as an absence. `--since DATE` widens it to every session after that date |
| "what happened in THIS session" | `deglacer --summary FILE` / `--json` / `--stats` | Schema-aware; the rest of this reference |

Two things that were true of deja and stay true of any search over this corpus,
so keep them in mind when the native index lands:

- **hit@1 was 8–15% for every tool measured.** Treat a result list as a
  candidate set to skim, never as an oracle.
- **Echo hits.** Anything that indexes tool results as well as prose matches
  the session that *quoted* old content (reading a handoff, grepping a
  transcript) alongside the original. Use dates to tell originals from echoes.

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
| `system` | Turn timing, API errors, slash commands | Yes |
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

**Two traps in the rows above, both measured 2026-08-22 on CC 2.1.239/2.1.240.**

**`ai-title` is absent from phone-spawned sessions, which makes them anonymous locally.** A session created from the Claude mobile app records `entrypoint=sdk-cli` and never gets an `ai-title`; the title you see in the app lives server-side only. So it shows up nameless in `claude --resume` and you must pass its id explicitly. An interactive session (`entrypoint=cli`) usually does get one — but not always, so absence of a title is not proof of a phone origin. This cost a real session its work: three duplicate phone sessions were archived to save compute, and identifying which had progressed furthest took eight probes because none had a name. Measured era-matched on one estate (sessions since 2026-08-15, so every one of them post-dates `ai-title` itself): **v4 UUIDs 21/25 carry an `ai-title`; v5 UUIDs 0/12.** An earlier pass at this measurement sampled sessions at random and got a meaningless 0/30 against 1/30, because most of them pre-dated the field entirely: era-match the control.

**Corrected 2026-09-09 (CC 2.1.266): namelessness is real, but it is not why they are missing — the picker FILTERS SDK-spawned sessions out by design.** The lister in the bundle returns null with the debug line `filtered from /resume: entrypoint=…` whenever the transcript-head `entrypoint` is `sdk-cli`, `sdk-ts` or `sdk-py` and the current process is not itself an SDK entrypoint; the same pass drops `sessionKind` daemon/daemon-worker, `teamName` mismatches, sessions continued elsewhere (`continuedInSessionId`), and `bookkeepingOnly` transcripts. Measured live under hublot: the picker in a directory with 65 rows showed none for a 27-minute-old phone session, and a search for its opening words returned *No sessions match* while a titled control filtered to one row. The earlier "nameless, so nothing to render" reading in this paragraph was wrong: a nameless session that survives the filter is listed under its first prompt (the display falls back `agentName → customTitle → aiTitle → summary → firstPrompt → id`), though the picker's search matches `customTitle ?? aiTitle` only, so it stays unsearchable. Consequence: no title backfill can surface a phone session in `/resume`; pass the uuid explicitly (`teleport-id.sh` prints the line), or use a lister of your own (`remote-sessions.sh`, Guéridon's session index). **While the session is live, its registry record (`~/.claude/sessions/<pid>.json`, or the commis seat's dir) already pairs `bridgeSessionId` with `sessionId`** — `teleport-id.sh` reads that first and warns that a live pid holds the transcript, because a plain `--resume` beside a live driver puts two writers on one JSONL. A phone session that has hit its model limit is still a live bridge child until something ends it (SIGTERM by pid is graceful and resumable).

**`bridge-session` is NOT a reliable work-id map.** It looks like the obvious way to tie a local transcript to the `cse_…` work item that created it, and it isn't: of three sessions from one phone dispatch, two had no `bridge-session` entry at all and the third named a *different* `cse_…` than the work item in the bridge log — apparently a later Remote Control re-registration after the session was resumed. Treat it as "some Remote Control association", never as provenance. To map work id to session, read the server's `--debug-file` log, or match on opening prompt and timing.

**Translating a teleport id into a local session UUID.** The phone hands you `session_01SJ6FncRfJsipguyykkbvQZ`; `claude --resume` wants a UUID. The translation is a one-line computation; the rest is fallbacks for when it stops being one (measured 2026-08-28, CC 2.1.250):

- **`session_<body>` and `cse_<body>` are one id with two prefixes.** The bundle does exactly that swap: `function Jl(e){if(!e.startsWith("session_"))return e;return"cse_"+e.slice(8)}`.
- **The local UUID is COMPUTABLE — no logs, any age, offline.** It is a uuid5 over the SDK resume URL, with a namespace constant that lives in the CC bundle as `var Z="3ab19d7e-…"` and is used as `QY(t.href, Z)`:

  ```python
  uuid.uuid5(uuid.UUID("3ab19d7e-9f35-45c2-926e-75e271cc60b3"),
             f"https://api.anthropic.com/v1/code/sessions/cse_{body}")
  ```

  Confirmed 6/6 against sessions that still had a bridge transcript, then **out-of-sample** on 6 more whose transcripts were gone. Three caveats: `CLAUDE_CODE_REMOTE_SESSION_ID`, when set, is hashed instead of the URL; a `/clear` in a cloud session mints a new worker id; and the namespace is a *client constant*, so a future CC could move it — cross-check against a bridge transcript whenever one exists, and treat disagreement as the tell.
- **How this was nearly missed, which is the transferable part.** A first pass brute-forced uuid3/uuid5 across the five standard namespaces and concluded "not derivable, it must be a lookup" — and shipped that. The namespace was in fact reachable, and one of the tried candidates was even the right one; what was wrong was the *name* being hashed (the bare id, not the resume URL). **A negative result from a search over guessed candidates is a statement about your guesses, not about the system.** When the artefact that computes the answer is on disk — a binary, a bundle, a minified blob — read it before concluding something is unknowable. `rg -a` over the CC executable took one command.
- **`~/.claude/logs/bridge-transcript-cse_<body>.jsonl` carries the local UUID in `.session_id`.** Read it *structurally*. A raw grep for a UUID over that file also matches UUIDs merely quoted in its own tool output, and that echo hit made two different sessions claim one teleport id in a first draft of the tool below — the same echo-hazard as the `hook_success` row above, in a new place.
- **Bridge-transcript retention is short, which is why the computation matters.** One estate held 64 programmatically-spawned sessions against 6 bridge transcripts, all from the preceding ~24h. Past that window the only surviving record is the derived title: `sed -n "s/.*derived title for session_<body>: //p" ~/.claude/logs/claude-remote-*.log*` yields the session's first prompt, which you match against local transcripts. Slower, and it needs the prompt to be distinctive.
- **The bridge log redacts `sessionId=[REDACTED]`** in its own lines, so the log alone will not give you the UUID — only the per-session transcript and debug files do.

```bash
SCRIPT="${CLAUDE_PLUGIN_ROOT}/trousse/skills/transcripts/scripts/teleport-id.sh"
[ -x "$SCRIPT" ] || SCRIPT=$(find ~/.claude/plugins/cache -path "*/skills/transcripts/scripts/teleport-id.sh" 2>/dev/null | sort -rV | head -1)
"$SCRIPT" session_01SJ6FncRfJsipguyykkbvQZ     # prints the UUID; resume hint on stderr
"$SCRIPT" --fallback session_01SJ…             # force the title-match path
```

**The v5 tell — spotting these sessions in the first place.** A programmatically-spawned session gets a **version-5 UUID**, where an ordinary interactive one gets a v4. Character 15 of the filename is the version nibble: `4d64fcc3-f878-`**`5`**`f74-b74e-75b4dd3a4f7a`. The mechanism is why it holds — the harness derives the id by hashing a caller-supplied session id, and a name-based hash is by definition a v5. Every v5 sampled carried `entrypoint=sdk-cli`; v4 is mixed, so **v5 implies sdk-cli but not the converse** — don't run the inference backwards. It catches teleport, Remote Control and any SDK-spawned session (scheduled jobs, email loops) alike.

```bash
SCRIPT="${CLAUDE_PLUGIN_ROOT}/trousse/skills/transcripts/scripts/remote-sessions.sh"
[ -x "$SCRIPT" ] || SCRIPT=$(find ~/.claude/plugins/cache -path "*/skills/transcripts/scripts/remote-sessions.sh" 2>/dev/null | sort -rV | head -1)
"$SCRIPT" 20      # date, uuid, cwd, first prompt — and which are still teleport-resolvable
"$SCRIPT" -t      # only the ones a teleport id can still be translated to
```

Both scripts are bash 3.2 clean (they run on macOS's stock `/bin/bash`) and need `jq`. Filter to v5 by *filename* before calling `stat`: on a 6k-session estate that is ~60 stat calls instead of 6,000.

### Common Fields (on user/assistant entries)

```
uuid            string    Unique entry ID
parentUuid      string?   Previous entry (linked list)
sessionId       string    Session UUID (matches filename)
timestamp       string    ISO 8601
cwd             string    Working directory
gitBranch       string    Current git branch
version         string    CC version (e.g. "2.1.85")
slug            string    Human-readable session name
userType        string    Always "external"
entrypoint      string    "cli" (absent in v2.0.x)
isSidechain     boolean   Side conversation flag
```

### assistant entries

```json
{
  "type": "assistant",
  "message": {
    "id": "msg_...",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-4-6",
    "content": [/* content blocks */],
    "stop_reason": "end_turn" | "tool_use" | null,
    "usage": {
      "input_tokens": 119,
      "cache_creation_input_tokens": 18531,
      "cache_read_input_tokens": 36004,
      "output_tokens": 500
    }
  },
  "requestId": "req_..."
}
```

**Content block types:**
- `{type: "text", text: "..."}` — Claude's text
- `{type: "tool_use", id: "toolu_...", name: "Bash", input: {...}}` — tool call
- `{type: "thinking", thinking: "...", signature: "..."}` — extended thinking

**DRAGON: Multiple entries share the same `message.id`.** CC streams
incremental updates. Merge content blocks by `message.id`, dedup
`tool_use` blocks by their `id` field. deglacer handles this automatically.

**DRAGON: `stop_reason` is null in older sessions** (pre-v2.1.79).

**`requestId` is the only thing that names the billing lane.** Nothing in the JSONL records the provider, and model ids are *identical* across providers — a `claude-opus-5` turn looks the same whether the Anthropic API or Vertex served it. But **Vertex stamps `requestId` as `req_vrtx_…`** while everything else uses a bare `req_…`, so that one prefix splits any historical usage or cost analysis by lane. `deglacer.billing_lane(entry)` returns `'vertex' | 'other' | None`, and `--stats` reports the split.

Measured 2026-08-26 over 6,347 sessions and ~499k assistant entries: exactly those two shapes, no third. Five things to hold, four of them learned the hard way:

- **`'other'`, not `'anthropic-api'`.** This corpus contains no Bedrock or Foundry traffic, so what those stamp is unmeasured. On an estate that uses them, a bare `req_` may not mean the Anthropic API.
- **Count distinct `requestId`s, not entries.** CC streams one response across several entries sharing a `message.id` *and* a `requestId`; counting lines reports three requests where one was made.
- **No `requestId` is not a lane.** Local and synthetic responses (`model: "<synthetic>"`) carry none — that means no API request was made, not that some other provider served it. ~2,600 such entries in this corpus.
- **The repo is NOT a proxy for the lane, however much it looks like one.** Tempting control, and it fails: the three repos here carrying gitignored Vertex billing pins measure 0%, 31% and 73% Vertex, because the pins landed only days before the census and different wrappers get used in the same directory. Ground truth comes from `claude-whoami` (which names the route *and* the transcript) or from a probe against the provider, not from `cwd`.
- **Don't `grep` the raw file for `req_vrtx_`** — the anti-pattern table's echo-hit warning bites here specifically. A session that merely *discusses* Vertex has the string all over its tool results: searching for it during this very investigation returned the session doing the searching. Read `requestId` on `assistant` entries structurally.

### user entries (TRIPLE DUTY)

The `user` type serves several purposes, and the human arrives in more than one shape. **Prefer `deglacer --entries --kind human FILE` (or `--summary`)**, which applies every rule below; hand-rolled jq is where these get missed. Measured 2026-12-13 over tube's newest 600 sessions (CC up to 2.1.346):

| Subtype | How to detect | Content shape |
|---------|--------------|---------------|
| Human, typed or SDK | not `isMeta`, no `toolUseResult`; `promptSource` is `typed`, `sdk`, `queued` … | **String, or an array of `{type:"text"}` blocks** (plus `{type:"image"}` for a paste). Paseo and other SDK clients send the array: 551 of 1,483 human turns |
| Human slash command | text starting `<command-message>` / `<command-name>`; **no `permissionMode`, no `promptSource`** | Tags: `<command-name>/bon:open</command-name>` + optional `<command-args>`. Usually a string, occasionally a text-block array (65 of 5,375 across all history, mostly `/exit`) |
| Tool result | Has `toolUseResult` | Array of `{type: "tool_result"}` |
| Skill/system injection | `isMeta: true` | Array of `{type: "text"}` |
| Background-task notice | `origin.kind == "task-notification"`; text starting `<task-notification>` | Usually a string (143 entries in the newest 600 sessions, which look human by every older rule) |
| Machine notes in human form | text starting `<local-command-stdout>` / `-stderr>`, `<bash-stdout>`, `<paseo-system ` (one Claude briefing another), `[Request interrupted by user`, `[sonner opened this chat`, `This session is being continued` (compaction, also flagged `isCompactSummary`) | Either form. `<local-command-stdout>` alone is 3,108 entries across all history. `<bash-input>` is NOT machine: it is the human typing a `!` command |

`permissionMode` is no discriminator: it is on most human turns of either content shape, but absent from every slash command.

**Human message (TUI):**
```json
{
  "type": "user",
  "message": {"role": "user", "content": "the actual human text"},
  "permissionMode": "default",
  "promptSource": "typed",
  "origin": {"kind": "human"}
}
```

**Human message (SDK / Paseo):**
```json
{
  "type": "user",
  "message": {"role": "user", "content": [{"type": "text", "text": "the actual human text"}]},
  "permissionMode": "default",
  "promptSource": "sdk"
}
```

**Tool result:**
```json
{
  "type": "user",
  "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_...", "content": "output text"}
  ]},
  "toolUseResult": {/* shape varies by tool */},
  "sourceToolAssistantUUID": "..."
}
```

**toolUseResult shapes:**

| Tool | Keys |
|------|------|
| Bash | `stdout, stderr, interrupted, isImage, noOutputExpected` |
| Bash (large) | + `persistedOutputPath, persistedOutputSize` |
| Write/Edit | `content, filePath, originalFile, structuredPatch, type` |
| Read | `file, type` |
| Agent | `agentId, agentType, content, prompt, status, totalDurationMs, totalTokens, totalToolUseCount, usage` |
| Error | Bare string — **wording drifts by CC version**: older sessions say `"User rejected tool use"`, current ones `"The user doesn't want to proceed with this tool use. The tool use was rejected…"` (both live in the corpus, the new form now the majority). Count rejections by `toolUseResult` being a *string*, or match a stable substring (`rejected` / `doesn't want to proceed`) — never the full documented sentence. |

### Token Counting

The `input_tokens` field is ONLY the non-cached portion.
Real input = `input_tokens + cache_creation_input_tokens + cache_read_input_tokens`.

**Dedupe per request, and take the WHOLE row from the entry with the highest `output_tokens`.** The row above says to count distinct `requestId`s rather than entries, which is right and not enough: the repeated entries do **not** all carry the same usage. Output *grows* as the response streams, so keeping the first entry of each group looks like a clean dedupe and silently halves your output figure.

Measured 2026-08-27 across 400 session files (5,193 requestIds, 4,422 with more than one entry): 2,487 groups — 56% — vary, 2,484 of those in `output_tokens` only, and **all 2,487 non-decreasing**. A worked group:

```
(in 2, cache_w 59726, cache_r 11007, out    5)
(in 2, cache_w 59726, cache_r 11007, out    5)
(in 2, cache_w 59726, cache_r 11007, out  499)   <- take this row, entire
```

The arithmetic both ways: summing raw entries overcounts totals **2.3×**; keeping the first of each group undercounts output **50.6%**. Never splice a max output onto another row's cache figures — in the rare group where input and cache move too, they move *together with* output.

Two notes on the key itself. `message.id` and `requestId` partition assistant entries **identically** on this corpus (zero cross-mappings either way; 5,200 vs 5,193 distinct, the gap being entries with no `requestId`), so either works — it is the keep-one-vs-max-output choice that carries the error, not the key. And input and cache figures are stable across a group to within 0.05%: only output streams.

Reference implementation: `dedupe_by_request()` in deglacer `parsing.py`. **Both a July 2026 field report and a fresh reading in August reached "the usage objects are identical" from a small sample** — 4 entries of one session, and 2 sessions respectively — and the July one nearly shipped as the fix. Widen the sample before trusting this shape.

**Counting tokens yourself from transcript content? Price images and documents at the vision rate, never by tokenising their base64.** An image block's base64 run through a text tokenizer charges about 40× what the model pays: roughly 20,000 tokens for an 800×450 thumbnail the model bills at about 480 (≈ width × height / 750), and about 95,000 for a PDF page render. One such scorer manufactured a whole "cost crossover" finding in the mise Tier 1 bench before a pre-registered tripwire caught it (2026-09-23, dot-claude-febami). Before trusting any tally, count the image and document blocks it saw and check what it charged for each. The `usage` fields above avoid this, because the API has already priced the blocks.

### Checking the parser still fits — `deglacer --doctor`

The schema moves with CC releases and a drifted parser does not raise; it quietly reports different numbers. `deglacer --doctor FILE` reports lines read, bad-JSON and non-object lines, entry-type counts, requests vs assistant entries, and duplicates collapsed — then renders findings and **exits 1 if anything is flagged**, so it works in a pipeline.

The load-bearing one is the dedupe count. **Zero duplicates collapsed on a transcript of any size means the key has stopped matching and every total is inflated** — that is the exact failure above, and the check exists because it went unnoticed for seven weeks. Run it before trusting numbers from an unfamiliar session or after a CC upgrade. Swept over 120 real sessions it flagged 8, all true positives: workflow `journal.jsonl` files (a different format — `started`/`result`, no conversation) and genuinely abandoned sessions.

### summary entries (minimal)

```json
{"type": "summary", "leafUuid": "...", "summary": "short text"}
```

No uuid, parentUuid, timestamp, version, or sessionId. Three fields only.

### system entries

`.subtype` discriminates:
- `turn_duration`: `{durationMs, messageCount}`
- `api_error`: `{error: {status, headers, requestID}, retryInMs, retryAttempt}`
- `local_command`: `{content: "...", level: "info"}` — slash commands

---

### attachment entries

`.attachment.type` discriminates many subtypes — measured across one 2026-08 session: `total_tokens_reminder` (299), `hook_additional_context` (117), `command_permissions`, `queued_command`, `hook_success`, `edited_text_file`, `hook_cancelled`, `deferred_tools_delta`, `skill_listing`, `ultra_effort_enter`.

**Hook output lives here, and reading it structurally is what makes the read echo-proof.** A `hook_success` attachment carries `{hookEvent, hookName, command, stdout, stderr, exitCode, durationMs, toolUseID}`, so what a SessionStart hook actually printed is:

```bash
jq -r 'select(.type=="attachment" and .attachment.type=="hook_success"
  and .attachment.hookEvent=="SessionStart") | .attachment.stdout' FILE.jsonl
```

Two measured cautions (2026-08-22, the handoff-routing analysis over 6,257 sessions):

- **Never grep the raw file for hook-output markers instead.** Tool results and prose quote hook output freely — one session carried 20 spurious `HANDOFF=` strings in tool results and zero in its actual hook output. A raw grep counts echoes as the real thing; the attachment filter is structural.
- **A resumed session's first SessionStart attachment is the resume-fire**, which skips the briefing by design. Take the first hook whose stdout carries the briefing banner, not `hooks[0]` — the naive choice misread 5 sessions as briefing-blind before this was caught.

## jq Recipes (when deglacer isn't enough)

**Quick schema discovery (do this FIRST, not `head | jq .`):**
```bash
jq -r '.type' FILE.jsonl | sort | uniq -c | sort -rn
```

**Extract human messages** (better: `deglacer --entries --kind human FILE | jq -r .text`, which also renders slash commands as typed):
```bash
jq -r 'select(.type == "user" and (.isMeta | not) and (.toolUseResult | not)
         and (.origin.kind // "") != "task-notification")
  | .message.content
  | if type == "string" then . else ([.[]? | select(.type == "text") | .text] | join("\n")) end
  | select(length > 0 and (startswith("<task-notification>") or startswith("<local-command-")
      or startswith("<bash-stdout>") or startswith("<paseo-system ") or startswith("[Request interrupted")
      or startswith("[sonner opened") or startswith("Base directory for this skill")
      or startswith("This session is being continued") | not))' FILE.jsonl
```
The old recipe here selected on `.permissionMode`, which dropped every slash command and printed SDK turns as raw JSON arrays.

**Extract assistant text (handles multi-block):**
```bash
jq -r 'select(.type == "assistant")
  | [.message.content[]? | select(.type == "text") | .text]
  | select(length > 0) | join("\n")' FILE.jsonl
```

**Extract tool calls:**
```bash
jq -c 'select(.type == "assistant")
  | [.message.content[]? | select(.type == "tool_use")
  | {tool: .name, input_keys: (.input | keys)}]
  | select(length > 0)' FILE.jsonl
```

**Session timeline:**
```bash
jq -c 'select(.type == "user" or .type == "assistant")
  | {ts: .timestamp, type, model: .message.model?}' FILE.jsonl
```

**Token usage per turn:**
```bash
jq -c 'select(.type == "assistant") | .message.usage
  | {in: (.input_tokens + .cache_creation_input_tokens + .cache_read_input_tokens),
     out: .output_tokens}' FILE.jsonl
```

**Find sessions mentioning a term:**
```bash
# Prefer: deglacer --find "term" (recent window, prints its scope)
# Else:   rg -li -F 'term' ~/.claude/projects -g '*.jsonl' (all history, unranked)
# Raw jq fallback:
for f in ~/.claude/projects/*/*.jsonl; do
  if jq -e 'select(.type == "user" and (.message.content | type) == "string"
    and (.message.content | test("term"; "i")))' "$f" >/dev/null 2>&1; then
    echo "$f"
  fi
done
```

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
| Treat any search result list as exhaustive | Every tool here is capped or scoped — `deglacer --find` at 200 sessions / 10 hits, `rg` at whatever you globbed | Read the scope line, re-probe with a rarer term, and say what you searched before claiming absence |

---

## This reference is a floor, not a ceiling

It covers the common cases, not every case. The schema moves with CC releases and nothing announces a new entry type, a renamed field, or a shape that changed — the six types added on 2026-08-22 had all been landing in live transcripts for a while before anyone looked. So when something here doesn't match what you are reading, believe the file and reason from the mechanisms above: discriminate on `.type` first, sample keys before assuming a shape, merge assistant content by `message.id`, and check a count against what was matched before reading a zero as an absence. Then add the row you wished had been here.
