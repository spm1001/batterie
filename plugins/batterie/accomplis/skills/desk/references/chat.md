# desk — chat mode: what's waiting for the person in Slack or Google Chat

"Anything waiting for me on Slack?" asks for what is the person's, and much of what is theirs never names them. A good answer has swept the whole window, read whole every thread on something they own, and says plainly what it didn't read. Chat sits beside mail as a source, not a feed to pour into the conversation: quote who said what, when, with the link.

The engines: **Google Chat through mise** (`search(..., sources=["chat"])`, `fetch` on a space or thread), and for Slack **whatever reader the person has installed** (a team or personal kit may ship one; its own skill covers the commands and the permissions it was granted). Every reader here is read-only: never offer to post or react. Draft the words for the person to paste.

## Why name searches alone fail

On 9 Dec 2026 a session answered "what's waiting for me on Slack?" with three name searches and reported four items. It left out a thread asking the working group whether a data backfill had worked, on a product the person had signed off as its owner. It never named them. The full sweep below, run over the same three days, read all 249 messages and found it; a fresh agent given the recipe found seven more, among them an approval stuck in a thread the person had started before the window.

## The recipe

1. **Set the window and say it.** The window they name; else the last seven days. Not "since their last message": people who post most days make that window a few hours long. Whether they've answered is a per-thread question (step 4).
2. **Name searches, for what's addressed to them:** direct mentions, their name and handle, each excluding their own messages. Then **their own messages over a longer window** (a month back): the threads they started or joined, matched against the sweep in step 3, find a thread opened before the window that has new replies inside it.
3. **Sweep everything in the window, and count.** Everything not from them, with the limit raised until the reader says it returned *all* of them, not "the latest N of TOTAL". Count messages per channel. Every channel in that count is either read in step 4 or named in the not-covered list; none goes unread by accident.
4. **Read whole every thread on something they or their team own.** Start from this floor and add from what you know of their work: channels named for their team or its projects, products they signed off, external channels where their team is the home side, any thread they started or posted in, and every DM. A question to "the working group", "the owner" or "whoever signed this off" is theirs even when it names nobody. For each thread, note its state: the next move is theirs; settled by someone else; or answered by them after the question.
5. **Report three lists, then the coverage.**
   - **Your move:** open questions on them or on what they own, and answers that hand them the next step, oldest first.
   - **On things you own, for your eye:** threads someone else settled, or that change something they hold.
   - **Not covered:** channels skimmed rather than read, with their counts, and "N of TOTAL messages read", where read means read whole.

Never drop a thread you've seen on something they own because it doesn't name them; list it, and let them wave it off.

## Google Chat through mise

- `search("is:unread", sources=["chat"])` lists unread messages; `search("<one keyword or exact phrase>", sources=["chat"])` searches text. Chat matches words as **one exact phrase** and refuses Gmail operators (`from:`, dates), so run one search per term.
- **Google's Chat search skips muted spaces, app messages and private messages**, and `cues.chat_coverage` says so on every search. A zero is never "nothing was said": fetch the space (`fetch("spaces/…")`) to read it whole.
- Rows arrive newest first; DMs and group chats are named after their members.

## Behaviours that bite in any reader

| Behaviour | Why it matters | Do |
|---|---|---|
| An unknown or misspelt channel returns nothing, like a quiet one | "Nothing new" may be a typo | Check the channel name, then run a search you know should hit |
| A search without a channel covers only joined channels and DMs (Slack) | A "day in Slack" is the joined world | For "did anyone say X", find the likely channels and search each by name |
| `OR` and multi-word queries match unpredictably | Alternatives silently vanish | One search per term; quote a distinctive phrase for a precise hit |
| Replies posted top-level instead of in the thread | One reading of a thread misses half the exchange | Catch up on the channel over the window, then open each thread it surfaces |
| A capped result reads like a complete one | Counts given against a cut list mislead | Raise the limit until the reader says "all N" |
| Group mentions may print unresolved | You can't tell whether the person was in the group | Say so rather than guess |

## Common mistakes

| Mistake | Better |
|---|---|
| Answering "what's waiting for me?" with name searches only | Sweep the window and read whole the threads on what they own |
| Reporting "no messages" from an empty result | Check the name and run a search known to hit |
| Pulling hundreds of messages into context to skim | Narrow with a person, a phrase or a later window, then read whole what matters |
| Offering to reply in the chat | Draft the words for them to paste |
| Putting DM content into a shared document | Paraphrase, and keep it with the person unless they ask |

This covers the common shapes of a chat catch-up, not every one. Where it runs out, reason from the recipe's aim — everything that is theirs, read whole, with the coverage stated — and from what the reader can and cannot see.
