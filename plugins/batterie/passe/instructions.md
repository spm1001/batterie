# passe: web pages and a real browser, from the shell

`url2md URL` prints a web page or PDF as Markdown, so it pipes: `url2md URL | head -50`. Use it for ordinary pages, rather than `curl` and stripping the HTML: you get the page's own text, where a web-fetch tool may return a summary of it or be refused. It starts Chrome by itself for pages built with JavaScript, and `url2md --browser URL` uses Chrome's sign-ins. Check stderr's one line, as a blocked page prints nothing on stdout. `passe fetch URL` does the same as JSON.

For screenshots, clicking, forms, pages that need a sign-in and recording requests, load the `browse` skill first.

There's nothing to start: if no Chrome is running, passe starts a hidden one. If somebody has set one up for it, it may be signed in as them, so don't submit, buy or post anything you weren't asked to.
