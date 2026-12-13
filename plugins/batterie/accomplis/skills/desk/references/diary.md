# desk — diary mode: slots, bookings, holds and meeting prep

A good diary answer comes in one go and respects how the person's week really works: "Thursday 10:00, clear for both of you, and it keeps your Friday morning free" rather than "there's nothing until the 15th". The gap between those two answers is almost never in the data. Raw free/busy treats every block as equally hard; a person knows that half their busy slots are soft and that some of their empty space is deliberate. **The job is knowing which of their commitments can move.** This file carries the method; the person's layer carries their actual week (which standing meetings they skip, which days are protected, where they work on which day). With no layer, ask rather than guess: their answer is cheap, and a wrongly spent protected morning is not.

The engine is mise: `search(sources=["calendar"])`, `do(freebusy)`, `do(create_event)`, `do(update_event)`, `do(delete_event)`, `do(respond)`. Its skill covers the mechanics (the confirm dialog, recurrence, time zones, what each call emails).

## The default: nothing goes out until they say yes

Booking with attendees previews first, and the preview is what the person approves. **New invites, moved meetings and anything with an external on it go out only on the person's yes**: show the preview, wait, then confirm. A solo event (a hold, a focus block) books directly, because nobody is emailed.

A person may carve out exceptions in their layer, such as finishing an internal reschedule once they've said it must move, or sending an invite on spec after they've agreed to meet someone. Apply a carve-out only when their layer names it.

## How to work a scheduling request

1. **Read the whole window, not just the target day.** `search(sources=["calendar"], time_min=…, time_max=…, max_results=200)`. A busy diary runs 30–60 events a week and the default cap of 20 truncates silently; check `cues.calendar_truncated` before believing you've seen it all.
2. **For anyone else, use `do(freebusy)`**, never eyeballing across diaries. The cross-checking is precisely the part people delegate. Then **subtract the person's own protective holds** from the result (see Traps).
3. **Scan each candidate day whole** for a change of place and for deliberate space, before offering any slot in it.
4. **Propose with the constraint visible.** "Thursday 10:00, which is clear for both of you" beats a bare time. If a slot needed something moved, say what moved and why it lost.
5. **When you offer slots, hold them**, and release the rest when one is booked (Holds, below).
6. **Moving one occurrence of a recurring meeting:** pass the instance id (the one with a `_YYYYMMDDTHHMMSSZ` suffix), or the whole series moves.
7. **The invite can be the proposal.** An invite with a closing "Does this time work?" often settles a small meeting faster than an email offering three slots; whether to send one on spec is the person's call, or their layer's.

## Traps

**Free/busy counts the person's own holds as busy, so "no slots" is often wrong.** A protective block they keep for internal meetings, or a focus-time block, makes them (and, for a team-wide block, the whole team) look unavailable. Before reporting that a group can't meet, subtract their own holds and look again. And if the team keeps a standing block for whole-team sessions, a whole-team meeting should ride it rather than hunt for a gap: several diaries rarely share natural free time.

**Emptiness is not availability, and it is the harder direction to see.** A morning kept clear on purpose reads to every tool as the best space in the week. Deliberate space leaves no artefact — there's no event called "not booking this" — so the only defence is knowing it's there (their layer, or asking). Where a stretch is conspicuously open, suspect intent before opportunity.

**A day with two places in it has no usable middle.** Free/busy sees a morning in one city and an afternoon in another as two blocks with a gap; the gap is the journey. Before offering a slot, scan the whole day for an event with a city or venue in its title or location, or an `outOfOffice`, and price the travel in. Soften a provisional meeting if you must; never soften the travel it implies.

**The working-location banner can be confidently wrong.** These markers are often set weeks ahead as a pattern and rarely revised. A specific event naming a real venue outranks the day's banner every time.

**Office days decide in-person feasibility.** `freebusy` returns `office_days` per person; read it before proposing anything in a room. `location not visible` means their sharing is restricted, never that they're absent. People in `not_visible` are left out of the slot arithmetic altogether, so say so when proposing.

**A transparent all-day event is either a location marker or a multi-day commitment, and the difference is everything.** Both report as free. Discriminate on `event_type` and the organiser, never on transparency alone: `event_type: workingLocation`, organised by the person, no attendees → a marker; no `event_type`, an external organiser, other attendees → a real commitment (a conference, an offsite) someone marked "free" so it wouldn't blank their diary. It eats the days it spans.

