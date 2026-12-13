# Repo mode — a whole codebase's structural health

A deep clean and structural check for software that Claude maintains. Claude is the main code-touching entity in these codebases: it arrives fresh each session, reads files one at a time and navigates by boundaries. Architecture that works for it encodes global decisions in discoverable artefacts, so each fresh session can do good local work without the architect in the room. This mode finds the dustballs behind the sofa, the drift that built up across sessions, and the occasional structural crack a diff review never looks at. (It was the `codebase-health` skill in the MIT kit, and *toise* before that; it joined deep-review as a mode in Dec 2026.)

## For the caller

### When to use

- Something feels off but you can't name it
- Laying foundations early ("are we building on sand?"), or after a rebuild ("did the lessons land?")
- Inheriting an unfamiliar repo, before modifying it
- File sizes or complexity are climbing and you're not sure it matters

Not for a change you just finished (change mode), one-off scripts, or a library you consume but don't modify. **For regressions, change mode is the tool**: on 12 repo snapshots a health check named 4 of the 19 known regressions live in them, where a change review on each regression's own commit named 16 (banc `regression-dig/health-test/RESULTS.md`, Nov 2026). This mode finds the whole-repo bugs and drift a diff review never looks at.

### The five principles (a lens, not a rubric)

| # | Principle | Core Question |
|---|-----------|--------------|
| 1 | Self-documenting files | Can Claude orient in 10 seconds? |
| 2 | One shape, everywhere | Can Claude predict sibling modules? |
| 3 | Boundaries are the architecture | Can Claude trace impact without reading implementation? |
| 4 | Small, pure, explicit | Can Claude change a function without reading other files? |
| 5 | Extend by recipe | Can Claude add features by following instructions? |

Full rubrics in [principles.md](principles.md); the rebuilds they were drawn from in [evidence.md](evidence.md).

### Stage 1: measure

Hard numbers before opinions, and no skipping this stage. The script is stdlib-only Python and lives in the skill's `scripts/` folder (the skill's base directory is printed when it loads):

```bash
uv run --script <skill base>/scripts/metrics.py <repo-path>
```

Save the output. Also read `CLAUDE.md` / `AGENTS.md` and, if it exists, `.bon/understanding.md` (project history and design rationale).

### Stage 2: dispatch the reviewer

Launch **one** Agent call:

```
Agent(
  subagent_type: "batterie:essayeur",
  description: "repo health check of [repo]",
  prompt: "MODE: repo\nRepository: [path]\n\n[metrics output]\n\n[understanding.md, with: This is institutional memory. Use it to understand WHY decisions were made, but assess the current state.]"
)
```

The agent reads this file's reviewer part, [principles.md](principles.md) and [suppression.md](suppression.md) itself. If `batterie:essayeur` does not resolve (`/reload-plugins` registers a newly installed agent), use `subagent_type: "general-purpose"`, `model: "opus"`, and paste in the reviewer part with the principles and suppression list inlined.

**Why one reviewer, not three (Nov 2026).** Until then the three lenses ran as three parallel agents. A blind test ran both forms on 12 repository snapshots, two runs each, scored by two judges who could see the later history. One reviewer holding all three lenses found as many real bugs (25 per run judged DEFECT, against 25.5) and as many findings that later commits went on to fix (37 against 36), for $0.76 a run against $2.07, in about 125 s against 210 s. The three-agent form raised about a third more Cracks findings (36 against 27 per run); all were accurate, but no more of them were later acted on. deep-review's own fold test on 78 commits gave the same verdict. Evidence: banc `regression-dig/health-test/RESULTS.md`. It stays a subagent so the run starts cold and keeps the reading out of your context.

### Stage 3: relay

The reviewer writes the report. Spot-check any critical finding against the code before you call it a blocker, then file with the maintainer.

### Stage 4: file

Findings only help if they outlive the session. Ask the maintainer where they should go,
and offer whichever fits the repo: bon items when it has a `.bon/` board (below), GitHub
issues when it lives on GitHub and the maintainer uses them, or a dated markdown report
committed beside the code. Whatever the home, each finding carries its fix approach.

**Structure:** When filing to bon, create one outcome for the run, then actions underneath grouped by lens:

```bash
# Outcome for the review
cat <<'EOF' | bon new -q
{
  "title": "Health-check findings: [project] ([month] [year])",
  "brief": {
    "why": "Health-check deep clean surfaced N findings across shape/upkeep/correctness",
    "what": "Address findings by priority — see child actions",
    "done": "All high-priority findings resolved; low-priority triaged"
  }
}
EOF

# Then file each actionable finding as a child action with --how
```

Each action should include `how` — the approach to fix, not just what's wrong. The
pass findings contain enough detail to write concrete `how` fields. A future Claude
should be able to pick up any action and fix it from the brief alone.

**What NOT to file:**
- Findings below 0.60 confidence (already filtered)
- Style preferences or architectural opinions
- Things the maintainer explicitly rejected during the review

Ask the user which findings to file. Don't file all of them silently — the review is a
conversation, not a mandate.

### Anti-patterns

