---
name: browse
allowed-tools: ["Bash(passe:*)", Read]
description: >
  Orchestrates browser automation with `passe` over Chrome CDP — read pages, take
  screenshots (desktop or mobile), fill forms, capture network traffic — required BEFORE
  any `passe` command. Triggers on 'screenshot a page', 'what does this page look like on
  mobile', 'fetch this page', 'fill out this form', 'log into this site'.
---

# Passe Cookbook

Fast CDP browser automation. One Bash call, one WebSocket, no model round-trips during execution.

## When to Use

Any task that needs a real browser: reading JavaScript-rendered pages, taking screenshots, filling forms, dismissing overlays, reverse-engineering APIs via network capture, verifying deployments, mobile device emulation.

## When NOT to Use

- **Google Workspace content** — use `mise fetch` for Drive, Gmail, Sheets
- **Static pages with no JS** — `passe fetch` tries HTTP-first automatically, but plain `curl` may suffice
- **Long-running browser sessions** — passe runs scripts, not interactive sessions

## Passe or the Claude in Chrome extension

The Claude in Chrome extension (the `mcp__claude-in-chrome__*` tools) is the other way a Claude drives a browser. The two can share one Chrome: when the extension is installed in the Chrome passe drives, both see the same profile and the same logins. Measured 2026-10-25 on a Linux backend: a tab the extension opened showed up in `passe tabs`, and `passe log` recorded its traffic.

| Job | Reach for | Why |
|-----|-----------|-----|
| Runs from a script, cron job, robot or team skill | passe | The extension acts only through a Claude tool call, so nothing runs without a live session |
| Request or response bodies, POST payloads, headers | passe (`capture --bodies`, `passe log`) | The extension's `read_network_requests` returns URL, method and status only, and only from its first call on that tab |
| Headless runs, device emulation, a particular browser fingerprint | passe | The extension can resize a window, nothing deeper |
| The person's everyday browser on their laptop, or a session on the phone or web with no route to a CDP port | extension | It connects through claude.ai, so it needs no tunnel or open port |
| Exploring a UI by eye: screenshot, click, read, repeat | either; the extension is the lighter loop | It batches clicks, typing and screenshots in one call and finds elements by description |

**Reverse-engineering with both.** Let the extension drive the UI while `passe log start` records underneath. The log sees every tab, the extension's included, with bodies. It also shows what the extension's own output filter hides: on 2026-10-25 that filter returned the path `/Search2/Home/Search` as `[BLOCKED: Base64 encoded data]`, and the log printed it plainly. Run `passe log stop` when you are done. Since 2026-11-15 the log writes `Cookie`, `Set-Cookie` and `Authorization` values as a short hash (cookie names and the auth scheme kept, so the same session still matches across requests), and its directory and files are owner-only. `passe log start --keep-credentials` writes them verbatim for token-replay work; then treat `~/.passe/logs/` like the capture files in recipe 6 and delete them after (passe-zinido). Bodies are never redacted: a login POST or a token endpoint's response is still in the log.

**Leave the extension's tabs alone.** They sit in a tab group the extension owns, and `--reuse-tab --tab <url-substring>` can match one: on 2026-10-25 only the "matches multiple tabs" refusal stopped passe attaching to it (passe-zohoha). When both tools are on the same site, take the tab id from `passe tabs` and pass that.

## Quick reference

| Need | Command |
|------|---------|
| Read a web page | `passe fetch URL` |
| Screenshot a page | `passe look URL` |
| Verify deployment | `passe check URL --contains TEXT` |
| See what APIs a page calls | `passe capture URL /tmp/reqs.jsonl` |
| Multi-step interaction | `passe run` with heredoc |
| Human needs to sign in | `passe login site.example.com` |
| Put a page in front of a human (pre-filled form, page to review) | `passe tab 'URL'` — prints the tab id; the whole query survives, unlike a raw `PUT /json/new` |
| Quick JS on current tab | `passe eval "expression"` |

