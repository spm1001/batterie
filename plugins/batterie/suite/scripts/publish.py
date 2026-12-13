#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""publish.py — one-command shard release for the Batterie de Savoir suite.

The publish dance, as it actually is in mid-2026, has three layers — and two
of the three are already automated:

  - ASSEMBLE (vendor every repo into the batterie marketplace repo, which
    triggers the Desktop/org re-sync) is owned by assemble.yml CI: daily at
    07:00 UTC + workflow_dispatch, hardened with the version-ratchet quarantine.
  - PULL (bring THIS machine current) is owned by the /batterie:update skill.
  - PUSH (bump the SUITE version, commit, push the source repo + the suite
    bump, trigger assemble, confirm it went green) was owned by nobody. That
    manual gap is this script.

So publish.py is the PUSH engine, with the targeted single-plugin PULL bolted
on the end (so one command takes an edit all the way to live-on-this-machine).
It operates on the source repo via the cwd, and on the marketplace via `gh`
against the spm1001/batterie remote — no local batterie checkout needed.

Single-version cutover (bds-suwoho): every published plugin carries ONE suite
version, stamped by the assembler. So the bump target is ALWAYS the suite
version (batterie-de-savoir's plugin.json) — never the cwd repo's. Publishing
a non-batterie repo is a 2-repo push: the content change in cwd, then the
suite bump in batterie-de-savoir. Publishing batterie-de-savoir itself is one
commit (the suite bump IS its content change).

  uv run --script publish.py [--patch|--minor|--major] [-m MSG]
                             [--no-wait] [--no-pull] [--dry-run] [--repo DIR]

Defaults: --patch, watch-to-green, then pull. Escape hatches let you opt out
of either half per-invocation.

Exit codes:
    0 — published (and, unless --no-wait, the CI run went green)
    1 — a precondition failed, or the CI run went red (e.g. a version-ratchet
        quarantine — bump was forgotten elsewhere, or content drifted)
"""

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

BATTERIE_REMOTE = "spm1001/batterie"
WORKFLOW = "assemble.yml"
# The suite version lives in batterie-de-savoir's plugin.json — and this
# script ships in that repo (scripts/publish.py), so its own location finds
# the suite repo without a hardcoded path. Overridable via --suite-repo for tests.
SUITE_REPO_DEFAULT = Path(__file__).resolve().parent.parent

# Plugins that ship a uv-installed CLI. repo dir -> (cli binary, extras).
# Mirrors the table in skills/update/SKILL.md — the canonical "all plugins"
# version of the pull. Keep them in sync.
CLI_REPOS = {
    "bon": ("bon", ""),  # [dolt] dropped: Dolt retired 2026-10-24 (bon-comowa)
    "passe": ("passe", ""),
    "accomplis": ("accomplis", ""),
    "sonner": ("sonner", ""),
}

# CLIs that ride in another component's wheels/ (batterie-de-savoir-wahuse).
# They converge only where already installed, matching the update skill's
# "never install it unasked", and have no git+https fallback: their source is
# a subfolder of the repo, not a repo of their own. deglacer moved from trousse
# to bon on 2026-12-13 (estate-mojiti) and ships as bon/wheels/deglacer-*.whl.
RIDER_CLIS = {
    "bon": (("deglacer", ""),),
}

# The kit (bds-jakemi, 2026-09-27): every source repo ships as a COMPONENT of
# one plugin, batterie@batterie, vendored into plugins/batterie/<component>/.
# So the pull always updates the kit, and a CLI's wheel sits under its
# component's subtree. A source repo's plugin.json name is its component name,
# except batterie-de-savoir's, whose name is the kit's own and whose component
# is "suite" (assemble.sh's COMPONENTS map is the authority).
KIT = "batterie"
COMPONENT_OF_NAME = {"batterie": "suite"}

# Flavour siblings: one source repo, several published plugins. The assemble
# run ships them ALL, but the pull below covers only the plugin being
# published — so a sibling's local install goes silently stale on every
# publish (mise-home sat five releases behind mise before anyone noticed,
# 2026-08-24). published plugin name -> [(sibling plugin, its marketplace)].
FLAVOUR_SIBLINGS = {
    "mise": [("family", "family")],  # was mise-home@batterie-home until the 27 Sep rename (bds-cofico)
}

# Session residue a publish never deletes (bds-malaju). Handoffs and the bon
# board are written by concurrent sessions in the same tree; a deletion there
# is either another session's half-finished work or a stale tree missing what
# a sibling just pushed — never part of a release. 2026-11-15 (d2fc346): a
# publish shipped the deletion of a handoff an hour old.
PROTECTED_PREFIXES = ("handoffs/", ".bon/")


def registry_path(config_dir: str | None) -> Path:
    base = Path(config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return base / "plugins" / "installed_plugins.json"


def registry_installs(key: str, config_dir: str | None) -> list[dict]:
    """Every install entry for `name@marketplace` — one per scope (and per
    projectPath). Raises on an unreadable registry: a failed read must never
    look like "nothing installed"."""
    return json.loads(registry_path(config_dir).read_text()).get("plugins", {}).get(key, [])


def shipped_wheel(component: str, package: str, config_dir: str | None) -> tuple[Path | None, str]:
    """The CLI wheel the assembler shipped inside the kit's user-scope install.

    Since bds-timule (2026-09-23) the assembler builds each CLI into a wheel so
    installs never need the (private) source repo; since the kit fold
    (bds-jakemi) it sits at plugins/batterie/<component>/wheels/.
    Returns (wheel, "") or (None, reason) — the reason is printed when the pull
    falls back to git, so a missing wheel is never a silent downgrade.
    """
    registry = registry_path(config_dir)
    try:
        installs = registry_installs(f"{KIT}@batterie", config_dir)
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"cannot read {registry}: {exc}"
    user = [i for i in installs if i.get("scope") == "user"]
    if not user:
        return None, f"no user-scope {KIT}@batterie install in {registry}"
    wheels = sorted(Path(user[0]["installPath"]).glob(f"{component}/wheels/{package}-*.whl"))
    if len(wheels) != 1:
        return None, f"{len(wheels)} {package} wheels under {user[0]['installPath']}/{component}/wheels (expected 1)"
    return wheels[0], ""


def rider_spec(binary: str, extras: str, on_path: bool,
               wheel: Path | None, why: str) -> tuple[str | None, str]:
    """(install spec, "") for a rider CLI to reinstall, or (None, reason) to
    skip it. A rider never installs where it is absent, and a missing wheel
    leaves the installed copy alone rather than falling back to git."""
    if not on_path:
        return None, f"{binary} is not installed here, so it is left alone (never installed unasked)"
    if wheel is None:
        return None, f"no shipped {binary} wheel ({why}), so the installed {binary} is left as it is"
    return f"{wheel}{extras}", ""


def die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


# ---- pure logic (unit-tested) ------------------------------------------------

def plugin_update_disposition(returncode: int, output: str) -> str:
    """Classify the pull-phase `claude plugin update` result: 'ok' | 'skip' | 'fail'.

    A publishing host needn't have the published plugin installed (tube
    publishing passe, 2026-07-22: CLI present, plugin never installed), so
    "not found" is a skip — the CLI reinstall must still run and the release
    still ends green (bds-dicalu). Any other non-zero stays fatal.
    """
    if returncode == 0:
        return "ok"
    return "skip" if "not found" in output.lower() else "fail"


def owning_config_dir(output: str) -> str | None:
    """From CC's 'corrupted installLocation' refusal, the config dir that owns
    the marketplace clone — the error echoes the recorded path back, and what
    sits above its /plugins/marketplaces/ IS the owner (bds-nawidu).

    CC ≥2.1.226 string-compares the registry's installLocation against the
    ACTIVE config dir, so a secondary config dir sharing the primary's plugins
    tree (tube: ~/.claude-commis/plugins is a symlink into ~/.claude) reads a
    correct shared registry as corrupt. One registry, two prefixes — no string
    can satisfy both dirs, so the cure is rerunning the op under the owner."""
    m = re.search(r"corrupted installLocation \((.+?)/plugins/marketplaces/", output)
    if not m:
        return None
    return m.group(1) or None


def project_scope_paths(installs: list[dict]) -> list[str]:
    """projectPaths of every project-scope entry. A bare `claude plugin update`
    touches only the user scope, so these are what the pull must visit
    separately (bds-wesumo, bds-getaka)."""
    return [i["projectPath"] for i in installs
            if i.get("scope") == "project" and i.get("projectPath")]


def scope_disagreement(installs: list[dict]) -> str | None:
    """None when every install entry carries one version; otherwise a line
    naming each scope's version — the pull's value check, so a green publish
    can't leave an older copy loadable on the machine that shipped it."""
    if len({i.get("version") for i in installs}) <= 1:
        return None
    return ", ".join(f"{i.get('scope')}{' ' + i['projectPath'] if i.get('projectPath') else ''}"
                     f"={i.get('version')}" for i in installs)


