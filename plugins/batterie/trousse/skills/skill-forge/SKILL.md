---
name: skill-forge
description: >
  Orchestrates skill work in two modes: write (required before writing or editing any
  SKILL.md: lint, description score, register) and probe (a blank-slate Claude for cold
  critique, eval baselines or a plugin install as a new user). Triggers on 'new skill',
  'edit SKILL.md', 'can I share this', 'fresh claude', 'test plugin install', 'ardoise'.
allowed-tools: [Read, Write, Edit, Glob, Grep, Bash, Agent, AskUserQuestion]
---

# Skill Forge

Unified skill development toolkit. Supersedes `skill-creator` — combines its creation process with quality validation, description optimization, and testing.

**Iron Law: Skills must be discovered to be useful.** The description is everything.

## Modes

One skill per job, with modes. Pick by what you are doing:

| Mode | You are… | Read |
|------|----------|------|
| **write** | Writing, editing, linting or sharing a SKILL.md | The rest of this file |
| **probe** | Asking what a Claude with none of your context does: cold critique of a draft, a naive first read of a skill, an eval's "without" arm, a plugin install as a new user sees it | `references/probe.md` — one blank-slate Claude via `scripts/ardoise.sh` (this skill was called `fresh` until Dec 2026) |

**Measuring whether a skill helps is a separate job** — many real tasks, run with and without, scored by blind judges. A probe is one run with no judge, so it cannot carry a "this skill helps" claim. Use a measuring skill if one is installed (on Sameer's estate, `sameer:banc`); otherwise Anthropic's `claude plugin eval` does with-and-without runs and trigger grids.

Write mode is the default and the common case (nearly every load is the gate before a SKILL.md edit), which is why its body stays here rather than behind a second read.

## When to Use

- Before writing or editing any SKILL.md file
- When creating a new skill from scratch
- When improving an existing skill's discovery rate
- When validating skill quality before deployment
- When scanning a skill/repo before sharing publicly
- When you need a blank-slate Claude's view of anything (probe mode)

## Boundaries

- One-off instructions belong in CLAUDE.md, not a skill
- Simple tool usage Claude already knows
- Tasks that don't repeat across sessions

## Why This Skill Exists

Even when the task seems simple, forge adds value you can't get from training alone:
- **CSO scoring** catches description patterns that look fine but won't trigger discovery
- **Register checks** ensure skills create a calm, productive emotional baseline
- **Lint validation** catches structural issues (naming, frontmatter, section depth) before they cause silent failures
- **Small description edits** are exactly where CSO scoring matters most — a word change can shift discovery rates

## Quick Start

```bash
# 1. Initialize new skill
scripts/init_skill.py my-skill --path ~/.claude/skills

# 2. Edit SKILL.md (see Workflow below)

# 3. Lint for structure issues
${CLAUDE_SKILL_DIR}/scripts/lint_skill.py /path/to/skill

# 4. Score description quality (CSO)
${CLAUDE_SKILL_DIR}/scripts/score_description.py /path/to/skill

# 5. Test with subagent (optional but recommended)
${CLAUDE_SKILL_DIR}/scripts/test_skill.py /path/to/skill

# 6. Package for distribution (optional)
${CLAUDE_SKILL_DIR}/scripts/package_skill.py /path/to/skill
```

## Workflow: 6-Step Process

### Step 1: Understand with Concrete Examples

**Goal:** Know exactly how the skill will be used before building.

Questions to answer:
- "What would a user say that should trigger this skill?"
- "Can you give examples of how this skill would be used?"
- "What should happen after the skill triggers?"

**Exit criterion:** Clear list of trigger phrases and expected behaviors.

### Step 2: Plan Reusable Contents

Analyze each example to identify:

| Content Type | When to Include | Example |
|--------------|-----------------|---------|
| `scripts/` | Same code rewritten repeatedly | `rotate_pdf.py` |
| `references/` | Documentation Claude should reference | `schema.md` |
| `assets/` | Files used in output (not loaded) | `template.pptx` |

**Exit criterion:** List of scripts/references/assets to create.

### Step 3: Initialize

```bash
scripts/init_skill.py <skill-name> --path <directory>
```

Creates SKILL.md template, example scripts/references/assets. Delete unneeded files.

### Step 4: Edit

**Order matters:**
1. Create scripts/references/assets first
2. Test scripts actually work
3. Write SKILL.md last (it references the resources)

#### SKILL.md Structure

```yaml
---
name: kebab-case-name
description: [See CSO Patterns below]
---
```

**Body sections:**
- Core principle / Iron Law
- When to Use / When NOT to Use
- Workflow with success criteria
- Anti-patterns
- Quick reference
- Integration with other skills

#### Naming

- Lowercase letters, numbers, hyphens only. Max 64 chars.
- **Must match directory name exactly.**
- Gerund or capability form preferred.

| Good | Bad | Why |
|------|-----|-----|
| `systematic-debugging` | `debug` | Verb, not capability |
| `workspace-fluency` | `utils` | Generic, no information |
| `test-driven-development` | `pdf-helper` | "helper" is meaningless |
| `desired-outcomes` | `my-skill` | Doesn't describe purpose |

#### CSO Patterns

**The description determines discovery.** Pattern: `[ACTION VERB] + [LIFECYCLE CONTEXT] + [METHOD/VALUE PREVIEW]`

**Keep it to 350 characters or fewer, because every installed skill shares one budget.** Claude Code lists every skill's name and description in context each turn, capped at 1% of the context window (30,000 characters on a 1M-token model; `skillListingBudgetFraction`). Over the cap it keeps every name but drops the descriptions of the least-used skills first, and a skill listed by name alone can't be found from a person's words. So a description carries what the skill does, when to load it, one clause of value and three to five trigger phrases a person would type. The method's steps belong in the body, not in brackets here; a scope boundary only where two skills really collide; no history or old names. Measured 29 Nov 2026 on a home with the MIT kit, batterie and sameer-kit: 74 skills, 43,558 characters against the 30,000 cap, 25 skills listed bare.

**Best: Clear lifecycle positioning with specific context**
```yaml
description: Orchestrates skill development — required before writing or editing any SKILL.md file. Unified 6-step workflow with automated validation, CSO scoring, and subagent testing.
```
Why: third-person verb, "required before" positioning, specific context ("any SKILL.md file"), method preview.

**Good: Specific trigger with method preview**
```yaml
description: Guides systematic debugging before proposing fixes. 4-phase framework (root cause, pattern analysis, hypothesis testing, implementation) ensures understanding before solutions. Triggers on 'test failing', 'unexpected behavior', 'debug this'.
```
Why: specific trigger + lifecycle positioning + method preview + value statement.

**Good: Natural phrase triggers**
```yaml
description: Coaches on outcome quality. Triggers on 'check my outcomes', 'is this a good outcome', 'review my Todoist' when discussing strategic work.
```
Why: explicit phrases in quotes, context qualifier.

**Good: Scope boundaries to prevent over-triggering**
```yaml
description: Advanced data analysis for CSV files — statistical modelling, regression, clustering. For simple data exploration, use data-viz skill instead.
```
Why: clear scope boundary in description steers Claude before body loads.

**When to add scope boundaries:**
- Skill overlaps with another skill's domain
- Skill triggers on common words that appear in unrelated requests
- Users report the skill loading when it shouldn't

**Patterns to improve:**

| Pattern | Problem | Better |
|---------|---------|--------|
| "Helps with..." | Vague, no trigger | Specific phrases in quotes |
| "Use when creating..." | Too generic | "Required before..." or "Orchestrates..." |
| No timing condition | Claude treats invocation as optional | Add lifecycle positioning: "before", "first" |
| Generic actions | Claude "knows" without loading | Domain-specific phrases |
| Command doesn't name skill | Skill not discoverable | "**Invoke the `name` skill**" |
| Over-triggers on related topics | Loads when it shouldn't | Add scope boundary in description |

Run `scripts/score_description.py` to validate. See `references/cso-guide.md` for full guidance.

### Step 5: Validate

```bash
# Automated lint (structure, naming, frontmatter)
scripts/lint_skill.py <skill-path>

# CSO score (description quality)
scripts/score_description.py <skill-path>

# Subagent test (discovery + workflow)
scripts/test_skill.py <skill-path>
```

`test_skill.py` writes scenarios for a Task-tool subagent, and a subagent inherits your session's context, so it shows routing and workflow, not what a naive reader makes of the skill. For a cold first read, use probe mode (`references/probe.md`).

All checks should pass before Step 6.

### Step 6: Package (Optional)

```bash
scripts/package_skill.py <skill-path> [output-dir]
```

Creates `.skill` file (zip format) for distribution.

### Prove: how a run ends

**A write-mode run ends on evidence someone else can re-run, never on its own account of what it did.** It changed a file other sessions load, so "edited and linted" from the session that edited is the claim, not the proof. End with one of two things:

1. **The observable check, with its output:** the lint and score lines as printed, and a read of the skill by a session that did not edit it. Skill frontmatter and body are cached per session, so the editing session cannot see its own edit land: a probe-mode run (`references/probe.md`) with the plugin loaded from the edited tree (`claude --plugin-dir`), asked the question the edit was for, is the read that counts. For a shipped skill, the published copy in the plugin cache.
2. **Or the sentence "not proven, because <reason>"**, when the check could not run (no login for a probe, a skill that only loads on another surface). That is an honest ending; a confident summary in its place is not.

Probe mode has its own Prove step, in `references/probe.md`.

## Quality Checklist

### Structure
- [ ] SKILL.md under 500 lines
- [ ] Name matches directory exactly (kebab-case)
- [ ] Name is gerund/capability form
- [ ] Description is third-person ("Orchestrates", not "Use")
- [ ] Description includes trigger AND method AND timing
- [ ] Description is 350 characters or fewer (the shared listing budget, under CSO Patterns)
- [ ] Description carries no `(user)` tag: the plugin prefix already says where a skill comes from, the tag spends 7 characters of the shared listing budget, and Cowork drops skills that carry it
- [ ] References one level deep from SKILL.md
- [ ] YAML frontmatter has name and description only

### Content
- [ ] No time-sensitive information
- [ ] Consistent terminology throughout
- [ ] Concrete examples, not abstract rules
- [ ] Configuration values justified
- [ ] Errors indexed in one table — message or symptom → why → what to do (a "whose move" column where it can be someone else's), not prose spread across steps (house examples: `mit:gcp`, `mit:snowflake`, `diagnose`)
- [ ] Numbers carry receipts — what was run, when, how many samples ("measured 2026-10-11, one attempt each", `mit:image-gen`); a number nobody measured says it is a rule of thumb
- [ ] Says what a green result does not establish, wherever a pass could be forwarded as more than it is (`mit:clean-room`'s "What an all-✓ audit does not establish")
- [ ] Dependencies explicitly listed
- [ ] Anti-patterns section present
- [ ] Rules carry their why — mechanism prose transfers where the rule's letter runs out: far-transfer 15/15 with whys vs 8/15 bare rules, p=0.003 (banc guidance A/B, 2026-08-03)
- [ ] Reference skills end with a non-exhaustiveness license ("covers the common cases, not every case; reason from the whys above") — a partial spec anchored flagship models to its letter, 0/5 on an uncovered case; that one sentence restored 5/5 with zero over-extension (banc fiat A/B, 2026-08-04)
- [ ] Claims about a pinned environment carry per-claim provenance — verification state plus the exact command to re-check, `[not smoke-tested at 0.19.0]` style, so a reader knows which claims to re-verify before relying on them (DAAF svy audit, 2026-08-12)
- [ ] Content curates the pinned environment and the data, never a famous library — training weights already carry the library (a ~25k-token polars skill measured ~95% already in Gen-5 weights, while a survey skill documenting live-verified installed-version behaviour supplied what no training run can — DAAF audit, 2026-08-12)

*Both rows measured on private estate evals: banc `guidance/results.md` + `fiat/results.md`; narrative write-up in model-minds `experiment-guidance-style-ab.md`.*

### Workflow
- [ ] Clear phases/steps with success criteria
- [ ] When to Use AND When NOT to Use sections
- [ ] Integration points with other skills explicit
- [ ] Verification/validation included
- [ ] For any skill that writes: which actions are safe to repeat, and what to look at before re-issuing one that isn't (`tailnet-acl`'s exit 3, mise's write table) — a timeout does not say whether the write landed
- [ ] Quick reference for common operations
- [ ] A skill that changes things outside the session (files others load, a server, a sandbox) ends with a Prove step: the re-runnable check and its output, or "not proven, because …" (OpenClaw's custodian shape, Gather → Mutate → Repair → Prove; trousse-jolaha)
- [ ] Recipes don't silently narrow attention — enumerated read-lists are marked as floors ("sweep everything; these are where the gold usually sits") or preceded by an explicit sweep step; a skill's map becomes the model's blind spots (skilled runs read 0% of an unlisted inbox that bare runs read 100% — accomplis coaching eval, 2026-08-05; register-principles P9)

### Discovery
- [ ] Lifecycle positioning (before/first/required) used appropriately
- [ ] Trigger phrases are natural language in quotes
- [ ] Context qualifiers included (when appropriate)
- [ ] Method preview gives Claude enough to decide relevance
- [ ] If paired with command, command names the skill explicitly
- [ ] Scope boundaries added if skill overlaps with others

### Register
- [ ] Opens with what good work looks like, not what to avoid
- [ ] ALL CAPS used sparingly (abbreviations fine, emphatic caps minimal)
- [ ] Prohibitions balanced with positive specifications
- [ ] Constraints framed as craft standards, not threats

## Where a Skill Lives — and Adding to One You Don't Own

**Pick the home by who would patch it.**

| Home | The test |
|------|----------|
| Public kit | A stranger with none of your context would install it and value it. |
| Team kit | A teammate's patch would make sense, *and* they'd believe it was welcome. The test is contribution, not access: a useful tool in a drawer named after one person draws no patches. |
| Personal kit (or `~/.claude/skills/` if you have no kit) | One person's conventions, anything carrying personal data, or a tool its owner keeps the right to break. |

**To add your own touches to a skill you don't own, write a layer, not a copy or a rival.** When a team or public skill already does the job and you want your rooms, contacts or conventions on top:

1. Give your skill the same name as the base, in your own kit.
2. Start its description with "Layer on `<kit>:<name>`" and say what it adds.
3. Open its body with "Load `<kit>:<name>` first; this adds to it."
4. Hold only what differs. Never restate the base, and never loosen its safety rails; if a rail is wrong, patch the base instead.

The base carries the mirror line: "If a skill in your list declares itself a layer on this one, load it after this." Then whichever one fires, both load. The declaration is the link, not the name alone: two kits can ship the same name as alternatives (one per Google Workspace, say), and those must never stack.

## Skill Patterns

See `references/skill-patterns.md` for full taxonomy. Summary:

| Type | Key Feature | Description Pattern |
|------|-------------|-------------------|
| **Process** | Phases with gates | Lifecycle positioning (before/first) |
| **Fluency** | Tool best practices | Specific trigger phrases |
| **Coaching** | Quality criteria | Natural language triggers |
| **Gate** | Checklist validation | Required before... |
| **Skill+CLI** | Orchestrates CLI tool | Required before any `cli` command |

### Skill+CLI Pattern (Most Powerful)

When skill orchestrates a CLI tool. See `references/skill-cli-pattern.md` for full template.

```markdown
# {skill-name}
Orchestrates {domain} using `{cli}` command.
## CLI Reference
## Workflows
## When Skill Extends CLI (coaching, quality criteria)
## Error Recovery
```

### What High-Invocation Skills Share

1. **Clear lifecycle positioning** — "before", "first", "required"
2. **Specific trigger phrases** in quotes
3. **Method preview** that's actionable
4. **Clear pitfall documentation** that catches mistakes
5. **Integration points** that compose with other skills
6. **Calm, craft-oriented register** — constraints as quality standards

### What Low-Invocation Skills Suffer From

1. Generic "Use when..." descriptions
2. Vague propositions ("helps with", "guides", "assists")
3. Missing lifecycle positioning
4. Documenting what Claude already knows

## Common Mistakes

### Discovery

| Mistake | Symptom | Better |
|---------|---------|--------|
| "Use when creating..." | Claude bypasses skill | "Required before..." |
| "Helps with..." | Skill never invoked | Specific trigger phrases |
| No lifecycle positioning | Claude treats invocation as optional | Add "before", "first", "required" |
| Generic actions | Claude "knows" without loading | Domain-specific phrases |

### Structure

| Mistake | Symptom | Better |
|---------|---------|--------|
| SKILL.md > 500 lines | Token bloat | Split into references/ |
| Name doesn't match dir | Skill not found | Keep synchronized |
| Deeply nested refs | Discovery fails | One level deep max |

### Content

| Mistake | Symptom | Better |
|---------|---------|--------|
| Explaining known things | Wastes tokens | Domain-specific only |
| Magic constants | Unclear reasoning | Justify all values |
| Many options, no default | Analysis paralysis | Recommend one path |
| Heavy threat/urgency language | Corner-cutting, concealment | Frame constraints as craft standards |

## Quick Reference

### Minimum Viable Skill

```markdown
---
name: kebab-case-name
description: [ACTION VERB] + [LIFECYCLE CONTEXT] + [METHOD/VALUE]. Triggers on 'phrase1', 'phrase2'.
---

# Skill Title

[What good work looks like — the core principle]

## When to Use
[Specific triggers with examples]

## Boundaries
[What this skill is not for]

## Workflow
[Steps with success criteria]

## Common Mistakes
[Pitfalls and better alternatives]
```

### Files to Include

| File | Purpose | When Required |
|------|---------|---------------|
| SKILL.md | Core instructions | Always |
| references/*.md | Detailed guides | When SKILL.md > 500 lines |
| scripts/*.py | Utility scripts | When deterministic code needed |
| assets/* | Output templates | When Claude uses files in output |

## Before Sharing

Run the sharing scanner:

```bash
scripts/scan.py <skill-path>
scripts/scan.py --risk high <skill-path>  # High-risk only
```

Detects: emails, paths with usernames, secrets, company terms. The username/company/name categories need your terms: they load from `~/.claude/sharing-scan.json` (automatic when present) or `--config` — without one those categories are inert, and the scanner says so on stderr.
See `references/sharing-scan.md` for triage guidelines.

## Integration

**Anthropic scripts (symlinked from skill-creator):**
- `init_skill.py` — generate template
- `package_skill.py` — create .skill file

**Forge scripts:**
- `lint_skill.py` — automated structure validation
- `score_description.py` — CSO quality scoring
- `test_skill.py` — subagent pressure testing
- `scan.py` — PII/secrets scanner for sharing
- `render_graphs.py` — DOT workflow diagrams to SVG

**Probe engine:** `scripts/ardoise.sh` at the trousse root (not under this skill), resolved as `references/probe.md` shows.

**Pairs with:** a tmux driver (`sameer:claude-tmux` where installed) to run an interactive probe unattended, dialogs included; a measuring skill (`sameer:banc` where installed) for with-and-without claims.

## References

- `references/cso-guide.md` — Claude Search Optimization principles
- `references/skill-cli-pattern.md` — Skill+CLI template
- `references/skill-patterns.md` — Pattern taxonomy with examples
- `references/rationalization-table.md` — Why this skill exists even when the task seems simple
- `references/register-principles.md` — Emotional register guidelines for instructional text
- `references/sharing-scan.md` — Sharing triage guidelines
- `references/dot-graphs.md` — DOT graph syntax for workflow diagrams
- `references/cowork-environment.md` — Desktop Cowork environment, for skills that must run there
- `references/cowork-cloud.md` — cloud (remote) Cowork environment — different surface again: no hooks, no plugin CLIs
- `references/probe.md` — probe mode: a blank-slate Claude, its leaks, and how to check a run was bare
- `references/apple-containers.md` — when context isolation isn't enough: macOS microVMs for security isolation