## Anti-Patterns

1. **DO NOT run `passe eval` or `passe screenshot` expecting to see your `passe run` page.** The tab is gone. Put everything in one script.
2. **DO NOT add `wait` before `extract` after a `goto`.** Auto-wait handles this. Use `fetch` for the common case.
3. **DO NOT use passe for Google Workspace content.** Use `mise fetch` for Drive, Gmail, Sheets.
4. **DO NOT guess cookie button text.** Scout first — button labels vary wildly between sites.
5. **DO NOT write long inline one-liners.** Use heredoc for 5+ verbs.

---

## Recipes

### 1. Read a web page

The most common task. `fetch` handles goto + auto-wait + extraction in one step.

```bash
# Short content inlined in JSON output (no file round-trip)
passe fetch https://paulgraham.com/superlinear.html

# Long content to file
passe fetch https://react.dev/reference/react/useState /tmp/content.md
```

**Apple Developer docs** auto-detected — fetched from structured JSON endpoint. **Next.js** sites use `__NEXT_DATA__` fast-path. **Docs sites** are often served straight from their markdown source (`source: markdown_probe` — advertised `.md` alternates, `.md` siblings, llms.txt indexes); canonical source beats any extractor. Most pages try HTTP-first before touching Chrome.

**The summary says how the page was fetched:** `fast_path: true` means HTTP alone served it; `fast_path: false` comes with `fast_path_reason` naming why Chrome took over (`spa_shell`, `quality=0.25`, `http_403`, `skipped: device emulation needs Chrome`...). Read it before diagnosing a slow or odd fetch.

**If extraction looks thin:** check the `source` field and any `thin_read` diagnostic (word counts + probable cause: auth wall, empty page, JS hydration). A `code_block_warning` means the page's `<pre>` blocks were empty in the DOM — the code was never rendered; follow the hint to `capture --bodies` and find the source data instead of re-extracting. Try `--source readability` or `--source innertext` to bypass trafilatura. If a cookie banner is blocking content, dismiss it first (recipe 4).

### 2. Screenshot a page

```bash
# Quick look — always JPEG, good for Claude's eyes
passe look https://news.ycombinator.com

# Full-page PNG (large, high fidelity)
passe run -c 'goto https://example.com; screenshot /tmp/out.png'

# Fast iteration (JPEG, viewport-only: faster the longer the page — see below)
passe run -c 'goto https://example.com; screenshot --fast /tmp/out.jpg'
```

**How much faster `--fast` is** (measured 2026-10-22: Chrome 155 behind `:9222`, foreground tab, three pages, two or three pairs each). The gain comes mostly from capturing the viewport only, so it grows with page length: 1.0–1.3x on a short page (Hacker News), 1.5–2.4x on BBC News, 2.5–3.9x on a long Wikipedia article. Files were 3x smaller on the short page and 17–28x smaller on the long ones. A single run on one backend, so read it as a shape, not a constant.

**Mobile device emulation:**
```bash
passe --device "iPhone 14 Pro" --dpr 1 look https://example.com
```

Available presets: iPhone 14 Pro, iPhone SE, Pixel 7, iPad Air, iPad Pro 11, Desktop 1080p.

**A page that says `blocked` isn't the page.** When a site answers with a bot check or a short refusal (403, 429, 503), `fetch` exits 1 with `ok: false` and `blocked`, and `extract` fails the script but keeps the tab. Try once more after a few seconds. If it's still there, ask the person to clear it in the browser, then `--reuse-tab`.

**Chrome's own dialogs are out of reach.** A confirm raised by the browser itself ("Remove extension?", a permission prompt, a native print or file dialog) belongs to the browser window, not the page, so neither CDP nor the Claude in Chrome extension can click it. Hand that click to the human, unless the browser is streamed from a container on this machine (below). `chrome://` pages themselves *are* scriptable through passe (extensions are barred from them): `chrome://sync-internals` and `chrome.management` on `chrome://extensions` both answered `eval` on the atelier, 22 Nov 2026. An API that needs a user gesture (`chrome.management.uninstall`) takes one from `click --trusted`.