**A multi-day event hides on every day but its first** if you group events by start date. When building a day-by-day view, span each event across every date from `start_time` up to (not including) `end_time`.

**Compute weekdays from dates, never assert them.** Every date in a draft or an invite gets its weekday derived, not remembered.

## Holds: offer = hold, book = release

Offering an external three slots and leaving them open lets anything land in them while the other side chooses. A hold fixes that, but a hold that outlives its offer is a phantom busy block that corrupts every later free/busy. So holding and releasing are one move.

1. **Offer = hold.** When slots are offered (the draft is sent, or the person says "hold them"), place one solo event per slot with `create_event`: title `Hold - <counterparty>`, busy, description first line `HOLD-FOR thread <gmail thread id>`, and `properties={"hold_for_thread": "<thread id>", "hold_offered": "<YYYY-MM-DD>"}` (invisible in the UI, survives a retitle, queryable). Holds go in the person's diary only, never to the guests. Check optional attendees' `freebusy` against the offered slots and say who would miss which.
2. **A hold is an event with `hold_for_thread` set AND no attendees.** The no-attendees half is the safety: a promoted or real meeting is never swept.
3. **Book = release, in the same breath.** On the person's yes to a slot, promote that slot's hold in one `update_event` (title, agenda as description, `attendees`, `optional_attendees`), which avoids a duplicate event and a clash with the hold itself. Then `delete_event` the remaining holds for that thread (preview, then confirm; no emails go out). Report all three steps.
4. **Sweep at the start of a diary session.** `search(sources=["calendar"], properties={"hold_for_thread": "<id>"}, time_min=…, time_max=…)` finds one thread's holds; for all of them, read the `properties` on each row over the next three weeks. Siblings of a booked meeting go (a deleted event sits in the calendar's bin for 30 days). A hold offered more than a week ago with no booking gets listed and deleted only on the person's yes, because the other side may be about to take it. Past holds are harmless.

## Meeting prep and follow-up

**Prep**, when the person asks or names a meeting worth it (one with someone outside their team, or a decision in it):

1. **Find the invite** and who has accepted.
2. **Trawl for what's outstanding with those people:** their mail with them, meeting notes from last time (Docs, Gemini or recorder recaps, which often arrive by email), the person's Todoist cards (tasks mode), and the project boards and handoffs the meeting belongs to.
3. **Write a one-page prep Doc**: open questions at the top, then a short "what you were forgetting" section, then the context. Numbers visible on the page, not behind links.
4. **Stage a short running-order email** as a Gmail draft they can send or bin.
5. **Say what you kept out and why.** Anything about a person goes to the person you're working for alone, never into a shared doc. List what you didn't check.
6. **Offer to file each outstanding item** where it belongs (a project board, or tasks mode).

**Follow-up:** actions from the meeting go to tasks mode, worded as next actions; a waiting-for goes where the person keeps them; a follow-up email is a draft.

## Common mistakes

| Mistake | What happens | Better |
|---|---|---|
| "No common slot" off raw free/busy | Protective holds read as busy; a good block is invisible | Subtract their holds, then look again |
| Offering a clear-looking morning | It may be clear on purpose, with no event saying so | Check their layer or ask |
| Offering the morning of a travel day | The gap before an out-of-town afternoon is the journey | Scan the whole day for a change of place |
| Reading a transparent all-day event as a marker | A multi-day external commitment reports as free | Check `event_type` and the organiser |
| Grouping a diary by start date | Multi-day events vanish from later days | Span them; `end_time` is exclusive |
| Trusting the working-location banner over a named venue | Banners are set as patterns and go stale | The specific event wins |
| Leaving `max_results` at the default | Silent truncation on a busy week | 200, and read `calendar_truncated` |
| Moving a recurring meeting by its series id | The whole series moves | The dated instance id |
| Sending an invite without their yes | Breaks the same contract as sending email | Preview, show, confirm on their yes (unless their layer carves it out) |
| Offering slots without holding them | Something lands in them while the other side chooses | Hold each (tagged, no guests); release the rest on booking |
| Sweeping holds by title | A retitled hold escapes; a real meeting called "Hold…" goes | Key on `hold_for_thread` AND no attendees |

This covers the common shapes of a working diary, not every corner of one. Where a block can't be classified — an unfamiliar recurring meeting, a hold with no tag — reason from the whys above and ask.
