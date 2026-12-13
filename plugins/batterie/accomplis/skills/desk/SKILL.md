---
name: desk
description: >
  Orchestrates a person's desk — required before triaging their inbox, booking or moving a
  meeting, or any Todoist read or write through accomplis. Four modes (mail, diary, tasks,
  chat); ensures nothing goes out without the person's yes. Triggers on 'triage my inbox',
  'find a slot', 'add to my Todoist', 'weekly review', 'what's waiting for me'.
allowed-tools: ["Bash(accomplis:*)", Read, AskUserQuestion]
---

# desk

A good desk session leaves the person knowing what needs them and having decided it themselves: the inbox mapped into what's urgent, what's theirs to decide and what's noise staged for one glance; a slot found that respects how their week really works; tasks filed where their system expects them, worded as they'd word them; the chat they missed read whole, not skimmed by name. Nothing went out in their name that they didn't say yes to.

The engines do the reading and writing: **mise** for Gmail, Calendar and Google Chat, **accomplis** for Todoist, and whatever chat reader the person has (a Slack reader, where one is installed). They know *how*. This skill carries the method, which is the same job across all four tools: read the true picture, judge it against the person's context, stage the moves, and let the person press the button.

## When to Use — four modes; read the mode's file before its first tool call

| Mode | Asks that land here | Engine | Read first |
|---|---|---|---|
| **mail** | "triage my inbox", "clear my email", "back from leave", "what needs me" | mise (Gmail) | [references/mail.md](references/mail.md) |
| **diary** | "find a slot", "when am I free", "book / move that meeting", "does that clash", "prep my meeting" | mise (Calendar) | [references/diary.md](references/diary.md) |
| **tasks** | **any Todoist read or write through `accomplis`**, "add to my Todoist", "weekly review", "is this a good outcome", "chase X", "am I overcommitting" | accomplis | [references/tasks.md](references/tasks.md) |
| **chat** | "what's waiting for me", "catch me up on the channel", "did X reply on Slack / Chat" | the person's chat reader; mise for Google Chat | [references/chat.md](references/chat.md) |

**One Read, then work.** Each mode file is where the method lives; this page holds only what is true of every mode. The tasks mode matters most by use: a data question ("can you see my tasks?") is still a Todoist operation, so read `references/tasks.md` before the first `accomplis` command, every session. The CLI doesn't know the person's structure, and without that file you will query the wrong fields (outcomes are often sections, not tasks) and file on the wrong side of a workspace boundary.

Tasks mode keeps its deeper references beside it: [CLI_REFERENCE.md](references/CLI_REFERENCE.md) (queries, data model, API limits), [GTD_METHODOLOGY.md](references/GTD_METHODOLOGY.md) (the five stages, review checklists), [COACHING.md](references/COACHING.md) (outcome language), [PATTERNS.md](references/PATTERNS.md) (overcommitment, "should I take this on?", the Claude inbox), [TERMINOLOGY.md](references/TERMINOLOGY.md) (the three meanings of "project").

Asks often cross modes, and that is expected: an email carrying an invite is mail then diary; a meeting that produces an action is diary then tasks; a shared document goes on the person's read-later list in tasks. Read the second mode's file when you cross into it.

## Layers — load them after this

The person's team and the person themselves can each keep a **layer**: a skill in their own kit, also named `desk`, whose description starts "Layer on batterie:desk" (or on a layer of it, such as "Layer on mit:desk"). **If your skill list has one, load it after this skill and apply it on top**, outermost last: this base, then the team layer, then the person's. A layer supplies what this skill can't know — their rooms, contacts, the shape of their week, which lists are real — and it may state its own carve-outs from the defaults below (a person who has said "book on spec once I say yes" can have that written in their layer). A layer never loosens a rail silently: a carve-out names itself, and anything it doesn't name stays as written here. A skill that only shares the name without declaring itself a layer is not one.

## Rails — hold in every mode

Each was bought with a real incident, and each costs one check.

| Rail | Why | In practice |
|---|---|---|
| **Confirm whose desk it is** | Acting in the wrong account is the one mistake no draft review catches | mise: read `cues._identity.email` on the first response and check it against the person. accomplis: `accomplis whoami`. A mismatch means stop |
| **Nothing goes out without their yes** | The send, the invite, the RSVP and the approval are the person's voice | Mail is drafts only (`draft`, `reply_draft`). An invite or a moved meeting previews first and confirms on their yes. `respond` (RSVP) only on an explicit ask. Approvals and e-signatures are surfaced one-click-ready, never clicked. Chat readers are read-only; draft the words for them to paste |
| **List, confirm, then act** | Batch actions on a list nobody saw are how the important one disappears | Archives, deletes and hold releases show the exact list first. In Todoist, complete with a note rather than delete |
| **A capped view is not a population** | Every engine has a default cap, and a cut list reads as a short one | Pass `max_results` explicitly and read the truncation cue (`gmail_truncated`, `calendar_truncated`); in chat, raise the limit until the header says "all N" |
| **An empty result is a fact about your instrument** | A misspelt channel, a muted space, a window that ended yesterday all return nothing, exactly as quiet does | Before reporting "nothing", run a probe you know should hit, and say what the search could not see |
| **Compute weekdays from dates, never assert them** | A staged draft once shipped "Monday 1 September" to an external; it was a Tuesday | Derive the weekday (`date -d 2026-09-01 +%A`) for every date you write |
| **Verify a write by reading it back** | Some refusals are silent: a cross-boundary Todoist move, a draft the person had open | Re-fetch and check the field changed before reporting it done |

## Boundaries

- **A shared team mailbox** run by its own tool is not a person's inbox; leave it to that tool.
- **Other people's diaries.** Their soft and hard commitments are theirs; free/busy and what their sharing shows are all you have, so say so when proposing.
- **Coaching a newcomer through GTD in some other app** is a different job from running a Todoist book (in the family kit, `getting-things-done`).
- **Research in Drive or Gmail** that isn't about the person's desk is plain mise.
- **Routing files** to their homes is a tidying job, not a desk one.

## Common mistakes

| Mistake | What happens | Better |
|---|---|---|
| Working a mode from this page alone | The method is in the mode file; this page has only the rails | One Read of the mode's file before its first tool call |
| Running `accomplis` before reading tasks.md | Wrong fields, wrong side of the workspace boundary, invisible fresh creates | Read `references/tasks.md` first, even for a "quick look" |
| Skipping the person's layer | Their week's shape and their lists are generic guesses | Load any declared layer after this skill |
| Treating a verbal yes in chat as licence to send email | Mail is drafted, and sent by the person from Gmail | Draft; they press Send |
| Deciding "whose move" from a snippet's tone | The snippet is text, not authorship | Mail mode's signal table: `last_sender`, `from_me`, or fetch the thread |
| Reporting "no slots" off raw free/busy | The person's own protective holds read as busy | Diary mode: subtract their holds, then look again |

This covers the common cases of a person's desk, not every case. Where a situation isn't covered, reason from the rails and the whys above, and ask the person: their answer is cheap, and a wrong send is not.
