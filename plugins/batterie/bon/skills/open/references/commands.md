# Bon commands — filing, editing and reading items

Read before any bon CLI write in any mode. Bon tracks work as **Outcomes** (desired results) and **Actions** (concrete next steps). No sprints, no story points, no priority levels — just ordering and a clear answer to "what can I work on now?"

## The Brief

Every bon item answers up to five questions. Three are required, two optional:

| Flag | Question | Required |
|------|----------|----------|
| `--why` | Why are we doing this? | Yes |
| `--how` | How will we approach it? | No |
| `--what` | What will we produce? | Yes |
| `--done` | How do we know it's complete? | Yes |
| `--badly` | What would show this went wrong? | No — outcomes, and **the human writes it** |

**`--badly` is the falsifier, and it is not a fifth flag bolted onto a four-field
form** — it restores the half of GTD's first planning phase that bon dropped
(purpose *and principles*). `--done` asks how we know the work is complete, which
a Claude can satisfy by construction and routinely does; `--badly` asks what
would show it went wrong. Those catch different failures, and "met the criteria
but built the wrong thing" is now the more common one.

It only works if the implementer didn't author it. **If you are filing the item,
leave `--badly` absent** — an absent falsifier is an honest, visible gap, while
one you wrote is `--done` in a hat: a test that cannot fail. `/lay-out` asks the
human for it, in their words, verbatim. `/bon-review` checks work against it.
Outcomes only; the CLI nudges if it lands on an action.

`--how` captures approach, strategy, constraints, and sequencing — things that don't belong in `--what` (deliverables) or `--why` (motivation). For simple work, skip it. For anything with technology choices, ordering dependencies, or coordination needs, include it.

**For outcomes:** `--how` is the overall strategy. "Use Redis distributed locks, not file locks. Coordinate with API gateway. Don't modify auth middleware."

**For actions:** `--how` is the specific approach. "Parse the JSONL with streaming reads, not load-all. Test with the 10k-item fixture."

**`bon work` surfaces `--how` as "Approach:" above the step list**, so the executing Claude has strategy context before touching code.

---

## Plans Become Bons

When you'd normally enter plan mode, create bon items instead. A bon hierarchy **replaces** a plan file — it's persistent, trackable, and the next Claude can pick it up.

| Plan mode | Bon |
|-----------|-----|
| Goal/context | `--why` |
| Approach, strategy, constraints | `--how` |
| Steps (ordered) | `--what` (numbered → tactical steps) |
| Success criteria | `--done` |

**The transmutation:**
1. Think through the work as you normally would
2. Create an outcome with `--why` (motivation) and `--how` (strategy)
3. Break into actions with `--how` (approach per step) and `--what` (numbered deliverables)
4. The plan IS the bon hierarchy — no separate document to maintain

**The test:** After creating the bons, could you delete the plan file with no information loss?

---

## The Draw-Up Pattern

**When filing work for a future Claude:**

1. **Add `--how` for complex work** — approach, constraints, things to avoid
2. **Include concrete details** — file paths, API endpoints, error messages
3. **Number steps in `--what`** — these become extractable tactical steps
4. **Define `--done` clearly** — verifiable criteria, not vague "it works"
5. **Name the progenitor** — an item discovered mid-work opens `--why` with where it came from ("Discovered while working bon-A"). Write-once provenance: it never rots, grep finds it, and the genealogy survives without a schema field

**The test:** Could a Claude with zero context execute this from the brief alone?

### Use JSON stdin by default — for `bon new` **and** `bon edit`

**When creating outcomes or actions with `--how`, or with more than 3 numbered steps
in `--what`, use `bon new --json` — not flags.** Flags with backslash continuations
look like they work but produce quoting errors on special characters (quotes, backticks,
parentheses in technical content). JSON stdin eliminates this entire class of failure.

**`bon edit` reads JSON the same way**, and it matters more there, because an edit
rewrites content that already exists. Pipe an object with only the keys you want
changed — everything else is left alone:

```bash
printf '%s' '{"how": "Redis locks. Do not touch auth middleware."}' | bon edit bon-zovili
```

Brief fields work nested under `"brief"` or flat at the top level; an unrecognised key
is an error rather than a silent no-op. `"how": ""` clears the field.

**Annotating an item — appending to `--how` — is its own verb, never a
read-modify-write:**

```bash
bon edit bon-zovili --append-how "UPDATE: blocked on the API rename, resuming after."
printf '%s' '{"append_how": "Text with \"quotes\" survives the pipe."}' | bon edit bon-zovili
```

