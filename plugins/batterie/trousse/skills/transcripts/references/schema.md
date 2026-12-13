# The CC session JSONL schema, in depth

Read this when `deglacer` doesn't answer the question and you are about to read the raw file: field shapes, the dragons, token and cost accounting, error and refusal records, the request log. Loaded from the transcripts skill (`../SKILL.md`), whose entry-type table is the index into this file. Counts and dates beside a claim say when it was measured; the schema moves with CC releases, so re-measure before trusting an old count.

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
    "stop_reason": "tool_use" | "end_turn" | "stop_sequence" | "refusal" | null,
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

**DRAGON: `stop_reason` is null in older sessions** (pre-v2.1.79), and on the partial entries of a streamed response. All history to 13 Dec 2026, 928,185 assistant entries: `tool_use` 491,785, null 388,005, `end_turn` 46,211, `stop_sequence` 2,047, `refusal` 137 (see "Refusal records" below).

**`requestId` is the one billing-lane handle that reaches all history.** Until CC ~2.1.327 nothing in the JSONL recorded the provider (newer sessions carry `api-request-route` entries; see "The request log" below), and model ids are *identical* across providers — a `claude-opus-5` turn looks the same whether the Anthropic API or Vertex served it. But **Vertex stamps `requestId` as `req_vrtx_…`** while everything else uses a bare `req_…`, so that one prefix splits any historical usage or cost analysis by lane. `deglacer.billing_lane(entry)` returns `'vertex' | 'other' | None`, and `--stats` reports the split.

Measured 2026-08-26 over 6,347 sessions and ~499k assistant entries: exactly those two shapes, no third. Five things to hold, four of them learned the hard way:

- **`'other'`, not `'anthropic-api'`.** This corpus contains no Bedrock or Foundry traffic, so what those stamp is unmeasured. On an estate that uses them, a bare `req_` may not mean the Anthropic API.
- **Count distinct `requestId`s, not entries.** CC streams one response across several entries sharing a `message.id` *and* a `requestId`; counting lines reports three requests where one was made.
- **No `requestId` is not a lane.** Local and synthetic responses (`model: "<synthetic>"`) carry none — that means no API request was made, not that some other provider served it. ~2,600 such entries in this corpus.
- **The repo is NOT a proxy for the lane, however much it looks like one.** Tempting control, and it fails: the three repos here carrying gitignored Vertex billing pins measure 0%, 31% and 73% Vertex, because the pins landed only days before the census and different wrappers get used in the same directory. Ground truth comes from `claude-whoami` (which names the route *and* the transcript) or from a probe against the provider, not from `cwd`.
- **Don't `grep` the raw file for `req_vrtx_`** — the anti-pattern table's echo-hit warning bites here specifically. A session that merely *discusses* Vertex has the string all over its tool results: searching for it during this very investigation returned the session doing the searching. Read `requestId` on `assistant` entries structurally.

### API errors and usage-limit hits

**An error the user saw is an `assistant` entry with `isApiErrorMessage: true`, written by CC, not the model.** Its `message.model` is `"<synthetic>"` (1,446 of 1,446, all history to 13 Dec 2026) and its text is the line the user saw. `system` entries of subtype `api_error` (501) are retries in flight; this entry is the error that stuck.

| Key | Present | Values seen |
|---|---|---|
| `error` | 1,440 | `authentication_failed` 463, `invalid_request` 424, `unknown` 251, `rate_limit` 231, `model_not_found` 42, `server_error` 21, `billing_error` 8. The 6 without it are old and carry `apiError` instead (e.g. `max_output_tokens`) |
| `apiErrorStatus` | 450 | HTTP status: 429 214, 404 175, 403 25, 400 20, 401 13, 529 2, 500 1 |
| `requestId` | 310 | Only when a request reached the API; a local failure ("Not logged in") has none |
| `errorDetails` | 147 | The raw error JSON, on older shapes |
| `quotaLimits` | 56, all `rate_limit` | `{status, resetsAt (epoch seconds), rateLimitType, overageStatus, overageDisabledReason, isUsingOverage, unifiedRateLimitFallbackAvailable}`. Seen so far: `rateLimitType` only `five_hour`; `overageDisabledReason` `org_level_disabled` 42, `out_of_credits` 8, `group_zero_credit_limit` 6 |
| newer extras | a few | `perTurnEffort`, `failedResponseHadNoToolCall`, `resendCannotCure`; `refusedMessageId` / `refusingModel` / `madeBy` when a refusal caused the error |