def entries_behind(installs: list[dict], expected: str) -> str | None:
    """None when every install entry is at `expected` or newer; otherwise a
    line naming the laggards. The value check scope_disagreement is not: two
    scopes can agree on the PREVIOUS version, which is how the 1.86.22 publish
    printed "every scope current" with both copies still on 1.86.21
    (2026-09-23, caught by the close's cold read)."""
    want = tuple(int(x) for x in expected.split("."))
    def ver(i):
        try:
            return tuple(int(x) for x in str(i.get("version", "")).split("."))
        except ValueError:
            return ()
    lag = [i for i in installs if ver(i) < want]
    if not lag:
        return None
    return ", ".join(f"{i.get('scope')}{' ' + i['projectPath'] if i.get('projectPath') else ''}"
                     f"={i.get('version')}" for i in lag)


def bump_version(version: str, level: str) -> str:
    """Compute the next semver. Pure — the heart of the testable surface."""
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"not a 3-part numeric semver: {version!r}")
    major, minor, patch = (int(p) for p in parts)
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    if level == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"unknown bump level: {level!r}")


def replace_version(text: str, new: str) -> str:
    """Targeted replace of the plugin.json version string, leaving every other
    byte untouched. NOT json.dumps — that would reformat sibling arrays (bon's
    `keywords`) and bury the bump under hundreds of spurious diff lines."""
    new_text, n = re.subn(
        r'("version"\s*:\s*")[^"]+(")',
        lambda m: m.group(1) + new + m.group(2),
        text,
        count=1,
    )
    if n != 1:
        raise ValueError(f"expected exactly one version field, replaced {n}")
    return new_text


def prepend_changelog(text: str, version: str, date: str, message: str) -> str:
    """Prepend a `## [version] - date` entry above the newest existing entry.

    Single-version (bds-mawitu): one canonical suite CHANGELOG, one entry per
    suite release. The entry goes directly above the first `## ` heading — the
    header blockquote sits above that, so it's preserved. Idempotent guard: if
    the newest entry is already this version, raise (a double-publish of the
    same version would otherwise stack duplicate headings)."""
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if ln.startswith("## "):
            if ln.startswith(f"## [{version}]"):
                raise ValueError(
                    f"CHANGELOG already has a [{version}] entry — refusing to "
                    "stack a duplicate (was this version already published?)")
            entry = f"## [{version}] - {date}\n\n{message.rstrip()}\n\n"
            return "".join(lines[:i]) + entry + "".join(lines[i:])
    # No existing `## ` heading (empty/degenerate changelog): append the entry.
    return text.rstrip() + f"\n\n## [{version}] - {date}\n\n{message.rstrip()}\n"


# ---- side effects ------------------------------------------------------------