**Passkeys, on a streamed browser.** A sign-in that never finishes may be waiting on Chrome's "Use a saved passkey?". Keep the page open and in front, and look before every press:

```bash
passe run --foreground --keep-tab -c 'goto https://site.com/login; click "Sign in with a passkey"; wait 2; window look'
passe window press Return    # then `passe window look` again
passe window pin             # only when the picture asks for the PIN; types it once, never shows it
```

Read the picture named in the output each time. `press` and `pin` refuse if the page would get the keys, but can't tell a pop-up from the address bar. A wrong PIN counts towards Google locking it, so if the first is refused, stop and ask.

**A background tab doesn't render unless passe keeps it awake.** passe keeps every background tab it opens painting frames (an invisible screencast), so screenshots return; before 15 Dec 2026 the second background capture in a browser could hang for minutes (passe-tipuke). The page itself still sees a hidden tab: media stays unloaded (`readyState` 0), animations and `requestAnimationFrame` are throttled, and an infinite list or lazy image that waits for an IntersectionObserver never loads (on the bench, 15 of 60 items). For those pages add **`--awake`** (`passe --awake run …`, or `PASSE_AWAKE=1`): the tab then acts focused and visible, lists load and media plays, still without stealing the person's foreground. Leave it off for tag and consent work, because visibility-gated tags fire under it. `--foreground` remains the way to put a page in front of a human.

**A screenshot is a claim about one moment.** A UI that recomputes in place can pair your new input with its old answer: Snowsight keeps the previous result on screen while a new query runs, so a mid-run capture shows the new SQL above the old result and reads as one coherent frame. On 2026-09-02 that produced a demo slide evidencing the opposite of its caption. Wait for the busy indicator to appear and clear before capturing, then check the frame against what you expected it to show (dot-claude-pulapu).

### 3. Understand page structure

Two complementary tools: `snapshot` lists interactive elements with CSS selectors. `ax-tree` shows the browser's semantic accessibility tree.

```bash
# Interactive elements (buttons, links, inputs) with CSS selectors
passe run -c 'goto https://site.com; snapshot /tmp/elements.txt'
# Shows: [0] button "Sign in" css=#sign-in

# Full semantic tree — roles, names, hierarchy
passe run -c 'goto https://site.com; ax-tree'
# Shows: RootWebArea > heading "Dashboard" > navigation > link "Settings"

# Limit tree depth on heavy pages
passe run -c 'goto https://site.com; ax-tree --depth 3'

# Semantic skeleton only — strips StaticText/InlineTextBox noise
passe run -c 'goto https://site.com; ax-tree --compact'

# Find specific elements by role or name
passe run -c 'goto https://site.com; ax-find button'
passe run -c 'goto https://site.com; ax-find --role link --name Settings'

# Inspect a specific element's accessibility subtree
passe run -c 'goto https://site.com; ax-node nav'
```

**Scout-then-act by ref — no CSS needed:**
```bash
# Scout: interactive elements only, one line each, tab kept
passe run --keep-tab -c 'goto https://site.com; ax-tree --flat-refs'
# Shows: {"ref":"e1","role":"link","name":"Sign in"} {"ref":"e2","role":"button","name":"Search"}

# Act in a later call — click/type/hover take refs directly, and the act
# step attaches to the tab the refs were snapped in
passe run --reuse-tab -c 'click e1; wait; extract /tmp/out.md'
```

Refs are cleared on navigation; a stale ref fails with "re-run ax-tree --flat-refs", not a CDP error. Repeated `--keep-tab` runs to the same site replace the old tab rather than accumulating strays.

