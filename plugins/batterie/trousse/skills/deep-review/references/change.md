# Change mode — a diff before it ships

One fresh reviewer, three lenses, one synthesis. The reviewer is a plain `general-purpose` Opus subagent, so that it reads the change cold, with this file's reviewer part and both lens files pasted into its prompt; it holds all three lens briefs itself rather than splitting them across three agents. It is deliberately not `batterie:essayeur`, which handles deep-review's other modes: on our regression test the plain reviewer did as well for half the price ("Why this shape", below).

## For the caller

### When to Use

- **After substantial work** — Before /close, when a feature/fix/refactor is "done"
- **Before shipping** — Final quality gate
- **Periodic hygiene** — "What's rotting that I haven't noticed?"

### When NOT to Use

- Quick fixes under 50 lines
- Exploratory spikes
- Throwaway scripts (unless they stopped being throwaway)
- When you need speed over thoroughness

### Beyond Code Review

The three-lens pattern works for more than code. The underlying structure (memory/craft/foresight) applies to any artifact worth reviewing thoroughly:

| Domain | Mnemosyne asks | Metis asks | Prometheus asks |
|--------|----------------|------------|-----------------|
| **Documentation** | What did this edit drop that readers relied on? | Is it clear, accurate and well-structured? | Does it serve future readers? |
| **Architecture** | Which contract or consumer did this change break? | Is it well-patterned, or fragile and debt-laden? | Does it enable what we're building toward? |
| **Process** | What used to work that now doesn't? | Is it efficient and clear? | Will it scale with the team? |
| **CLAUDE.md** | What true guidance did this edit lose? | Is it well-organized, or stale? | What should future Claude know? |

**Discovered Jan 2026:** Used titans pattern to review trousse itself for CLAUDE.md updates. The three lenses surfaced different categories of findings — infrastructure bugs (Epimetheus, the hindsight lens Mnemosyne later replaced), stale references (Metis), undocumented contracts (Prometheus). What earns its keep is the three *lenses*, not three *agents*: one reviewer working through each brief in turn does as well (see "Why one reviewer, not three", below).

**When adapting:** Adjust the reviewer briefs for the domain. The output structure (findings, assumptions, could-not-assess, questions) remains useful regardless of what you're reviewing.

### Scope the review

Before dispatching, establish:
- **What to review** — specific files, directory, a commit range, or "everything touched this session"
- **Context available** — CLAUDE.md, README, architecture docs
- **Goals if known** — roadmap items, intended consumers, lifespan

If scope is unclear, ask. Don't review the entire codebase by accident.

### Dispatch the reviewer

Read this file's "For the reviewer" part, [REVIEWERS.md](REVIEWERS.md) and [SYNTHESIS.md](SYNTHESIS.md), then launch **one** Agent call with all three pasted in verbatim:

```
Agent(
  subagent_type: "general-purpose",
  model: "opus",
  description: "deep-review of [scope]",
  prompt: "[this file's 'For the reviewer' part]\n\n[REVIEWERS.md]\n\n[SYNTHESIS.md]\n\n[scope: files, diff command or commit range]\n[context: what the change was for, goals, lifespan]"
)
```

This is the form the Nov 2026 test measured. The reviewer works through the change once per lens, Mnemosyne first, writes each lens's review in its template, then the synthesis.

A `general-purpose` agent has Edit and Write, so the "Review only" line in the reviewer part is the only thing keeping it off the change; keep that line when you paste. (`batterie:essayeur` has no write tools, but as the change reviewer it cost twice as much and caught a few fewer: below.)

### Collect the output

The reviewer returns three lens reviews and a synthesis. If it times out, errors or skips a lens: use what came back (two lenses beat none), say which lens is missing in what you relay ("the Prometheus pass did not come back"), and re-run with tighter scope or for the missing lens alone.

### Relay the synthesis

The reviewer has already synthesised. Relay it rather than rewriting it:
- Lead with the **critical path** and Mnemosyne's Findings
- Spot-check any critical finding against the code before you call it a blocker; you hold context the reviewer lacked (what the change was for, what the user said)
- Keep the lens reviews to hand for anyone who wants the detail

Findings feed `/close`: critical issues into "Now" (fix before closing), lower priority into tracker items, documentation debt into the handoff's Gotchas.

### Why this shape