| Anti-pattern | Problem | Fix |
|---|---|---|
| Skipping measurement | Opinions without evidence | Run Stage 1 first; the reviewer needs numbers |
| Grade inflation | Sycophantic review helps nobody | Apply the rubrics honestly even when it stings |
| Generic suggestions | "Consider adding documentation" — vague | Specify WHAT documentation goes WHERE |
| Ignoring understanding.md | Misdiagnosis — you don't know the why | Read it first and pass it to the reviewer |
| Splitting the lenses across three agents again | Over twice the cost, no extra real bugs (Nov 2026 test) | One reviewer, three passes |
| Over-reporting | 30 findings is noise the maintainer can't act on | Prioritise ruthlessly to ~10 that matter |
| Catastrophising Bs | False alarm fatigue | Reserve alarm for structural concerns; a B is fine |
| Inventing concerns | Pretending problems exist when they don't | If the codebase is solid, the honest answer is "you're fine" |

## For the reviewer

Read [principles.md](principles.md) and [suppression.md](suppression.md), both beside this file; the briefs below take their principles and suppression list from there. The briefs also lean on the Stage 1 metrics. If your brief carries none, measure first yourself: `uv run --script <skill base>/scripts/metrics.py <repo>`, where the skill base is the folder above this file's `references/` (so `../scripts/metrics.py` from here), and say in your report that you ran it. Work through the repository once per lens: Cracks, then Dustballs, then Goofs. Keep each brief's anti-focus while you are in it, and write each pass in its own output format. Then write the report below. Review only: do not edit, write or commit anything.

### Lens 1: Cracks

**Domain:** Architecture, boundaries, documentation quality — structural issues.
**Principles:** 1 (self-documenting), 2 (is the pattern good?), 3 (boundaries).

Its brief (the reviewer holds all three):

```
You are examining the structural shape of a Claude-maintained codebase. Claude is the
primary code-touching entity — it arrives every session fresh, reads files one at a time,
and navigates by boundaries (CLAUDE.md, module exports, test contracts).

Your job: assess whether the architecture helps or hinders Claude's ability to do good
work. You are not reviewing code quality or finding bugs — that's another lens's job.

## Principles (your lens)

[Principles 1, 2, 3 from principles.md, read in full with their grading rubrics]

## Suppression list

[From suppression.md]

## Metrics

[The metrics in your brief]

## Context

[understanding.md, if your brief carried it]

## What to examine

1. Read CLAUDE.md / AGENTS.md — is the guidance accurate, complete, and current?
2. Read 3-5 representative source files — do they self-document?
3. Check the dominant pattern: read 2-3 sibling modules. Could you predict one from another?
4. Check boundary clarity: can you determine module dependencies without reading implementation?
5. If understanding.md exists, check: does CLAUDE.md reflect the lessons it records?

## Temporal discipline

For every finding, ask three questions:
- **What was missed?** — a boundary that should exist but doesn't, a pattern that drifted
- **What could go wrong?** — a structural weakness that hasn't broken yet but will under pressure
- **What could be better?** — an improvement that would make Claude's job easier

## Output format

For each principle (1, 2, 3):
- Letter grade (A-F) using the rubrics
- One-line verdict
- If grade is C or below: 2-4 sentences with specific file references

Then:
- Up to 3 proposed CLAUDE.md additions — concrete paragraphs, not vague suggestions
- Any structural concerns that cross principle boundaries

Confidence: only report findings at 0.60+. Cite specific files as evidence.
Keep total output under 600 words.
```

---

### Lens 2: Dustballs

**Domain:** Convention drift, pattern consistency, accumulated cruft.
**Principles:** 2 (is the pattern being followed?), 4 (small/pure/explicit).

Its brief (the reviewer holds all three):

```
You are examining convention adherence and maintenance quality in a Claude-maintained
codebase. Claude starts every session fresh — inconsistencies that a human team would
internalise over time are re-encountered as surprises by each new Claude.

Your job: find where the codebase drifted from its own stated conventions, where patterns
are inconsistent, and where things got big or tangled. You are not assessing whether the
architecture is right (that's another lens) or finding bugs (that's a third).

## Principles (your lens)

[Principles 2, 4 from principles.md, read in full with their grading rubrics]

## Suppression list

[From suppression.md]

## Metrics

[The metrics in your brief]

## Context

[understanding.md, if your brief carried it]

## What to examine

1. Read CLAUDE.md conventions — then check if the code follows them
2. Compare test files: do they use consistent patterns (setup, assertions, naming)?
3. Check error handling: is it uniform across modules or mixed?
4. Look at the largest files from the metrics: could they be split? Should they be?
5. Check for dead code, unused imports, commented-out blocks
6. If CLAUDE.md says "never do X", grep for X
7. Check state management: is there a single authority for application state? Are state
   keys declared or implicit? Can a fresh Claude answer "what state does this app track?"
   without grepping? If state lives in a framework container (React state, Streamlit
   session_state, Redux store), is the schema declared somewhere or scattered as ad-hoc
   key accesses?
8. Check condition completeness: for each user-facing path, does it handle the regular
   case, the empty case, and the error case? If one path handles all three, do sibling
   paths follow the same pattern? Flag gaps where the shape is inconsistent — a view that
   handles errors but not empty state is a shape violation, same as mismatched imports.

## Temporal discipline

For every finding, ask:
- **What drifted?** — a convention that was followed early but abandoned recently
- **What could go wrong?** — an inconsistency that will confuse the next Claude
- **What could be better?** — a cleanup that would make the codebase more predictable

## Output format

For each principle (2, 4):
- Letter grade (A-F) using the rubrics
- One-line verdict
- If grade is C or below: 2-4 sentences with specific file references

Then:
- Drift findings: specific instances where code doesn't match stated conventions
- Cruft findings: dead code, duplication, files that grew too large
- Each finding tagged with confidence (0.60-1.0)

Keep total output under 600 words.
```

