# desk — mail mode: triaging a person's own inbox

Good triage ends with a short, honest map: what needs this person before noon, which decisions are theirs to make, what moved while they were away, and a clean pile of noise already staged for one confirming glance. Nothing has been sent. Nothing has been archived without a yes.

The craft underneath is **signal discipline: read the signals that are trustworthy, and fetch the truth for the ones that aren't.** A search result shows an inbox through a narrow window. Half of good triage is knowing which facts you can read off the list and which you have to go and get.

A post-leave backlog runs all four steps; a routine daily triage runs Steps 0–2.

The engine is mise (`search` / `fetch` / `do`); its skill covers the mechanics. Pass `base_path=<your cwd>` so deposits land beside your work.

## Step 0 — Establish the true picture

Three reads before any judgement, because the defaults mislead.

1. **Identity.** `cues._identity.email` on the first response is the mailbox you are in. Check it is the one you were asked about; if not, stop.
2. **The whole inbox, with an explicit cap.** `search("in:inbox", sources=["gmail"], max_results=300)`. The default is 20, and a 200-deep inbox read at 20 looks shallow, so the triage goes thin on the strength of it. If `cues.gmail_truncated` is present, raise `max_results` until it's gone.
3. **Their own drafts.** `search("in:drafts", sources=["gmail"], max_results=60)` and keep the set of `thread_id`s. Any inbox thread in that set already has a reply waiting to send: it belongs in "Awaiting your send" and is **never re-drafted and never archived**. A draft whose thread has left the inbox is an orphan; offer to discard it (`do(trash, file_id="r…")` is permanent for drafts, so ask first).

`do(reply_draft, …)` refuses on a thread that already carries a draft and names the existing one. That is a net under this step, not a substitute: the sweep is what puts those threads in the right bucket.

## Step 1 — Sweep the routine noise off the top

Classify against the rules below and stage the clear noise: **list → confirm → archive.** Two guards apply while you classify: never stage a thread in the Step 0 drafts set, and never stage a thread because it *looks* handled — read `from_me` and `last_sender`, not the snippet's tone.

**After any batch archive, re-search `in:inbox` and diff the `thread_id` sets.** Gmail's thread collapse can strip the INBOX label from a sibling you didn't archive, so the per-thread success count is not enough. If the person is working their inbox at the same time, the diff is confounded by their own actions: when extra threads have gone, ask before assuming collateral damage, and never restore blindly.

## Step 2 — Read what's left against the person's context

An email means nothing without the project it belongs to. Route each surviving thread to its context and interpret it there: the person's notes or knowledge repo (read the area's own `CLAUDE.md` or `README` first; in a session launched elsewhere they don't auto-load), their team's wiki, or the project folder the thread belongs to. With none of those, ask for the one-line context rather than guess: a confident misreading of a live thread costs more than a question. Don't copy the project taxonomy into a skill; it belongs where the project knowledge lives, and it drifts anywhere else.