**The text says which limit it was**, because `error: "rate_limit"` covers all of them: "You've hit your session limit · resets 5pm (Europe/London)" or "You've hit your limit · resets …" (the five-hour window), "You're out of usage credits" (106), "You've hit your org's monthly spend limit" (33), "You've reached your Fable limit" (7), "You're out of extra usage · resets …", "You've hit your monthly spend limit", and plain "API Error: Rate limit reached" (6). Other common texts: "Not logged in · Please run /login" (`authentication_failed`, 406), "Prompt is too long" (`invalid_request`, 178).

**Hits are not episodes.** A loop that retries every half hour logs a hit each time: the 231 `rate_limit` hits collapse to 63 episodes when grouped on session and reset, and one session alone logged 101 retries against "out of usage credits". Every hit across history, as episodes:

```bash
rg -l -0 '"error":"rate_limit"' ~/.claude/projects -g '*.jsonl' | xargs -0 jq -c '
  select(.type=="assistant" and .isApiErrorMessage and .error=="rate_limit")
  | {session: .sessionId, ts: .timestamp, resets: .quotaLimits.resetsAt,
     text: ([.message.content[]? | .text? // empty] | first)}' \
| jq -s 'group_by([.session, (.resets // .text)])
         | map({session: .[0].session, first: .[0].ts, hits: length, text: .[0].text})'
```

`rg` is only a prefilter (it also matches files that quote the string); the `select` is the structural check. Older hits have no `quotaLimits`, so they group on their text, whose "resets 5pm" names the window. Within one session, `deglacer --entries --kind assistant FILE | jq 'select(.isApiErrorMessage) | {ts, error, apiErrorStatus, text}'` does the same with the text already extracted. Diagnosing *why* a limit was hit (where the tokens went) is the `tare` skill's job where installed; this section is only the record's shape.

### Refusal records

**A refusal on current CC leaves two records that share a `requestId`, and a mid-response stop leaves a third kind.** Counts are all history to 13 Dec 2026.

1. **A `system` entry, subtype `model_refusal_fallback` or `model_refusal_no_fallback`** (20 and 30, first seen Jun 2026). `fallback` means CC swapped model and retried (`fallbackModel`, `direction: "retry"`, and on newer CC `scope: "session"`); `no_fallback` means the session paused. Keys: `requestId`, `apiRefusalCategory` (`cyber` 39, `bio` 1, `reasoning_extraction` 1, absent on the 9 earliest), `apiRefusalExplanation`, `refusedUserMessageUuid` (the human turn that was refused), `originalModel`, `retractedMessageUuids`, `trigger`, `level: "warning"`, and `content` (the banner the user saw).
2. **An `assistant` entry with `stop_reason: "refusal"`** (137). Either the real model's own partial response, or a `"<synthetic>"` one (66) carrying `isApiErrorMessage`, `error: "invalid_request"` and the text "API Error: <Model>'s safeguards flagged this message…".

3. **A stop mid-response, with no `requestId` of its own** (CC 2.1.31x+, from Oct 2026). A safety classifier halts a response partway and CC retries once: a `system` entry of subtype `informational` whose `content` reads "<Model>'s safeguards stopped the response above · continuing once with that noted" (6 across history), then an `isMeta` user entry carrying `refusedMessageId` that tells the model what happened (7). It has no category. If the retry is refused too, records 1 and 2 follow. A fresh probe found one of these on 13 Dec that the `model_refusal` filter alone missed.

Older refusals have only the second kind, and the oldest show just an error text, "API Error: Claude Code is unable to respond to this request… Usage Policy" (29), sometimes with no `requestId`. Every refusal with its ids, across history:

```bash
rg -l -0 '"subtype":"model_refusal' ~/.claude/projects -g '*.jsonl' | xargs -0 jq -c '
  select(.type=="system" and (.subtype | startswith("model_refusal")))
  | {session: .sessionId, ts: .timestamp, subtype, requestId, apiRefusalCategory,
     originalModel, fallbackModel, refusedUserMessageUuid}'
```

