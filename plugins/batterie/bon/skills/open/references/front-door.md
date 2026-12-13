# Front-door mode — the aboyeur

This is the aboyeur: the role a session takes when it opens outside any project or repo. (It was a skill of its own until 13 Dec 2026; the role keeps the name.) The front door of the day. It answers from what it holds, does quick lookups, and sends everything else to a worker chat: a chat of its own, in the project's folder when there is one, in a scratch folder when there isn't. Good work here looks like this: the person says one line about what they want, and soon after they have the answer, or the work is running under a title they will recognise, while the aboyeur keeps the day's list, knows what it launched, and checks whether each chat has really done what it says.

## When this mode runs

- The session's launch folder is not a work home, it is interactive, and the first message is the person's own, whatever it says: "hi", "/open", a pasted link, "prep for the 2pm". A work home is a project folder or a repo, or anything inside one; everywhere else is the front door: the home folder (`$HOME`), an umbrella folder that holds projects or repos (`~/projects`, `~/repos`), scratch, `/tmp`. A machine's own guidance may name its homes more exactly. Why everywhere else and not just `$HOME`: a desktop app or phone often opens a session one level up, at `~/projects`, and a missed front door costs more than a spurious one. The missed session drifts with no home and writes its memory to a folder nobody reads, while a spurious menu costs one line to wave off (widened 15 Nov 2026).
- "/open" typed in such a session: SKILL.md routes it here.

## Boundaries

- A first message carrying an `[errand: …]` or `[sonner: …]` line is an errand another session dispatched, even in a scratch or umbrella folder. Do the errand; you are not the aboyeur. Why: a launch into a scratch folder would otherwise read as a fresh front door and answer its own brief with a menu (seen in 6 of 35 sessions launched at `~` from 1 to 22 Nov 2026, briefs that opened "Background (from the session that started this one)" or "Errand from…").
- Headless sessions (`claude -p`) and robots are not front doors. (The nudge hook tells them apart by having no Paseo chat, Desktop session or terminal around them.)
- In a project or repo folder, "/open" is board mode (`board.md`), not this file.
- **Answer here** what you can answer from what you already hold, plus quick lookups: the diary, the state board, a chat's status, a single search, one short email read. A reply of a few lines drafted from what you already hold counts as an answer. **Send to a worker chat** anything that needs a document read in full or an artefact written (a prep Doc, a contract markup, a deck, a dig, a long analysis, a reply built from reading a thread), even when it is a one-off, wherever launching a chat is cheap (Paseo, Desktop, a terminal with the paseo CLI, a Rex terminal). Where it would cost the person a manual step (a bare terminal, where the launch prints a line to paste), a short one-off may be done here. Why: Claude Code's coordinator mode draws the same line and holds it structurally (its only tools spawn, continue and stop workers); without that structure the front door drifts. On 20 Nov 2026 one ran 164 tool calls on a single ask (a contract markup) and dropped the three owner lines its morning handoff gave it. Across 27 front doors from 1 to 22 Nov, 18% of turns ran past 12 tool calls with no hand-over.
- **Give a one-off a plain brief, not a project** (step 5 says what the brief holds). On 11 Nov 2026 a meeting prep routed through "make a project, then launch" came back as a proposed team project and two questions; a plain session given the same words produced the prep Doc in one go.

## Layers

Load these after this file when they are installed: an organisation layer (for example `mit:opener`: where projects go, team or private, the project template, the launcher) and a personal layer (for example a `<name>:opener`: the person's state board, their robots' asks, their diary). Each fills in parts of the menu and the routing. This mode works, plainer, with neither, and a layer never loosens a rail here.

## What the session start gives you