**Why a plain reviewer, not the essayeur (Dec 2026).** On the morning of 13 Dec 2026 the reviewer became `batterie:essayeur`, reading the lens files itself under a prompt that adds a refute-first core and a method section. Measured the same day on the same 78 commits, two runs, with a fresh blind panel judging it beside the plain `general-purpose` reviewer it had replaced: the essayeur caught 25 and 24 of the 42 known regressions, the plain reviewer 28 and 27. Every comparison leaned the old reviewer's way (5 to 2 on regressions either caught in some run) but none was near significant (p = 0.45), and the gap is the size of the wobble between two runs of one arm; caught-or-near was level. On ordinary commits it raised 8.0 findings against 8.4, about 6% fewer judged false, and its critical and warning findings were cleaner (about 22% fewer false). It cost about twice as much and took longer: a median $0.75–0.92 and 160 s a review against $0.37–0.47 and 96 s, from a median of 17–18 tool calls. Neither reviewer catches what only running the code shows (a phone layout, a radio, another program's environment); the nine regressions no run of either caught were all of that kind or buried in large rewrites. So change mode went back to the plain reviewer that afternoon (Sameer, 13 Dec 2026): as simple, half the price, and if anything slightly better. The trade is the write tools, above. The essayeur keeps repo, claim and record checks. Evidence: banc `regression-dig/review-test/RESULTS-essayeur-2026-12.md` (trousse-dociwa).

**Why these three?** Memory catches what the change broke. Craft ensures current quality. Foresight protects future-you. Small overlaps are fine — they're perspectives, not partitions.

**Why Mnemosyne replaced Epimetheus (Oct 2026).** Regressions are the defects that most often reach our users, and tests catch few of them. A blind test gave reviewers the 39 commits that shipped our 42 known user-facing regressions, plus 39 size-matched ordinary commits, and two blind judges scored the reviews. Epimetheus, the old hindsight lens, caught 19 of 42 but raised about 8 findings on every ordinary commit, roughly 9 in 10 of them false. A plain "review this for regressions" prompt caught 21 at about 3 findings per commit. Mnemosyne caught 26 at about 2 per commit, and her confirmed pile was about 70% real. The edge over the plain prompt is not significant at this size (p = 0.18), and her focus list was written from the same regressions, so expect a smaller edge on new code. Epimetheus's debt and fragility checks moved to Metis. Evidence: banc `regression-dig/review-test/RESULTS.md`.

**Why one reviewer, not three (Nov 2026).** Until batterie 2.26 the three lenses ran as three parallel subagents over the same diff, with the orchestrator synthesising. Anthropic's guidance on folding subagents back into one loop says to split agents by *context* (independent research paths, a verifier that must not share the author's view), not by *problem type*, because splitting by problem type hands the same material to three readers and loses detail at every handoff. A blind test put both forms over the same 78 commits (39 carrying 42 known regressions, 39 ordinary), two runs each, scored by two blind judges with the later history in hand. One reviewer holding all three briefs caught 28 and 27 of the 42 regressions; the three-agent triad caught 27 and 28, a tie inside run-to-run noise. On ordinary commits the single reviewer raised a third fewer findings (8.4 against 12.6 per commit), and the cut fell on false ones: the same ~38 real findings, about 260 false against 418. It cost $0.42 a review against $1.49, and finished in 96 s against 137 s. Mnemosyne's output was the same size either way; what shrank was Metis and Prometheus, by about 40%. The test grades regressions only, so whether the trimmed craft and foresight notes mattered is unmeasured. The one split that stays is by context: the reviewer is still a fresh subagent, because the session that wrote the change can only establish that the change agrees with itself. Evidence: banc `regression-dig/review-test/RESULTS-fold-2026-11.md`.

**Why not Anthropic's `/code-review` for the regression lens (Dec 2026).** Run over the same 78 commits at medium effort, twice, with the same blind judges, `/code-review` caught 21 and 23 of the 42 known regressions against 28 and 28 for this reviewer. Where they differed this reviewer was ahead 8 to 2 (p = 0.11: one-directional, not proven at this size), and `/code-review` was a little quieter and cheaper. Mnemosyne's focus list was written from these same regressions, so her edge on new code is probably smaller. Evidence: banc `regression-dig/review-test/RESULTS-codereview-2026-12.md`.

### Observed Cost

In the Nov 2026 test on 78 real commits (Opus 5.5 on Vertex), this reviewer took a median of $0.42 and 96 s per commit. The two forms it beat: the three-agent triad took $1.49 and 137 s (Nov 2026), and `batterie:essayeur` $0.75–0.92 and 160 s (Dec 2026). Mnemosyne's pass costs most where the changed code is widely used, because she traces outward to callers and consumers.

