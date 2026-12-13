# Jeton

Google OAuth for Python projects. Two functions, three auth modes, auto-refresh.

**Why this exists:** `google-auth-oauthlib` provides `InstalledAppFlow.run_local_server()` for browser-based OAuth, but has no support for SSH/remote sessions or non-interactive scripting. Jeton adds manual mode (paste the redirect URL) and code mode (pass the auth code directly) — the two flows you need when Claude Code, CI, or an SSH session is doing the authenticating.

## Install

jeton lives in the [mise-en-space](https://github.com/spm1001/mise-en-space) repo as its own package, in `jeton/` (it had its own repo until 13 Dec 2026).

```toml
# pyproject.toml
[project]
dependencies = ["jeton>=1.6"]

[tool.uv.sources]
jeton = { git = "https://github.com/spm1001/mise-en-space.git", subdirectory = "jeton" }
```

> **⚠️ The source pin is mandatory, not stylistic.** The `jeton` name on PyPI
> belongs to someone else's empty placeholder (0.1.0, Nov 2025, unrelated).
> A bare `pip install jeton`, `uv add jeton`, or `uvx --from jeton` resolves
> to that package and fails later with `cannot import name 'authenticate'`.
> Always name the source:
> `uvx --from 'jeton @ git+https://github.com/spm1001/mise-en-space.git#subdirectory=jeton' …`

## Usage

```python
from jeton import authenticate, load_credentials

# Load existing token (auto-refreshes if expired)
creds = load_credentials("./token.json")

# If no token exists, run the OAuth flow
if creds is None:
    creds = authenticate(
        credentials_path="./credentials.json",
        token_path="./token.json",
        scopes=["https://www.googleapis.com/auth/drive"],
    )

# Use with Google API client
from googleapiclient.discovery import build
service = build("drive", "v3", credentials=creds)
```

## Auth Modes

| Mode | When | How |
|------|------|-----|
| **Auto** (default) | Local machine with browser | Opens the browser, a localhost server catches the callback |
| **Headless** | SSH, remote, no display | Auto mode raises `HeadlessError`; its `.url` is the link to open elsewhere |
| **Code exchange** | Claude Code, CI, scripting | Pass `code=` (the code or the whole redirect URL) |
| **Listen for a minted URL** | One process hands out the link, another waits for it | `get_auth_url()` mints; `authenticate(auth_url=...)` listens and exchanges |

```python
# Auto: opens the browser
authenticate(creds_path, token_path, scopes)

# Headless: show the URL, then finish with the redirect URL the browser lands on
try:
    authenticate(creds_path, token_path, scopes)
except HeadlessError as e:
    print(e.url)
authenticate(creds_path, token_path, scopes, code="http://localhost:3000/oauth/callback?code=...")

# Listen for a URL minted elsewhere, without minting a second one
url = get_auth_url(creds_path, token_path, scopes)
authenticate(creds_path, token_path, scopes, auth_url=url, open_browser=False)
```

The listener binds its port before opening any browser, so a taken port fails
before a consent click is spent. With `auth_url=` it listens even with no
display, because an `ssh -L 3000:localhost:3000` tunnel can deliver the callback.

`load_credentials()` returns `None` when re-authenticating is the fix (no token,
no refresh token, or a grant Google refuses). If the refresh can't reach Google
it raises `google.auth.exceptions.TransportError` instead.

## Post-Auth Screen

For flows that need a follow-up action (e.g., copy a project number), pass `post_auth`:

```python
authenticate(
    creds_path, token_path, scopes,
    post_auth={
        "copy_value": "123456789",
        "copy_label": "GCP Project Number",
        "message": "Paste this in Apps Script settings",
        "button_url": "https://script.google.com/...",
        "button_label": "Open Settings",
    },
)
```

In auto mode, this renders on the callback page. In manual mode, it prints to the terminal.

## About the Name

In a professional kitchen, a *jeton* is a token exchanged between front-of-house and kitchen to track orders. Part of [Batterie de Savoir](https://github.com/spm1001/batterie-de-savoir).

## License

[MIT](LICENSE)
