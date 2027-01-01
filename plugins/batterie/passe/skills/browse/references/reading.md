# Reading and looking

## `url2md`, `fetch` and `extract`

**`url2md URL` prints the page as Markdown,** ready for `head`, `rg` or a file (`-o FILE`). `passe fetch URL` reads it the same way and gives you JSON, with anything over 2,000 words in a file. `url2md` prints it all, so look at the word count on stderr, or pipe it through `head`, before you take in a long one.

| `url2md` | |
|------|-----------|
| `--browser` | Straight to Chrome, with its sign-ins |
| `--raw` | The HTML instead |
| `--json` | One JSON object: the content, address, status and warnings |
| `--timeout 20` | Give up after 20 seconds in all (60 unless you say) |
| `url2md - --base-url URL` | HTML on standard input, from that address |

A bot check or a refusal prints nothing on stdout, and exits 1. A missing page (HTTP 404) prints what the site sent, and exits 1. After a pipe you see the last command's exit code, so read the line on stderr.

**PDFs** work in `url2md` and `passe fetch`, if poppler's `pdftotext` is installed. You get the text, and the path of the PDF, which is kept in case you need the pictures or the layout. A scan has no text: it says so. Neither can read a PDF that needs a sign-in, or one over 100 MB.

`passe fetch URL` tries plain HTTP first and starts Chrome only if that isn't good enough. The summary says which happened: `fast_path`, and `fast_path_reason` when Chrome took over. It doesn't use Chrome's sign-ins or cookies for that, so for a page behind one (or one already cleared in Chrome) pass `--browser`: `passe fetch --browser URL`, or use a script (`passe run -c 'goto URL; extract'`).

Exit codes for both: 0 fine; 1 you got something, but it's thin or `blocked`; 2 it failed. Only `url2md` counts an HTTP error page as 1.

**If the text looks wrong**, try these in order:

1. Read the diagnosis. `thin_read` carries a `possible_cause`: a sign-in in the way (`auth_wall`), nothing there (`empty_page`), JavaScript still filling it in (`js_hydration`), no such page (`not_found`), or `unknown`.
2. Dismiss a cookie banner first if it covers the page: [acting.md](acting.md).
3. Give late content something to wait for: `goto URL; wait .article; extract`.
4. Take everything visible, menus and all: `extract --source innertext`. To try another extractor, use `readability` or `trafilatura`.
5. `code_block_warning` means the page's code samples are empty in the page itself, so no extractor will find them. Look for the source file with `passe capture --bodies URL FILE`: [network.md](network.md).

JSON, XML, CSV and plain text come back as they are.

## Frames

A page that reads as almost nothing may keep its content in a frame.

- **To read it:** `extract` looks inside frames from the same address itself, and names the `frame` it used. If one fills late: `goto URL; wait 4; extract`.
- **To work in it,** or if it's from another address (payment forms, consent banners, embedded reports): `frame part-of-its-address`, then your steps, then `frame top`. Text, clicks and `eval` all happen inside the frame. Screenshots always show the whole page.

## Understanding a page

| Step | Gives you |
|------|-----------|
| `ax-tree --flat-refs` | Buttons, links and fields, one per line, each with a ref for `click`, `type` and `hover` |
| `snapshot` | CSS selectors for the same, and for plain elements that react to clicks |
| `ax-find button`, `ax-find link Settings` | Elements by role, or role and name |
| `ax-tree --compact`, `--depth 3` | The page's structure: headings, regions, names |
| `exists`, `count`, `visible` | One quick answer about a selector |

## Pictures

- `passe look URL` is a quick JPEG of the first screenful. `screenshot` in a script is the whole page as a PNG; `screenshot --fast` is the quick kind.
- **A screenshot is one moment.** A page that updates in place can show new settings beside old results. Wait for the busy sign to come and go before you trust the picture.
- `--device` takes iPhone 14 Pro, iPhone SE, Pixel 7, iPad Air, iPad Pro 11 or Desktop 1080p. `--dpr 1` keeps the picture small.
- `pdf` saves the page. Add `--no-background` to see what most people's printers will give them.

**While you're building a page:** run `passe run -c 'goto http://localhost:3000; watch --fast FILE.jpg'` in the background, with your own server's address, and it takes a new picture on every change.

## Pages that need to be looked at

A script's tab sits in the background. passe keeps it drawing, but the page can tell nobody's watching: endless lists stop, video doesn't load, animations slow down. `passe --awake run …` makes the page think it's in front. (`scroll end` does that for itself.) Leave it off when you're measuring trackers, because it sets some of them off.
