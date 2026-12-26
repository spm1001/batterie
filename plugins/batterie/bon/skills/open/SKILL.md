---
name: open
description: >
  Opens a project's bon board: the notes the last session left, what's ready to do, and how
  to keep the list true. Load BEFORE any bon command, and when starting work in a folder with
  a .bon/ board. Triggers on '/open', '/open PROJECT', 'next action', 'what should I work on',
  'where were we', 'add it to the board', 'mark that done'.
---

# Open: start where the last session stopped

A bon board is a project's to-do list, kept in `.bon/` beside the work. **Outcomes** are results somebody wants. **Actions** are the steps towards them. `/close` ends a session by leaving a note for the next one (a *handoff*), and this skill picks both up.

**Already open, and only here to change an item?** Go straight to `references/commands.md`. Read it before your first `bon new`, `bon edit` or `bon wait`.

## Starting

The session start printed what it found: outcomes, and lines like `HANDOFF=`. If that's been cut short, read the file it names.

1. **Read the notes.** That's every `UNPROCESSED=` file, oldest first, or the `HANDOFF=` one if there are none. For each `UNPROCESSED=` file:
   - Work what's under "For Claudes to come" into the project's `understanding.md` (the `UNDERSTANDING=` path). Rewrite the page so it reads as one; don't add to the end.
   - "Candidates" are board changes that session couldn't make. Make the ones that are still right, say which you dropped, and add `(minted YYYY-MM-DD)` to the heading to show it's been dealt with.
   - Then tick its line in that folder's `LEDGER.md`: `- [x] … (processed YYYY-MM-DD)`. If it has no line, add a ticked one. Keep the file.
   - Commit those edits when you've been through them (`Take in the notes up to 18 December`), or someone else will do it all again.

   If the user is waiting and there's a pile, read the newest, do what they asked, and say how many are left.
2. **Look at the board.** In a shared repo with nothing uncommitted, `git pull --ff-only` first, or you'll miss what others did. Then `bon list`. Write the relevant part in your reply: users often can't see command output.
3. **Say what you'd do next, and why.** If they've already said what they want, start on that.

## Doing an item

- **`bon show ID` first.** It may be out of date: check that the files it names exist, read the end of "how" for later notes, and see whether another item covers it. If it's wrong, say so and correct it.
- **`bon work ID`** turns its numbered steps into a checklist, and `bon step` ticks one off. The last step marks the whole item done, unless you add `--no-complete`. A `Baton:` line names the last note about this item: read that first.
- **If `bon work` is refused, it says why.** If another session in this folder has something in progress, leave theirs alone.
- **If the user says something's finished, mark it done.** Say so if what you can see disagrees, but it's their call.
- **`bon done ID --note "what happened"`**. Anything that was waiting for it becomes ready.
- **`bon wait ID "supplier's statement, due 5 January"`** when it's in someone else's hands.

**bon commits every change at once, and pushes it if the branch has a remote**, so other people on the project see it. Tell the user the first time. Two exceptions: a new board isn't shared until somebody commits `.bon/` once, and while there are commits of yours waiting to be pushed, board changes wait with them.

## Starting somewhere else

- **`/open NAME`**: go to that project's folder and do the same there. If two match, ask. Nothing was printed for it at the start, so read its `CLAUDE.md`, `understanding.md` and `handoffs/` yourself, and `cd` there in every command: bon uses the board of the folder you're in.
- **A subject rather than a project** ("the invoices thing"): look in the boards, the `handoffs/LEDGER.md` files, then past chats (`transcripts` skill). Say where you found it, then open that project.
- **Outside any project** ("what should I do today?"): find the boards, for example `find ~/projects ~/repos ~/code -maxdepth 5 -name .bon -type d 2>/dev/null`, and answer from them and from any notes nearby. If a skill in your list calls itself a layer on this skill's *front door*, read `references/front-door.md`, then load that skill and follow it instead.
- **A message with an `[errand: …]` or `[sonner: …]` line** came from another session. Do that job and skip the tour.

## If something's missing

- **No `bon` command:** read `.bon/items.jsonl`, but never edit it. Write the changes you'd make under "Candidates" in your handoff.
- **An item has vanished:** `bon restore ID` brings it back from git.
- **`ACCENT=` was printed:** that file holds this user's own additions. Follow its `## open.personal` section after showing the board.