The same verb exists for every brief field and for a done item's closing note:
`--append-why`, `--append-what`, `--append-done`, and `--append-note` (stored as
`done_note`; done items only). A follow-up to a closing note is
`bon edit ID --append-note "..."`, never a read of `done_note` plus `--note`, which
replaces the whole note: that is how a 1,685-character closing note was lost
on 30 Oct 2026 (bon-jevali).

The append is atomic (sets the field when absent, joins with a blank line when
present). The old recipe — read the field, concatenate in python, write it back
with `--how` — silently REPLACES the field when any step misfires, which is how
a correction once destroyed the accurate half of another session's brief
(dot-claude-vudusu). If you must script other whole-field edits, call bon via
`subprocess.run` with an argument **list** (no shell, so quotes can't be
reinterpreted), and read the field back — intent to encode is not execution
of encoding.

**Repairing a closing note:** `bon done ID --note` refuses to overwrite a note that's
already there, so a note mangled by shell quoting used to be permanent. `bon edit ID
--note "..."` is the way back (done items only; `--note ""` clears).

**The rule:** Pipe JSON to `bon new` for all real work. Flags are only for quick
throwaway stubs: `bon new "Fix typo" --why w --what x --done d -q`

```bash
cat <<'EOF' | bon new -q
{
  "title": "API stays responsive under peak load",
  "parent": "bon-zovili",
  "brief": {
    "why": "Load tests show 5s P99 at 200 RPS — users are dropping off",
    "how": "Redis distributed locks, not file locks. Don't modify auth middleware.",
    "what": "1. Add rate limiter middleware 2. Configure per-endpoint limits 3. Load test at 500 RPS",
    "done": "P99 < 500ms at 500 RPS sustained for 10 minutes"
  }
}
EOF
```

The JSON path honours `title`, `type`, `parent` (or `outcome`), `area`, `waiting_for` and `brief` — brief fields may also be given flat. `waiting_for` (a string or a list) lets an action be born blocked: `"waiting_for": ["bon-abc", "external review"]` creates it already waiting, and it may sit flat or inside `brief` (bon-pidajo — three items were born open when the nested form was silently dropped, 2026-09-14). Any other key is a hard error, never a silent drop — including a structural key such as `title` or `area` placed inside `brief` — the same contract as `bon edit`.

**Standalone actions** — for field reports, one-off fixes, observations — use `type: "action"`:

```bash
cat <<'EOF' | bon new -q
{
  "type": "action",
  "title": "Field Report: OAuth flaky under concurrent load",
  "brief": {
    "why": "Noticed 3 failures in 10 test runs under load",
    "what": "Document the pattern, identify root cause",
    "done": "Either fixed or filed as action under appropriate outcome"
  }
}
EOF
```

### When to Track vs Just Do

| Track in Bon | Just do it |
|-------------|------------|
| Multi-session work | Quick single-step action |
| Work needing handoff to future Claude | Research / exploration |
| Complex outcomes with multiple actions | Trivial fix (typo, config tweak) |
| Anything with approach worth preserving | Side quest done in minutes |

---

## Outcome Language Coaching

Outcomes describe what will be true, not work to be done. The CLI warns on activity-verb titles automatically.

| Activity | Achievement |
|----------|-------------|
| Implement OAuth | Users can authenticate with GitHub |
| Build rate limiter | API stays responsive under peak load |
| Add test coverage | Claudes don't hit surprising edges |

**Don't coach on actions.** Actions *should* be activity language.

---

## Core Commands