If the reviewer seems to be looping, it usually indicates unclear scope — consider interrupting and re-scoping rather than waiting it out.

### Anti-Patterns

| Pattern | Problem | Fix |
|---------|---------|-----|
| Vague scope | The reviewer loops, misses focus | Explicit file list or "changes since X" |
| Skip synthesis | Three reports, no action | Always synthesize findings |
| Splitting the lenses across three agents again | Three times the cost, half again the findings, no extra catches (Nov 2026 test) | One reviewer, three passes |
| Reviewing in the authoring session | It can only find that the change agrees with itself | A fresh subagent, always |
| Reading only the last message of a headless (`claude -p`) run | The harness backgrounds some dispatches and not others. A backgrounded reviewer's report arrives as its last streamed message and the orchestrator may end on a one-line note; a foreground one arrives only inside the Agent tool result (89 and 67 of 156 scripted runs in the Dec 2026 test; 12 of 156 lost syntheses in the Nov 2026 three-agent test) | Capture with `--output-format stream-json --verbose` and take the report from whichever place it landed: the Agent tool result, or the last message carrying the subagent's `parent_tool_use_id` |
| Ignore partial failures | Miss perspectives | Say which lens is missing, proceed with the rest |
| Review before work is "done" | Premature review | Complete the feature first |
| Every finding read at equal weight | Real breaks drown in notes | Mnemosyne's Findings first, then her Unresolved, then the rest |

## For the reviewer

You are reviewing a change through three lenses. Read [REVIEWERS.md](REVIEWERS.md) (all three briefs and its "Holding three lenses" paragraph) and the synthesis instructions in [SYNTHESIS.md](SYNTHESIS.md), both pasted below this part (or beside this file, if you were given paths), then work through the change once per lens, Mnemosyne first. Review only: do not edit, write or commit anything, and write no scratch files (read an old version with `git show REV:path`, to the screen).

### The triad

| Titan | Lens | Question | Focus |
|-------|------|----------|-------|
| **Mnemosyne** | Memory | "What did this change make the code forget?" | Regressions: callers, contracts, removals, platforms, lost protection |
| **Metis** | Craft | "Is this well-made, right now, for what it is?" | Clarity, idiom, structure, tests, fragility, debt |
| **Prometheus** | Foresight | "Does this serve what we're building toward?" | Vision, extensibility, knowledge capture |

### Output structure (All Lenses)

Each lens's review uses this template:

```markdown
## [TITAN] Review

### Findings
Numbered list of issues, each with:
- What: the problem
- Where: file/line/function
- Severity: critical | warning | note
- Fix complexity: trivial | moderate | significant

### Assessed Under Assumptions
State the assumption, then the conditional finding:
- "Assuming this is a long-lived component: [concern]"
- "If throwaway prototype, this concern evaporates"

### Could Not Assess
What's missing that blocks review:
- "No visibility into intended consumers"
- "Can't evaluate against patterns — no access to rest of codebase"
- "Token refresh flow undocumented"

### Questions That Would Sharpen This Review
Specific, answerable questions:
- "Is this called by other agents or only orchestration?"
- "What's the expected lifespan?"
- "Who are the intended consumers?"
```

**Mnemosyne uses her own two-pile template** (Findings, then Unresolved), set out in her brief. Read her Findings first. Unresolved is a second pile to work through, not noise: it is where she puts suspected breaks she could not prove from the code alone.

**"Could not assess" is itself diagnostic.** A codebase that leaves Prometheus constantly asking "what are we building toward?" has a documentation problem worth surfacing.

### Synthesis output

After the three lens passes, the reviewer produces:

```markdown
## Review Triad Synthesis

### High-Priority Findings (Multiple Lenses)
| Finding | Mn | M | P | Action |
|---------|----|---|---|--------|
| [issue] | ✓  | ✓ | — | [fix]  |

### Conflicts Reveal Trade-offs
| Trade-off | Metis says | Prometheus says | Resolution |
|-----------|------------|-----------------|------------|
| [tension] | [position]| [position]      | [decision] |

### "Could Not Assess" → Documentation Debt
Repeated across lenses:
- [gap] — [what's needed]

### Critical Path Before Shipping
| # | Issue | Risk | Fix Complexity |
|---|-------|------|----------------|

### Lower Priority (Track as Tech Debt)
- [items to track but not block on]

### Questions to Resolve
1. [question surfaced by review]
```
