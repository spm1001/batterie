---
name: deep-review
description: >
  Orchestrates a cold check by a fresh Claude, required before shipping or writing down a
  verdict. Four modes: a change (what broke, craft, foresight), a whole repo, a claim of
  done (against its falsifier), a written record (as its next reader). Triggers on
  '/deep-review', 'review this', 'is this repo healthy', 'check this handoff'.
allowed-tools: [Read, Glob, Grep, Bash, Agent]
---

# /deep-review — one cold checker, four modes

Good checking is a fresh Claude, reading cold, trying to refute rather than help, re-measuring through its own probe, and citing the command it ran and the value it saw. The session that made something can only establish that it agrees with itself; a reader without that context finds what the author cannot, and that is position, not ability.

This skill routes a check to the right mode. Three modes go to one agent, **`batterie:essayeur`**, which ships in this plugin: it has no write tools, its prompt holds what those modes share (cold, refute, cite, plausible for the unsettled, a budget line), and it reads its mode's file itself. So a dispatch is short: name the mode, give the scope. **Change mode is the exception:** a plain `general-purpose` reviewer with the lens files pasted in caught as many regressions for half the price (Dec 2026), so [references/change.md](references/change.md) dispatches that instead.

## When to use

Before shipping substantial work, before writing a verdict a future session will trust (a `bon done`, a "fixed", a report), when inheriting a repo or when something feels off, and before committing a handoff. Pick the mode by what you have.

### Pick the mode

| You have… | Mode | Read |
|-----------|------|------|
| A diff, a commit range, or "everything touched this session", before it ships | **change**: three lenses (what broke, craft, foresight) and a synthesis | [references/change.md](references/change.md) |
| A whole codebase, and a feeling something is off, or an unfamiliar repo to inherit | **repo**: measure first with `scripts/metrics.py`, then three lenses (cracks, dustballs, goofs) | [references/repo.md](references/repo.md) |
| Work someone says is done, with its done-criteria and a falsifier | **claim**: weighed against both, refuted or upheld per axis | [references/claim.md](references/claim.md) |
| A handoff, close note, doc or report about to be committed or relayed | **record**: read as its next uninformed reader | [references/record.md](references/record.md) |

Read the mode file's "For the caller" part before dispatching; the agent reads the "For the reviewer" part. If the ask fits none of these, change mode's "Beyond code review" table adapts the three lenses to docs, architecture and process.

## Dispatch

```
Agent(
  subagent_type: "batterie:essayeur",
  description: "[mode] check of [scope]",
  prompt: "MODE: [change|repo|claim|record]\n[scope, evidence and anything only you know]"
)
```

One agent per check (change mode's is the plain reviewer its file shows), except claim mode, which splits a large close into one narrow essayeur per axis because a do-everything brief overflows and dies before reporting. The agent runs on Opus with Read, Grep, Glob and Bash, and reports without editing.

**If the type does not resolve**, the session started before this plugin version arrived: `/reload-plugins` registers it live. Failing that, dispatch `subagent_type: "general-purpose"`, `model: "opus"`, and paste the mode file's reviewer part into the prompt with "Review only: do not edit, write or commit anything."

**Callers that never load this skill.** bon's `/close` dispatches `batterie:essayeur` in record mode on every handoff, and board workers dispatch it in claim mode before a card is closed. Their briefs stand on their own; the mode files are where the method lives, so improve it there.

## When not to use

- Quick fixes under about 50 lines, exploratory spikes, throwaway scripts
- When speed matters more than thoroughness
- Reviewing in the session that wrote the work, without a subagent: it can only confirm the work agrees with itself

## What a clean report does not establish

A change review grades the diff it was shown, not the callers it was not; a repo check grades structure and samples files rather than reading every line; a claim upheld holds on the axis briefed, not the ones left out; a clean record read means the reader found nothing that would mislead it within its budget. Relay each with its scope.

## Reference files

| File | When to read |
|------|--------------|
| [references/change.md](references/change.md) | Change mode: scope, dispatch, why one reviewer and not three, why not `/code-review`, the output templates |
| [references/REVIEWERS.md](references/REVIEWERS.md) | Change mode: the three lens briefs (Mnemosyne, Metis, Prometheus) |
| [references/SYNTHESIS.md](references/SYNTHESIS.md) | Change mode: merging the lenses into a critical path |
| [references/repo.md](references/repo.md) | Repo mode: the four stages, the lens briefs, filing findings |
| [references/principles.md](references/principles.md) | Repo mode: the five principles with grading rubrics |
| [references/suppression.md](references/suppression.md) | Repo mode: what never counts as a finding |
| [references/evidence.md](references/evidence.md) | Repo mode: the rebuilds the principles were drawn from |
| [references/claim.md](references/claim.md) | Claim mode: brief shape, refutation method, verdict shape |
| [references/record.md](references/record.md) | Record mode: what to hunt, report shape |
| `scripts/metrics.py` | Repo mode, stage 1: `uv run --script <skill base>/scripts/metrics.py <repo>` |

These cover the four checks this estate runs, not every check worth running; for an artefact that fits none, reason from the shared method above and say which mode you adapted.

## Anti-patterns

| Pattern | Problem | Fix |
|---------|---------|-----|
| Checking in the authoring session | It can only find that the work agrees with itself | A fresh subagent, always: the essayeur, or change mode's plain reviewer |
| Vague scope | The checker loops or sweeps | An explicit file list, commit range or artefact path |
| One claim-mode essayeur for a whole large close | Overflows and dies before reporting | One narrow essayeur per axis |
| Pasting a record's text instead of its path | Proofreading, not verification | Give the path; let it check the claims against the estate |
| Relaying a clean result without its scope | A scoped pass gets read as a general one | Say what was checked and what was not |
| Splitting change or repo mode's lenses across three agents | Two to three times the cost, no extra real catches (Nov 2026 tests) | One reviewer, three passes |
