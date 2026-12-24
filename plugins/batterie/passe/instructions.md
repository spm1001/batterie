# Passe — Instruction Shard

Auto-loaded via `~/.claude/rules/passe.md`.

## Overrides

| Your Default | What I Need |
|-------------|-------------|
| WebFetch (summaries) | `passe fetch` for web content. Never WebFetch — summaries miss nuance. |
| `open URL` | `browse URL` for quick inspection (opens in the backend Chrome). |

## Which Chrome passe drives

A real, logged-in Chrome over CDP, and which one is host configuration: `passe status` names it
(`cdp_endpoint`, `reachable`); with no `--cdp` or `PASSE_CDP` it uses the machine's own streamed browser when `/etc/atelier/browser-slots` names you (the MIT atelier and machines), else `localhost:9222`. Gated pages need
nothing extra — the backend already holds the logins. A host that runs a backend maps its ports in
its own rules file (on Sameer's estate, `rules/tube.md`, with the checks for a missing endpoint in
the `diagnose` skill). A host with no backend (`reachable=False`) has no
units to hunt for.

- Browser automation: `passe` (CDP CLI). Compound ops in one Bash call.
