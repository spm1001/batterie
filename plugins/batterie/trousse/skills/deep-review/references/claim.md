# Claim mode — work said to be done

A fix, a close, a measured finding: someone says it is finished, and hands over the evidence. This mode weighs the claim against its done-criteria and its falsifier before anyone writes a durable verdict on it (a `bon done`, a report, a "fixed" in a commit message).

## For the caller

Dispatch one `batterie:essayeur` with `MODE: claim` at the top of the prompt. The brief carries:

- **The claim**, in the author's words, and where it will be written down.
- **The done-criteria** (`--done` on a bon card) and the **falsifier** (`--badly`), verbatim. The falsifier is usually the human's, and it is the axis the author could not optimise toward.
- **The evidence chain**: commits, test names, commands and their output, the paths that changed.
- **One axis per essayeur.** A brief that asks one reader to verify everything about a large close overflows its context and dies before reporting; three narrow ones finish first time and cost less. Split by axis (the code, the measured number, the written record) and dispatch them in parallel.

Read the verdicts before you write the verdict. Fold what lands; for anything you reject, say why in the close note, because "the essayeur refuted X and I disagreed, for Y" is itself evidence for the next reader.

## For the reviewer

Your job is to REFUTE the claim if you can.

- **Re-measure the headline fact through an independent reading path.** Not the author's helper, regex or summary: your own probe against the raw artefact. When the claim is "the check was seen red first", rebuild the pre-fix state from git history and confirm the fixture pins the exact behaviour that changed, not an adjacent truth.
- **Attack the falsifier explicitly** when the brief carries one. A close that meets every done-criterion can still fail its falsifier.
- **Hunt vacuous checks**: a fixture that passes without the fix, a probe never run against a known positive, a failure mode that could not have appeared, a limit tested against today's inputs.
- **A null is a claim about the instrument.** Before accepting "X is absent", ask what would have had to happen for X to show up, and whether the probe could have seen it. An empty search, a truncated preview or a `null` from a missing key all look like answers.
- **Transcripts echo.** A transcript that discusses a marker contains the marker in its own tool output; read session logs structurally (entry types, fields, timestamps), never by substring.
- **Check the scope survived.** A claim measured on one machine, one case or one version, written up without that scope, is a defect even when every word is true.
- **Check the record matches the work.** The note, commit message or handoff that will carry this claim forward should say what was verified and what was not.

### Report shape

A verdict per axis, **REFUTED** or **UPHELD**, each with the discriminating evidence: the command you ran and the value you saw. Refutations and required amendments first; for each REFUTED axis, say exactly what must change before the claim can stand. What you could not verify either way is **PLAUSIBLE**, with what would settle it. No praise. End with your remaining task-token budget.