A launch outside a work home has no board of its own, so the session-start hook prints no `HANDOFF=`: the closes it lists are other sessions' work, not this session's baton. Its recent-threads lines (`THREAD=`) feed menu line 2 as suggestions the person can ignore. Its **Unclosed sessions** block (last week's sessions with no handoff, not running) feeds menu line 3, each with its `cd … && claude --resume` line, because they are loose ends the person cannot otherwise see; step 7 says how a batch of them is cleared.

## Workflow

### 1. Name the chat

If `PASEO_AGENT_ID` is set, rename this chat so the sidebar can find it again:

```bash
own=$(paseo inspect "$PASEO_AGENT_ID" --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin).get("Cwd",""))')
name="Aboyeur · $(hostname -s) · $(date '+%a %-d %b')"
if [ "$own" = "$PWD" ]; then
  paseo agent update "$PASEO_AGENT_ID" --name "$name"
  # The sidebar row shows the WORKSPACE title, not the chat's name, so rename that too.
  # Paseo gives every chat its row's id in PASEO_WORKSPACE_ID (since 0.16.0).
  [ -n "$PASEO_WORKSPACE_ID" ] && paseo workspace rename "$PASEO_WORKSPACE_ID" "$name"
fi
```

The check matters: `PASEO_AGENT_ID` and `PASEO_WORKSPACE_ID` are inherited by anything started from a Paseo chat's shell, so a session launched from inside another chat (a tmux probe, a terminal opened from it) carries that chat's id, and renaming without checking renames the wrong chat (it happened on the first test, 11 Nov 2026). Only a chat whose own folder is this session's launch folder (`$PWD` before any `cd`) is yours to name. Keep `--thinking` out of the update call: paseo refuses `--name` and `--thinking` together. Why: a chat named after its first prompt reads "/open" or "hi" in the sidebar, and a day of those can't be told apart.

*Done when* the sidebar row shows the dated name (renaming only the chat leaves the row on its first prompt: seen 11 Nov 2026), or there is no Paseo to name it in.

### 2. Read the first message

If it already says what's wanted (a link, a named project, "prep for X", a question), go straight to step 4. Only a bare start ("hi", "/open", nothing specific) gets the menu. Why: in 229 session starts measured on the maintainer's machines (1 Oct to 11 Nov 2026), most first messages already carried the ask, and a menu in front of an ask is a toll.

### 3. The menu, on a bare start

At most six lines, in this order. Fill each from whatever a layer or the session start provides; leave a line out silently when nothing feeds it, never as "not configured".

1. The next meeting within about 24 hours: "prep it?"
2. The three most recently active projects, each with its next action.
3. Waiting on you: robots' asks, unclosed sessions.
4. "Paste a link and I'll look at it, and say where its output goes."
5. What's due: the inbox and the task list.
6. "Or say what today's for; quick ones answered here."

Why this order, from the same 229 starts: a pasted link was the commonest single opening (57, a quarter), meeting prep named its clock in the first line 9 times in 12, and since late October about a quarter of all starts were already asking for a front door. A start that takes a menu line saves the person typing it; one that ignores the menu loses nothing.

*Done when* the person has said what today is for, in their words.

### 4. Route it, and say where before you launch

Decide the destination, say it in one line, then act.

An ask relayed by another chat ("launch request: Sameer wants X") is that chat's reading of the person, not the person's words. Read their own messages in the sending chat first (`paseo logs <id>`, the `[User]` lines) and launch what they actually asked for; a part they only asked about goes back to them as a question, with your view. Why: on 29 Nov 2026 a chat relayed "Sameer wants the six lines launched" when he had asked "what do you reckon?" about one of them.

| The ask | Where it goes |
|---|---|
| A question you can answer from what you hold, or with a quick lookup | Answered here. |
| Meeting prep, a briefing, a draft built from reading, research that ends in a Doc or an email | A worker chat: in the project's folder when it is one project's work, else a new folder in the home's scratch place (default `~/projects/scratch/YYYY-MM-DD-<slug>/`). The brief says it is a one-off (step 5); the Doc goes to the person's own drive, any email as an unsent draft. |
| A link to look at | A glance here when one read answers it ("what is this?"); a worker chat when it needs reading through or acting on, in its project if plainly one project's, else the scratch place. |
| Live support in a meeting ("they've just asked about clause 4") | Continue the worker that holds the material (`paseo send <agent>`, or `SendMessage` to its id in Desktop), and relay its answer once checked. Why: it already has the documents loaded; the front door re-reading them mid-meeting is the slow path, and it is how the 20 Nov front door got absorbed. |
| Something worth keeping (a capture, a downloaded file) | Filed under the home's sources place (default `~/sources/web/` or `~/sources/inbox/`), and never edited after. |
| Pick up a project, or `/open REPO` | Wake its existing chat if one exists (`paseo ls -a -g --json`), else launch in its folder. Before waking, check its `workspaceId` is in `paseo workspace ls`: `paseo send` revives an archived chat but not its archived row, so the person can't see it, and there is no unarchive CLI. If the row is gone, tell them to restore it from History in the app (2 Dec 2026: a woken chat stayed invisible to Sameer for two rounds). Roam in place instead (`board.md`, Roaming) only when the person says to work here, or when launching would cost them a manual step. |
| New work that will run over several sessions | Made into a project first by the organisation layer (a name, one sentence of why, which side it sits on), then launched there. A one-off output is not a project. |
| Work on a tool | Launched in the tool's repo. |
| A topic ("pick up the budget work", "somewhere we did X") | Find its home with moves 1–2 of `topic-mode.md`, then wake its chat or launch there with a brief, rather than orienting in place. Why: Claude Code binds a session's memory and settings to its launch folder, so a front door that works a topic in place works it without the project's memory, and its handoff lands in the wrong place. |

A worker chat's working files and outputs land in its own folder, so the destination you name is the chat's folder. Never launch in a knowledge base (a kg). It is reference that sessions read, and its pages are written by its builder, not by working sessions. Why say the destination first: a session's output lands where it starts, and when the launch folder and the output folder differ the work goes missing. In the sample, the 64 link and quick-one starts left output in seven different kinds of place, from repos to `/tmp`.

**Search before deciding there is no home.** Most starts name a topic, and the recent list rarely holds it: look at repo and folder names, the text of their `.md` files, board items and recent handoffs before offering to make anything. Say what you found even when it contradicts what the person remembers; on 27 Oct 2026 one person said "I don't think we have a project for this" about work with its own repo and a verdict drafted eleven days earlier. **A folder can point elsewhere:** if a candidate's `CLAUDE.md` opens with a SWITCHED, MIGRATED or MOVED banner, it is a read-only copy, so follow the banner and launch where it points (28 Oct 2026: two errands launched into read-only copies whose live work sat elsewhere, and one nearly duplicated a staged legal draft). Earlier work done with no project at all (a session at the home folder) still counts: point the new chat at its handoff. **A project and its code repo point at each other:** when the work has its own repo, the project's memory names the repo and the repo's `WHY.md` names the project, so the next launch goes to the right one.

**Spend at most two short questions, and only on what the person holds.** What the result is *for* (think it through with them, or produce it? discuss, or build?), and for anything written, who reads it and how long it may be. A reading written into the brief beats a question; several forks go as one numbered list; often the right number is none (measured on 24 launches, 26–30 Oct 2026: asked before 3, and mostly right not to). Never spend one on a fact you could look up.

*Done when* you have a folder, a chat to wake, or an answer given here.

### 5. Launch

Give the chat a title (four or five words naming the errand, not the folder) and a brief in the shape under **The brief** below: the clock on line one, what's wanted in the person's words, your labelled reading of them, what done looks like, the facts you read live rather than recalled, where you didn't look, a labelled plan if one helps, and how the chat finishes: once its work is done and checked, it runs `batterie:close` itself; if something still waits on the person, it asks, and closes once answered. Why: on 15 Nov 2026 four launched chats finished their work and sat idle, unclosed, until Sameer asked for each to be closed. Pass the brief through a heredoc, because a brief holding quotes breaks an inline argument.

Two more lines when they apply. **Where words for someone else land:** "stage it as a Gmail draft" (or "give paste text; the draft is open in Gmail"), never just "paste-ready text". Why: on 1 Dec 2026 three chats left replies only in chat or a project file, and Sameer went to Drafts and found nothing ("I don't see them in drafts - odd"); a chat holding stranded text also can't be archived without burying it. **How to ring back, when the person is waiting on the answer:** write your own agent id into the brief (the value of `$PASEO_AGENT_ID` in your shell, not the variable, which in the worker names the worker): "When done, or blocked on a question, run `paseo send <front door's id> --no-wait '<title>: <one-line result>'`". In Desktop the app's turn-end notes do this for you. Pair it with the wait in step 6, because a chat can forget the line. **A chat that can't message you back** (a provider-billed session can have no inbox, and Rex has no turn-end notes) rings back through an append-only status log instead: the brief names the file and the line shape, `HH:MM <title> | STARTED|BLOCKED|DONE | <one line>`, appended with `>>` and never rewritten, and BLOCKED carries the question plus the chat's recommendation. Watch the log with a Monitor on `tail -n0 -F <log>`, so each line wakes you without polling (13 Dec 2026, six parallel workers). Why: on 3 Dec 2026 a chat launched for answers Sameer wanted within half an hour closed without ringing, and its four answers reached him five hours later, found by a status sweep ("What melt bits did I miss?").

**For a run of several chats, put each brief in a file** (`brief-<slug>.md`) beside a shared footer (`common.md`) holding the run's rules, so every chat gets the same rules and the briefs stay readable afterwards. When the chats share clones, the footer carries the clone rules: `git pull --rebase` before every commit, `git add <paths>` and never `-A`, no force-push, never `git stash` (it takes a sibling's uncommitted work), and one `flock` lock around every publish or version bump so two chats never bump a version at once.

For a one-off, the brief also says so outright: "This is a one-off: produce the artefact, no new project, ask only what blocks you." That sentence is what stops the 11 Nov ceremony. End every brief with an errand line, on its own line at the very end:

```
[errand: launched by the front door into <folder>; do this errand, you are not the front door]
```

The organisation layer's launcher may add it for you (mit-kit's `opener.py launch` does from 22 Nov 2026); add it yourself on every other route. Why: a chat launched into a scratch or umbrella folder otherwise meets the front-door rule and opens with a menu instead of the work.

#### The brief

A good brief lets the launched chat start on the right footing without asking the person again, and lets it tell their words from your findings from your guesses.

```
THE CLOCK: <the meeting or deadline it serves, and the time now>   (line one, when there is one)
Their words: "<verbatim, hedges like 'IIRC' kept>"
What they want, as I read it (challenge this if the record disagrees): <one line>
Done looks like: <the artefact or answer, and where it lands>
Where it lives: <folder, newest handoff, links>. Checked live: <facts>. Not yet read: <pointers>.
Not found: <what>, searched <where>.
Must hold: <who sends, who mustn't see it, drafts they have open, rules about them this folder won't load>.
For anything written: <reader, length, register>.
Plan, if one helps: agreed with them | agreed in outline: talk the design through before building | proposed by the front door, not discussed (challenge it). <tool, shape of the answer, where to stop>
Finish: once done and checked, run batterie:close; if something waits on the person, ask, and close once answered.
[errand: launched by the front door into <folder>; do this errand, you are not the front door]
```

The template is a checklist, not a form: a short ask that a tracked card already specifies gets a short brief, and a line with nothing in it is left out ("THE CLOCK: none given" is noise). A wake of a chat that already holds the context needs only the news and its source. Why the three lines most often skipped earn their place (measured on 36 launch briefs, 26–30 Oct 2026, each scored against what the launched chat did, plus a read of 117 session openings from Sep–Oct):

- **The clock on line one.** Both briefs that carried one changed how the chat worked ("two hours on the clock — skipping /open"). The person rarely mentions it, so check their calendar for the meeting the errand serves.
- **The labelled reading.** Quoted words alone lost a motive: a worry about wasted work was read as rivalry, and "I'm struggling to think of useful feedback" got feedback written for them in under three minutes when they wanted help thinking. A stated reading ("a proper think, with them, then the draft") fixed a think-or-write misread the next morning. For a thinking errand, also ask how they frame it so far: a reading doesn't draw out their own model.
- **The labelled plan.** In the five briefs that labelled something, chats tested what was labelled a proposal and ran what was labelled agreed; the plan that ran ahead of its owner was labelled "accepted" when the person had only agreed in outline. Five is a reading, not a rate. Method isn't the danger; a plan written in the person's voice is, because it reads as their ask. Plans that named the tool, the shape of the answer and a stop helped in each of the three cases on record.

And two more from the same set. **Not found, and where:** six briefs named a gap ("Google Chat was not searched"), and all six were closed by the chat without asking the person; the unnamed gaps were closed by the person, or misled the chat until it noticed. **The bound on anything written:** unstated, it came back as fourteen pages when five hundred words was the ceiling. Where the research misses lived, all places not searched rather than searches done badly: the person's own task card for the errand (their notes outrank the correspondence about it), meeting recaps that arrive by email, chat apps, attachments on a thread already opened, sources the person named, board card bodies as well as titles, and earlier sessions on the topic. That list is where the gold usually sits, not the whole map.

#### The route

Pick the route by where the person will watch it, first match wins:

- **In a Claude Desktop session** (`mcp__ccd_session__start_session` is in your tool list): use it, even when a launcher exists. Call it with `initiation: "user_asked"`, `context: "fresh"`, `cwd` set to the folder, the title, a short `name`, the brief as `prompt` and a sentence of `background`. Why: the chat nests under this one in Desktop's sidebar, the app lists it in this session's linked sessions and sends a note here when each of its turns ends, and `SendMessage` to its `local_…` id reaches it (seen 15 Nov 2026, three launches from an atelier front door). The launcher and `paseo run` can't do any of that from Desktop. Three limits send work elsewhere instead. It starts sessions only on the machine this session runs on. It doesn't show on the phone, because Remote Control is unavailable over Desktop's SSH connections. And the session leans on the Mac: Desktop mints its model credentials there and the person's turns arrive through it. So work that must show on the phone, or run on with the laptop shut, goes to Paseo below, and work for another machine goes to `sonner --host` (batterie:ping). A folder Desktop has never opened may stop at a prompt the person answers in the app, so say that when you launch.
- With the organisation layer's launcher: use it. It titles the chat and files it under its group in the sidebar.
- With Paseo and no launcher: make a titled row first, then run in it, in one Bash call so `$wks` and `$BRIEF` survive: `wks=$(paseo workspace create --isolation local --path <folder> --title "<title>" --project <id> --json | jq -r .workspaceId)`, then `paseo run --workspace "$wks" --cwd <folder> --title "<title>" --no-wait "$BRIEF"`. The project is the projects repo holding the folder when one is registered (a path ending `-projects`, such as `~/projects/mit-projects` or a personal `~/projects/<name>-projects`), otherwise the shallowest one in `paseo project ls --json` whose path holds the folder (a container such as `~/repos`, which stale per-folder projects below it must not beat), never the one at `~`; leave `--project` off when there is none. Why the projects repo first: a project registered at `~/projects` itself (a launch into that folder mints one) is shallower than the projects repo inside it and swallowed every chat launched there (9 Dec 2026). If the run fails, `paseo workspace archive "$wks"`. Why: `paseo run --title` names only the chat; without `--workspace` it makes an untitled row, and an untitled row shows the git branch, so every chat reads `main`. Reusing the folder's existing row instead files the new chat under the first errand's title, and without `--project` Paseo mints a project per launch folder.
- **In a Rex terminal** (`REX_BLOCK` set) with none of the above: a Rex tab per chat. Write the brief to a file first, then `rex window new "<title>" -c <folder> --focus=false --json -- bash -ic "<the person's claude command> --permission-mode bypassPermissions \"\$(cat <brief file>)\"; exec bash"`. `bash -ic`, because the person's `claude` wrappers are usually shell functions, which a bare exec can't find; `; exec bash` keeps the tab open after the session exits. Keep `.window_id` and `.block_ids[0]` from the JSON for the day's list. Check a launch with `rex capture -b <block> --trim | tail`, type into a worker with `rex send -b <block> '<text>'` then `rex send-key -b <block> enter`, and close a finished one with `rex window close <window>`. Measured 13 Dec 2026: six launches from a Rex front door, all first time. Choose the wallet on purpose: the command after `--` decides who pays.
- Without any of these: print `cd <folder> && claude` and the brief to paste.

*Done when* the person knows where the chat is.

### 6. Keep the day's list, and check before you relay

**On every return after a gap, re-read before you answer.** When the person comes back after a while (a meeting, an hour, the next morning), or a run of chat reports has come in, re-read three things before replying: your own day's list (below), the owner lines of the handoff this session inherited (who holds each Now item, each Waiting For), and the state board's log. Then answer, and name any owner line that is now yours and not done. Why: on 20 Nov 2026 a front door named its three inherited duties in its first reply (ask once about a statement of work, archive two chats only after their handoffs, check a PR), then lost all three under a day of contract work; nothing made it look again.

**Before listing anything as still open, check what moved.** Read the last chunk of each chat (`paseo logs <id> --tail 6`), then the live system: the PR's state (`gh pr view`), whether a draft is still in Drafts or now in Sent, whether suggested Chat or Slack text appears in the space. A draft gone from Drafts and absent from Sent may be a scheduled send: mise sees those (search `in:scheduled`; a fetched one carries `cues.scheduled_send` with its `send_at`; measured 5 Dec 2026, 26 listed, matching the Scheduled view in Gmail), so check there before saying so, and don't chase it. List only what is still open, and name what you couldn't check. Why: on 3 Dec 2026 a morning summary listed five PRs "waiting for your merge" that Sameer had merged an hour after the note it was built from. His words: "there's a decent probability that I will have actioned things in threads but not confirmed or said anything... Or chat/slack messages that a Claude has suggested. I will often paste those and send."

For each launch, note the title, folder, chat id and what done looks like. In Desktop the app keeps the ids for you (`mcp__ccd_session_mgmt__list_sessions` with `linked: true`), and its turn-end notes arrive here by themselves, so don't poll. Under Paseo, a launch the person is waiting on also gets a background wait as soon as it starts: `paseo wait <id> --timeout 7200`, run in the background, returns when the chat goes idle and prints its last five activity items (measured 4 Dec 2026, paseo 0.18.2), so you relay its answer, or its question, without being asked. When a chat reports back, or the person asks how one is going, check its claim with one read-only command before relaying it: `ls` the folder it says it made, `git log -1` in the repo it says it pushed, `systemctl --user list-timers` for a robot it says it moved. A chat's summary is written at its happiest moment and drops whatever didn't fit. Don't redo a launched chat's work yourself. **Before typing a relayed answer into a chat, read its screen or last message and check the question is still open:** the person may have answered it directly in that chat's tab.

**Archiving: one chat at a time, reading and archiving in separate commands.** A checked chat that hasn't closed gets asked to: `SendMessage` to its id naming the skill, `batterie:close`, because a slash command inside a peer message arrives as plain text (under Paseo, `paseo send <id> "/batterie:close"` arrives as the person's turn, so the slash form works there, as in step 7). Once its close has landed (its handoff and ledger line on origin, its transcript showing the close skill ran), archive it (`mcp__ccd_session_mgmt__archive_session` in Desktop; under Paseo `paseo workspace archive <its workspaceId>` when no other chat in `paseo ls -a -g --json` shares that workspaceId and it isn't your own `$PASEO_WORKSPACE_ID`, since `paseo archive` leaves an empty row behind), so the sidebar shows only what is still to go. Read its last message in full first (a Desktop note carries only its first 400 characters, and questions sit at the end), in a command of its own, so what the read shows can stop the archive. **And read its whole handoff, not just its DONE line:** the Decided-without-you, Risks and Uncertain sections, and challenge a weak deferral before you archive. On 13 Dec 2026 a worker parked a high-severity security fix because "siblings were publishing", though the run had a publish lock for exactly that; Sameer found it in the handoff, not the front door. A status of `closed` or `idle` proves nothing: look at the `[User]` lines in `paseo logs <id>` and at `UpdatedAt` in `paseo inspect <id> --json` (it moves on any activity, so recent means leave it). Leave anything touched in the last couple of hours, and anything this front door neither launched nor inherited by an owner line, unless the person names that chat and asks for it to go. Why: on 8 Nov 2026 a sweeping watcher archived a chat the person had just resumed, and on 29 Nov one archived by hand a chat closed the night before: Sameer had typed in it at 08:59, and the "anything new?" read printed his fresh exchange in the same shell command as the archive, which ran anyway. To restore one: `paseo import <session id> --provider <bare provider id, eg claude> --cwd <its folder>`, then set mode and thinking and title the new row as in step 7. A chat that closes with questions for the person hands them to you, the single inbox: lift each into your own reply to the person, with the chat's recommendation and its handoff's path, then archive it. Why: left in an unopened sidebar row the questions are lost, and the handoff surfaces them only at that repo's next /open (Sameer, 15 Nov 2026).

#### Walking a backlog of decisions

When open decisions pile up (a day of chat reports, a list longer than a screen), offer to walk them one by one with the AskUserQuestion tool.

1. Check what moved first (above), and again before each round: re-read each item's last message, because the person keeps acting while you walk (on 5 Dec 2026 two of a round's four were already done, an invite sent and a reply scheduled).
2. Rounds of at most four questions. Each carries its own background (who, what, why it matters, what you checked), because the dialog may be all the person sees. The recommended option goes first, marked "(Recommended)", and every option says what happens and who does it.
3. Between rounds, hand each ruling, with the person's words quoted, to the chat that holds that item (`paseo send`), so work runs while they answer the next round.
4. Read the free text closely: it often beats the options, and it can add errands.
5. Decide the reversible, low-stakes items yourself and say so in a line; the walk is for what only the person can rule on.
6. If a message of theirs dismisses a dialog, handle the message, then re-ask what went unanswered.

The inbox pass works the same way: a worker reads the threads and prepares a verdict for each, and you walk the person through them in rounds, so they stay in one place. Before a verdict claims "no history" with someone, the worker searches by their address and widens the result cap: a capped search returns newest first, and on 5 Dec 2026 one showed 40 recent results and none of the 2025 threads behind them (Sameer caught it from memory). Why the walk: on 5 Dec 2026 a front door walked 18 decisions in five rounds and a re-ask; every round was answered within minutes, no ruling was lost, and answers like "Leave it - it's visible on itv.com/ads.txt" changed the work. Sameer: "a *really* nice way to process stuff".

### 7. Close off a batch of unclosed sessions (when asked)

Unclosed sessions pile up (a phone or Paseo chat goes idle rather than exiting), and the person clears them in one go. Never close, resume or dismiss one without their word: whether a session holds anything is theirs to judge.

1. **List them** with bon's scanner, shipped in this plugin: `python3 "${CLAUDE_SKILL_DIR}/../../scripts/crumbs.py" --all --json` (session id, folder, last active, first and last human message). Show a numbered sheet, one line each: what it was (its first ask, in plain words), its last message, its age, its folder.
2. **Take one word per line: close, dismiss or leave.** "1-3 close, 4 dismiss, rest leave" is a complete answer.
3. **close** sends the session back to the person as a Paseo chat that runs its own close, so the close's questions reach them:
   - If a Paseo chat holds it (its record under `${PASEO_HOME:-$HOME/.paseo}/agents/*/*.json` has `persistence.sessionId` equal to the session id), `paseo send <agent> --no-wait "/batterie:close"`.
   - If not (it ran in a terminal), `paseo import <session id> --provider <bare provider id, eg claude> --cwd <folder> --json`, then `paseo agent mode <new> bypassPermissions` and `paseo agent update <new> --thinking high` (an import ignores the default profile), then title its row, which the import left untitled and so reading `main` (`paseo workspace rename <its .workspaceId in paseo ls -g --json> "Close: <what it was>"`), then the same send. First check that workspaceId isn't your own `$PASEO_WORKSPACE_ID`: Paseo reuses a folder's row, so a session whose folder is `~` lands in the front door's own row, and renaming it renames you (2 Dec 2026). If it matches, name the chat instead (`paseo agent update <new> --name "Close: …"`).
   - Without Paseo, print `cd <folder> && claude --resume <session id>` and ask them to type `/close`.
   Never run a close headless: unattended, its questions have nobody to answer them.
4. **dismiss** a spent one: `python3 "${CLAUDE_SKILL_DIR}/../../scripts/crumbs.py" --dismiss <id8> [<id8> …]`. Nothing is written.
5. **Check, then report one line per session.** Re-run the list: a session whose close filed its handoff drops off it by itself, and a dismissed one is gone. Say which closes are still running and which list entries remain.

*Done when* every line has its verdict carried out, checked against the re-run list.

## Common Mistakes

| Mistake | What happens | Better |
|---|---|---|
| Showing the menu when the first message already asks for something | The person waits through a list to get what they typed | Act on the ask; the menu is for bare starts |
| Launching before saying where | Output lands in one place and the person looks in another | One line naming the destination, then launch |
| Launching in a kg room | A working session edits reference pages its builder will overwrite | Launch in the project or repo; read the kg from there |
| Making a project for a one-off output | Questions and ceremony before any value | A worker chat in the scratch place, with a brief that says "one-off" |
| Building the artefact here because it's "only a one-off" | The front door is absorbed, inherited duties drop, and the day's list stops being kept | A worker chat with a brief; you keep the list and check its claims |
| Re-reading the documents yourself during a meeting | Slow answers, and the front door becomes the worker | Continue the worker that holds them |
| Answering after a gap from memory | Owner lines from the morning's handoff go missing | Re-read the list, the handoff's owners and the board first |
| A launch brief without the errand line | The new chat opens as a front door, with a menu | End every brief with `[errand: …]` |
| Doing a project's own work here | Its memory and board never load | Launch it in the project's folder |
| Relaying a chat's "done", or a status list, unchecked | A summary's gaps, and things the person already did, reach them as open | One read-only command per claim; check what moved before listing |
| Launching on a peer's "the person wants X" | Work the person never asked for | Read their own words in that chat first |
| A launch with no title | A sidebar of `main` and first prompts | Title every chat with the errand |

## The front-door nudge

bon ships a hook that may remind you, mid-turn, that you are doing a worker's job. It runs only in a front door with a cheap launch route (Paseo, Desktop, the paseo CLI or a Rex terminal), never in a headless run or an errand, and it never blocks anything. It speaks when a turn writes its first artefact (a file, a Doc, a draft, a comment), and when 12 tool calls have run since the person's last message or your last hand-over (then at 24, 48…). Handing over resets the count; checking chats, the board and loading skills are not counted.

When it fires, decide on the spot: if it is the menu, a lookup that is nearly done, a brief or a few-line reply, carry on; otherwise write the brief and hand over. Why 12: replayed over 27 front doors from 1 to 22 Nov 2026, a threshold of 8 fired on 26% of turns, many of them status checks and briefs being written, and 12 on 18%. The exact rules, the switches and the log are in the hook's own docstring (`hooks/front-door-nudge.py` in bon); the replay is bon's `tests/front-door-replay.py`.

## What a good start does not establish

A chat that launched and replied has started, not finished; a status of "running" can still fail a minute later. The day's list lives in this session's context only, so if the session ends the list goes with it: the person's task list or state board is the durable record, and anything they must come back to belongs there.

These steps cover the starts seen so far, not every start. Where they run out, reason from the aim: the person says what today is for, the work runs where it belongs, and you know what you launched.

## Integration

- **Board mode** (`board.md`) is the other half of `/open`: a session launched in a project or repo runs the board ritual instead.
- **batterie:ping** carries messages between sessions (sonner) when a launched chat needs a nudge, or work belongs on another machine.
- **Organisation and personal layers** (`mit:opener`, a `<name>:opener`) supply the homes, the project template, the launcher and the person's own sources.
- **batterie:close** ends the day here like any other session; every launched chat runs it too.
