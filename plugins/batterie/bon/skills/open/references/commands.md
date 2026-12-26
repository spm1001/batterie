# bon commands

`bon COMMAND --help` has every option. An id is the project's name and a made-up word, like `shop-bamuti`. In a command the word alone will do: `bon show bamuti`.

## Writing an item

Someone with none of your context should be able to do it from what you write. Every item needs:

| | |
|---|---|
| `why` | What it's for, and what happens if it isn't done. If you noticed it while doing something else, say what |
| `what` | What there'll be at the end. Number the steps: `bon work` turns them into a checklist |
| `done` | How anyone could check it's finished |
| `how` (optional) | The approach, things to avoid, files by name |

Send it as JSON. Quotes and backticks in flags get mangled by the shell, and you won't notice.

```bash
cat <<'EOF' | bon new -q
{"title": "Serve the opening hours at /hours", "parent": "shop-hidora",
 "brief": {"why": "Three people a day ring to ask", "what": "1. Add hours.json 2. Return it at /hours",
           "how": "Keep server.py's other routes as they are", "done": "curl localhost:8417/hours shows Saturday"}}
EOF
```

- **With `parent` it's an action. Without, it's an outcome**; for a one-off action add `"type": "action"`.
- **An outcome's title says what will be true**: "Customers can book a repair", not "Build the booking page". An action's title says what to do.
- `"waiting_for": ["shop-bamuti", "Priya's answer"]` makes it wait from the start. **To wait for another item, give its id and nothing else**: then finishing that one frees this one. A sentence that mentions the id doesn't, so clear that yourself with `bon unwait`.
- `area` groups items by theme.
- Add items one at a time. In parallel, one failure cancels the rest.
- Check `bon list` for the same thing under another name before adding it.
- `badly` (outcomes only) is what would show it had gone wrong even with every box ticked. Only the user can write it, in their words. If they haven't, leave it out.

Don't put everything on the board: something you'll finish in the next few minutes doesn't need an item.

## Changing one

```bash
bon edit ID --append-how "Blocked on the rename until Monday."       # adds to a field
printf '%s' '{"what": "1. … 2. …"}' | bon edit ID                    # replaces only the fields you give
```

To add to a field, always use `--append-how`, `--append-why`, `--append-what`, `--append-done` or `--append-note`. Reading it and writing it back has lost people's text. If an edit is refused because someone else changed the item, read it again and redo yours.

## The rest

```bash
bon list [--ready | --waiting | --someday | --all]     # --ready: what can be started now
bon show ID · bon log                                  # one item · what's happened lately
bon work ID · bon step · bon work --status             # checklist for an action
bon work --release                                     # stop, but keep your place (--clear loses it)
bon done ID --note "…" · bon reopen ID
bon wait ID "reason" · bon unwait ID                   # wait adds a reason; --replace overwrites. Loses the checklist
bon someday ID "when to look again" · bon unsomeday ID # park it, out of the main list
bon edit ID --outcome PARENT · --order N               # move under another outcome ("none": on its own), or up the list
bon convert ID · bon move ID --to PROJECT              # outcome to action or back · to another project's board
bon init                                               # start a board here
bon doctor                                             # something looks wrong
```

There's no delete: use `bon done ID --note "dropped: why"`.

For scripts, add `--json`. `bon list --json` gives `{"outcomes": [...], "standalone": [...]}`, and `why`, `what`, `how` and `done` are inside `brief`. Pipe it to `python3 -c '…'`, not to a heredoc, which would take over the input.