def run(cmd: list[str], *, cwd: Path | None = None, dry: bool = False,
        capture: bool = False, env: dict | None = None) -> subprocess.CompletedProcess | None:
    """Echo then run. In dry mode, echo with a DRY marker and don't execute."""
    shown = " ".join(shlex.quote(c) for c in cmd)
    if dry:
        print(f"  DRY  {shown}")
        return None
    print(f"  $    {shown}")
    return subprocess.run(
        cmd, cwd=cwd, text=True,
        capture_output=capture, check=False, env=env,
    )


def checked(cp: subprocess.CompletedProcess | None, what: str) -> subprocess.CompletedProcess:
    """Fail loudly on a non-zero subprocess, surfacing captured stderr."""
    if cp is None:  # dry run
        return cp  # type: ignore[return-value]
    if cp.returncode != 0:
        if cp.stderr:
            print(cp.stderr, file=sys.stderr, end="")
        die(f"{what} failed (exit {cp.returncode})")
    return cp


def git_lines(repo: Path, *args: str) -> list[str]:
    """NUL-separated git path output as a list; dies loud if git fails."""
    cp = subprocess.run(["git", "-C", str(repo), *args, "-z"], text=True,
                        capture_output=True, check=False)
    checked(cp, "git " + " ".join(args))
    return [p for p in cp.stdout.split("\0") if p]


def protected(path: str) -> bool:
    return path.startswith(PROTECTED_PREFIXES)


def pending_protected_deletions(repo: Path) -> list[str]:
    """Protected paths a `git add -u` would stage as deleted: missing from the
    worktree, or already staged as deleted against HEAD."""
    gone = set(git_lines(repo, "ls-files", "--deleted"))
    gone |= set(git_lines(repo, "diff", "--cached", "--name-only", "--diff-filter=D"))
    return sorted(p for p in gone if protected(p))


def unstage_protected_deletions(repo: Path, *, dry: bool) -> list[str]:
    """Run right after the publish's `git add`: put any staged deletion under
    PROTECTED_PREFIXES back to HEAD in the index (the worktree is untouched,
    so the file stays missing and the loss stays visible in `git status`),
    and say so loudly. Returns the paths kept out."""
    if dry:
        paths = pending_protected_deletions(repo)
    else:
        paths = [p for p in git_lines(repo, "diff", "--cached", "--name-only",
                                      "--diff-filter=D") if protected(p)]
        if paths:
            checked(run(["git", "-C", str(repo), "reset", "-q", "--", *paths],
                        capture=True), "git reset (keep protected deletions out)")
    if paths:
        listing = "\n".join(f"    {p}" for p in paths)
        print(f"  WARNING: {len(paths)} deletion(s) under {'/'.join(PROTECTED_PREFIXES)} "
              f"kept out of this publish (bds-malaju) — still missing from {repo.name}'s "
              f"worktree, left unstaged for whoever owns them:\n{listing}",
              file=sys.stderr)
    return paths


def recover_from_race(repo: Path, pj_rel: str, cl_rel: str) -> None:
    """Undo our unpushed publish commit and move onto the twin's upstream
    without losing either side's work (bds-zofino, rebuilt for bds-malaju).

    The old recovery, `reset --soft @{u}`, kept the INDEX of the commit we had
    built on our stale base, so the retry commit reverted every file the twin
    had touched beyond the two suite files (d2fc346, 2026-11-15: a fresh
    handoff and its LEDGER line vanished), and in the 2-repo case it left
    that stale index staged in the suite clone for the next plain commit.

    Now: soft-reset to our commit's parent (our content stays as local
    changes), put the two suite files back to that parent (the bump is
    recomputed on the next attempt), then `reset --keep @{u}`, which moves
    onto the twin's commit, updates every file it changed and keeps our local
    changes — or refuses when both sides changed one file, which dies here
    naming git's complaint rather than guessing a merge. Local changes come
    back unstaged; the retry's `git add` (one repo) or pathspec commit (two
    repos) takes it from there."""
    ahead = subprocess.run(["git", "-C", str(repo), "rev-list", "--count", "@{u}..HEAD"],
                           text=True, capture_output=True, check=False)
    if ahead.returncode != 0 or ahead.stdout.strip() != "1":
        die(f"{repo.name}: push raced a twin publish, but {ahead.stdout.strip() or '?'} "
            "local commits are unpushed (expected only the publish commit) — "
            "recovery would drop them. `git pull --rebase`, then publish again.")
    checked(run(["git", "-C", str(repo), "reset", "--soft", "HEAD~1"], capture=True),
            "race recovery (undo publish commit)")
    checked(run(["git", "-C", str(repo), "checkout", "HEAD", "--", pj_rel, cl_rel],
                capture=True), "race recovery (drop our bump)")
    kept = run(["git", "-C", str(repo), "reset", "--keep", "@{u}"], capture=True)
    if kept is not None and kept.returncode != 0:
        print(kept.stderr, file=sys.stderr, end="")
        die(f"{repo.name}: the twin publish changed a file this publish also changed — "
            "nothing was lost (your edits are uncommitted in the tree, the bump undone). "
            "Pull, resolve, and publish again.")


