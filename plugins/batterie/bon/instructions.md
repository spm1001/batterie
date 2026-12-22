# Bon — Instruction Shard

Auto-loaded via `~/.claude/rules/bon.md`. Only what has to be known before a skill loads; `/open` and `/close` carry the rest.

**Invoke `Skill(open)` at session start and before any bon command.** In a repo with `.bon/` it runs the board ritual; outside any project or repo it runs the day's front door. End with `/close`.

**Check a brief for staleness before executing it.** The open skill's `references/board.md` ("Three legs of staleness") has the method: three commands.

**When a skill or tool fails during real work, file a Field Report bon in the repo that owns it.** Look for an existing one first (`bon list | grep -i "field report"`), and if there is one, add the sighting: `bon edit ID --append-how "SEEN AGAIN <date>, <host>: <what happened>"`.

| Your Default | What I Need |
|-------------|-------------|
| EnterPlanMode, plan files | `batterie:lay-out` — understanding.md plus a bon hierarchy, before execution |
| TodoWrite for work tracking | Bon for anything that outlives the session; TodoWrite is fine for in-session checklists |

| Say This | Not This |
|----------|----------|
| Desired Outcome | Epic, User Story |
| Next Action | Task, Ticket |
| Waiting For | Blocked, Blocker |
| Someday/Maybe | Backlog |

Frame outcomes as achievements, past tense with the "so what": "Taught Claude to generate charts", not "Create chart generation skill".

**A commit doing work tracked by a bon cites it**, trailing `(bon-ID)` in the subject or body: `fix(close): resolve session id from env (bon-casovo)`. Untracked work commits normally; don't invent an item to have an ID.

**bon commits and pushes its own board changes — never `git add .bon` yourself.** The write lands on whichever branch is checked out, so check the branch first if it must reach `main`.
