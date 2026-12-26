---
name: transcripts
description: >
  Reads and searches past Claude Code sessions on this computer. Load BEFORE running jq or
  grep on any .jsonl under ~/.claude/. Triggers on 'what happened last session', 'find when
  we discussed', 'which chat was that', 'token usage', 'what did that session cost', 'resume
  a teleport session', 'not in the --resume list'. Not for git history.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Past sessions

Claude Code keeps every session as a file: `~/.claude/projects/{folder, with / as -}/{session id}.jsonl`. `deglacer` reads them. The raw format is full of traps: the same message several times over, tool output filed as the user's words.

If `deglacer` isn't installed, this plugin carries it:

```bash
uv tool install "${CLAUDE_SKILL_DIR}"/../../wheels/deglacer-*.whl
```

| To find out | Run |
|---|---|
| Have we talked about this before? | `deglacer --search opening hours` (every session, best match first; `--since DATE` narrows it) |
| What was I doing lately? | `deglacer --recent`, `--today` or `--since 2026-05-04` |
| What was that session about? | `deglacer --summary FILE` (only what the user said) |
| What was said? | `deglacer FILE`; `--last 5` for the end; `--from 10:44 --to 11:30` for a stretch; `--with-tools` to see what was run |
| Which commands ran, and which failed? | `deglacer --entries --tool Bash FILE \| jq 'select(.result.isError) \| {ts, cmd: .input.command, err: .result.text}'` |
| What did it cost? | `deglacer --stats FILE` (the whole session, subagents included). Don't add up `usage` from the raw file: it repeats |
| Anything else in there | `deglacer --entries FILE \| jq …`: one line per entry, sorted into kinds. `--meta FILE` lists the kinds |

- **Read long sessions in parts**, with `--from`, `--to` and `--chars 400`.
- **`--search` prints how many sessions it covered, and as of when.** Read that before saying something was never discussed. It leaves out tool output: for that, `rg -l -F 'text' ~/.claude/projects -g '*.jsonl'`. One very common word finds little, so add a second.
- **A match may only be quoting the original.** Go by the dates.
- **Say which session you found and when it was.** To go back to it: `cd` to its folder, then `claude --resume ID`. The folder is the `cwd` in `--meta`; don't work it out from the file's path, because a dash there may have been a slash.
- **It's private.** Sessions, and the search index in `~/.cache/deglacer`, hold whatever was typed or pasted. Don't copy them anywhere more public.
- **Claude Code changes its format without notice.** If something looks wrong, `deglacer --doctor FILE` says what it didn't recognise. Believe the file over these notes.

More, when you need it:

- `references/schema.md`: the raw format, usage limits, refusals, what hooks printed.
- `references/remote-sessions.md`: sessions from a phone or the web, and why some aren't in `claude --resume`.
