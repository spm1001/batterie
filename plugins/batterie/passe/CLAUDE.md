# Working on passe

passe drives Chrome from the shell over the Chrome DevTools Protocol (CDP): one short-lived program, one WebSocket, no server. An agent writes a script and one call runs it, because the slow part of browser automation is the model's turns, not the browser.

**To use passe rather than change it,** read `skills/browse/SKILL.md`. `passe run --help` is the reference for every verb, and it's generated, so it can't be out of date.

## Try a change

```bash
uv run passe fetch https://example.com       # your working copy; plain `passe` is the installed one
uv run pytest                                # about 90 s; starts its own throwaway Chrome
uv run python tests/bench/run.py --check-baseline     # text extraction, scored on saved pages
```

`tests/bench/armatures/` measures the guides: cold agents, fixed tasks, graded by the harness. Its README says how. Run it when you change `SKILL.md`; it costs money. Then try the guide cold on a clean machine: `tests/bench/stranger/`. On Christmas Day 2026 that found a dozen faults no other test could, because every developer's machine had Chrome running.

## Where things are

Under `src/passe/`:

| Module | What |
|--------|------|
| `cli.py` | Global flags, then `_COMMANDS`: one `_cli_X(args, opts)` per command |
| `commands.py` | What each command does: tabs opened, kept and closed |
| `parser.py` | The script language. `VERBS` is the one table of verbs; the help and argument checks come from it |
| `runner.py` | Runs a script. One `@_handles('verb')` function per verb turns arguments into a `do_X` call, and the answer into the step's JSON |
| `verbs_*.py` | The `do_X` functions: `navigation`, `interaction`, `observation`, `reading` (pages as markdown) and `control` |
| `verbs.py` | Re-exports them all under one name. Tests patch through it, so keep it |
| `fastpath.py` | `fetch` over plain HTTP, before Chrome |
| `extraction.py` | The one trafilatura call, and what counts as a blocked page |
| `client.py` | `CDPClient`: messages, tabs, network recording |
| `connection.py` | Finding a Chrome, or starting one |
| `window.py` | Chrome's own pop-ups, on a browser streamed from a container |
| `tabmemory.py`, `refcache.py` | Which tabs passe kept, and what `e7` refers to, in `~/.passe/` |
| `log_daemon.py`, `log_lifecycle.py`, `log_query.py` | `passe log`: a separate background recorder with its own connection |
| `_libs.py` | JavaScript that runs in the page: Readability and Turndown (vendored), and ours |

Imports go one way: parser and client, then connection and verbs, then runner, commands, cli.

**To add a verb:** a row in `parser.VERBS`, a `do_X` in a `verbs_*` file and in `verbs.py`, and a `@_handles` function. `tests/test_verb_table.py` fails if one is missing.

## What must stay true

- **Never touch a tab passe didn't open.** The browser may be someone's own, signed in and in use. `--reuse-tab` stops and lists the tabs when it can't tell which one is meant. `--keep-tab` replaces only a tab passe kept, still where passe left it.
- **Never pass a wrong answer off as a right one.** A bot check, a thin page, a cut-off text or a click that missed has to say so in the output. Most of the bugs worth fixing here have been this kind.
- **stdout is one JSON object.** Steps and messages go to stderr.
- **An error says what to do next.** It's read by an agent that will act on it at once.
- **Being there mustn't change what's measured.** Anything that makes a page think it's in front (`--awake`) sets trackers off, so it's never on by default.
- **Secrets stay out of the output.** Cookie values are hashed, and the recorder redacts sign-in headers.
- **The guides are for anyone.** No names, machines, employers or in-house tools: `tests/test_guides.py` checks. It also checks that every example in them is a valid command.

## Things that catch people out

- **Mock in the right place.** Inside `run_script`, patch `passe.runner.do_X`. For a verb that calls another, patch `passe.verbs.do_X`. When testing `cmd_fetch`, stub `passe.fastpath.try_http_fetch`, or the test goes to the real internet.
- **Mocks hide timing bugs.** The recorder once passed 30 unit tests and froze on first use, because none of them waited for a real reply. For anything about connections or tabs, use the `local_chrome` fixture.
- **A test web server** needs `timeout = 2` on its handler, or it hangs on shutdown while Chrome holds a connection open.
- **Hidden tabs don't draw.** Chrome stops painting an idle background tab, so a screenshot waits for ever. `keep_rendering()` holds a tiny screencast open to prevent it.
- **Focus belongs to the page, not the frame.** Use `client.send_to_page()` for page-wide calls while a frame is selected: on a frame's own session they can hang.
- **`Target.getTargets` is empty on a new connection.** For a list of tabs use the `/json` address, as `_get_pages()` does.
- **A redirect is several requests with one ending.** Count the chain once, or a bare `wait` never settles.
- **passe's own Chrome ends with the command,** unless a tab or pop-up was kept: `leave_running()` in `connection.py`. It shows only on a machine with no Chrome already running, so test there too.
- **Several chats can share one browser.** `tabmemory.py` files kept tabs by chat, so one never resumes or closes another's.
- **Closing a tab goes to `about:blank` first,** so a page with a live connection doesn't hold it open.
- **trafilatura isn't pinned.** A new release can change extraction with no change here, so a weekly job scores it.

## Releasing

passe ships inside the [batterie](https://github.com/spm1001/batterie) plugin, which is public. **Everything in `skills/`, `hooks/`, `scripts/`, `src/`, `instructions.md` and this file reaches strangers**, usually by the next morning, whether or not anyone runs a release. The version in `.claude-plugin/plugin.json` is set by the release; don't edit it.

`NOW.md` says what's being worked on. Older work is on the board in `.bon/`; read `.bon/README.md` before changing it.
