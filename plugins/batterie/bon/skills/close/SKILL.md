---
name: close
description: >
  Ends a session so the next one can carry on: finishes small things, puts the rest on the
  board, writes a handoff note and commits. Triggers on 'wrap up', 'let's finish', 'close out',
  'stopping for today', '/close', and requests that end 'then wrap up'.
allowed-tools: [Bash, Read, Write, Edit, Glob, Grep, Agent, AskUserQuestion, Skill]
---

# Close: leave it so someone else can carry on

You know things about this work that the next session won't. Pass them on, in the places it will look: the board, a handoff note, and the project's own docs. Match the effort to the session: ten minutes' work deserves a few lines, and a session with nothing to carry on needs no note at all.

## 1. See where things stand

```bash
"${CLAUDE_SKILL_DIR}/../../scripts/close-context.sh"
```

It prints the state of git and the board, then `HANDOFF_DIR`, `HANDOFF_FILE` and `SESSION_ID` for your note. If the path came out wrong, this skill is at `…/batterie/<version>/bon/skills/close` and the script is at:

```bash
ls -1d ~/.claude/plugins/cache/*/batterie/*/bon/scripts | sort -V | tail -1   # bon ships inside batterie@batterie since the kit fold
```

Most of what it prints is for information. These need something from you:

| If it prints | Then |
|---|---|
| `HANDOFF_DIR_SOURCE=ambiguous` | Choose the project you really worked in from the `HANDOFF_CANDIDATE` lines |
| `HANDOFF_DIR_SOURCE=global-fallback` | You're outside any project, so the note stays on this computer. If the work belongs to a project, put the note in that project's `handoffs/` |
| `HANDOFF_DIR_SOURCE=repo-root` | The project had no `handoffs/` folder, so this starts one. If the repo isn't the user's own, use `~/.bon/handoffs` instead |
| `HANDOFF_MIGRATED=…` | Old notes were moved for you. Include the move in your commit and say so |
| `WORKTREE_SESSION=true` | This folder will be deleted. Push or merge first, or say what would be lost |
| `SESSION_ID_SOURCE=unavailable` | Leave `session_id` blank. Don't guess it |
| `ACCENT=…` | That file is this user's own additions. Follow its `## close.personal` section after step 2 |

The note goes where the work was done, which isn't always where the session started. A subfolder with its own `handoffs/` keeps its own notes.

## 2. Look back, then act

Ask yourself: what did we miss? What could break later? What do the project's docs now say that's no longer true? What did I decide that nobody asked me to?

- **Do now** what takes a few minutes while you know it: a fix, a line in the docs, an item to mark done.
- **Put on the board** what needs another session, with enough in "how" for someone starting cold (`open` skill, `references/commands.md`). Break down any outcome that has no actions, if you know how.
- **Let the rest go.**

Get on with it: it can all be undone. Ask first only for something that can't be, that reaches other people, or that's the user's to decide.

No board? Don't start one now. The note is enough.

## 3. Write the note

Write it to `HANDOFF_DIR/HANDOFF_FILE`. Keep these headings and the block at the top (including `fond-v2`, the name of this layout), because the next session's start reads them. Leave out a section that has nothing in it, except "Decided without you".

```markdown
---
session_id: {SESSION_ID}
purpose: {one line: what the session was for. No colon followed by a space}
author: {your model, e.g. claude/opus-5.6}
items: {ids worked on, all on this one line, separated by commas. Not ones you only added. Leave the line out if none}
format: fond-v2
---

# Handoff — {YYYY-MM-DD}

## For the next Claude

### Done
- {what was finished, with ids. Say what you checked and what you didn't}

### Decided without you
- {choices you made that others will build on, and the obvious alternative. "None" if there weren't any}

### Reflection
{what the user said that matters later, and what worked or didn't}

### Uncertain
- {what you couldn't find out}

### Risks
- {what could trip up the next person}

### Opportunities
- {what to do next. The next session is shown the first sentence of each, so put the point there}

## For Claudes to come

{What's worth knowing about this project long after tomorrow. It goes into understanding.md. Usually a few lines or nothing.}
```

Then add it to the list of notes. The next session finds unread notes there:

```bash
"${CLAUDE_SKILL_DIR}/../../scripts/close-context.sh" --ledger-append "HANDOFF_DIR" "HANDOFF_FILE" "the purpose line"
```

If it prints `LEDGER_ERROR`, nothing was written: do what it says.

**When others will act on a long or complicated note, have it checked** by an agent that wasn't here. This plugin has one: `Agent(subagent_type: "batterie:essayeur")`, with `MODE: record` as the first line, the note's path, the claims that matter most, any big files to search rather than read, a limit of about 25 tool calls, and "end with `COLD READ COMPLETE — N findings`". Without that last line it didn't finish. Fix what's right.

**If the `bon` command isn't available,** add the changes you'd have made to the board under "For the next Claude", for the next session to make:

```markdown
### Candidates
- **NEW** action under `shop-hidora` — "Title" — why: … / what: … / done: …
- **DONE** `shop-bamuti` — "why it's finished"
- **EDIT** `shop-lopeka` — how: "text to add"
```

## 4. Commit and finish

Commit the work, the note and `LEDGER.md`, with any edits to `understanding.md` and older notes. Put an item's id in the message when there is one: `Add the contact page (shop-lopeka)`. Leave alone changes to the work that aren't yours. Push if that's usual here; otherwise offer, and say that until then other people won't see the note, or any later change to the board.

Tell the user, briefly: what's done, what's left and where it's written down, what you decided without them, and any question for them. Don't describe the steps of this skill, or list the ones you skipped. To carry on tomorrow, they open Claude in this folder and say so.
