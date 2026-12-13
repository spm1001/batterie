# Board mode — a session launched in a repo or project

The ritual for a session that starts inside a work home with a bon board: orient on the handoffs and the board, then draw down the next action. SKILL.md chose this mode; `/open TARGET` (roaming, below) runs the same ritual against another repo.

## Session Start Ritual

The session-start hook provides orientation automatically (handoff, outcomes, suggested items). Your job is the LLM-mediated work the hook can't do.

The hook output may be truncated in the system-reminder preview. When you see "Output too large ... Full output saved to: {path}", Read that file — the handoff (including "For Claudes to come") is likely past the truncation point.

### 0. The First Reply

Many sessions launch with the user's first message already typed, so the first reply orients on that message, not on whatever the hook printed. A good one reads like this:

- **Line one names the site and how you found it**: "Site: mit-kg lantern room (newest handoff mentioning Lantern, 22 Oct)", "Site: bon (launched here)". The site is the repo or room where the work lives. Write step 3's breadcrumb for it as soon as it is settled, because `/close` reads that breadcrumb to file the handoff (`HANDOFF_DIR_SOURCE=oriented:…`); without one, a session launched at `~` files into the office diary, `~/.bon/handoffs`, however much it worked on one subject.
- **Then play the brief back in two or three lines**: the job, and what done looks like, for the user to correct before work starts.
- **Ask only when the brief is thin or two homes tie.** Otherwise infer, state and proceed. A tie is the one case to ask about, because orienting on the wrong board fails silently.
- **A topic ask** inside a work home ("/open on the budget work", "pick up the Tube work", "somewhere we did X") is topic mode: read `topic-mode.md` first, find where the subject lives, then run this ritual on *that* board. (Outside a work home it is the front door's.)
- **Unclosed sessions.** When the hook prints them (a repo launch shows only this repo's: last week's sessions here with no handoff, not running), name them with their `cd … && claude --resume` lines, because they are loose ends the user cannot otherwise see. Never resume, summarise into a handoff or close one without the user's word: whether it holds anything is theirs to judge. A spent one leaves the list with the `--dismiss ID8` command the block prints; to clear a batch, `front-door.md` step 7's procedure works here too.

In a repo launch the site is the repo, line one is short, and steps 1–6 follow.

**A work home with no board** (a project folder or repo without `.bon/`) still runs this file: sweep its handoffs and read its `understanding.md` if it has them (step 1), skip the board steps (2, 3's hierarchy, 5), still write the breadcrumb, and say in line one that there is no board. Candidates in a swept handoff then have nowhere to mint: name them to the user rather than dropping them.

### 1. Sweep and Synthesize Knowledge

**The sweep replaces latest-wins** (bon-supuko). The hook emits every handoff whose LEDGER.md line is still unticked, one `UNPROCESSED=<path>` line each, oldest first — and, in a ledgered dir, every handoff file NO ledger line mentions at all, annotated `[no ledger line — process, then ADD a ticked line for it]`. That annotation means some close never registered the file (an older plugin's close, a forgotten append, a hand-dropped file): process it identically, then ADD a fresh ticked line for it rather than editing one — without this, one coexisting unticked line would make that file permanently unreachable. Process ALL of them, not just the newest — two interleaved closes in a shared repo used to silently drop the older one: its For-Claudes-to-come never synthesised, its Candidates never minted, nothing said so. When no `UNPROCESSED=` lines appear (no ledger yet, or all ticked), process just the `HANDOFF=` file — that is the latest-wins fallback, and it stays correct for repos that haven't adopted a ledger. A launch outside any work home has no `HANDOFF=` and nothing to sweep: it is front-door mode, not this file.

For EACH unprocessed handoff, oldest first:

1. Read the project's `understanding.md` — the session-start hook resolves and prints its path as `UNDERSTANDING=<path>` (a visible root/nearest-room copy if the repo uses the visible convention, else `.bon/understanding.md`). Read *that* path (once is enough for the whole sweep).
2. Read the handoff's `## For Claudes to come` section, when present
3. **Rewrite** that same `understanding.md` (the resolved path — not blindly `.bon/`) — integrate the new knowledge, make salience judgments, restructure where needed. Don't append. In a multi-handoff sweep, integrate as you go — a later handoff may supersede an earlier one's framing, and processing in write order is what lets you see that happen.
4. Mint its Candidates (step 2 below), then **tick its ledger line**: edit `- [ ]` to `- [x]` and append `(processed YYYY-MM-DD)` — the generalisation of the candidates `(minted YYYY-MM-DD)` heading-edit. An unticked line is a handoff the next session will re-process; a ticked line without the processing done is a dropped baton. Tick AFTER the work, never before.

This synthesis is onboarding. Integrating new knowledge into an existing document forces you to read the existing understanding, find where the new insight fits, and rewrite with judgment. By the time you're done, you know the project — not just the words on the page.

> **Note — `understanding.md` has two authors.** `/open` *maintains* it (synthesizing each handoff's durable knowledge, as above); `/lay-out` *seeds* it with architectural framing when planning multi-session work (`/lay-out` Phase 2). Same file, two roles — don't clobber plan-seeded framing during synthesis; integrate around it.

The handoff stays on disk — never delete it. Not every handoff has a compost zone; when absent, skip this step.

**Transition:** If `.bon/contributions/` contains files, process those the same way (read, integrate into understanding.md, delete the contribution files). This path is being retired.

### 2. Mint Pending Candidates

Any swept handoff (step 1's loop — not only the newest) may carry a `### Candidates` section — board mutations proposed by a session that could see the board but couldn't reach a writer (candidate mode; the live case is a Cowork close). They are proposals, not tracked work: mint them now, or they're lost. When the handoff has no such section — the common case — skip this step for that file.

For each candidate, run the matching verb, tagging where it came from so provenance survives:

- **NEW** → `bon new` (JSON stdin); add its origin to the brief, e.g. `"(candidate from Cowork session local_7c379a74, 2026-06-10)"`
- **DONE** → `bon done ID --note "…"`
- **EDIT** → `bon edit ID …`

Mint deliberately, not on autopilot: if a candidate is stale, already done, or wrong, drop it and say so to the user — a conscious drop is a real decision; an unnoticed one is the leak this step exists to close. Two worked examples predate the spec and carry their candidates as an "Opportunities — bon candidates" prose list rather than a `### Candidates` heading — treat that shape as candidates too (citations: `docs/HANDOFF-CONTRACT.md`).

**Then mark them minted**, so a re-open doesn't double-mint: edit the handoff's candidate heading to `### Candidates (minted YYYY-MM-DD)`. This is the step that re-syncs the board with the handoffs — it's what cures "where do I pick up".

**And adopt the file when its candidates belong to another board.** A candidate-mode handoff lands on whatever mount its session had, which isn't always the board that owns the work. When the board you just minted on is a different repo, move the handoff into that repo's handoffs dir in the same change (updating any ledger line that links it) — the board item and its artefact travel together. Minting the item while leaving the file behind lets it drift into another room's briefing: the 2026-08-04 Cowork hello wrote a mit-commons handoff to the notes root, its candidate was minted on the mit-commons board five days later, and the stranded file was then served as the baton to an unrelated notes session.

### 3. Present Hierarchy

**On a JSONL board, refresh its truth first — one fetch per session, here** (bon-wevodu). The board is a local file, so a behind-origin clone renders a stale hierarchy and lets you file duplicates against it (the passe-partout twin was filed exactly this way — the duplicate-check ran clean against a stale clone).

```bash
git fetch -q origin 2>/dev/null
behind=$(git rev-list --count HEAD..@{u} -- .bon/items.jsonl 2>/dev/null || echo 0)
```

If `behind` is greater than 0, say so in the orientation ("board is N commits behind origin") and bring it current with `git pull --ff-only` when the working tree is clean. One boundary, phrased by mechanism: the fetch touches only the remote-tracking ref, but a pull is a branch write — so in a repo whose git writes belong to a robot (an auto-committing sync agent; such boards carry `off` in `.bon/sync` for the same reason), stop at the warning and let the robot carry the merge. After this fetch, `bon new`'s own staleness check (which compares against the tracking ref without network) stays honest for the rest of the session.

Show the full picture — outcomes with progress and their actions — **as text in your response** (not via Bash, which collapses behind Ctrl+O).

Run `bon list`, capture to a temp file, Read and output:
```bash
OUT=$(mktemp "${TMPDIR:-/tmp}/bon-hierarchy.XXXXXX"); bon list > "$OUT"; echo "$OUT"
```

**The X's stay at the end, which is why there is no `.txt`.** macOS's BSD `mktemp` only randomises a run of X's at the very end of the template. With a suffix after them it creates the file at the literal path and exits 0, so the guard below silently becomes the fixed shared path it exists to prevent. Then it compounds: the literal file persists, every later call exits 1 with an empty string, and `bon list > ""` hands the next Claude a blank path. GNU `mktemp` accepts the suffix, so this was invisible from Linux. `TMPDIR` is per-user on macOS, which makes the path collision-proof by construction as well as by randomness. (A family user's fix, f359706 on their fork, 27 Aug. It had nowhere to land until 2026-09-23.)

Read the path it echoes. The path must be unique per session: a fixed
`/tmp/bon-hierarchy.txt` is shared by every concurrent `/open`, and on
2026-07-26 one session overwrote another's capture seconds before its Read —
the second session was one unnoticed glance from presenting a different repo's
board as its own (bon-potipe). Wrong-board orientation fails silently, so the
collision-proof path is the whole guard.

**Then declare the orientation** (bon-lateje). The estate's launch pattern has moved: sessions start in a high-level folder and `/open REPONAME` orients against a repo, but the statusline shows the directory the process was launched in — so a session working `mit-kg` reads as sitting in `~`. The dissolve is not to track the session but to have it *declare*, here, at the moment it commits to a board:

```bash
mkdir -p ~/.claude/state/oriented
printf '%s %s\n' "$CLAUDE_PID" "/absolute/path/of/the/repo/you/just/oriented/on" \
  > ~/.claude/state/oriented/"$CLAUDE_CODE_SESSION_ID"
```

Write it on **every** `/open`, not only a roaming one. A session that roams to another repo and later comes back would otherwise leave a breadcrumb still naming where it went, and the statusline would confidently show the wrong repo — which is the exact failure the card exists to prevent. Overwriting on every orientation keeps the file true by construction; when it names the launch dir the statusline draws nothing, so the plain in-repo case looks precisely as it does today.

**And the breadcrumb follows the DRAW-DOWN, not only the `/open`** (bon-monevu; Sameer's call, 2026-09-01). When you `bon work` a card whose board is not the one you declared here, write the breadcrumb again for that board — same command, new path. The case that decided it: a session launched at `~` `/open`ed `~/.claude` because that was where the unticked handoff sat, then drew down a notes-board card and spent its evening in a bench directory, with its statusline reading `.claude` the whole time. Orientation is where you read; the claim is where you commit, and the glance should show the commitment.

This stays a *rite* step rather than a side effect of the `bon work` command, and the reason is measured (2026-09-01): **the CLI cannot tell a dispatched worker from a top-level session, so a CLI-side write would defeat the subagent guard below.** A write from `bon work` was built, tested and published in suite 1.85.0, then reverted in 1.85.1 on that finding.

Three things are contract with the reader (`statusline.local.sh`, dot-claude-kasepo) rather than free choices: the filename is the session id **from the environment**, never inferred from the newest file — deriving identity from ambient state is how two sessions come to read each other's state; the PID goes *inside* the file rather than in its name, because a session id survives `claude --resume` while a PID does not; and the format is one line, `<pid> <absolute path>`. The reader checks the PID with `kill -0` and renders nothing at all when the breadcrumb is absent, malformed or dead — a confidently wrong location is worse than a coarse right one, so if you cannot name the repo with certainty, write nothing.

**If you are a subagent, do not write it.** A dispatched worker inherits the PARENT's `CLAUDE_CODE_SESSION_ID` — measured 2026-08-31, byte-identical to the `--session-id` on the parent harness's own command line — and the parent's live `CLAUDE_PID` with it. So a worker that writes the breadcrumb does not mint its own: it overwrites the parent's, with a liveness token that passes every check the reader makes, and the human's statusline then confidently shows wherever the *worker* roamed. That is the failure this card exists to prevent, arriving through the one door that looks like a rounding error. **Knowing you were dispatched is the authority here, and `CLAUDE_CODE_CHILD_SESSION` is not even a hint — it marks nothing.** Measured 2026-09-01, and it retires the older reading of that variable as a worker marker that merely *leaks* sometimes (dot-claude-suruta, 2026-08-24): the `claude` process itself carries neither `CLAUDE_CODE_CHILD_SESSION` nor `CLAUDE_CODE_SESSION_ID` (read straight off `/proc/<CLAUDE_PID>/environ` — 54 variables, zero matches), and **the Bash tool injects both into every subprocess it spawns.** So the variable means "your parent is a Claude Code session", which is true of every Bash call in an ordinary top-level session as much as in a worker. Anything keyed on it either fires always or never; it can never discriminate. That is why the estate's other worker-detector reads structure instead — a worker's tool_use lands in `subagents/*.jsonl`, never the root transcript — and why this guard is addressed to you rather than to a script.

**And there is no other variable to reach for: the door is measured shut** (bon-kigeti, same day, both arms running one script file so the instrument could not differ). Of 69 environment variables, a dispatched worker's Bash environment differs from its parent's in exactly **one** — `CLAUDE_EFFORT`, absent in the worker. `CLAUDE_CODE_SESSION_ID`, `CLAUDE_PID`, `CLAUDE_CODE_ENTRYPOINT` and even `CLAUDE_CODE_MESSAGING_SOCKET` (whose socket the worker confirmed live, killing the plausible guess that an unmessageable worker would lack it) are byte-identical. Do not build on that one difference: it exists only because this machine sets `effortLevel` in settings.json, so it evaporates wherever no effort is set — and if a future CC ever propagates effort to subagents, the guard inverts *toward* workers writing, silently. A guard whose failure is silent and unsafe is worse than none, which suite 1.85.0 already proved once. The leak is harmless here — a top-level session that wrongly skips the write leaves no breadcrumb, and the reader then shows the honest launch dir, which is the coarse-right answer we want. It is the opposite mistake that costs: a top-level session that wrongly skips leaves no breadcrumb and the reader falls back to the honest launch dir, where a worker that wrongly writes hands the human a confident lie.

And if you are roaming as a worker, the orientation you would be declaring is not the one the human is looking at anyway: the breadcrumb has no expiry and nothing restores it when you exit, so a worker's write to its repo would outlive the work and stand there after the worker is gone.

### 4. Personal Half (variation point `open.personal`)

`open.personal` names a POINT INSIDE this one rite — there is exactly one /open for everyone, never a personal /open beside a team one; the personal half is a file this step reads, silently absent on most machines. The spine ends at the hierarchy; what a given operator wants rendered between the hierarchy and the direction pick — a dispatch-queue digest, a calendar glance, nothing — is theirs, and lives in their personal half (`~/.claude/mit-accent.md`, spec: `docs/ACCENT.md`). The session-start hook prints `ACCENT=<path>` when the file exists. The four personal variation points are named by ownership, uniformly — `open.personal`, `close.personal`, `plan.personal`, `review.personal` (settled by the operator, 2026-08-30; "personal" not "local", because local means per-machine on this estate and this split is per-person) — and whatever the operator calls the content inside their own file is theirs to change without touching core.

- **`ACCENT=` present:** Read the file's `## open.personal` section and follow it here, then continue to step 5. The worked example is an operator whose accent renders a three-line digest of their own task-manager dispatch queue.
- **No `ACCENT=` line, or no `## open.personal` section in the file:** skip SILENTLY to step 5. The rite is complete without it — no nudge, no placeholder, no "you could configure this", ever (law 1: complete-without).
- **`ACCENT=` present but the file won't read, or its section errors mid-run:** one plain line — "personal half unreadable — running the team spine" — then continue. Never banners, never abort (law 3).
- **The accent fills THIS slot only** — it cannot skip, reorder or override steps 1–3 and 5–6 (law 2), and it writes into the operator's own systems only under a sanction the accent itself records (law 4).

### 5. Pick Direction

Assess which ready items align with what's already in context — files read, handoff content, understanding document, whatever the personal half rendered at step 4. State your reasoning briefly. When context is thin, just present the list.

User picks direction.

### 6. Read the Room

In a **multi-room repo** — one with a `rooms.md` index, or nested `CLAUDE.md` files below the root — read the tissue of the room you'll actually work in *before* touching its files: its `CLAUDE.md`, its `understanding.md`, and its recent `handoffs/`. Do this with the Read tool, yourself — the harness won't. It loads a subtree `CLAUDE.md` only on-demand (and Cowork not at all), and it *never* autoloads understanding.md or handoffs on any launch. A session that skips this works a room half-blind and mints twins — the `notes` egta twin was a duplicate room built beside its unread predecessor, caught twelve days later.

This fires **regardless of where the session launched**: a room-launched session still needs the explicit understanding.md + handoffs read, because the harness's upward walk carries only CLAUDE.md. `rooms.md`, when present, is the map of what rooms exist — read it first to place your work. In a single-room repo this is a no-op: the tissue the hook already resolved is the whole story.

Then **draw-down** before touching code.

---

## Roaming: `/open TARGET`

`/open` accepts a target — a path, or a repo name — and runs the whole ritual against *that* repo from wherever the session launched. Treat it as a first-class move, not an exotic one: a session can work any repo beneath its launch folder, entering repos by name as the conversation turns. At the front door (a launch outside any work home), launching or waking a chat in the repo comes first, because memory binds to the launch folder; roam in place there only when the person says to work here, or when launching would cost them a manual step.

**Resolving the target.** You are the resolver, so fuzzy input is fine — but converge deterministically, matching `bon move --to`'s convention so the two agree: anything containing a slash, or starting with `~` or `.`, is a path; a bare name globs `~/repos/*/NAME` (the owner-bucket layout). No exact hit → widen to a case-insensitive substring glob. Several candidates → list them and ask rather than guess; wrong-repo orientation fails silently, which is why guessing is the one move barred here.

The ritual is reliable only if you supply what the harness will not — each behaviour below was hit or measured live, not assumed:

1. **cd per command.** The harness re-anchors every Bash call at its recorded directory, so a lone `cd` does not persist. Every board or repo-relative command is `cd TARGET && …`. From a container directory a bare bon call adopts whatever board it finds walking upward — the filed-where-cd'd hazard.
2. **No orientation arrives for the target.** The session-start hook ran where you launched. Run steps 1–6 above by hand, anchored at TARGET: understanding.md, the handoff sweep (read the target's `handoffs/LEDGER.md` for unticked lines — not just the latest file; the sweep of step 1 applies to a roamed repo too), the board fetch, `bon list`. The handoff is the read sessions skip — it was skipped in the run that minted this section.
3. **Rank handoffs by header date, never `ls -t`** — file migrations reset mtimes, so a years-old handoff can look newest. `lib-handoff.sh` carries the ranking. **And if the target still has a `.bon/handoffs/` pile, converge it first**: `source <bon-scripts>/lib-handoff.sh; handoff_migrate_legacy TARGET`. The reader stopped looking under `.bon/` in bon-sedoze, and the session-start hook that normally migrates ran at your launch dir, not here — so a roaming session is the one path that can read a repo whose handoffs are still stranded, and conclude it has none.
4. **The target's CLAUDE.md self-loads only when TARGET sits under the session's working directories** (the launch dir, or an added one). Under a root launch that is everything beneath the root — measured: editing a sibling repo's files pulled its CLAUDE.md in unbidden. Anywhere else, Read it yourself before working.
5. **No tactical nudges for the target.** The UserPromptSubmit injection keys on the launch cwd, so step discipline is manual: `cd TARGET && bon work --status` on each return. Mirror hazard: claims key on the invoking cwd, so two roaming sessions working the same target read as one session to the claim guard — declare the lane where a collision is plausible.
6. **Check the target's billing pin.** A repo can pin its own billing route (an `env` block in its `.claude/settings.local.json`, or a launcher-level pin registry); pins bind at launch, so a roaming session silently dodges them. If the target carries a pin this session isn't honouring, say so in one line before heavy work — the user owns the lane choice.
7. **Tell /close where you were.** Handoff placement is work-based, not launch-based (the /close skill's placement table) — name the repo(s) actually worked, so the handoff lands in the target's `handoffs/`, not the launch cwd's.
8. **Declare the orientation** — step 3's breadcrumb, and this is the case it was built for: a roaming session is precisely the one whose statusline is otherwise wrong all session. Write it for TARGET, and rewrite it whenever you roam again — **unless you are a dispatched worker, which is the other thing roaming sessions usually are.** A worker's write lands on its parent's breadcrumb, not its own; step 3 has the mechanism and the reason.

A target carrying its own visiting protocol in CLAUDE.md (route → read on entry → search before mint → register on write) is stating this same rite in local terms — follow the stricter. The list covers the seams found so far, not every seam; where it runs out, reason from the mechanism: nothing launch-scoped follows you, everything on-demand does.

---

## The Draw-Down Pattern

**Pre-flight checklist** (before touching code):

1. **`bon show <id>`** — verify the item exists, check its type and brief
   - If the ID came from a handoff or memory, it may have been archived. Verify first.
   - If `Type: outcome`, pick one of its actions instead.
2. **Three legs of staleness** — see below. About thirty seconds; skip for a card you filed this session.
3. **`bon work <id>`** — initialize tactical steps from `--what`
   - Shows "Approach:" context from `--how` when present
   - If `--what` has no numbered steps, provide explicit ones: `bon work <id> "Step 1" "Step 2"`
   - **A `Baton (date): <handoff>` line means another session last worked this thread** (bon-jeweke: the newest handoff citing this item in its `items:` frontmatter). Read that handoff before starting — it is the directional briefing addressed to whoever picks the thread up, which is now you. A fresh item shows no Baton line.
   - **If this card's board is not the one you declared at orientation, re-write the breadcrumb for this board** (bon-monevu) — the same two-line write from step 3 of the session-start ritual, pointed at the board root you just claimed on. The statusline arrow then follows the work rather than the reading. Same subagent rule as there: dispatched workers do not write it.
4. **Work through with checkpoints:** `bon step` after each
5. **Final step auto-completes** the action

### Three legs of staleness (bon-kejika)

A brief is written at the moment of least knowledge about the work, and everything after that makes it wronger. The bon instruction shard has long said to check briefs for staleness before executing, without naming a method — this is the method, borrowed from the dispatch loop, where it caught two of ten queue lines describing work that had already shipped before any worker rebuilt it (2026-08-30). A solo session drawing a card down has the same exposure and nobody above it to catch the miss.

One command each, on the brief you just read:

1. **Do the named artefacts still exist?** `ls` the paths the brief names. Renames are invisible from a brief, and a path that moved reads as a path that was never built. Paths only — where the artefact is a database column, a doc section or a deployed behaviour, note that the leg didn't apply and move on rather than going looking.
2. **Has the card been overtaken?** Read the tail of `--how`, which `bon show` has already printed — no command. Supersession notes, `PARKED for Sameer:` lines and other lanes' claims all land there, because bon refuses a second `bon work` anywhere in one clone, so a parallel lane's claim arrives as appended brief prose rather than in `bon work --status` (bon-kapipu).
3. **Is a sibling already building it?** Scan the hierarchy you already presented at orientation for an open item producing the same artefact; re-run `bon list` only if the session has been going a while. Near-duplicate items spike when several sessions run in parallel, and the board is where that becomes visible.

**A failing leg is information, not a stop sign.** Say what you found before starting rather than discovering it forty minutes into an implementation: `bon edit ID --append-how "STALE <date>: <what you found>"`, then either pick something else or re-brief the card and carry on. Where the evidence needs a human — the desire may have changed, not just the facts — park it in the same append and move on.

Three legs is the whole check. A fourth, or a fifteen-minute investigation, is the failure mode this is guarding against: an orientation nobody finishes is worse than one that occasionally misses.

**Constraints:**
- **Actions only** — `bon work` on an outcome will error
- One active tactical per **clone**, not per cwd: every directory inside one checkout resolves to the same board root, so a second session in the same clone is refused even on a different card (bon-kapipu). Different git worktrees each get their own claim and can run in parallel
- A second lane in the same clone: work in a separate worktree, or mark the card with `bon edit ID --append-how "CLAIMED <date> by <lane>"` and work it without steps. Never `--release` or `--clear` a claim you didn't make — that is the other session's progress
- Context-switch: `bon wait <id> "reason"` (clears tactical — re-plan on return)
- Parking work that's waiting on a scheduled event, not on a blocker: `bon work --release`
  keeps the steps and your position, hands the claim back so the session can draw down
  something else, and stops the step being injected into every prompt. `bon work <id>`
  resumes at the same step, no `--force`. Reach for this over `--clear` (discards) or
  `bon wait` (silently discards) whenever the progress is worth keeping.

### UserPromptSubmit Hook

A hook injects the current tactical step into every prompt. When you see a `<user-prompt-submit-hook>` mentioning bon tactical, work on the current step and, when complete, run the `bon step --expect N` invocation the hook prints — the guard refuses without writing if another session moved the board (re-read with `bon work --status`).

**The injected tactical may belong to another live session.** Session identity is keyed on the board root (one per clone), so a parallel session in the same repo (a bg fork, a second roster session, a dispatched agent) sees — and is invited to advance — a tactical it didn't claim. If the injected step doesn't match work you've been asked to do, leave it alone: it's another Claude's thread, and stepping it desynchronises their bookkeeping (observed 2026-06-10: an email-dispatched session finished a tester's tactical and closed an item under them).

---

## Between Actions, and at Close

Between actions: complete the current one (`bon done <id>`), run `bon list --ready` (capture to a file, Read and output), and draw down the next action before starting. At session end, use `/close` — it handles reflection, handoff, and capture.