```bash
bon init --prefix myproj     # Initialize .bon/ with prefix
bon list                     # Hierarchical view
bon list --ready             # Actions with no blocker
bon list --group-by area     # Cluster by Area of Focus ((ungrouped) last); --area X filters to one

bon show ID                  # Full details including brief
bon show --current           # Active tactical steps
cat <<'EOF' | bon new -q                             # Pipe JSON to stdin (default)
{"title":"...","parent":"...","brief":{"why":"...","how":"...","what":"...","done":"..."}}
EOF
bon new "Quick fix" --why W --what X --done D -q     # Flags: only for one-line stubs
bon done ID                  # Complete (unblocks waiters)
bon done ID --note "reason"  # Complete with context
bon wait ID REASON           # Mark waiting (clears tactical!) — APPENDS to existing blockers, prints the resulting list
bon wait ID REASON --replace # Overwrite ALL blockers with this reason (correcting a stale one)
bon unwait ID                # Clear waiting (or one blocker: bon unwait ID BLOCKER)
bon unwait ID --note "..."   # Record WHY the block lifted (met/abandoned/decided against) — survives as released_note
bon work ID                  # Init tactical from --what
bon work ID "step1" "step2"  # Init with explicit steps
bon work --status            # Current tactical state
bon work --release           # Hand back the claim, KEEP the progress (resume with `bon work ID`)
bon work --clear             # Clear without completing (discards the progress)
bon step                     # Advance to next step
bon step --expect N          # Advance with CAS guard — refuses if the board moved (use the printed N)
bon step --skip "reason"     # Skip current step
bon step --no-complete       # Final step: don't auto-complete
bon edit ID --title/--why/--how/--what/--done/--note/--order  # Edit fields
printf '%s' '{"how":"..."}' | bon edit ID    # JSON stdin — only the keys present change
bon edit ID --how ""         # Clear how field
bon edit ID --note "..."     # Repair a closing note (done items only)
bon edit ID --append-how "..."   # Add to a field atomically (also --append-why/-what/-done)
bon edit ID --append-note "..."  # Add a follow-up to a done item's closing note
bon edit ID --parent NEW     # Move action to another outcome ('none' = standalone)
bon convert ID               # Action → outcome, or outcome → standalone action
bon convert ID --outcome P   # Outcome → action under P (demote + re-home in one move)
bon restore ID               # An item vanished from a JSONL board? Bring it back from git history — never hand-edit items.jsonl
bon move ID --to REPO        # Move to another repo's board (path or ~/repos name);
                             # filed where you're cd'd ≠ where it belongs — move is cheap

bon status                   # Overview counts
```

All commands support `--json` for output. `bon new` reads JSON from piped stdin by default — no flag needed. `bon new` supports `-q` (quiet, prints ID only).

---

## JSON Field Reference

**`bon show ACTION --json`** returns:
```json
{
  "id": "bon-muvuri", "type": "action", "title": "...",
  "brief": { "why": "...", "how": "...", "what": "...", "done": "..." },
  "status": "open", "parent": "bon-zovili",
  "waiting_for": null, "tactical": { "steps": [...], "current": 0, "session": "..." }
}
```

`how` is `null` in JSON output when not set. Absent from stored data when not provided.

**Field-name mapping:**

| Instead of | Use |
|---|---|
| `item["why"]` | `item["brief"]["why"]` |
| `item["how"]` | `item["brief"]["how"]` |
| `item["done"]` | `item["brief"]["done"]` (not `item["done_at"]`) |
| `item["parent_id"]` | `item["parent"]` |
| `item["note"]` | `item["done_note"]` (the closing note) |

**JSON shape contract:**
- `bon list --json` → `{"outcomes": [...], "standalone": [...]}`
- `bon show ID --json` → single object (use `.field` not `.[0].field`)

---

## Quick Corrections

| What you typed | Use instead | Why |
|---|---|---|
| `bon add "title"` | `bon new "title"` | `add` isn't a command |
| `bon work OUTCOME_ID` | Pick an action | `work` is for actions only |
| `bon step` (at session start) | `bon show --current` first | Check for active tactical |
| `bon done ID --resolution "text"` | `bon done ID --note "text"` | `--resolution` doesn't exist |
| Recreate item under new outcome | `bon edit ID --parent NEW` | Re-parenting is one edit, not a copy-and-close dance |

### Shell Escaping

**For creating items:** Pipe JSON to `bon new` with a heredoc for anything with special
characters (quotes, backticks, parentheses). Flags are only for quick stubs.

**For reading items:** When piping `bon --json` output through inline python, use `python3 -c` (script as an argument) — **not** a heredoc:

```bash
bon list --json | python3 -c "
import json, sys
data = json.load(sys.stdin)
for o in data['outcomes']:
    if o['status'] != 'done':
        print(o['id'])
"
```

`python3 -c '…'` keeps stdin pointed at the pipe. `bon list --json | python3 <<'PYEOF' … PYEOF` is **broken**: the heredoc claims stdin, so python reads its *script* from there and the piped JSON never arrives — `json.load(sys.stdin)` then reads empty and raises. (If a heredoc is unavoidable, write the JSON to a file first and `json.load(open(path))`.)

### Creating Multiple Items

Create sequentially, not in parallel tool calls: if one fails, Claude Code cancels all its sibling calls. Pipe JSON to `bon new` for each item, one heredoc each, so nothing needs escaping.