**Quick checks — no eval needed:**
```bash
# Does an element exist?
passe run --reuse-tab -c 'exists "#login-btn"'

# How many matches?
passe run --reuse-tab -c 'count ".search-result"'

# Is it visible (not hidden, has dimensions)?
passe run --reuse-tab -c 'visible ".error-banner"'

# Save page as PDF
passe run --reuse-tab -c 'pdf /tmp/page.pdf'
```

`exists`, `count`, `visible` return their result directly in the step JSON — no eval wrappers needed. `pdf` writes via `Page.printToPDF` with backgrounds and CSS page sizes. **Checking what a person will print? Add `--no-background`:** real print dialogs default background graphics off, so a logo or swatch drawn as a CSS background prints blank for them while the default `pdf` shows it (passe-hotibi, 2026-08-19).

**When to use which:** `ax-tree --flat-refs` for act-steps — cheapest scout, refs work across invocations. `snapshot` when you need CSS selectors (e.g. for `wait .selector`). `ax-tree` for understanding page semantics — what the page *means*, not just what's clickable. `ax-find` for targeted search (e.g. finding all buttons on a cookie banner). `exists`/`count`/`visible` for quick assertions without writing JS.

### 4. Dismiss a cookie banner

Never guess button text. Scout first.

**Step 1: Scout** — find the button:
```bash
passe run -c 'goto https://spiegel.de; ax-find button'
```

**Step 2: Act** — click it (in a separate Bash call):
```bash
passe run - <<'EOF'
goto https://spiegel.de
click "#reject-button-selector"
wait 0.5
extract /tmp/content.md
EOF
```

Alternative: `snapshot` gives CSS selectors directly:
```bash
passe run -c 'goto https://spiegel.de; snapshot /tmp/elements.txt'
```

Two Bash calls total. `ax-find button` is often faster because it returns all buttons with their accessible names — you can identify "Reject All" vs "Accept" immediately.

### 5. Fill out a form

Scout unknown pages first, then interact. Default to `type` (not `fill`) for SPAs.

```bash
passe run - <<'EOF'
goto https://example.com/signup
type "#email" "test@example.com"
type "#password" "hunter2"
press Enter
wait .dashboard
screenshot /tmp/result.png
EOF
```

**`type` vs `fill`:** `type` sends character-by-character via CDP — works with React, Vue, plain HTML. Auto-detects controlled inputs. `fill` sets the value directly — faster but may skip framework reactivity. Default to `type`.

**`click` smart dispatch:** CSS selectors (`. # [ : > ~ +`) → querySelector. Plain text → find by visible text. `click "Submit"` for text, `click ".btn-primary"` for CSS.

**A click that should open a popup, write the clipboard or open a file picker: add `--trusted`.** Plain `click` is a JavaScript `el.click()`, which the page sees as untrusted, so `target=_blank` links, `window.open`, most "Sign in with …" buttons, clipboard writes and fullscreen silently do nothing while the step reports success. `click --trusted "Sign in with Google"` sends real CDP mouse events at the element's centre, with focus emulation on so passe's background tab is hit-tested without stealing the human's foreground tab. It refuses a hidden (zero-size) or off-page target. Real input lands on whatever is topmost at that point: when that isn't the target or something inside it, the step carries `topmost` (a `<label>` over a hidden file input is fine; a cookie overlay means dismiss it first). Popups it opens outlive the run: tidy with `passe tabs close --matching …`. Measured on the atelier, 22 Nov 2026: without `--trusted` a `target=_blank` link opened nothing and `navigator.userActivation.hasBeenActive` stayed false.