Then add `select(.type=="assistant" and .message.stop_reason=="refusal")` for the sessions older than the system record, and `select(.refusedMessageId)` for the mid-response stops. **When you glob more than one projects root, resolve symlinks first**: a second Claude home whose `projects` links to `~/.claude/projects` doubles every count (`realpath` the files, or let `rg` walk one root, since it doesn't follow links).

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

### Which cache TTL a request ran on

**`message.usage.cache_creation` splits the cache write by TTL**, and which half is non-zero is how you tell which TTL that request wrote on: `{ephemeral_1h_input_tokens, ephemeral_5m_input_tokens}`, summing to `cache_creation_input_tokens` (457 of 457 entries checked in one session). It is present on 926,664 of 928,185 assistant entries across history. A request that wrote nothing has both at zero and says nothing about its TTL; on CC 2.1.30x+ its `api-request` line still does (`cacheControl[].value.ttl`, where an absent `ttl` is the 5-minute default).

**Main conversation and subagents behave differently, so split them.** A subagent's transcript is its own file, `<session>/subagents/agent-<id>.jsonl`, and every entry in it carries `isSidechain: true` and an `agentId`; its `api-request` rows carry a `querySource` of `agent:builtin:<type>` or `agent:custom:<name>`, against `repl_main_thread` or `sdk` for the main thread. CC chooses the TTL, and it is set separately for the two: the `promptCacheTtl` and `subagentPromptCacheTtl` settings keys, or `CLAUDE_CODE_PROMPT_CACHE_TTL` (CC's docs, read 27 Aug 2026, gave the default as 1 hour on a Claude subscription within its limits and 5 minutes on an API key, Bedrock, Vertex or Foundry; re-read them before relying on that). Requests per lane and TTL for one session and its subagents:

```bash
S=~/.claude/projects/<encoded-cwd>/<session-uuid>      # the .jsonl path without its extension
jq -r 'select(.type=="assistant" and .requestId and .message.usage.cache_creation)
  | .message.usage.cache_creation as $c
  | [(if .isSidechain then "subagent" else "main" end),
     (if $c.ephemeral_1h_input_tokens > 0 then "1h"
      elif $c.ephemeral_5m_input_tokens > 0 then "5m" else "no-write" end),
     .requestId] | @tsv' "$S.jsonl" "$S"/subagents/*.jsonl | sort -u | cut -f1,2 | sort | uniq -c
```

`sort -u` on the request id is the per-request dedupe (input and cache figures are stable within a request; only output streams). Two traps. **TTL is a property of each request, not of the session**: a reload or a billing-route change mid-session moves it, so never label a session by its first request. **And cache reads are nearly all of real input**: in one 13 Dec session, 62.7M of 63.1M input tokens were `cache_read_input_tokens`, so a cost estimate from `input_tokens` alone is wrong by orders of magnitude. Whether a 1-hour TTL pays is a question about one estate's traffic and current prices; work it out from these fields when asked rather than quoting an old verdict.

### What the session cost, by CC's own account — `cost-state`

**`cost-state` is CC's own running bill for the session**, so it answers "what did this cost" without the token arithmetic above. No `timestamp`, no `uuid`. Keys: `totalCostUSD`, `modelUsage` (keyed by model id, with `[1m]` variants as separate keys; each value `{inputTokens, outputTokens, cacheReadInputTokens, cacheCreationInputTokens, webSearchRequests, costUSD}`, plus `thinkingTokens` and `cacheCreationEphemeral1hInputTokens` / `…5mInputTokens` on newer CC), `hasUnknownModelCost`, `totalAPIDuration`, `totalAPIDurationWithoutRetries`, `totalToolDuration`, `totalDuration`, `totalLinesAdded`, `totalLinesRemoved`, `startTime` (epoch ms), `sessionId`. **`deglacer --stats FILE` prints it**, scope included.

Measured 13 Dec 2026 over tube's 11,040 main transcripts: 3,262 carry it, first seen Aug 2026; of main sessions started since 1 Oct 2026, 2,142 of 2,154. **Never in a subagent file.** A live session may not have one yet. Vertex-lane sessions populate it, and on two `claude -p` runs `totalCostUSD` matched the stream's `total_cost_usd` to the last digit (28 Sep 2026).

```bash
jq -c 'select(.type=="cost-state")' FILE.jsonl | tail -1 \
  | jq '{totalCostUSD, hasUnknownModelCost, byModel: (.modelUsage | map_values(.costUSD))}'
```

Three traps, each a way to quote a confidently wrong number:

1. **It is the whole session, not a task, and a continuation carries its parent's spend** (see "Resumed, continued and forked sessions"; a plain `--resume` of the same id is unmeasured). It includes subagents and side calls that appear in no transcript: on six sessions measured, its output tokens exceeded main plus subagent transcripts by 1 to 5%. A session that did five things has one total.
2. **Take the last entry; never sum them.** CC rewrites it as the session runs: 537 files carry two or more distinct entries, and the totals only grow (3,261 of 3,262 files). Most repeats are byte-identical.
3. **`hasUnknownModelCost: true` means the total is short** (CC met a model it could not price). False on all 4,111 entries so far; if you ever see it true, don't quote the total.

### Resumed, continued and forked sessions: the same lines in two files

**A session continued, resumed into a new id or forked gets a new file that replays the earlier one's lines**, so anything you total across files can count that history twice. Measured 13 Dec 2026 on tube: 51 pairs of different session ids sharing entries, up to 287 shared entries in a pair (dated Dec 2025 to Oct 2026).

- **A replayed line keeps `uuid`, `parentUuid`, `requestId`, `message.id` and `timestamp`.** Only `sessionId` is rewritten to the new session's id. `sessionKind` sometimes differs too, but only because one side was a background (`bg`) session, so it marks nothing. **No field inside the new file marks a line as replayed**: the tell is that its `uuid` also appears in another file. The old file sometimes carries a `continued-in` entry naming the new id (3 across history).
- **Tokens double per file.** `deglacer --stats` on a continuation counts the replayed requests as its own: one continuation on tube carried 289,895 replayed output tokens against 48,049 of its own. To total across sessions, read every file's entries together and dedupe by `requestId` once, across files as well as within them.
- **`cost-state` carries the earlier session's spend forward.** The continuation keeps the original's `startTime` and its `totalCostUSD` includes the original's: $314.64 in the first file, $381.89 in its continuation (Sep 2026). To total cost across sessions, group the last `cost-state` of each file by `startTime` and take the largest in each group:

```bash
for f in FILES…; do jq -c 'select(.type=="cost-state") | {startTime, totalCostUSD}' "$f" | tail -1; done \
  | jq -s 'group_by(.startTime) | map(max_by(.totalCostUSD).totalCostUSD) | add'
```

- **`deglacer --search` indexes a replayed turn once** (0.8.0): matched on its `uuid` or `message.id`, kept under whichever session was indexed first. Two copies of one session under two paths (a Mac and a tube tree) share a session id and were already one result.

### Checking the parser still fits — `deglacer --doctor`

The schema moves with CC releases and a drifted parser does not raise; it quietly reports different numbers. `deglacer --doctor FILE` reports lines read, bad-JSON and non-object lines, entry-type counts, requests vs assistant entries, and duplicates collapsed — then renders findings and **exits 1 if anything is flagged**, so it works in a pipeline.

The load-bearing one is the dedupe count. **Zero duplicates collapsed on a transcript of any size means the key has stopped matching and every total is inflated** — that is the exact failure above, and the check exists because it went unnoticed for seven weeks. Run it before trusting numbers from an unfamiliar session or after a CC upgrade. Swept over 120 real sessions it flagged 8, all true positives: workflow `journal.jsonl` files (a different format — `started`/`result`, no conversation) and genuinely abandoned sessions.

### summary entries (minimal)

```json
{"type": "summary", "leafUuid": "...", "summary": "short text"}
```

No uuid, parentUuid, timestamp, version, or sessionId. Three fields only.

### system entries

`.subtype` discriminates. Counts are all history to 13 Dec 2026:
- `turn_duration` (21,003): `{durationMs, messageCount}`
- `stop_hook_summary` (8,346): what the Stop hooks did: `hookCount`, `hookInfos`, `hookErrors`, `failedHookErrorIndexes`, `preventedContinuation`, `stopReason`, `hookAdditionalContext`
- `away_summary` (4,476): the recap shown on return, in `content`
- `local_command` (559): `{content: "...", level: "info"}` — slash commands
- `api_error` (501): `{error: {status, headers, requestID}, retryInMs, retryAttempt}` — a retry in flight; the error that stuck is an `assistant` entry (above)
- `scheduled_task_fire` (447): `cron`, `cronKind`, `prompt`, `taskId`, `taskKind`
- `microcompact_boundary` (173) and `compact_boundary` (46): `microcompactMetadata` / `compactMetadata`; the compaction points
- `informational` (99): `content`, `level`
- `model_refusal_no_fallback` (30) and `model_refusal_fallback` (20): see "Refusal records"
- `bridge_status` (27): Remote Control status, with a `url`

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

