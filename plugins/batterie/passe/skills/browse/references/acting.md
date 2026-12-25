# Clicking, typing and files

## Clicking

`click` works out what you gave it: a ref (`e7`), a CSS selector (`#save`, `.menu a`), or the visible text, in any case. With text it takes the first match, so be specific. If your text could pass for a selector, use `click-text`.

**`click --trusted`** is a real mouse click. Pages can tell the difference: a plain `click` often can't open a pop-up, start "Sign in with…", copy to the clipboard or go full-screen, and nothing says it failed. If the step reports `topmost`, something else is over your target and took the click, often a cookie banner.

A pop-up opened this way stays open after the script, and the summary lists it under `opened_tabs`. Read it with `passe run --tab part-of-its-address -c 'extract'`, then `passe tabs close`.

## Forms

- `type` suits nearly everything. `fill` sets the value in one go, and some sites don't notice.
- `select "#size" "Medium"` takes an option's label or its value.
- **"Next" may send what's typed so far.** If nothing is to be sent, stop before it and say so.
- Read the fields back before you say it's done: `eval document.querySelector("#email").value`.

## Cookie banners

List the buttons, then click one by the exact words you see:

```bash
passe run -c 'goto https://example.com; ax-find button'
passe run -c 'goto https://example.com; click "Reject all"; extract'
```

Banners often turn up a few seconds late: put `wait 3` before `ax-find`. If it still isn't in the list, it's probably in a frame. Find its address, then work inside it:

```bash
passe run -c 'goto https://example.com; wait 3; eval [...document.querySelectorAll("iframe")].map(f => f.src)'
passe run -c 'goto https://example.com; frame part-of-that-address; click "Reject all"; frame top; extract'
```

 To test what a site does before and after consent, see [network.md](network.md).

## Uploads and downloads

- `upload "#file" report.pdf` (several paths allowed) checks that the browser could really open each file.
- `download "Export CSV"` clicks, waits for the file, and gives you its path. It never overwrites. For a slow export add `--timeout 300`.
- If Chrome runs in a container or on another machine, it can't see your files. Share a folder with it and set `PASSE_BROWSER_FILES=<your folder>:<the browser's name for it>`.

## Apps with nothing to name

A drawing canvas, a map or a remote desktop has no elements to list. Work by eye:

```bash
passe run --keep-tab -c 'goto https://excalidraw.com; wait 5; screenshot --css'
passe run --reuse-tab -c 'click-at 500 400; keys "Hello"; screenshot --css'
```

- `screenshot --css` makes one pixel in the picture equal one pixel on the page, so you can use the coordinates you see.
- `click-at X Y` takes `--double` and `--right`.
- `keys` presses real keys, which these apps need; `type` won't reach them. `\n` is Enter and `\t` is Tab.
- Look again after each step. Nothing else will tell you whether it worked.

## Longer JavaScript

`eval` takes one line and gives back data, lists and objects included. Put anything longer in a file: `eval-file script.js`. A promise has 15 seconds to finish.
