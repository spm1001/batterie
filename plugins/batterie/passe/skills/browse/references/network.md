# What a page sends

## Find a site's API

Before you automate a lot of clicking, look at the requests behind it. One call to the site's own API often replaces the whole flow.

```bash
passe run - <<'EOF'
capture --bodies requests.jsonl
goto https://app.example.com
type "#query" "annual report"
press Enter
wait
EOF
passe log list --file requests.jsonl --method POST
passe log show ID --file requests.jsonl --headers --body
```

Then call it from the page, which already has the sign-in:

```bash
passe run -c 'goto https://app.example.com; eval fetch("/api/search?q=report").then(r => r.text())'
```

- `capture` has to be the first step. The summary counts requests by type and lists `domains` and errors. `passe capture --filter URL FILE` leaves out common analytics.
- In the file, a request that never finished has `failed` and `error`; each redirect is a record of its own.
- Requests made inside another site's frame are recorded too, each tagged with `frame`. If a frame or body couldn't be recorded, the summary lists it under `warnings`.

Sign-in headers (cookies, authorization, API keys) and password, token and secret fields in form and JSON bodies are replaced with short codes by default. Pass `--keep-credentials` if you need them verbatim (for token replay). Still don't commit captures or leave them around — other personal data can be in there.

## Trackers and consent

`--fresh` makes you a new visitor, so nothing in the browser has already answered the banner.

```bash
# What happens before any choice
passe run --fresh -c 'capture before.jsonl; goto https://shop.example; wait 8; cookies'
# After refusing
passe run --fresh -c 'capture after.jsonl; goto https://shop.example; wait 5; click --trusted "Reject all"; wait 5; cookies'
```

- `cookies` lists every cookie the visit set, other sites' and hidden ones included, with values turned into short codes.
- Compare both lists: refusing can delete a cookie whose request has already gone.
- Many tags only fire on the next page, so add `reload` after a choice.
- Leave `--awake` off here. It sets some tags off.

## Record everything

`passe log start` records every tab in the background until `passe log stop`. Use it while a person, or another tool, does the clicking.

```bash
passe log tail                                        # the latest requests
passe log list --filter api.example.com --status 4xx
passe log show ID --headers --body
passe log clear
```

Cookies, sign-in headers, and password, token and secret fields in form and JSON bodies are replaced with short codes, unless you start it with `--keep-credentials`.