def converge_project_scopes(key: str, *, env: dict | None, dry: bool,
                            expected: str | None = None) -> None:
    """Bring every project-scope copy of `key` level with the user scope just
    pulled, then assert the scopes agree (bds-wesumo, bds-getaka).

    Run after the user-scope update. The command resolves the project from
    cwd, so each entry is updated from its own projectPath. A `$HOME` project's
    config dir IS the user config dir, so a scope-targeted command there can
    rewrite user settings.json (an uninstall once deleted enabledPlugins,
    2026-08-17) — snapshot it and put it back if it moved."""
    if dry:
        print(f"  DRY  (then: update each project-scope copy of {key} from its projectPath)")
        return
    config_dir = (env or {}).get("CLAUDE_CONFIG_DIR")
    try:
        installs = registry_installs(key, config_dir)
    except (OSError, json.JSONDecodeError) as exc:
        die(f"cannot read {registry_path(config_dir)} to check {key}'s scopes: {exc}")
    for path in project_scope_paths(installs):
        if not Path(path).is_dir():
            print(f"  note: project scope {path} no longer exists — skipped")
            continue
        settings = registry_path(config_dir).parent.parent / "settings.json"
        guard = Path(path).resolve() == Path.home().resolve() and settings.is_file()
        before = settings.read_bytes() if guard else None
        checked(run(["claude", "plugin", "update", key, "--scope", "project"],
                    cwd=Path(path), capture=True, env=env),
                f"plugin update {key} (project scope {path})")
        if guard and settings.read_bytes() != before:
            settings.write_bytes(before)
            print(f"  WARNING: the project-scope update at {path} rewrote "
                  f"{settings} — restored it")
    installs = registry_installs(key, config_dir)
    if expected and entries_behind(installs, expected):
        # The marketplace clone can lag the assemble push by a few seconds, so
        # `plugin update` reports "already at latest" on the old version.
        # Refresh once and retry every scope before calling it a failure.
        print(f"  note: {key} still behind {expected} "
              f"({entries_behind(installs, expected)}) — refreshing once and retrying")
        time.sleep(15)
        mkt = key.rsplit("@", 1)[1]
        checked(run(["claude", "plugin", "marketplace", "update", mkt],
                    capture=True, env=env), f"marketplace update {mkt}")
        checked(run(["claude", "plugin", "update", key], capture=True, env=env),
                f"plugin update {key}")
        for path in project_scope_paths(installs):
            if Path(path).is_dir():
                checked(run(["claude", "plugin", "update", key, "--scope", "project"],
                            cwd=Path(path), capture=True, env=env),
                        f"plugin update {key} (project scope {path})")
        installs = registry_installs(key, config_dir)
        lag = entries_behind(installs, expected)
        if lag:
            die(f"{key} shipped as {expected}, but this machine still holds {lag} "
                f"after a retry — the release is live; run /batterie:update here")
    bad = scope_disagreement(installs)
    if bad:
        die(f"{key} scopes disagree after the pull ({bad}) — this machine can "
            f"still load an older copy than the one just shipped")
    print(f"  {key}: every scope current")


def list_dispatch_runs() -> list[dict] | None:
    """The newest workflow_dispatch runs for the assemble workflow, straight
    from GitHub's ledger. None on a gh failure (caller decides how loud)."""
    cp = subprocess.run(
        ["gh", "-R", BATTERIE_REMOTE, "run", "list",
         "--workflow", WORKFLOW, "--event", "workflow_dispatch",
         "--limit", "5", "--json", "databaseId,createdAt,status"],
        text=True, capture_output=True, check=False,
    )
    if cp.returncode != 0:
        return None
    return json.loads(cp.stdout or "[]")


def pick_dispatched_run(runs: list[dict], baseline: set[str]) -> str | None:
    """Pick OUR dispatch out of a run listing: the EARLIEST-created run that
    did not exist when the baseline was snapshotted just before dispatching.

    Identity by novelty against GitHub's own ledger, not by timestamp
    (bds-gebaza): the old fence — newest run within a 30s backward grace of a
    local clock — watched a stranger's run created 26s before our dispatch
    and reported its green as ours. A baseline ID set involves no clocks, so
    skew can neither admit a foreign run nor reject our own. Earliest-first
    because a fresh run LATER than ours is someone else's dispatch racing us:
    ours registered first."""
    fresh = [r for r in runs if str(r["databaseId"]) not in baseline]
    if not fresh:
        return None
    # ISO-8601 UTC sorts lexicographically — no strptime, and the old
    # timegm-vs-mktime BST hazard retires along with the parsing.
    return str(min(fresh, key=lambda r: r["createdAt"])["databaseId"])


def find_run_id(baseline: set[str], *, attempts: int = 15, delay: float = 2.0,
                list_runs=list_dispatch_runs) -> str | None:
    """Find the run OUR dispatch created. It takes a few seconds to register,
    so poll — and accept only a run absent from the pre-dispatch baseline.
    A pre-existing run, green or not, can never satisfy the wait."""
    for _ in range(attempts):
        runs = list_runs()
        if runs:
            picked = pick_dispatched_run(runs, baseline)
            if picked:
                return picked
        time.sleep(delay)
    return None


