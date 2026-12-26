---
name: bon-review
description: >
  Reviews the bon boards across all of someone's projects: what's stuck, stale, finished but
  not ticked off, or no longer wanted. Load before looking at more than one board. Triggers on
  '/bon-review', 'review my bons', 'stocktake', 'what's on my plate across everything', 'what
  needs closing'.
allowed-tools: ["Bash(bon:*)", "Bash(uv:*)", "Bash(git:*)", Read, Write, Glob, Grep, Agent, AskUserQuestion]
---

# Review the boards

At the end, the user knows what they've got on, and the boards say what's true. For one project, `bon list` is enough.

Two questions, and only one is yours. **Is it still true?** Check that against the files. **Is it still wanted?** Only the user knows. A quiet project may be finished and in use, or abandoned, and they look the same from here.

## 1. Gather

```bash
RUN=$(mktemp -d "${TMPDIR:-/tmp}/bon-review.XXXXXX"); echo "$RUN"      # write the path out in later commands
uv run --script ${CLAUDE_SKILL_DIR}/scripts/audit_survey.py > "$RUN/before.json"
```

It looks in the usual folders (`~/projects`, `~/repos`, `~/code` and so on). For anywhere else add `--roots FOLDER…`; to narrow it, `--repos NAME…`. Read what it prints to the screen: it says there if it left something out.

For each board you get its open items, recent finishes, whether it's gone quiet in git, and the folder. Tell the user which folders were searched: a project that isn't on this computer isn't counted. Any it lists under `stale_clones` need a `git pull` before you can trust them. Look in nearby notes too, for jobs that never reached a board.

Two more, if they help: `scripts/net_motion.py` shows whether the boards are growing faster than things get finished, and `scripts/orphans.py --repo FOLDER` finds items that commits mention but nobody ticked off.

**With only a handful of items,** read them, check them yourself and go straight to step 3.

## 2. Check what's true

Bring each project up to date first (`git fetch`, then `git pull --ff-only` if nothing's uncommitted). If you can't, say its answers may be out of date.

For a lot of items, send out read-only agents, about one per project and five at a time. Each writes its answers to a file in the run folder as it finishes. For every item:

| Answer | When |
|---|---|
| Done | What "done" asks for is there. Say what you looked at |
| Out of date | It names things that have gone or changed |
| Still to do | The text is right and the work isn't done |
| Waiting | On whom, and since when |
| Can't tell from here | It depends on a document, a website or an email. Say which |

Also ask for a sentence on what's really left whenever the item says something else. **Expect far more items that need correcting than closing.** That's a good result.

## 3. Tell the user, then stop

Put it in your reply, project by project: what's moved, what's stuck, what has a date coming up. Lead with what needs them. With a lot of projects, ask about whole projects and outcomes first ("still want this?") before showing any list of items.

- **`badly`** on an outcome is what the user said would show it had gone wrong. Check against that as well as "done".
- **Parked items** (`bon list --someday`) say when to look again. Has that come?

**Change nothing until they've answered.**

## 4. Make the changes

`cd` into the project first: bon uses the board of the folder you're in. Look at each item again just before you change it, in case someone else has since.

| They say | Do |
|---|---|
| It's finished | `bon done ID --note "…"`. If an outcome still has open actions, deal with those first |
| Not now | `bon someday ID "when to look again"` |
| Drop it | `bon done ID --note "dropped: why. Look again if …"` |
| Part of something else | Add it to that item, then close this one with a note saying where it went |
| Correct it | `bon edit ID --append-how "CORRECTION 2026-05-04: …"`. If the numbered steps are wrong, rewrite `what`. Ask before changing `done` |

Run the survey again, say what changed, and give the path of the run folder if they'd like to keep it.

If the session start printed `ACCENT=`, that file has this user's own way of doing reviews, under `## review.personal`.
