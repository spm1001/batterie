# Which Chrome, and signing in

## Which one you're driving

You rarely need to know, but `passe status` says. passe uses the first of these it finds:

1. the address in `--cdp` on the command, such as `--cdp http://localhost:9223`
2. the address in `PASSE_CDP` in the environment
3. Chrome's debugging port on this machine, 9222

If nothing answers at a local address, passe starts a hidden Chrome of its own, signed in to nothing. It closes after the command, or stays if you kept a tab or opened a pop-up. Then `passe tabs close` ends it, or it ends itself after an hour unused.

**To use a browser that stays signed in,** start Chrome with a debugging port and a profile folder of its own. Chrome refuses the port on your everyday profile.

```bash
google-chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.chrome-passe"
```

The program may be called `chromium`; on a Mac it's `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`. The port has no password. Any program on that computer can use the accounts the browser is signed in to, so never open it to a network.

**Two identities** (work and home, say) need two of these, each with its own folder and port. Choose with `--cdp http://localhost:9223`. Profiles inside one Chrome don't work: passe can't choose between them.

## Signing in

```bash
passe login https://app.example.com      # opens a window for the person
passe run --reuse-tab -c 'goto https://app.example.com/reports; extract'
```

**On a server with no screen,** passe can use the Chrome on the person's own computer. They start it as above, sign in, and connect with this, which lasts as long as the connection does:

```bash
ssh -R 9222:localhost:9222 the-server
```

Then carry on as normal: passe on the server finds that Chrome at its usual address. Other people with an account on that server could reach it too, so only do this on one you trust, and disconnect when you've finished.

Once Chrome is signed in, `eval` with `fetch()` can call the site's own API with that sign-in: [network.md](network.md).

## Chrome's own pop-ups

"Use a saved passkey?", "Allow notifications?" and print windows belong to Chrome, not the page. passe can't see them, so ask the person to answer. (If Chrome runs in a container that streams its screen, `passe window --help` may be able to.)

## Keeping a tab

| Flag, after `run` | What it does |
|------|----------|
| none | Closes the tab. If a step failed it stays, so you can look, unless the Chrome was passe's own |
| `--keep-tab` | Leaves it open, replacing the one passe left at that site last time |
| `--reuse-tab` | Carries on in the tab passe kept. If it can't tell which, it lists them and stops |
| `--tab part-of-url` | Carries on in the tab you name |
| `--foreground` | Opens it in front, for a person to see |
| `--fresh` | A brand-new visitor: no cookies or sign-ins, and all forgotten afterwards |

`passe tabs close` closes the tabs you had passe keep, pop-ups included, and leaves everyone else's alone. `passe tab URL` opens a page for a person and leaves it there.

## When it won't connect or load

- **`reachable=on-demand`** is fine: no Chrome is running, and passe will start one.
- **`reachable=False`:** passe can't get to a Chrome or start one. If `PASSE_CDP` or `--cdp` is set, is it right, and is that Chrome running?
- **No Chrome at all:** install Google Chrome or Chromium. `passe fetch` still reads many pages without one.
- **"Chrome's safety sandbox can't start"**, on some Ubuntu machines and in containers: Google's own Chrome package usually fixes it. In a throwaway container, `PASSE_CHROME_ARGS=--no-sandbox` does, but it removes Chrome's protection against harmful pages, so ask first anywhere else.
- **`passe: command not found`:** passe comes with its plugin and installs itself when a session starts, if [uv](https://docs.astral.sh/uv/) is there. It runs on macOS and Linux, and in WSL on Windows.
- **A site refuses hidden Chrome** but loads for people: `passe --user-agent desktop run …`. If it still refuses, ask the person instead of trying to get round it.
