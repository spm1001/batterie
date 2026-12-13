# deep-review — one cold checker, four modes

deep-review routes four kinds of cold check. **Change** (a diff, through the three Titan lenses below) goes to a plain general-purpose reviewer with the lens files pasted in; it beat the essayeur agent on cost and matched it on catches (Dec 2026). The other three go to one agent, `batterie:essayeur` (in this plugin's `agents/`): **repo** (a whole codebase, measured then graded; was the MIT kit's `codebase-health`), **claim** (work said to be done, against its falsifier) and **record** (a handoff or doc, read as its next reader). The last two were separate agents, `essayeur` and `cold-reader`, in Sameer's personal kit.

## Change mode: the Titans

Three-lens code review by one fresh reviewer, the lenses named for the Greek Titans (until Nov 2026 each lens was its own subagent; one reviewer holding all three did as well at a third of the cost):

- **Mnemosyne** (memory) — What did this change break that used to work?
- **Metis** (craft) — Is this well-made, and is it fragile or accruing debt?
- **Prometheus** (foresight) — Does this serve where we're going?

## Usage

```
/deep-review
```

Or trigger naturally: "review this code", "what did I miss", "before I ship this"

## When to Use

After completing substantial work, before /close. Sits in the workflow as:

```
/open → [work] → /deep-review → [fix critical items] → /close
```

## The Mythology

Prometheus means "forethought" — he warned against accepting Zeus's gifts. Mnemosyne is the Titaness of memory, mother of the Muses: a regression is code forgetting something it used to do. Metis is the Titaness of practical wisdom, cunning intelligence, and good counsel.

Until October 2026 the first lens was Epimetheus ("afterthought", who accepted Pandora anyway), hunting bugs, debt and fragility. A blind test on the commits behind our known regressions found he caught no more than a plain "review this for regressions" prompt while raising about three times the findings, nearly all false. Mnemosyne took his place, and his debt and fragility checks moved to Metis. See the skill's "Why Mnemosyne replaced Epimetheus".

The three lenses form a largely MECE set: memory catches what the change broke, craft ensures current quality, foresight protects future-you.

## Files

```
deep-review/
├── SKILL.md              # Router: pick the mode, dispatch the checker
├── scripts/metrics.py    # Repo mode, stage 1 (stdlib only)
└── references/
    ├── change.md         # Change mode: caller and reviewer halves
    ├── REVIEWERS.md      # Change mode: the three Titan briefs
    ├── SYNTHESIS.md      # Change mode: merging into a critical path
    ├── repo.md           # Repo mode: stages, lens briefs, filing
    ├── principles.md     # Repo mode: five principles, rubrics
    ├── suppression.md    # Repo mode: never a finding
    ├── evidence.md       # Repo mode: the rebuilds behind the principles
    ├── claim.md          # Claim mode
    └── record.md         # Record mode
```

## Origin

Developed in conversation, January 2026. First run produced a synthesis that surfaced:
- High-priority findings (3 reviewers converged on ContentType literal)
- Trade-offs (Metis vs Prometheus on architecture violations)
- Documentation debt (4 items repeated across "could not assess")
- Clear critical path (3 items blocking shipping)

The token disparity told a story: Epimetheus (127k, the lens since replaced by Mnemosyne) did the most spelunking, Prometheus (74k) could assess vision from less code.