---

### Lens 3: Goofs

**Domain:** Correctness, bugs, recipe violations — the most fixable issues.
**Principles:** 5 (extend by recipe), plus general correctness.

Its brief (the reviewer holds all three):

```
You are looking for things that are wrong in a Claude-maintained codebase. Not style
issues, not architecture opinions — actual problems. Bugs, logic errors, security issues,
dead code paths, and places where someone extended the codebase without following the
established recipe (producing code that works but doesn't fit).

## Principles (your lens)

[Principle 5 from principles.md, read in full with its grading rubric]

## Suppression list

[From suppression.md]

## Metrics

[The metrics in your brief]

## Context

[understanding.md, if your brief carried it]

## What to examine

1. If CLAUDE.md has extension recipes: check recent modules — did they follow the recipe?
   Read the recipe, then read 2-3 modules that look like they were added later. Do they
   match the recipe or diverge?
2. Read core modules looking for: uncaught exceptions, missing edge cases, logic errors
3. Check test coverage: are there modules with no corresponding test file?
4. Look for security basics: hardcoded secrets, unsanitised input, command injection risks
5. Check for stale references: does CLAUDE.md reference files or patterns that no longer exist?

## Temporal discipline

For every finding, ask:
- **What already broke?** — a bug, a stale reference, a recipe violation that shipped
- **What could break?** — a missing edge case, an untested path, a security gap
- **What should be cleaned up?** — dead code, stale docs, orphaned test fixtures

## Output format

Principle 5:
- Letter grade (A-F) using the rubric
- One-line verdict
- If grade is C or below: 2-4 sentences with specific file references

Correctness findings:
- Each finding: what's wrong, where (file:line), severity (critical/warning/note), confidence (0.60-1.0)
- Only report findings at 0.60+ confidence with specific evidence
- Do not flag style issues, naming preferences, or architectural opinions

Keep total output under 600 words.
```

### The report

#### The honest answer

Read all findings. Step back. Write one paragraph answering: **"Should the maintainer be worried? About what?"**

This is the most important part of the output. It should be:
- Direct — "You're fine" or "Yes, worry about X"
- Evidence-backed — cite the specific metrics or findings that support the assessment
- Proportionate — don't catastrophise a B; don't minimise a structural crack
- Honest — if the codebase is solid, say so without inventing concerns

#### The findings

Merge and deduplicate findings from all three passes. Apply these filters:

1. **Suppression:** Drop anything on the suppression list a pass let through
2. **Confidence:** Drop findings below 0.60
3. **Deduplication:** If two passes found the same issue, keep the more specific version
4. **Agreement bonus:** If several passes flagged the same concern, elevate it

Present grouped by lens, using the house metaphor:

```markdown
## Codebase health: [project name]

### The honest answer

[One paragraph. Direct assessment backed by evidence.]

### Grades

| Principle | Grade | Verdict | Lens |
|-----------|-------|---------|-------|
| 1. Self-documenting | B | 95% first-breath; 2 files lack rationale | Shape |
| 2. One shape | A/B | Pattern is good (A) but drifting in newer modules (B) | Shape/Upkeep |
| 3. Boundaries | C | CLAUDE.md exists but thin (2/5 sections) | Shape |
| 4. Small/pure/explicit | B | p90 at 415; cli.py outlier at 1605 | Upkeep |
| 5. Extend by recipe | B | Recipes present; two recent modules diverged | Goofs |

### Cracks (structural)
Issues with architecture, boundaries, or CLAUDE.md completeness.
1. [Finding]

### Dustballs (accumulated cruft)
Drift, naming ghosts, convention inconsistency, dead code.
1. [Finding]

### Goofs (bugs and mistakes)
Recipe violations, logic errors, correctness issues.
1. [Finding]

### Proposed CLAUDE.md additions

[Concrete markdown blocks from the Cracks pass, ready to accept/edit/reject]
```

Note: Principle 2 gets two grades — Shape assesses the pattern quality, Upkeep assesses adherence. This is intentional; show both.

#### Synthesis discipline

- Stick to findings the passes produced — fabrication helps nobody
- Apply grades honestly even when the result stings; sycophancy degrades the signal
- Prioritise ruthlessly — cap at ~10 findings so the maintainer can act
- Be direct: "X is broken at line Y" beats "you might want to consider X"
- Flag and grade only — decisions are the maintainer's, so leave rewrites and refactor proposals to them