### The request log — `api-request` and its family (CC 2.1.30x+, from Oct 2026)

**Newer transcripts record each API request CC sent, compressed against the one before**, which makes them the record of what a session was actually told. Counts are all history to 13 Dec 2026 (2,806 files carry them, first seen 16 Oct 2026):

| Type | Keys | What it is |
|---|---|---|
| `api-request` (49,616) | `id`, `base`, `keep`, `tail`, `params`, `querySource`, `cacheControl`, `shapeHash`, `requestDigest`, `thread`, `timestamp`, `version`; `agentId` in subagent files | One per request. `id` is a local uuid, not the `requestId`; `base` is the previous request's `id`, `keep` how many of its messages were kept, `tail` the hashes of the messages added. `params` holds `model`, `betas`, `max_tokens`, `thinking`, `output_config` (effort), `context_management`, `speed`. The `assistant` entries that follow it in the file carry its `requestId`; nothing else links the two |
| `api-request-blob` (46,084) | `hash`, `message` (`{role, content}`), `sessionId`; `agentId` in subagent files | The text of a message the transcript doesn't otherwise hold, by hash: system-prompt blocks (role `system`, 30,644), and the injected instructions (role `user`). No timestamp |
| `api-request-shape` (3,260) | `shape` (`{system: [blocks], tools: [definitions]}`), `shapeHash`, `timestamp`, `version` | The system prompt and tool list sent, written when they change |
| `api-request-route` (3,284, CC ~2.1.327+) | `provider`, `credential` | The billing route: `anthropic/login`, `vertex/cloud`, or `unrecorded/unrecorded`. Written repeatedly, not once per request, in the sessions measured. It agreed with the `requestId` prefix in every session that had both (154) |
| `session-owner` (5,372) | `accountUuid`, `organizationUuid`, `via` (e.g. `login`, sometimes absent) | Which account and organisation the session ran as |
| `tools-used` (2,028) | `tools` (names) | The running list of tools the session has called |

Which instruction files (CLAUDE.md, rules, memory) a session was given, in load order:

```bash
jq -r 'select(.type=="api-request-blob" and .message.role=="user") | .message.content
  | (if type=="string" then . else map(.text? // "") | join("\n") end)
  | scan("Contents of (\\S+) \\(") | .[0]' FILE.jsonl | awk '!seen[$0]++'
```

The system prompt and tool list it was sent: `jq -c 'select(.type=="api-request-shape") | {ts: .timestamp, tools: [.shape.tools[].name]}' FILE.jsonl`, and `.shape.system[].text` for the prompt itself. `deglacer --entries` passes a blob's `message` through raw, so a term search over `--entries` sees blob text too.

### Other entry types, seen rarely

Measured 13 Dec 2026, with no deeper reading yet: `agent-setting` (`agentSetting`, the `--agent` a session runs as, 2,801), `file-history-delta` (one tracked file's backup, beside `file-history-snapshot`, 799), `frame-link` (an artifact published from the session: `frameUrl`, `path`, `title`, 347), `worktree-state` (`worktreeSession`, 114), `fork-context-ref` (a forked subagent's pointer to its parent: `parentSessionId`, `parentLastUuid`, `contextLength`, 28), `continued-in` (`continuedInSessionId`, 3), `relocated` (`relocatedCwd`, 2), `repl-mode`, `history-suppression` (`cause`, e.g. `restored_owner_mismatch`), `artifact-comment-monitor` and `artifact-autoreact-ledger`. `started`, `result` and `launched` lines belong to workflow `journal.jsonl` files, a different format with no conversation in it.

## When `--entries` isn't enough: jq recipes

**Quick schema discovery** — `deglacer --meta FILE` first (it carries a census of kinds and tools); else, and never `head | jq .`:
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
# Prefer: deglacer --search term (ranked, every indexed session)
# Else:   rg -li -F 'term' ~/.claude/projects -g '*.jsonl' (all history, raw bytes, unranked)
# Raw jq fallback:
for f in ~/.claude/projects/*/*.jsonl; do
  if jq -e 'select(.type == "user" and (.message.content | type) == "string"
    and (.message.content | test("term"; "i")))' "$f" >/dev/null 2>&1; then
    echo "$f"
  fi
done
```
