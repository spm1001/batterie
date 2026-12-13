# trousse — Project Context

Trousse is a **skill drawer** for Claude Code — a tight set of general-purpose SKILL.md files that teach Claude specialized workflows (code review, skill authoring, context isolation).

It does NOT own session lifecycle hooks or scripts. Those belong to [bon](https://github.com/spm1001/bon), which owns the full session protocol (hooks, handoffs, briefings, tactical tracking).

## Skill homes — what belongs in trousse

Public trousse is a **tight, general-purpose knife-roll**: skills a stranger on the internet would genuinely seek out. Public status is *earned*, not the default — most skills belong elsewhere. Today it holds two: `skill-forge` and `deep-review`, plus one agent, `essayeur`.

**The home test now lives in skill-forge** ("Where a Skill Lives — and Adding to One You Don't Own", moved there 24 Oct 2026), because every Claude writing a skill loads skill-forge first and almost none reads this file. On this estate the three homes are the public kit (`batterie@batterie`, sourced here and in the sibling repos), the team kit ([`ITV/mit-kit`](https://github.com/ITV/mit-kit), plugin `mit`), and Sameer's personal kit ([`spm1001/sameer-kit`](https://github.com/spm1001/sameer-kit), plugin `sameer`). A personal skill that adds to a team or public one is a **layer**: same name, a description starting "Layer on `<kit>:<name>`", and the base loads any declared layer (first instance: `mit:inbox-clean` with `sameer:inbox-clean`, 24 Oct 2026; rule in mit-kit's CLAUDE.md, naming section).

**Between the team kit and the personal drawer, the test is contribution, not access** (Sameer, 2026-09-13, decided 2026-09-23 on batterie-de-savoir-kucowa): would a teammate's patch make sense, *and* would they believe it was welcome? A useful tool in a drawer named after one person fails the second half by the name alone — from July to 23 Sep 2026 the commons drew 24 commits from teammates, while six core suite repos (bon, trousse, mise-en-space, accomplis, batterie-de-savoir, trousse-personal) had drawn 5 in their whole history. So a tool a colleague could sensibly patch goes to the commons even though Sameer wrote it (toise moved there as `mit-codebase-health` on 2026-09-23); what stays personal is conventions, plus a deliberately small set he keeps the right to break (scaffold, server-checkup — homelab-flavoured).

**"General-purpose" is not the bar for public trousse** — plenty of generic skills (server checkups, codebase health) are things no stranger would seek. The bar is stranger-*appeal*, because public status is an ongoing maintenance tax (genericise, de-brand, document for strangers) paid only when the reach is real. Anthropic's `knowledge-work-plugins` now covers the broad-utility ground (data, design, docs, marketing) — so trousse needn't be a wide drawer; mine those for ideas, adopt only on a clean drop-in.

*(This rule drove the 2026-07 slim-down from 18 skills to 4 — bon `trousse-pijuha`.)*

## Versioning & releasing (suite-managed)

trousse ships as part of the **Batterie de Savoir** suite, which carries **one suite-wide version**. So:

- **Do NOT hand-bump `.claude-plugin/plugin.json` to release.** This repo's own `plugin.json` version is **local-dev-only** — the assembler stamps every published plugin to the suite version, overwriting it.
- **Release via `/ship`** from this working tree — it bumps the suite version centrally and ships the change (a 2-repo push: this repo + the central suite bump). Never hand-run the assemble.
- **A `CLAUDE.md` / `instructions.md` / `skills/` edit here is vendored content** — it must ride a suite bump (a publish) to actually ship, or the assembler quarantines the plugin. `docs/` / `.bon/` edits are free.

Full picture: `spm1001/batterie-de-savoir` → `CLAUDE.md` "Versioning convention" + `.bon/understanding.md`.

## Compatibility

**Tested with Claude Code:** 2.1.x
**Minimum required:** 2.0 (plugins API)

## Installation

Two paths:

| Path | Command | Skill names |
|------|---------|-------------|
| **Plugin** (recommended) | `claude plugin marketplace add spm1001/batterie` then `/plugin install batterie@batterie` (trousse ships inside it since the kit fold) | `/batterie:deep-review` |
| **Manual** | `git clone` → plugin auto-discovers | `/deep-review` |

The plugin system discovers skills from `skills/*/SKILL.md` — no hooks, no settings.json registration needed.

## Skill Architecture

### Types

| Type | Trigger | Example |
|------|---------|---------|
| User-invocable | Slash command | `/deep-review`, `/skill-forge` |

### Conventions

- Descriptions carry no `(user)` tag (dropped 13 Dec 2026, trousse-lecuto): the plugin prefix shows provenance, the tag costs listing budget, and Cowork drops skills carrying it. skill-forge's lint now flags it.
- `user-invocable: false` for skills loaded programmatically (companion skills)
- Reference files live in `references/` subdirectory, linked from main SKILL.md

### Current Skills (2)

deep-review, skill-forge

The 27 Sep 2026 rename (5eab669) made titans `deep-review`, ardoise `fresh` and deglacer `transcripts`, retired the `review` alias, and moved hublot to sameer-kit as `claude-tmux`. On 13 Dec 2026 `fresh` folded into skill-forge as its probe mode (`skills/skill-forge/references/probe.md`; estate-gofuko, trousse-haletu); `scripts/ardoise.sh` stays here as the engine probe mode drives. On 13 Dec 2026 `transcripts` and its CLI, deglacer, moved to bon with their history (estate-mojiti), so trousse holds only checking skills. Measuring whether a skill helps is a separate personal skill, `sameer:banc`. No commands. See "Skill homes" above for where everything else went.

### Deep Review and the essayeur agent

Trousse ships the suite's one **agent**, `agents/essayeur.md`, registered as `batterie:essayeur` (plugin agents take the kit's prefix). It is the cold checker behind three of deep-review's four modes (repo, claim, record); change mode uses a plain `general-purpose` reviewer instead, since it matched the essayeur's catches at half the cost (trousse-dociwa, 13 Dec 2026). `/deep-review` is the router (trousse-lokafi, 13 Dec 2026, merging deep-review, the MIT kit's codebase-health and sameer-kit's essayeur and cold-reader agents; design in estate `docs/2026-12-12-merge-reviewer.md`):

| Mode | Checks | Mode file |
|------|--------|-----------|
| change | a diff, through three lenses: **Mnemosyne** (what broke; replaced Epimetheus Oct 2026), **Metis** (craft), **Prometheus** (foresight) | `references/change.md` + `REVIEWERS.md`, `SYNTHESIS.md` |
| repo | a whole codebase: `scripts/metrics.py`, then cracks, dustballs, goofs | `references/repo.md` + `principles.md`, `suppression.md`, `evidence.md` |
| claim | work said to be done, against `--done` and `--badly` | `references/claim.md` |
| record | a handoff or doc, as its next reader | `references/record.md` |

The agent's prompt holds only the shared core (cold, refute, cite, PLAUSIBLE, report-never-edit, budget, the house preferences as plain rules); each mode's own method, such as claim mode's independent re-measure, lives in its mode file, which the agent reads itself through `${CLAUDE_PLUGIN_ROOT}`, so **the method lives in the mode files and callers stay short**. bon's `/close` (record) and sameer-kit's work-the-board (claim) dispatch the agent without loading the skill, so a mode file edit reaches them on the next publish. The change mode keeps our own lenses rather than Anthropic's `/code-review`, which caught 21 and 23 of 42 known regressions against 28 and 28 for the general-purpose reviewer the essayeur replaced (banc-vigila, Dec 2026). The essayeur, judged as the change reviewer beside that plain reviewer on a fresh panel, caught 25 and 24 against 28 and 27 at about twice the cost per review, so change mode went back to the plain reviewer (trousse-dociwa, 13 Dec 2026). The assembler (spm1001/batterie `assemble.sh`) wires component `agents/` into the kit manifest since this change; before it, a component shipping `agents/` failed the fold.

## Extending trousse

### Adding a New Skill

1. Create `skills/<name>/SKILL.md` with frontmatter
2. Add `skills/<name>/README.md` (optional but recommended)
3. Plugin auto-discovers from `skills/*/` — no hardcoded list

### Reference Files

Skills can have a `references/` subdirectory:
- Read as-needed, not loaded automatically
- Linked from main SKILL.md with "When to read" guidance
- Naming: UPPERCASE for major references, lowercase for specific topics

## Testing

### Mechanical (pytest)

```bash
uv run pytest           # All tests
uv run pytest -x        # Stop on first failure
uv run pytest -k close  # Single skill
```

Tests check:
- CSO linter pass + score >= 95/100
- Referenced files exist
- Scripts executable with shebang
- Anti-patterns table format consistency

### Semantic (deep-review)

For "does this skill actually make sense?" — use `/deep-review` (change mode). Its reviewer's three lenses catch issues the linter can't see (stale references, semantic contradictions, missing error handling).

## Architecture References

| Document | What it covers |
|----------|---------------|
| `docs/error-patterns.md` | Common issues and troubleshooting |

The handoff contract (`HANDOFF-CONTRACT.md`) lives in bon — it specifies bon's session protocol.

### Cross-Skill Routing

- **Reading or searching past sessions, or running jq on `~/.claude/projects/**/*.jsonl`** → `/transcripts`, which lives in bon with its CLI, deglacer, since 13 Dec 2026 (estate-mojiti).

## README skill table is generated

The Skills table in README.md (between `GENERATED:SKILLS` markers) is rendered from
`skills/*/SKILL.md` frontmatter — never hand-edit it. After adding, removing or renaming
a skill: `uv run --script ../batterie-de-savoir/scripts/render-skills.py .` from the repo
root. CI re-checks it on every push (fetching the published copy from spm1001/batterie
main, `plugins/batterie/suite/scripts/render-skills.py`, byte-identical to the source), so a stale table fails the build. If a table one-liner reads badly, fix the
SKILL.md description (skill-forge), not the table.