**Uploading a file:** `upload "#file-input" ~/report.pdf` (several paths allowed; an `eN` ref works too). It reads one byte back from the browser's side and fails loud if the browser can't open the file, because a path the browser can't see is otherwise accepted and only fails when the form is sent. When the browser runs on another filesystem (the atelier's per-home browser is a container), `PASSE_BROWSER_FILES=<local dir>:<browser dir>` names the shared folder: `upload` copies the file into a fresh `.passe-upload-*` subfolder there and hands over the browser's path; it refuses two files with one name, a symlink inside the shared folder, and more files than a single-file input keeps. The mapping applies only to the `PASSE_CDP` browser (or, with no setting, the machine's own streamed browser found through `/etc/atelier/browser-slots`, whose folder passe knows), not to a `--cdp` override. On the atelier `atelier-browser install` sets it, and the same folder (`~/.local/share/atelier-browser/files`) is where the browser's downloads land.

### 5b. Rehearse consent as a brand-new visitor

`passe run --fresh` runs the script in a new isolated browser context inside the same Chrome: no cookies, logins or extensions (so a consent clicker in the profile stays out of it), deleted when the run ends. It is the clean visitor a consent test needs, without a second browser. `cookies` lists what the visit set, HttpOnly and other sites' cookies included, with values reduced to a short hash; in the person's own profile it lists only the current page's cookies. `--fresh` refuses `--keep-tab`, `--reuse-tab`, `--tab`, `--frame` and `--flash`, because nothing survives the run.

```bash
# No answer: what fires before the visitor chooses?
passe run --fresh -c 'goto https://www.tapi.co.uk/; wait 8; cookies'
# Customise, marketing off (Cookiebot, in-page)
passe run --fresh - <<'SCRIPT'
goto https://www.tapi.co.uk/
wait 6
click --trusted "#CybotCookiebotDialogBodyLevelButtonCustomize"
click --trusted "#CybotCookiebotDialogBodyLevelButtonMarketingInline"
click --trusted "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowallSelection"
wait 6
cookies
SCRIPT
# Banner inside a consent iframe (Sourcepoint): select the frame, click, come back
passe run --fresh -c 'goto https://www.sky.com/shop/mobile; wait 6; frame privacy-mgmt; click --trusted "Essential cookies only"; frame top; wait 6; cookies'
```

Scout the banner's buttons first with `ax-find button` (after `frame <pattern>` for an iframe banner). Read the requests from the page with `performance.getEntriesByType("resource")`, or `capture` in the same script. A consent manager can delete a refused category's cookies after the choice, so read both what was sent and what remains: on Tapi, refusing marketing removed the `__adal` cookies, but Adalyser's `lce1` beacon had already gone at page load, and TikTok kept sending. Measured on the atelier, 22–23 Nov 2026: `document.cookie` showed 20 of the 28 cookies Tapi set before consent, and `cookies` showed all 28, X's included.

### 5c. Download a file

`download <target>` clicks the target with a real click, waits for Chrome to say the download began and finished, and returns the file's local path. On the atelier that's the shared files folder, mapped through `PASSE_BROWSER_FILES`. A same-named file is kept, not overwritten: the new one becomes `report (1).pdf`. The step reports where the file came from without its query string, since report links often carry signed tokens. Chrome's download behaviour goes back to default afterwards, so a person's own downloads are untouched. `--timeout N` allows a slow export longer (to start and to finish; default 15 s to start, 120 s to finish). A click that starts no download fails, saying so. Only downloads from this run's own page, or a popup it opened, count: a download the person starts in another tab mid-step is ignored, not returned as yours. Two passe runs downloading in the same Chrome at once can still disturb each other's download settings; run them one after the other.

```bash
passe run -c 'goto https://the-internet.herokuapp.com/download; download "#content a[href$=\".txt\"]"'
passe run -c 'goto https://app.example.com/report; download "Export CSV" --timeout 300'
```

It works in `--fresh` runs too, and for files generated in the page (a JavaScript "Export" button building a blob). Pages opened from `file://` can't download at all; that's Chrome's own rule.

### 5d. Drive a pixel app (a canvas, or a remote desktop in the browser)