def commit_and_push_suite(*, suite_repo: Path, commit_repo: Path, is_suite: bool,
                          add_flag: str, level: str, name: str,
                          user_message: str | None, changelog_msg: str,
                          dry: bool, attempts: int = 3) -> str:
    """Write the suite bump + changelog entry, commit, push — and when a twin
    publish wins the push race, recompute on the twin's base and go again
    (bds-zofino). Returns the version that actually shipped.

    Two publishes racing used to mint the SAME next-version: the loser's
    ad-hoc rebase then resolved the changelog ours-wins and the winner's
    entry vanished (2026-07-26, both lanes computed 1.22.6). Recompute-on-
    reject makes the collision structurally impossible rather than mergeable
    — two publishes become two sequential versions with two stacked entries,
    and prepend_changelog's duplicate guard backstops. Recovery is
    recover_from_race: undo our commit, move onto the twin's commit keeping
    our edits as local changes, re-bump on top (bds-malaju; the first
    version's reset --soft to upstream reverted the twin's other files).
    Claim-first (bump before content) was rejected: it inverts the
    content-first ordering that makes the safe half-failure (bds-kodoli)."""
    suite_pj = suite_repo / ".claude-plugin" / "plugin.json"
    changelog = suite_repo / "CHANGELOG.md"
    pj_rel = str(suite_pj.relative_to(suite_repo))
    cl_rel = str(changelog.relative_to(suite_repo))
    for attempt in range(attempts):
        suite_text = suite_pj.read_text()
        version = bump_version(json.loads(suite_text)["version"], level)
        message = user_message or f"chore({name}): publish suite {version}"
        bump_msg = (f"chore(batterie): bump suite version to {version}"
                    + ("" if is_suite else f" (carrying {name})"))
        new_changelog = prepend_changelog(
            changelog.read_text(), version,
            datetime.date.today().isoformat(), changelog_msg)
        if attempt:
            print(f"  recomputed: suite -> {version} (twin publish won the race)")
        if dry:
            print(f"  DRY  write suite version {version} into {suite_pj}")
            print(f"  DRY  prepend [{version}] entry to {changelog}")
        else:
            suite_pj.write_text(replace_version(suite_text, version))
            changelog.write_text(new_changelog)
        if is_suite:
            checked(run(["git", "-C", str(commit_repo), "add", add_flag], dry=dry),
                    "git add")
            unstage_protected_deletions(commit_repo, dry=dry)
            checked(run(["git", "-C", str(commit_repo), "commit", "-m", message],
                        dry=dry, capture=True), "git commit")
            pushed = run(["git", "-C", str(commit_repo), "push"], dry=dry, capture=True)
        else:
            checked(run(["git", "-C", str(suite_repo), "commit", "-m", bump_msg,
                         "--", pj_rel, cl_rel], dry=dry, capture=True),
                    "git commit (suite bump)")
            pushed = run(["git", "-C", str(suite_repo), "push"], dry=dry, capture=True)
        if pushed is None or pushed.returncode == 0:  # dry run, or it landed
            return version
        # Push rejected. A twin RACE means upstream moved under us; anything
        # else (auth, network) dies loud with the push's own stderr.
        subprocess.run(["git", "-C", str(suite_repo), "fetch", "-q"],
                       text=True, capture_output=True, check=False)
        behind = subprocess.run(
            ["git", "-C", str(suite_repo), "rev-list", "--count", "HEAD..@{u}"],
            text=True, capture_output=True, check=False)
        if behind.returncode != 0 or (behind.stdout or "0").strip() == "0":
            checked(pushed, "git push (suite)")
        print("  note: suite push raced a twin publish — recovering (bds-zofino)")
        recover_from_race(suite_repo, pj_rel, cl_rel)
    die(f"suite push lost the race {attempts} times running — "
        "check for a publish storm before retrying")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="One-command shard release: bump, push, assemble, pull.")
    lvl = ap.add_mutually_exclusive_group()
    lvl.add_argument("--patch", dest="level", action="store_const", const="patch")
    lvl.add_argument("--minor", dest="level", action="store_const", const="minor")
    lvl.add_argument("--major", dest="level", action="store_const", const="major")
    # Line-buffer our own progress so it interleaves correctly with the
    # gh/git subprocesses' real-time output when stdout is a pipe (the skill
    # runs us piped). In a TTY Python line-buffers already; this fixes the pipe.
    sys.stdout.reconfigure(line_buffering=True)

    ap.set_defaults(level="patch")
    ap.add_argument("-m", "--message", help="commit message (default: chore(<plugin>): publish <version>)")
    ap.add_argument("--changelog", help="one-line human narrative for the suite "
                    "CHANGELOG entry (default: the commit message). An entry is "
                    "ALWAYS written — skipping is what let changelogs drift.")
    ap.add_argument("--repo", type=Path, default=Path.cwd(),
                    help="source repo to publish (default: cwd)")
    ap.add_argument("--suite-repo", type=Path, default=SUITE_REPO_DEFAULT,
                    help="repo holding the suite version, the bump target "
                         "(default: this script's own repo; override for tests)")
    ap.add_argument("--no-wait", action="store_true",
                    help="trigger assemble but don't watch the run to green "
                         "(also skips the pull — an unwatched publish can't "
                         "confirm what shipped; bds-gebaza)")
    ap.add_argument("--no-pull", action="store_true",
                    help="push only; don't bring this machine current")
    ap.add_argument("--all", action="store_true",
                    help="sweep ALL content-repo changes incl. untracked files "
                         "(git add -A). Default stages tracked modifications only "
                         "(git add -u) and refuses on untracked files (bds-fifuko).")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan; touch nothing")
    args = ap.parse_args()
    dry = args.dry_run

    repo = args.repo.resolve()
    suite_repo = args.suite_repo.resolve()
    pj_path = repo / ".claude-plugin" / "plugin.json"
    if not pj_path.exists():
        die(f"no .claude-plugin/plugin.json under {repo} — not a plugin source repo")
    name = json.loads(pj_path.read_text())["name"]
    cli = CLI_REPOS.get(repo.name)

    # Single-version cutover (bds-suwoho): the bump target is ALWAYS the suite
    # version, which lives in batterie-de-savoir's plugin.json — never the cwd
    # repo's. The assembler stamps every vendored plugin to this one number, so
    # source repos' own plugin.json versions are local-dev-only: publishing bon
    # bumps the SUITE, not bon.
    suite_pj_path = suite_repo / ".claude-plugin" / "plugin.json"
    if not suite_pj_path.exists():
        die(f"no .claude-plugin/plugin.json under suite repo {suite_repo}")
    suite_text = suite_pj_path.read_text()
    suite_current = json.loads(suite_text)["version"]
    suite_new = bump_version(suite_current, args.level)
    is_suite = (repo == suite_repo)

    message = args.message or f"chore({name}): publish suite {suite_new}"

    # Suite CHANGELOG (bds-mawitu): one canonical changelog in the suite repo,
    # maintained here at publish time so a shipped plugin's changelog can never
    # predate its release. The narrative line defaults to the commit message; an
    # entry is ALWAYS written (skipping is what let changelogs drift). Resolved
    # and validated NOW — before any push — so a missing changelog fails loud and
    # early, not half-way through a 2-repo push.
    changelog_path = suite_repo / "CHANGELOG.md"
    if not changelog_path.exists():
        die(f"no CHANGELOG.md in suite repo {suite_repo} — the suite changelog "
            "is maintained at publish time; seed it before publishing")
    changelog_msg = args.changelog or message
    changelog_date = datetime.date.today().isoformat()
    # Fail early on a same-version double-publish rather than after the push.
    # Validation only — commit_and_push_suite re-derives at push time, so a
    # race recompute always prepends against the changelog as it then stands.
    prepend_changelog(
        changelog_path.read_text(), suite_new, changelog_date, changelog_msg)

    print(f"Publish {name}: suite {suite_current} -> {suite_new}  ({args.level})")
    if is_suite:
        print(f"  repo:    {repo}  (== suite repo: one commit carries content + bump)")
    else:
        print(f"  content: {repo}")
        print(f"  suite:   {suite_repo}  (2-repo push: content first, then suite bump)")
    print(f"  commit:  {message!r}")
    print(f"  changelog: [{suite_new}] {changelog_msg!r}  → {changelog_path}")
    print(f"  wait:    {'no' if args.no_wait else 'watch to green'}")
    if args.no_pull:
        pull_desc = "no"
    elif args.no_wait:
        pull_desc = "no (--no-wait can't confirm green; /batterie:update after)"
    else:
        riders = [b for b, _ in RIDER_CLIS.get(repo.name, ())]
        pull_desc = ("this machine" + (f" + reinstall {cli[0]}" if cli else "")
                     + "".join(f" + {b} if installed" for b in riders))
    print(f"  pull:    {pull_desc}")

    # What would be committed in the CONTENT repo. bds-fifuko: default stages
    # tracked modifications only (git add -u), so an untracked scratch/WIP file
    # lying around can't be silently swept into a pushed, marketplace-triggering
    # release commit — the classic foot-gun. Untracked files present WITHOUT
    # --all is a HARD STOP (loud, not silent). --all restores git add -A
    # (include untracked); the skill's human-reviewed path passes it after
    # showing this dry-run. This guard sits BEFORE the assemble trigger, so a
    # dry-run exercises it without firing CI. (The case-B suite bump is a
    # TARGETED plugin.json+CHANGELOG commit — never -A — so it can never sweep
    # the suite repo's own WIP; only the content repo is staged here.)
    add_flag = "-A" if args.all else "-u"
    status = subprocess.run(["git", "-C", str(repo), "status", "--short"],
                            text=True, capture_output=True, check=False)
    pending = status.stdout.rstrip()
    untracked = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard"],
        text=True, capture_output=True, check=False).stdout.split()
    if untracked and not args.all:
        listing = "\n".join(f"    {f}" for f in untracked)
        die(f"{repo.name}: {len(untracked)} untracked file(s) present — refusing to "
            f"sweep them into a release commit (bds-fifuko):\n{listing}\n"
            "  Stage or remove them, or pass --all to include them deliberately.")
    # Lint the plugin being published BEFORE anything is pushed (bds-lewabi):
    # batterie-lint otherwise runs only in the assemble workflow, after the
    # push, so a fault it catches costs a red run and a second suite version
    # (1.86.6, 2026-09-23: a backtick inside the update skill's snapshot block).
    # It needs the marketplace checkout beside this repo; without one, say so.
    # Lint the KIT, not the component: since the fold every source repo ships
    # inside batterie@batterie, and batterie-lint only knows marketplace plugin
    # names, so `batterie-lint mise` failed "no matching plugins" and blocked
    # every publish from a component repo (found publishing mise, 28 Sep).
    lint = suite_repo / "scripts" / "batterie-lint.py"
    if not (suite_repo.parent / "batterie" / ".claude-plugin" / "marketplace.json").is_file():
        print("  lint: skipped — no spm1001/batterie checkout beside the suite repo "
              "(the assemble workflow still lints after the push)")
    elif lint.is_file():  # read-only, so it runs under --dry-run too
        cp = subprocess.run(["uv", "run", "--script", str(lint), KIT],
                            text=True, capture_output=True, check=False)
        if cp.returncode != 0:
            print(cp.stdout, end="")
            die(f"batterie-lint fails on {KIT} (publishing {name}) — fix it before publishing "
                f"(the assemble run would go red on the same check)")
        print(f"  lint: batterie-lint passes on {KIT}")
    print(f"  staging (git add {add_flag} in content repo) — these files plus the suite bump:")
    print("\n".join(f"    {ln}" for ln in pending.splitlines()) or "    (only the version bump)")

    # --- PUSH ---
    print("\n[push]")
    if is_suite:
        # One repo: the suite bump IS this repo's plugin.json; the helper stages
        # content + bump in a single commit (bds-fifuko: -u by default so
        # untracked WIP is excluded; -A under --all) and recovers from a
        # twin-publish push race by recomputing on the twin's base (bds-zofino).
        shipped = commit_and_push_suite(
            suite_repo=suite_repo, commit_repo=repo, is_suite=True,
            add_flag=add_flag, level=args.level, name=name,
            user_message=args.message, changelog_msg=changelog_msg, dry=dry)
    else:
        # Two repos, content FIRST (bds-kodoli): if the suite bump (b) then
        # fails, the assembler quarantines the drifted content — a loud, caught
        # half-fail. The reverse (suite bumped, content unpushed) only re-ships
        # byte-identical content — harmless. So ordering makes the safe failure.
        # (a0) Lazy version convergence (bds-jomiwa): stamp the published
        # repo's own plugin.json to the suite version being minted, so its
        # CLI --version reads "the suite release that last changed this
        # repo". Only the repo BEING PUBLISHED is stamped — never siblings
        # (that would be the every-release multi-repo dance the japoca
        # decision rejected). The assembler stamps the VENDORED copy anyway;
        # this reaches the SOURCE copy that hatchling reads for the CLI.
        stamped = False
        content_pj = repo / ".claude-plugin" / "plugin.json"
        if content_pj.exists():
            pj_text = content_pj.read_text()
            if json.loads(pj_text).get("version") != suite_new:
                if dry:
                    print(f"  DRY  stamp suite version {suite_new} into {content_pj}")
                else:
                    content_pj.write_text(replace_version(pj_text, suite_new))
                stamped = True
        # (a) content repo — stage the edit being shipped (add_flag: -u default,
        # -A with --all — bds-fifuko).
        if pending:
            checked(run(["git", "-C", str(repo), "add", add_flag], dry=dry), "git add (content)")
            unstage_protected_deletions(repo, dry=dry)
            nothing = (not dry and subprocess.run(
                ["git", "-C", str(repo), "diff", "--cached", "--quiet"],
                check=False).returncode == 0)
            if nothing:  # the only pending change was a protected deletion
                print(f"  (nothing left to commit in {repo.name} after the guard)")
            else:
                checked(run(["git", "-C", str(repo), "commit", "-m", message], dry=dry,
                            capture=True), "git commit (content)")
            checked(run(["git", "-C", str(repo), "push"], dry=dry, capture=True), "git push (content)")
        elif stamped:
            # Tree was clean apart from the stamp we just wrote: commit it
            # TARGETED (never -A on a tree the caller left clean — bds-fifuko).
            # The push also carries any pre-committed unpushed content.
            checked(run(["git", "-C", str(repo), "commit", "-m", message,
                         "--", str(content_pj.relative_to(repo))], dry=dry,
                        capture=True), "git commit (version stamp)")
            checked(run(["git", "-C", str(repo), "push"], dry=dry, capture=True), "git push (content)")
        else:
            # No worktree changes — but a careful caller may have COMMITTED the
            # content by hand already. Skipping the push then ships a suite bump
            # while origin still holds the OLD content, and the eventual content
            # push drifts under an unbumped suite → ratchet quarantine at the
            # next assemble (seen live 2026-07-06: mise wheel fix vs 1.2.3).
            # Push anything already committed but unpushed.
            probe = subprocess.run(
                ["git", "-C", str(repo), "rev-list", "@{u}..HEAD", "--count"],
                text=True, capture_output=True, check=False,
            )
            ahead = (probe.stdout or "0").strip() if probe.returncode == 0 else "0"
            if ahead != "0":
                print(f"  ({repo.name}: {ahead} pre-committed unpushed commit(s) — pushing)")
                checked(run(["git", "-C", str(repo), "push"], dry=dry, capture=True), "git push (content)")
            else:
                print(f"  (no pending content in {repo.name} — suite bump only)")
        # (b) suite repo — TARGETED plugin.json+CHANGELOG commit via the helper
        # (git commit -- PATH commits those paths' worktree state, ignoring any
        # other staged/dirty files; never -A here — bds-fifuko), with
        # twin-publish race recovery (bds-zofino).
        shipped = commit_and_push_suite(
            suite_repo=suite_repo, commit_repo=suite_repo, is_suite=False,
            add_flag=add_flag, level=args.level, name=name,
            user_message=args.message, changelog_msg=changelog_msg, dry=dry)
        # A race recompute leaves the content repo's lazy stamp (a0) one
        # version behind the release that actually carries it. Cosmetic — the
        # assembler stamps the vendored copy regardless — but the CLI
        # --version footnote should stay truthful, so re-stamp and push.
        if not dry and shipped != suite_new and content_pj.exists():
            pj_text = content_pj.read_text()
            if json.loads(pj_text).get("version") != shipped:
                content_pj.write_text(replace_version(pj_text, shipped))
                checked(run(["git", "-C", str(repo), "commit", "-m",
                             f"chore({name}): re-stamp to suite {shipped} (publish race)",
                             "--", str(content_pj.relative_to(repo))], capture=True),
                        "git commit (re-stamp)")
                checked(run(["git", "-C", str(repo), "push"], capture=True),
                        "git push (re-stamp)")

    if shipped != suite_new:
        print(f"  (shipped as suite {shipped} — a twin publish took {suite_new})")

    print("\n[assemble]")
    # Snapshot the runs that already exist BEFORE triggering — the identity
    # fence for the watch (bds-gebaza). Taken only when something will watch;
    # a failure here dies BEFORE the dispatch, while nothing is in flight.
    baseline: set[str] = set()
    if not dry and not args.no_wait:
        baseline_runs = list_dispatch_runs()
        if baseline_runs is None:
            die("couldn't list existing assemble runs to fence the dispatch — "
                "fix gh/network and retry (nothing was dispatched)")
        baseline = {str(r["databaseId"]) for r in baseline_runs}
    checked(run(["gh", "-R", BATTERIE_REMOTE, "workflow", "run", WORKFLOW],
                dry=dry, capture=True), "workflow dispatch")

    if args.no_wait:
        print("  --no-wait: not watching. Check: "
              f"gh -R {BATTERIE_REMOTE} run watch <id> --exit-status")
    elif dry:
        print("  DRY  poll for the dispatched run, then: gh run watch <id> --exit-status")
    else:
        print("  waiting for the run to register...")
        run_id = find_run_id(baseline)
        if not run_id:
            die("triggered, but couldn't find the run to watch — check the "
                f"Actions tab for {BATTERIE_REMOTE}")
        print(f"  watching run {run_id} (assemble + lint; ~1-2 min)...")
        watch = subprocess.run(
            ["gh", "-R", BATTERIE_REMOTE, "run", "watch", run_id,
             "--exit-status", "--interval", "10"],
            text=True, check=False,
        )
        if watch.returncode != 0:
            die(f"assemble run {run_id} went RED — likely a version-ratchet "
                "quarantine (a plugin's content drifted without a bump). See: "
                f"gh -R {BATTERIE_REMOTE} run view {run_id} --log-failed")
        print("  green — shipped to the marketplace.")

    # --- PULL (this machine) ---
    if args.no_pull:
        print("\n[pull] skipped (--no-pull). When ready: /batterie:update")
    elif args.no_wait:
        # bds-gebaza (4): the pull is only meaningful AFTER our own run went
        # green — under --no-wait we never learn that, and pulling now would
        # race the assemble and reinstall the PREVIOUS version.
        print("\n[pull] skipped (--no-wait: assemble outcome unknown; a pull "
              "now would race it). When the run is green: /batterie:update")
    else:
        print("\n[pull] bringing this machine current")
        # Deliberately pinned to the public "batterie" marketplace — NOT the same
        # hardcode the /batterie:update and /batterie:version skills were freed of
        # (bds-lodita). Those are the *read/pull* side: they must see every plugin
        # installed locally, across any batterie-family marketplace. This is the
        # *push* side — it pushed one plugin to the single remote hardcoded above
        # (BATTERIE_REMOTE) and pulls that same plugin back from that marketplace.
        # Publishing to a private flavour would be a different remote + workflow
        # (a separate concern); generalising only this line would be incoherent.
        # bds-nawidu: a secondary config dir that shares the primary's plugins
        # tree fails every marketplace op on a prefix check. The error names
        # the owning dir — parse it, retry once under it, and let the plugin
        # update reuse the override. Fires only on that refusal; everywhere
        # else the env passes through untouched.
        claude_env = None
        cp = run(["claude", "plugin", "marketplace", "update", "batterie"],
                 dry=dry, capture=True)
        if cp is not None and cp.returncode != 0:
            owner = owning_config_dir(f"{cp.stdout or ''}{cp.stderr or ''}")
            if owner:
                print(f"  note: plugin registry owned by {owner} (shared "
                      f"plugins tree) — retrying claude calls with "
                      f"CLAUDE_CONFIG_DIR={owner}")
                claude_env = {**os.environ, "CLAUDE_CONFIG_DIR": owner}
                cp = run(["claude", "plugin", "marketplace", "update", "batterie"],
                         dry=dry, capture=True, env=claude_env)
        checked(cp, "marketplace update")
        cp = run(["claude", "plugin", "update", f"{KIT}@batterie"],
                 dry=dry, capture=True, env=claude_env)
        if cp is not None:
            verdict = plugin_update_disposition(
                cp.returncode, f"{cp.stdout or ''}{cp.stderr or ''}")
            if verdict == "skip":
                print(f"  note: {KIT}@batterie not installed on this host — "
                      f"plugin update skipped (CLI reinstall still runs)")
            elif verdict == "fail":
                checked(cp, "plugin update")
            else:
                converge_project_scopes(f"{KIT}@batterie", env=claude_env, dry=dry,
                                        expected=shipped)
        else:
            converge_project_scopes(f"{KIT}@batterie", env=claude_env, dry=dry,
                                    expected=shipped)
        # Flavour siblings shipped in the same assemble run: pull them too,
        # tolerantly — a host without the sibling (or its private marketplace)
        # skips with a printed note, never silently and never fatally.
        for sib_name, sib_market in FLAVOUR_SIBLINGS.get(name, []):
            cp = run(["claude", "plugin", "marketplace", "update", sib_market],
                     dry=dry, capture=True, env=claude_env)
            if cp is not None and cp.returncode != 0:
                print(f"  note: marketplace {sib_market} not reachable on this "
                      f"host — {sib_name} pull skipped (/batterie:update later)")
                continue
            cp = run(["claude", "plugin", "update", f"{sib_name}@{sib_market}"],
                     dry=dry, capture=True, env=claude_env)
            if cp is not None:
                verdict = plugin_update_disposition(
                    cp.returncode, f"{cp.stdout or ''}{cp.stderr or ''}")
                if verdict == "skip":
                    print(f"  note: {sib_name} not installed on this host — "
                          f"sibling pull skipped")
                elif verdict == "fail":
                    checked(cp, f"plugin update {sib_name}")
                else:
                    converge_project_scopes(f"{sib_name}@{sib_market}",
                                            env=claude_env, dry=dry, expected=shipped)
        owner_dir = (claude_env or {}).get("CLAUDE_CONFIG_DIR")
        if cli:
            binary, extras = cli
            # bds-timule: reinstall from the wheel the assemble run just shipped
            # inside the plugin we pulled above — the artifact every other
            # machine installs, so this one converges on the same bytes. Never
            # the local working tree (bds-zelobu: that silently flipped a
            # machine's provenance on every publish). git+https remains only
            # as a loud fallback: the source repos are private, so it works on
            # a maintainer machine with GitHub credentials and nowhere else.
            wheel, why = (None, "dry run") if dry else shipped_wheel(
                COMPONENT_OF_NAME.get(name, name), binary, owner_dir)
            if wheel:
                spec = f"{wheel}{extras}"
            else:
                print(f"  note: no shipped {binary} wheel ({why}) — falling "
                      f"back to git+https (needs GitHub credentials)")
                spec = f"{repo.name}{extras} @ git+https://github.com/spm1001/{repo.name}"
            # --no-cache is load-bearing: uv reuses a cached *build* and
            # `uv cache clean` does NOT clear it, so a bump that leaves src/
            # byte-identical (plugin.json-only) silently reinstalls the old
            # wheel (bon CLAUDE.md gotcha, verified 2026-06-17). Never
            # installPath/PyPI — the plugin cache ships no pyproject.toml.
            checked(run(["uv", "tool", "install", spec,
                         "--force", "--reinstall", "--no-cache"],
                        dry=dry, capture=True), f"reinstall {binary}")
        for binary, extras in RIDER_CLIS.get(repo.name, ()):
            if dry:
                wheel, why = Path(f"<shipped {binary} wheel>"), ""
            else:
                wheel, why = shipped_wheel(COMPONENT_OF_NAME.get(name, name), binary, owner_dir)
            spec, note = rider_spec(binary, extras, shutil.which(binary) is not None, wheel, why)
            if spec is None:
                print(f"  note: {note}")
                continue
            checked(run(["uv", "tool", "install", spec,
                         "--force", "--reinstall", "--no-cache"],
                        dry=dry, capture=True), f"reinstall {binary}")

    print("\nDone." + ("  (dry run — nothing changed)" if dry else ""))
    if not dry and not args.no_pull and not args.no_wait:
        print("Restart Claude Code (/exit then claude) to activate hook/skill "
              "changes — SessionStart hooks only fire on a full restart. "
              "(CLI reinstall is already live.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
