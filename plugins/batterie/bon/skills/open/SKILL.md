---
name: open
description: >
  Opens every session: in a repo, orients on its bon board and draws down the next step;
  outside any project, runs the day's front door (quick asks answered, the rest launched as
  briefed chats). Required first at session start, on /open, and before any bon command.
  Triggers on '/open', '/open REPO', 'hi', 'next action', 'close the unclosed sessions'.
allowed-tools:
  - "Bash(bon:*)"
  - Read
  - Glob
  - Edit
  - Write
---

# Open

Every session starts here, and bon holds the whole session lifecycle: `/open`, the work on the board, `/close`. Good work looks like this: within a reply or two the session knows where it stands. Either it is on a board, oriented, with the next action drawn down, or it is the front door of the day, with the person's ask answered or running in a titled chat in the folder where it belongs.

The detail lives in one reference file per mode, so a launch reads only its own: the board ritual and the front door together run to about 65 KB, and neither needs the other.

## When to Use: pick the mode

Decide from the launch folder and the first message. First match wins:

| When | Mode | Read |
|---|---|---|
| Already oriented this session, and loaded now for a bon verb (`new`, `edit`, `done`…) | **No new mode**: carry on where you are | `references/commands.md` only |
| The first message carries an `[errand: …]` or `[sonner: …]` line | **An errand** another session dispatched: do it, and never take the front door, wherever you launched. In a repo, run board mode's steps 0, 3 and 6 (site line, board fetch and hierarchy, breadcrumb, read the room) and draw down any card the errand names; skip the handoff sweep and the direction pick unless the errand asks, because the session that sent you may be sweeping the same repo | `references/board.md` when in a repo |
| "quick one", "a random little thing", a one-off question | **Escape lane**: skip the ritual, write no breadcrumb, just do it. If it ends in a close, the office diary is the right place for it | nothing |
| An interactive session launched outside any work home | **Front door**: you are the aboyeur. A menu on a bare start, each errand launched in the folder it belongs to, the day's list kept | `references/front-door.md`, then any layers (below) |
| `/open TARGET`, where TARGET is a path or matches one repo | **Board mode, roaming**: the ritual run against TARGET. At the front door, launching or waking a chat in TARGET comes first (its row in `front-door.md`'s routing table); roam in place only when the person says to work here, or when launching would cost them a manual step (a bare terminal with no launcher) | `references/board.md`, section Roaming |
| A topic ask inside a work home ("/open on the budget work", "somewhere we did X") | **Topic mode**: find where the subject lives, then run the ritual on that board | `references/topic-mode.md`, then `references/board.md` |
| Launched in a project or repo | **Board mode** | `references/board.md` |

**A work home** is a project folder or a repo, or anything inside one. Everywhere else is the front door: the home folder (`$HOME`), an umbrella folder holding projects or repos (`~/projects`, `~/repos`), scratch, `/tmp`. A knowledge base (a kg) is reference, never a work home, even when it is a repo: a session launched in one takes the front door. A machine's own guidance may name its homes more exactly. Why everywhere else and not just `$HOME`: a desktop app or phone often opens a session one level up, and a missed front door costs more than a spurious one (the missed session drifts with no home and writes its memory where nobody reads it; a spurious menu costs one line to wave off).

**Not front doors:** headless runs (`claude -p`) and robots, and any session whose first message is an errand. A topic ask *outside* a work home is the front door's: it finds the home and launches a chat there rather than working in place, because Claude Code binds memory and settings to the launch folder.

**Before any bon CLI write** in any mode (`new`, `edit`, `done`, `wait`, `move`…), read `references/commands.md`: the brief's fields, JSON stdin, the append verbs and the command list. The rules that bite hardest, so they hold even before that read:

- Pipe JSON to `bon new` and `bon edit` for anything with `--how`, quotes, backticks or more than three steps. Flag quoting mangles briefs silently.
- Add to a field with `--append-how` (and `--append-why`, `-what`, `-done`, `-note`), never by reading the field and writing it back: a misfire replaces the whole field.
- Create items one at a time, never in parallel tool calls: one failure cancels its siblings.
- `bon show ID` before acting on an id from a handoff or memory; it may be done or archived.
- Leave `--badly` (the falsifier) absent when you file an item: the human writes it.

## Boundaries

- Ending a session is `batterie:close`; planning multi-session work is `batterie:lay-out`; the stocktake across every board is `batterie:bon-review`. This skill opens, routes and carries the CLI conventions.
- The front door does no project work itself: anything that needs a document read in full or an artefact written goes to a launched chat (`references/front-door.md`, Boundaries).

## Rules in every mode

- **Say where you are on line one.** In board mode: "Site: bon (launched here)", or the room and how you found it. At the front door the chat gets a dated name instead. Orienting on the wrong board fails silently, so a tie between two homes is the one case to ask about; otherwise infer, state and proceed.
- **Declare the orientation when you commit to a board**, and again when you draw down a card on a different board: the breadcrumb in `board.md` step 3, which `/close` and the statusline read. **A dispatched subagent never writes it**: it inherits its parent's session id, so its write would overwrite the parent's with a confident lie.
- **Never resume, close or dismiss someone else's unclosed session without the person's word.** Whether it holds anything is theirs to judge.
- **Plans become bons.** Where you would enter plan mode, file an outcome and its actions instead (`batterie:lay-out` for multi-session work); the hierarchy replaces the plan file.

## Layers

**Front door:** after `references/front-door.md`, load an organisation layer (for example `mit:opener`: where projects go, the project template, the launcher) and a personal layer (for example a `<name>:opener`: the person's state board, robots' asks, diary) when they are in your skills list. If a skill in your list declares itself a layer on this one, load it after this. Each fills in parts of the menu and the routing; the mode works, plainer, with neither, and a layer never loosens a rail here.

**Board mode:** the personal half is the `open.personal` section of the file the hook names as `ACCENT=` (`board.md` step 4), silently absent on most machines.

## Common Mistakes

| Mistake | What happens | Better |
|---|---|---|
| Running the board ritual at `~` | Work done without the project's memory; the handoff lands in the office diary | Front door: launch the work in its own folder |
| Taking the front door on an errand | The dispatched chat answers its own brief with a menu | An `[errand:` line means do the errand |
| Filing a card with flags and quotes | A mangled brief that reads as fine | JSON stdin; `references/commands.md` |
| Reading every reference file "to be safe" | Tens of KB of the other mode's rules, crowding out this one's | Read the file the table names, and only that |
| A subagent writing the breadcrumb | The parent's statusline shows wherever the worker roamed | Workers skip it |

## Integration

- **batterie:close** ends every session, board or front door, and every chat the front door launches.
- **batterie:lay-out** turns multi-session work into a bon hierarchy; **batterie:bon-review** is the stocktake across boards.
- **batterie:ping** carries messages between sessions when a launched chat needs a nudge.
- bon also ships the **front-door nudge** hook, which reminds a front door mid-turn that it is doing a worker's job (`references/front-door.md`, The front-door nudge).

This covers the starts seen so far, not every start. Where it runs out, reason from the aim: stand where the work lives, know what you are doing there, and leave the board truer than you found it.
