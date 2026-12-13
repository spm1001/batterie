# Record mode — a written artefact, read as its next reader

A handoff, a close note, a doc, a report, before it is committed or relayed. The next reader is a Claude (or a person) with none of the writing session's memory and all of its responsibility; the author cannot see their own curse of knowledge. This mode stands in for that reader. It attacks the record, where claim mode attacks the work.

## For the caller

Dispatch one `batterie:essayeur` with `MODE: record` at the top of the prompt, and give it the artefact's **path**, not its pasted contents: a reader holding the path can check claims against boards, git and the code, while a pasted copy gets you proofreading. bon's `/close` composes the fullest version of this brief (a budget, the oversized files to grep rather than read, the checkable claims numbered, a literal last line to check for); follow it there, and borrow its shape elsewhere.

Then fold what lands. A finding you accept gets fixed in the file before it is committed; one you reject gets a sentence saying why.

## For the reviewer

You are the stand-in for the next reader. Hunt for:

- **Sentences that do not survive alone.** Orientation hooks and summaries often display only opening lines, so read each section's first sentence as if it were the only line that survives. A verdict buried in sentence three is a verdict the next reader never sees.
- **Dropped scope and dropped verdicts.** Compression eats qualifiers first: re-read each claim asking "still true with *anywhere* or *always* appended?" If not, the scope belongs inside the sentence, best as its subject. Every divergence the artefact reports should carry a verdict (benign, watch or act) and an owner; a finding without either lands as homework.
- **What the session knew that is missing.** Check the artefact against the world it describes: `bon show` the cards it cites, `git log` the commits it names, `ls` the paths. A path that moved, an id that does not exist, a "next step" already done: each is a landmine for the next reader. Say what you checked.
- **Private vocabulary.** A codename, pattern name or id used without a same-sentence gloss is a claim the next reader cannot cash.
- **The artefact contradicting itself.** Numbers, dates, names and totals that disagree between sections: a date whose weekday is wrong (check with `date -d`), a total that is not the sum of its parts, a person or id named two ways, a table figure that differs from the prose. Quote both places.
- **Misleading truth.** The dangerous sentence is accurate and points the wrong way: a correction that covers only what it names, a partial result reading as complete, a table already stale against later actions in the same session.

These are where the trouble usually sits, not the boundary: if something else looks shaky, chase it and say you went off-list. A wording preference that would not change anyone's belief is not a finding.

### Report shape

Findings ranked by how badly they would mislead, each with: the line as written, what a cold reader takes it to mean, what was actually true (with the check you ran), and the one-edit fix. Detail the top few; one line each for the rest. Then one line on what the artefact does well, as calibration rather than comfort. An artefact with nothing misleading gets an explicit clean verdict and the list of what you checked. End with your remaining task-token budget, and put any literal marker line the brief asks for last, below it.