**Signal discipline — what a mise search row can and cannot tell you** (fields read from mise's Gmail adapter, Dec 2026):

| Signal | Trust it? | Why |
|---|---|---|
| `is_unread`, `unread_count` | **Yes** | An unread latest message is inbound and unseen; `unread_count` says how much of the thread is new |
| `last_sender` | **Yes** | The From of the thread's latest message: who spoke last |
| `from_me` | **Yes, when not null** | True means the latest voice is the person's own, so the ball is usually with the other side. **`null` means "can't tell"**, never "theirs" |
| `from` | **As the originator only** | It is the thread *starter*, often a different person from the last speaker |
| `has_invite` | **Yes** | The thread carries a calendar invite; see Invites below |
| `snippet` | **For gist, not authorship** | It comes from the latest message, but it can open with quoted text. Never decide "whose move" from its tone |

**To settle whose move it is** where it changes the bucket (renewals, legal, anything a reply might be owed on), `fetch(file_id=<thread_id>)` and read the deposited `content.md`: it numbers every message `[1/3] From: … | Date: …`, and the last one is definitive.

Surface three flags as you go: **(a)** needs a quick response, **(b)** feels significant, **(c)** you're unsure. The unsure pile is how the classifier gets tuned over time, so show it rather than guess.

A rule of thumb for the quick pile: *email is like tennis — sometimes you just have to get the ball back.*

## Step 3 — Trace the pre-leave handoff (post-leave runs only)

**Establish the leave window first:** ask for the dates, or infer the start from the last composed mail before the quiet stretch and confirm it. Then find what was handed off on the way out: `search("in:sent after:<start-minus-7d> before:<start>")`, composed mail only. Look for a handover email (often mostly signature, with the substance in a linked Doc: open the Doc).

Trace each handed-off item to its current state from colleagues' reciprocal run-downs ("since you've been gone…") and the thread state itself. Report the split that matters: what **moved or closed while they were away** against what **still needs them**.

## Triage rules — the default classifier

A starting classifier, not a fixed one. Every inbox differs; tune it from the unsure pile, and put a person's own noise in their layer.

**Archive — routine noise (stage, show the list, confirm):**
- **Ownership scattergun** fired at a whole group ("if this brand is one of yours…"): not theirs.
- **Vendor "your new report is ready" notifications.**
- **Invoices**, unless someone is chasing non-payment. Then read the thread: if a colleague is already on it, archive; if nobody is, draft a note to whoever handles payables for them.
- **"Cancelled" calendar notices.**
- **E-signature "completed / you were copied" notices.** The *action* sign-requests get surfaced, not archived.
- **Launch and completion announcements**, congratulations threads.
- **Portal and working-group system notifications.** Note any dormant "set up access when you next need it".
- **Bystander on a group request someone else closed.**
- **Backward-looking summaries already read**, with no ask in them.

**Keep — even when it looks quiet.** The line is: noise, announcement or bystander-social → archive; substantive work → keep. Keep, even when others have acked or they're only cc'd:
- **Forward-looking content**: roadmaps, plans, next steps they'll want sight of.
- **Live operational or legal threads they're cc'd on.** The action may be someone else's; the tracking is theirs.
- **Community and external sessions they're part of.**
- **Live external relationships.** A quiet thread with a real counterparty is not noise, and a generic holding reply would be worse than nothing. Surface it for engage / defer / decline.

**Surface for their action — flag with context, never act:**
- **Meeting invites** (next section).
- **Approvals** (leave, spend, purchase requisitions, invoices for payment): one-click-ready, never auto-approved.
- **E-signature requests**: routine, but it's their click.
- **Ticket mentions** (Jira and the like): read the ticket before forming a view, where you can; never act off the notification text.
- **"X shared a document with you"**: not FYI. Put it on their read-later list (tasks mode, if it lives in Todoist), read it, give them the summary, then archive the notification.

## Invites — read the live state, don't infer it

An invitation email is a frozen snapshot: the event may since have been cancelled, moved or answered. mise closes the gap:

- `search` flags invite-carrying threads with `has_invite`.
- `fetch(file_id=<thread_id>)` on such a thread resolves the invite against the person's calendar and returns **`cues.invite_state`**: `status` (`confirmed` / `cancelled`), `my_response`, `current_start` (the time *now*, which may differ from the email) and `cancelled_at`.
- **`invite_state` absent or null means "no matching event on this calendar"**, typically an external invite never added, not "confirmed". Say which you're looking at.
- **Past-dated invites** → archive. **Future invites** → recommend accept or decline, naming what any clash is *with*; read diary mode before judging a clash, because raw free/busy treats every block as equally hard. A large multi-attendee session is usually an accept even against a clash, with the clash flagged.
- **The RSVP is theirs.** mise's `respond` registers immediately and the organiser sees it, so use it only when they say "accept it" or "decline that", never speculatively during triage.

## Output format

1. **🔥 Before or at noon today** — time-sensitive, plus anything blocking other people (approvals, signatures, today's diary).
2. **✍️ Awaiting your send** — threads that already carry a draft, from Step 0.
3. **Decisions and replies that need you** — with project context. Don't draft these blind.
4. **Moved or closed while you were away** — from the Step 3 trace.
5. **Quick returns** — safe to draft as holding replies.
6. **Archive — N of M are noise** — staged, listed in full, awaiting a yes.
7. **Unsure** — what you couldn't place, and what you'd need to know.

State your confidence per item: triaged from sender and subject, or opened and read. Those are different claims.

## What this can't do

| Gap | Why | Instead |
|---|---|---|
| Send, approve or sign | The rails: those are the person's voice and click | Stage drafts; surface approvals one-click-ready |
| Read a ticket or click an approve link | No connector, or browser territory | Surface the key or link with full context |
| Know an external invite's real state | It was never on their calendar | Report "not on your calendar" as exactly that |

## Anti-patterns

| Anti-pattern | Problem | Fix |
|---|---|---|
| Reading "whose move" off the snippet | It can open with quoted text | `last_sender` / `from_me`; fetch and read the last `From:` for the few that matter |
| Reading `from_me: null` as "theirs" | Null means identity unresolved | Treat as unknown; fetch if it matters |
| Searching the inbox on the default cap | Silently 20 | `max_results=300`, then check `gmail_truncated` |
| Re-drafting or archiving a thread that already has a draft | Duplicates or bins unsent work | Sweep `in:drafts` first and match `thread_id`s |
| Asserting an invite is live from the email | Event state lives on the calendar | `fetch` the thread and read `invite_state` |
| Trusting the per-thread archive count | Thread collapse can strip a sibling | Re-search and diff after every batch |
| Auto-archiving a quiet external thread | It's a live relationship | Surface for engage / defer / decline |
| Archiving substantive content because others acked | Roadmaps and live threads are keep | Only noise, announcements and bystander-social go |

## Mechanics worth keeping in view

- Only call `do` with `draft`, `reply_draft`, or a confirmed `archive` / `trash` / `label`. There is no triage path that sends.
- Drafts auto-append the person's Gmail signature; don't write a sign-off into `content`.
- Before nudging someone to send a draft you staged earlier, check it still exists (mise's skill says how): they have often sent it already.

This covers the common shapes of a personal inbox, not every one. Where a thread doesn't fit, reason from signal discipline and the rails, and put it in the unsure pile with your best guess.