Some apps have no elements to name: a canvas whiteboard, or a Windows app streamed into a canvas (TechEdge AxM through Parallels' HTML gateway; Citrix and VNC web clients look the same). Read them by eye and act by coordinate:

```bash
passe run - <<'SCRIPT'
goto https://excalidraw.com/
wait 6
screenshot --fast --css /tmp/where.jpg
SCRIPT
# look at /tmp/where.jpg, then click what you saw, at the coordinates you saw it
passe run - <<'SCRIPT'
goto https://excalidraw.com/
wait 6
keys t
click-at 500 400
keys Hello AxM
press Escape
SCRIPT
```

- **`screenshot --css`** captures at CSS scale, one image pixel per CSS pixel. Without it, a device-pixel-ratio-2 screen gives a picture twice the size, and an image viewer may shrink it again: on the atelier (23 Nov 2026), a 2560×1432 capture was shown at 2000×1119, so a button seen at (812, 59) was really at (520, 38). With `--css` the picture was 1280×716, shown as is, and clicks at the coordinates read off it landed (Excalidraw's Help dialog opened, a tool was selected).
- **`click-at X Y`** clicks there with real mouse input (focus emulated, like `click --trusted`); `--double` and `--right` as you'd expect. Coordinates are always the whole page's, even with a `frame` selected, matching `screenshot --css`. The step reports `topmost`, the element under the point.
- **`keys "text"`** types as real key presses, one keydown/keyup per character, with a real Shift press around capitals and shifted symbols (scancode-style remote desktops need it); `\n` is Enter and `\t` is Tab. Characters off a US keyboard (é, £) go as text with no key code, so check them on the target. Quote the text: unquoted runs of spaces collapse. `type` inserts text into a focused field instead, which a canvas or remote desktop never sees. `press <Key>` sends one named key (Escape, Enter, Tab, arrows).
- Verify through the app's own state where you can (Excalidraw keeps its scene in `localStorage`), or with a fresh `screenshot --css`.
- A remote desktop's session URL is often single-use: never open a second tab on it, reuse the person's tab with `--reuse-tab --tab <pattern>`, and agree any test on a licensed vendor tool with its owner first.

### 6. Reverse-engineer an API

```bash
# Record all network traffic during a flow
passe run - <<'EOF'
capture --bodies /tmp/reqs.jsonl
goto https://spa.example.com
click "Search"
type "#query" "parental leave"
press Enter
wait 2
EOF
```

Stderr summary shows request count by type, domains, redirects and errors. In the file, a request that never completed has `failed: true` and `error` (Chrome's reason, e.g. `net::ERR_BLOCKED_BY_CLIENT`), and each redirect hop is its own record with `redirect_to`. Requests made inside cross-site iframes are not captured yet (passe-puvumu). Then:

```bash
# Find the API calls
passe log tail --file /tmp/reqs.jsonl --method POST
```

**The pattern:** capture → identify API endpoint → call it directly via `eval` + `fetch()` using Chrome's authenticated session. Skip the UI entirely.

**A capture of a logged-in site is a credential file.** `capture --bodies` writes the live bearer tokens and session cookies the browser sends. On 2026-09-10 a `jq` meant to list header names printed a full refresh cookie into the transcript, where it stays. Inspect headers as name and length, never value: `jq '.request_headers | to_entries[] | "\(.key): len=\(.value|length)"'`. Keep the file out of any repo, and delete it before the session ends (dot-claude-sucupa).

### 7. Verify a deployment

```bash
# Quick check (exit 0/1)
passe check https://your-site.com --contains "Dashboard"

# With screenshot proof
passe check https://your-site.com --contains "Welcome" --screenshot /tmp/proof.jpg

# Multi-assertion smoke test
passe run - <<'EOF'
goto https://your-site.com
assert document.title.includes("Expected")
assert document.querySelectorAll("nav a").length > 0
assert !document.querySelector(".error-banner")
screenshot --fast /tmp/healthy.jpg
EOF
```

### 8. Mobile development loop

Device emulation + watch verb = Claude sees mobile UI changes live.

```bash
# One-shot mobile screenshot
passe --device "iPhone 14 Pro" --dpr 1 \
  run -c 'goto http://localhost:5173; screenshot --fast /tmp/mobile.jpg'

# Continuous: auto-screenshot on every Vite HMR update
passe --device "iPhone 14 Pro" --dpr 1 \
  run -c 'goto http://localhost:5173; watch --fast /tmp/mobile.jpg'
```

Start `watch` with `Bash run_in_background`. Read `/tmp/mobile.jpg` after each edit.

### 9. Handle auth pages

#### The human-login moment

When a site needs the human to sign in (auth wall, no API), `login` is the verb — don't reach for `--cdp` incantations or navigate their tabs:

```bash
passe login https://app.example.com
# Starts-or-attaches a VISIBLE Chrome at the resolved endpoint, opens the
# page in a foreground tab, keeps browser and tab alive, records the tab.
# Ask the human to sign in, then resume exactly where they left it:
passe run --reuse-tab -c 'goto https://app.example.com/reports; extract /tmp/out.md'
```

`--reuse-tab` resolves to the recorded login tab — it never grabs an unrelated tab (see Tab lifecycle below).

#### Authenticated API shortcut

When Chrome already has cookies, skip the login UI — use `capture` + `eval` to call APIs directly with Chrome's session. See recipe 6 for the full pattern.

### 10. Work inside an iframe

```bash
passe run - <<'EOF'
goto https://page-with-iframe.com
wait 2
frame accounts.google.com
eval document.title
ax-tree --depth 3
frame top
EOF
```

`frame` matches by URL substring. Only works with cross-origin iframes (OOPiF). Same-origin iframes: use `eval` with `querySelector('iframe').contentDocument`. `screenshot` always captures the parent page (Chrome limitation).

**A shell page reads empty.** Some intranets (Oak Engage, seen 2026-10-25) serve a near-empty top document and write the real page into a same-origin iframe with no `src`. Until 2026-11-15 `fetch` returned 0 words there (`fast_path_reason: empty_extraction`), and the extension's page readers are just as blind; the content frame is filled after load (1 word at once, 356 words after `wait 4`, measured once on that site). Now `extract` and `fetch` handle it themselves: when the top document extracts thin and holds an `<iframe>`, they read the same-origin frame with the most text and name it (`"frame": "main"` in the step line, `frame` in the `fetch` summary). Auto-wait now counts same-origin frame content, but if the frame fills late, `goto` + `wait 4` + `extract` is the sure route. To see the frames yourself:

```bash
passe run -c 'goto https://intranet.example.com; wait 4; eval JSON.stringify([...document.querySelectorAll("iframe")].map(f=>({id:f.id, src:f.src, words:(f.contentDocument?.body?.innerText||"").split(/\s+/).length})))'
```

### 11. Connection troubleshooting

```bash
# First: check connection — reports cdp_endpoint / reachable / chrome_version
passe status

# Point at a different Chrome (scheme optional — localhost:9223 works)
passe --cdp localhost:9223 look https://example.com
```

When Chrome is unreachable, passe emits `[passe:connection]` diagnostics with `endpoint`, `reason`, and `alternatives`. Common causes: remote endpoint down, stale process holding the port, wrong `PASSE_CDP` value.

**A site refuses headless Chrome** (a challenge page or a 403 where a person's browser loads fine): `passe --user-agent desktop run …` swaps `HeadlessChrome` for `Chrome` in the UA of every tab passe opens; `--user-agent '<string>'` sets any UA, `PASSE_USER_AGENT` does it per shell. `fetch`'s HTTP fast path is unaffected, so use `run` with `goto` + `extract` to be sure Chrome serves the page.

**Auto-launch follows the address you give.** If nothing answers at a *local* endpoint, passe launches Chrome on that endpoint's port — headless when the endpoint was implicit (the default), visible when you named it explicitly or used `passe login`. Auto-launched headless Chrome dies when the run ends; the launched profile is bare (no auth cookies).

### 12. Monitor Chrome network traffic

```bash
# Start background daemon (captures all tabs)
passe log start

# Query recent requests
passe log tail
passe log list --filter api.example.com --method POST

# Stop
passe log stop
```

**One-shot vs continuous:** `passe capture URL /tmp/out.jsonl` records one page visit. `passe log start` captures everything Chrome does indefinitely.

**Credentials:** the log redacts `Cookie`/`Set-Cookie`/`Authorization` values to `<redacted:1a2b3c4d>` by default; `passe log start --keep-credentials` keeps them. One-shot `capture` does not redact (recipe 6).

---

## Common mistakes

| Mistake | Fix |
|---------|-----|
| `passe eval "..."` after `passe run` | Tab is gone. Put everything in one `passe run` script. |
| `goto URL; wait 1; extract` | `extract` auto-waits after navigation. Just `goto; extract` or use `fetch`. |
| `scroll down 500` | Pixel coordinates: `scroll 0 500` |
| "Passe is broken" on connection refused | Run `passe status`. Diagnose the connection, not the tool. |
| Chasing "doubled output" | Claude Code bash quirk on non-zero exit. Check the error, ignore the duplication. |
| PNG for inner-loop iteration | Use `screenshot --fast` (JPEG viewport-only; 1–4x faster depending on page length, far smaller). |
| Monster inline one-liners | Use heredoc for 5+ verbs. |
| `click e1` with no refs snapped, or after a navigation | Refs come from `ax-tree --flat-refs` and clear on navigation. Re-snap, then act. |
| `--cdp` gymnastics to get a human signed in | `passe login <url>` is the verb — visible Chrome, foreground tab, kept + recorded. |

---

## Tab lifecycle

`passe run` creates a fresh tab (background on an existing browser; foreground when passe itself just launched a visible window — a fresh window has no human context to disturb), runs your script, closes on success. **On failure the tab is kept open — no auto-close timer** — and recorded, so `--reuse-tab` resumes exactly there; stderr shows the resume command. If passe auto-launched headless Chrome, nothing survives the run and the failure message says so.

| Flag | Behavior |
|------|----------|
| (default) | Create → close on success, keep + record on failure |
| `--keep-tab` | Keep + record. Replaces the tab passe itself kept at that origin last time, if it hasn't moved since. Tabs a person opened, moved, or signed in to through `passe login` are left alone |
| `--reuse-tab` | Attach deterministically: `--tab` match → cached eN refs → last kept tab → goto-origin match → **fail with the open-tab list**. Never grabs an unrelated tab. Stderr names which rung won. |
| `--tab <id-or-url-substring>` | Explicit target for `--reuse-tab` |
| `--flash [secs]` | Best-effort auto-close timer, explicit only — Chrome blocks `window.close()` on tabs with navigation history |
| `--no-keep-on-fail` | Force close on failure |

Cleanup: `passe tabs` lists all Chrome tabs; `passe tabs close --matching PATTERN` or `--all` for bulk close.

---

## Invocation

```bash
# Short (≤4 verbs): inline
passe run -c 'goto https://example.com; screenshot /tmp/out.png'

# Long (5+ verbs): heredoc
passe run - <<'EOF'
goto https://example.com
click "Accept"
wait 0.5
screenshot /tmp/out.png
EOF

# Reusable: .passe files
passe run tests/checkout.passe

# Global flags:
passe --cdp http://host:9222 run -c '...'
passe --device "iPhone 14 Pro" run -c '...'
passe run --foreground -c '...'
```

---

## Reference

Read when you need a verb not covered in the recipes above, or need output format details.

- Verb list: `references/verbs.md`
- Output protocol and extraction cascade: `references/internals.md`
