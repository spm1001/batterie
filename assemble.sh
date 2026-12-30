#!/bin/bash
# Assemble every Batterie de Savoir marketplace from the source repos.
# Run from the repo root: ./assemble.sh
#
# ONE pipeline, TWO outputs (bds-nagoru / bds-mumise):
#   PUBLIC  "batterie"      → this repo (plugins/ + .claude-plugin/marketplace.json,
#                             committed + pushed by assemble.yml — the update bus).
#   FAMILY  "family"        → a LOCAL dir (default dist/family, gitignored):
#                             family@family, a second kit standing alone — the
#                             public kit's mise component unmodified plus the
#                             Planet Modha client, wired by mcpServers.mise.env
#                             (bds-cofico; it retired make-mise-flavour.sh).
#                             Emitted ONLY when FAMILY_OAUTH_CLIENT is set; it
#                             derives from the just-vendored PUBLIC mise, so both
#                             kits carry identical engine bytes and the same
#                             suite version. Never committed here; assemble.yml
#                             pushes it to the private spm1001/family-kit
#                             (formerly batterie-home) over a write deploy key.
#
# Every vendored plugin is stamped with ONE suite version (the batterie/suite
# plugin's — bds-suwoho), so all published plugins carry an identical number.
#
# ONE PLUGIN, batterie@batterie (bds-jakemi, 2026-09-27). The public shelf is
# one marketplace holding one plugin named after its ring, because claude.ai
# and Desktop mishandle catalogue changes (deletions above all — sonnette stayed
# installed on claude.ai after it was delisted); with a fixed catalogue, adding
# or retiring a tool is an ordinary version bump inside the kit. Each source
# repo is a COMPONENT vendored whole into plugins/batterie/<component>/, exactly
# as it used to be vendored into plugins/<name>/ — five components ship a
# hooks/session-start.sh and every hook finds its root from its own path, so
# keeping each tree whole means no hook or script changes shape. The kit's
# root .claude-plugin/plugin.json is GENERATED from the component manifests
# (write_kit_manifest below): a skills array, the union of their hooks with
# each command re-rooted, and their MCP servers re-rooted. Design:
# batterie-de-savoir docs/plans/jakemi-fold-design-2026-09-27.md.
#
# Failure model is two-tier. STRUCTURAL faults (husk/parity guard, manifest
# invariant, MCP entry-point) hard-exit 1 immediately — corrupt content is
# never published. A VERSION-RATCHET lag (content changed but the suite
# version didn't bump) is QUARANTINED, not fatal: the laggard's vendored dir is
# reverted to last-published and named in a sentinel file
# ($ASSEMBLE_QUARANTINE_FILE, default /tmp/assemble-quarantine.txt); the run
# still exits 0 so the healthy plugins publish, and assemble.yml's final step
# fails the build red on the sentinel. One missed bump no longer wedges the
# whole bus (bds-pujaki, 2026-06-17).

set -euo pipefail

BATTERIE_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE_DIR="$(dirname "$BATTERIE_DIR")"

# The kit: one plugin, named after the ring, and its one marketplace field no
# plugin.json carries (bds-dekava). No colon in these on purpose: assemble.yml's
# clone list greps every `name:repo` line in this file.
KIT="batterie"
KIT_CATEGORY="productivity"

# component:repo_dir pairs, in load order. Each lands in plugins/$KIT/<component>/.
# `suite` is batterie-de-savoir's own content (update, version, the batterie
# shard) — its .claude-plugin/ also supplies the kit's identity (name,
# description, keywords) to write_kit_manifest. The component name is the
# kitchen name the CLI, shard and wheel already carry; it never reaches a
# user-visible id, which is batterie:<skill> and mcp__plugin_batterie_<server>.
# arete left for the sameer kit with the fold (Sameer-only: macOS + MindNode).
COMPONENTS="
suite:batterie-de-savoir
bon:bon
trousse:trousse
mise:mise-en-space
accomplis:accomplis
sonner:sonner
passe:passe
dragram:dragram
"
# sonnette DELISTED 2026-08-24 (son-pilalu, Sameer's call): superseded by sonner,
# which shipped two suite versions earlier. Its conductor-channel MCP traffic
# stopped 2026-07-19 (measured, harness-ergonomics data/calls-2026-08-16.csv.gz)
# and it was already disabled-but-installed on tube. Per the de-registration note
# below, this removal comes WITH the marketplace.json entry and plugins/sonnette
# in the same commit — the assembler never deletes a dest dir for an unmapped
# plugin, so leaving the directory would ship a frozen copy forever. The aboyeur
# SOURCE repo keeps the code and its sonnette-bundle-fresh CI guard; only
# distribution stops here.
# garde-manger delisted 2026-06-10 (decommissioned per the estate audit;
# Sameer confirmed). tafelmusik unvendored 2026-06-10 (too experimental to
# publish; Sameer's call — source repo lives on, just not distributed).
# passe delisted 2026-07-07 (bds-wobari via bds-mumise: browser infra, not a
# knowledge plugin — the CLI installs standalone from spm1001/passe), then
# RELISTED 2026-07-26 (passe-mezigo, Sameer's call): the standalone-CLI
# rationale left the guidance shard, skills and hooks with no rot-proof
# install route — tube's shard died for a week via a Cowork-sandbox symlink.
# The plugin route plus a hook-generated shard (passe df1dbbc) is durable.
# Retiring a component is ONE edit: drop it from COMPONENTS. The run prunes its
# plugins/$KIT/<component>/ dir and regenerates the kit manifest without it —
# an ordinary version bump for every client, which is the point of one plugin.
# (bds-dekava made de-registration one edit when there were eight plugins; the
# accomplis rename had stranded the marketplace for ~30 min on 2026-08-02
# because marketplace.json and the map were both hand-kept.)

# Wheels shipped inside the kit (bds-timule, 2026-09-23): component_source_repo:wheel_repo.
# Keyed by the COMPONENT'S SOURCE REPO, not its name (bds-jasuha, E4): keyed by
# name, renaming a component silently dropped its wheel and shipped a lock that
# fetches a private repo. Each wheel repo is built into a wheel that lands in
# plugins/$KIT/<component>/wheels/,
# so every CLI and library a plugin needs installs from THIS public repo and the
# workshop repos can go private — batterie is the one public strand (Sameer:
# "a spider web when it should be a rope"). The SessionStart hooks install from
# these wheels; git+https survives only as a maintainer fallback. Repos listed
# here but absent from COMPONENTS are cloned by assemble.yml, whose clone list
# greps every `name:repo` line in this file — keep the shape. (jeton was the one
# case until 13 Dec 2026, when it moved into mise-en-space as jeton/ and began
# shipping as source with mise, not as a wheel: mise-en-space-ripubi.)
# A wheel_repo may name a subfolder of a component's repo (bon/deglacer: merged
# into trousse on 2026-12-12, moved with the transcripts skill to bon on
# 2026-12-13, estate-mojiti): the clone grep skips it, because the component's
# own repo is already cloned, and build_wheels reads $SOURCE_DIR/<path>. One
# component may ship several wheels (bon ships bon and deglacer); each lands in
# the same wheels/ dir, so every consumer must glob by package name.
# Hatchling wheels are reproducible, so an unchanged source rebuilds to the same
# bytes and the ratchet stays quiet; a changed source is content drift like any
# other and rides the suite bump.
WHEELS="
bon:bon
accomplis:accomplis
passe:passe
sonner:sonner
bon:bon/deglacer
"

# In the source repos but never shipped: scripts only a component's developers run.
# suite/scripts/render-skills.py is NOT here and must keep shipping: the CI of bon,
# trousse, mise-en-space and accomplis fetches it from this repo by URL.
DEV_ONLY="
mise/scripts
passe/scripts
suite/scripts/batterie-lint.py
suite/scripts/check-actions-currency.py
suite/scripts/lint.py
suite/scripts/publish.py
suite/scripts/render.py
"

# Build the wheels mapped to source repo $1 into $2/wheels/ (wiped first, so a renamed or
# retired wheel cannot linger). uv build writes a `*` .gitignore into its output
# dir, which would make git silently skip the wheel — so build into a temp dir
# and copy only the .whl across. Exactly one wheel per source, or fail loud.
build_wheels() {
  local plugin="$1" dest="$2" entry repo tmp whl n
  rm -rf "$dest/wheels"
  for entry in $WHEELS; do
    [ "${entry%%:*}" = "$plugin" ] || continue  # $plugin here is the component's source repo
    repo="${entry##*:}"
    [ -f "$SOURCE_DIR/$repo/pyproject.toml" ] || { echo "FAIL: wheel source $repo has no pyproject.toml (for $plugin)" >&2; exit 1; }
    tmp=$(mktemp -d)
    if ! uv build --wheel --quiet -o "$tmp" "$SOURCE_DIR/$repo" >"$tmp/build.log" 2>&1; then
      echo "FAIL: uv build of $repo (wheel for $plugin) failed:" >&2; cat "$tmp/build.log" >&2; exit 1
    fi
    n=$(find "$tmp" -maxdepth 1 -name '*.whl' | wc -l)
    [ "$n" -eq 1 ] || { echo "FAIL: $repo built $n wheels, expected 1" >&2; exit 1; }
    whl=$(find "$tmp" -maxdepth 1 -name '*.whl')
    mkdir -p "$dest/wheels"
    cp "$whl" "$dest/wheels/"
    rm -rf "$tmp"
    repoint_uv_source "$dest" "$(basename "$whl")"
  done
}

# If the vendored plugin is a uv project whose [tool.uv.sources] fetches this
# wheel's package from git, point it at the shipped wheel instead and relock —
# otherwise `uv run --project` would clone that package from GitHub on every
# host. mise's jeton was the case until it moved into mise as a path source
# (mise-en-space-ripubi); no component needs it today, and the path-source
# guard near the end checks the shape that replaced it. Targeted line edit, not a TOML rewrite (same reason as
# stamp_version). No matching source line → nothing to do.
repoint_uv_source() {
  local dest="$1" whl="$2" changed
  [ -f "$dest/pyproject.toml" ] || return 0
  changed=$(python3 - "$dest/pyproject.toml" "$whl" <<'PYEOF'
import re, sys
path, whl = sys.argv[1], sys.argv[2]
pkg = whl.split("-")[0].replace("_", "[-_]")
text = open(path).read()
new, n = re.subn(rf'(?m)^({pkg})\s*=\s*\{{\s*git\s*=[^}}]*\}}[ \t]*$',
                 lambda m: f'{m.group(1)} = {{ path = "wheels/{whl}" }}', text)
if n > 1:
    sys.stderr.write(f"FAIL: {n} uv source lines for {pkg} in {path}\n"); sys.exit(1)
if n:
    open(path, "w").write(new)
print(n)
PYEOF
) || exit 1
  if [ "$changed" = 1 ]; then
    uv lock --quiet --directory "$dest" || { echo "FAIL: uv lock after repointing $whl in $dest" >&2; exit 1; }
    if grep -q 'git = "https://github.com/spm1001/' "$dest/uv.lock"; then
      echo "FAIL: $dest/uv.lock still fetches from a spm1001 git repo after repointing $whl" >&2; exit 1
    fi
  fi
}

# The family kit (bds-cofico): its name and where it lands. Plain variables —
# two kits don't earn a data-driven loop; the shared machinery is the vendor
# loop and the guards, which both outputs pass through.
FAMILY_OUT="${ASSEMBLE_FAMILY_OUT:-$BATTERIE_DIR/dist/family}"
FAMILY_NAME="family"
# Family-only components, vendored whole into plugins/family/<component>/ and
# never into the public kit. Keep the `name:repo` line shape: assemble.yml's
# clone list greps every such line in this file. None today: coursier (Apple
# Mail, macOS only) was the one, and left on 2026-12-12, unused for months
# (Sameer); spm1001/coursier is archived. The loop below runs fine on an empty list.
FAMILY_COMPONENTS="
"

# The single suite version (bds-suwoho): one number stamped onto every
# vendored plugin so all published plugins carry an identical version. It
# lives in the batterie/suite plugin's plugin.json; source repos keep their
# own plugin.json versions for local dev + the CLI footnote, but those are
# overwritten in the vendored copies below. BATTERIE_SRC_REPO is read from
# the COMPONENTS map so there's no second hardcoding of the source repo name.
BATTERIE_SRC_REPO=$(echo "$COMPONENTS" | awk -F: '$1=="suite"{print $2}')
SUITE_VERSION=$(python3 -c "import json; print(json.load(open('$SOURCE_DIR/$BATTERIE_SRC_REPO/.claude-plugin/plugin.json'))['version'])")
# Last-published suite version, for the suite-level ratchet below: the
# committed batterie plugin in HEAD is the canonical holder. Empty on a fresh
# repo (no HEAD yet) — the ratchet treats empty as "can't compare, allow".
KIT_DIR="$BATTERIE_DIR/plugins/$KIT"
OLD_SUITE_VERSION=$(git -C "$BATTERIE_DIR" show "HEAD:plugins/$KIT/.claude-plugin/plugin.json" 2>/dev/null \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])" 2>/dev/null || echo "")

# Stamp a vendored plugin.json's version to the suite version via a TARGETED
# string edit — NOT json.dumps, which reformats every array it touches,
# turning a one-field stamp into a whole-file diff. Each plugin.json carries exactly one top-level
# "version"; the regex rewrites only that value, leaving the file byte-for-
# byte elsewhere. Fails LOUD if the field isn't matched exactly once: a silent
# no-op stamp would let a plugin ship at the wrong number.
stamp_version() {
  python3 - "$1" "$2" <<'PYEOF'
import re, sys
path, new = sys.argv[1], sys.argv[2]
text = open(path).read()
text2, n = re.subn(r'("version"\s*:\s*")[^"]*(")',
                   lambda m: m.group(1) + new + m.group(2), text, count=1)
if n != 1:
    sys.stderr.write(f"FAIL: stamp_version matched {n} version fields in {path} (expected 1)\n")
    sys.exit(1)
open(path, "w").write(text2)
PYEOF
}

# Generate a plugin's shipped CHANGELOG.md as a STUB (bds-mawitu): the suite has
# one canonical changelog (batterie-de-savoir/CHANGELOG.md); every plugin ships
# a generated pointer to it, stamped with the current suite version. Because the
# stub is (re)generated with $SUITE_VERSION on every assemble, a shipped
# changelog can never predate the release — the "stale changelog" failure class
# is inexpressible, not merely caught. Uniform across ALL plugins (batterie
# included) — no special case. It points at the marketplace README rather than
# the canonical changelog, whose repo is private (bds-juwone, 2026-09-23).
write_changelog_stub() {
  dest_dir="$1"; version="$2"
  cat > "$dest_dir/CHANGELOG.md" <<EOF
# Changelog

This plugin ships as part of the **Batterie de Savoir** suite and carries the
single suite version — currently **$version**.

What each plugin does and needs is in the marketplace README:

  $MARKETPLACE_HOME

The suite's release notes stay with its private source repo; this file is a
generated stub, so it can never fall behind the version this plugin ships at.
EOF
}

# Point a vendored plugin.json's "repository" at the marketplace README unless
# its source repo is public (bds-juwone, 2026-09-23). Most source repos are
# private, so their URLs 404 for teammates and strangers alike. Deny by
# default: a source missing from PUBLIC_SOURCES gets the README, so a repo that
# goes private later cannot leave a dead link behind — one that goes public
# merely keeps pointing at the README until it is added here. Targeted string
# edit, same reason as stamp_version; plugin.json is already filtered from the
# ratchet, and a plugin.json with no "repository" field is left alone.
MARKETPLACE_HOME="https://github.com/spm1001/batterie#readme"
PUBLIC_SOURCES="gueridon"   # mise-en-space went private 2026-10-24 (mise-ribife)
stamp_repository() {
  case " $PUBLIC_SOURCES " in *" $2 "*) return 0 ;; esac
  python3 - "$1" "$MARKETPLACE_HOME" <<'PYEOF'
import re, sys
path, home = sys.argv[1], sys.argv[2]
text = open(path).read()
text2, n = re.subn(r'("repository"\s*:\s*")[^"]*(")',
                   lambda m: m.group(1) + home + m.group(2), text)
if n > 1:
    sys.stderr.write(f"FAIL: stamp_repository matched {n} repository fields in {path}\n")
    sys.exit(1)
open(path, "w").write(text2)
PYEOF
}

# Skill, command and agent bodies are the one place Claude Code substitutes
# ${CLAUDE_PLUGIN_ROOT} inline — with the KIT root, not the component's. So a
# component's Markdown gets every ${CLAUDE_PLUGIN_ROOT} re-rooted to
# ${CLAUDE_PLUGIN_ROOT}/<component>, and a leftover bare root (braced or not)
# fails the run: resolved against the kit root, it names a path that does not
# exist, and a skill's primary route would silently fall through to its
# cache-glob fallback — which finds a stale pre-fold copy. rsync restores the
# source text on every run (checksums differ once rewritten), so this applies
# exactly once per run and the ratchet compares like with like.
reroot_markdown() {
  BATTERIE_DIR="$BATTERIE_DIR" python3 - "$1" "$2" <<'PYEOF'
import os, re, sys
from pathlib import Path
sys.dont_write_bytecode = True  # no __pycache__/ in this repo for the workflow's git add -A
sys.path.insert(0, os.environ["BATTERIE_DIR"])
from kitlib import reroot
root, comp = Path(sys.argv[1]), sys.argv[2]
bad = []
for sub in ("skills", "commands", "agents"):
    for md in sorted((root / sub).rglob("*.md")) if (root / sub).is_dir() else []:
        text = md.read_text()
        new = reroot(text, comp)
        if new != text:
            md.write_text(new)
        if re.search(r"\$CLAUDE_PLUGIN_ROOT(?![\w{])", new):
            bad.append(f"{md.relative_to(root)} uses $CLAUDE_PLUGIN_ROOT unbraced")
for b in bad:
    print(f"FAIL: {comp}: {b} — Claude Code only substitutes the braced form; write ${{CLAUDE_PLUGIN_ROOT}}", file=sys.stderr)
sys.exit(1 if bad else 0)
PYEOF
}

echo "Assembling $KIT from $SOURCE_DIR (suite version $SUITE_VERSION, last published ${OLD_SUITE_VERSION:-none})"

RATCHET_FAILURES=""
QUARANTINED=""

for entry in $COMPONENTS; do
  plugin="${entry%%:*}"   # the component name (kept as $plugin: the quarantine file speaks it; WHEELS keys on $repo)
  repo="${entry##*:}"
  src="$SOURCE_DIR/$repo"

  if [ ! -d "$src/.claude-plugin" ]; then
    echo "FAIL: component $plugin has no .claude-plugin/ in $src — a missing component would ship a kit with a hole in it" >&2
    exit 1
  fi

  dest="$KIT_DIR/$plugin"
  mkdir -p "$dest"

  # MCP plugins need their full runtime source, not the skill-plugin file
  # list — a vendored plugin.json pointing at ${CLAUDE_PLUGIN_ROOT}/server.py
  # with no server.py shipped is the mise-0.7.4 Cowork husk (diagnosis:
  # notes/raw/2026-06-10-mise-cowork-husk-diagnosis.md). uv.lock rides along
  # by design: the package must be self-contained for `uv sync` on the host.
  has_mcp=$(python3 -c "
import json
d = json.load(open('$src/.claude-plugin/plugin.json'))
print('yes' if d.get('mcpServers') else 'no')
" 2>/dev/null || echo no)

  if [ "$has_mcp" = "yes" ]; then
    # Full-source vendor. Excludes: non-runtime bulk (tests/docs/fixtures/
    # bakeoff), repo plumbing (.git/.github/.bon), the source repo's own
    # marketplace.json, and local-run hygiene (caches, venvs, deposit dirs,
    # secrets) that clean clones lack but working trees may carry.
    # /org_map.json is optional data for one organisation; mise runs without it.
    # Top-level pages are deny by default: only README.md and instructions.md ship.
    # Working notes got out twice by being new names nobody had excluded (handoffs in
    # August 2026, NOW.md in December). /scripts and /surfaces are for developing mise.
    # --delete-excluded: plugins/ is fully generated, so anything in dest
    # matching an exclude (e.g. cruft vendored before the exclude existed)
    # is stale and must go — without it, --exclude protects old cruft.
    # /handoffs + /HANDOFF.md (2026-08-23): session handoffs are internal
    # work notes and must NEVER ship to this public marketplace. The
    # visible-handoffs migration (bon-sanita) moved them out from behind
    # the /.bon exclusion and mise+sonnette handoffs went public for ~2
    # days before a /close self-check caught it. --delete-excluded sweeps
    # the already-vendored copies on this assemble.
    # Repo-shaped excludes are ROOT-ANCHORED (leading /): an unanchored
    # `mise/` matches at every depth and ate skills/mise/ — Desktop showed
    # "no skills" on 0.7.6. Only genuinely-anywhere patterns stay bare.
    # /dist: build output, gitignored in source repos (aboyeur's tsc output)
    # — absent from clean clones, present in working trees; local previews
    # were vendoring it (2026-07-19). NB sonnette's SHIPPED bundle lives in
    # sonnette/, deliberately not dist/, so this exclude can't eat it.
    # --checksum, not rsync's default size+mtime quick-check: a same-byte-size
    # version bump (e.g. 0.26.2→0.26.3) with an aligned mtime is otherwise
    # silently skipped — the bump never propagates, and the ratchet then
    # either misses it or FALSELY quarantines a plugin that did bump (mtimes
    # come from sequential git clones, so alignment is incidental, not
    # impossible; confirmed 2026-06-17). Tiny trees — checksum cost is noise.
    rsync -a --checksum --delete --delete-excluded \
      --include /README.md --include /instructions.md --exclude '/*.md' \
      --exclude /.git --exclude /.github --exclude /.bon \
      --exclude /handoffs --exclude /scripts --exclude /surfaces \
      --exclude /tests --exclude /docs --exclude /fixtures --exclude /bakeoff \
      --exclude /.claude-plugin/marketplace.json \
      --exclude /mise --exclude /mise-fetch --exclude /.mcp-workspace \
      --exclude /.mise --exclude /data --exclude /uploads \
      --exclude /.oauth-stash --exclude /.claude --exclude /.coverage \
      --exclude /dist \
      --exclude .venv --exclude node_modules --exclude __pycache__ --exclude '*.pyc' \
      --exclude .pytest_cache --exclude .mypy_cache --exclude .ruff_cache \
      --exclude .hypothesis --exclude '*.db' --exclude token.json --exclude .env \
      --exclude .gitignore --exclude .gitattributes \
      --exclude /credentials.json --exclude /org_map.json \
      --exclude /jeton/tests --exclude /jeton/CHANGELOG.md \
      "$src/" "$dest/"
    # /credentials.json exclusion (bds-jasuha): the public kit binds no Google
    # Workspace. mise's bundled client is ITV's; since the MIT switch-over the
    # mit kit carries it and runs the server, and batterie ships the engine
    # only. Deny by default for every full-source component, and
    # --delete-excluded removes the copy vendored before this rule.
    # /CHANGELOG.md exclusion (bds-mawitu): per-repo changelogs are no longer
    # shipped — the suite has ONE canonical changelog and every plugin ships a
    # generated stub (below) instead. Root-anchored + --delete-excluded, so a
    # CHANGELOG.md vendored before this rule (mise had a stale one) is removed.
    # Skill plugins never vendored CHANGELOG.md (it's not in their copy-list),
    # so only the full-source MCP branch needs the explicit exclude.
    # .gitignore exclusion is load-bearing, not cosmetic: a vendored source
    # .gitignore (mise's lists uv.lock) makes THIS repo's git treat vendored
    # files as ignorable, so the workflow's `git add` would silently skip
    # them — shipping a package that resolves deps unpinned. Nested
    # gitignores change the host repo's commit behaviour.

  else
    # Skill plugins: the lean copy-list.
    # Sync the .claude-plugin directory (marketplace.json excluded: a source
    # repo's own marketplace manifest is not plugin content)
    # --checksum: defeat the size+mtime skip on same-size bumps (see MCP branch)
    # The previous run's vendor-include list (read before the rsync below replaces it),
    # so a path dropped from the list is removed from the package rather than lingering.
    old_includes=""
    [ -f "$dest/.claude-plugin/vendor-include" ] && old_includes=$(cat "$dest/.claude-plugin/vendor-include")
    rsync -a --checksum --delete --exclude marketplace.json "$src/.claude-plugin/" "$dest/.claude-plugin/"

    # Copy plugin-level files that skills/agents/hooks might reference.
    # scripts/ is load-bearing: bon's close/open context scripts and
    # trousse's ardoise.sh live there — its omission at the 2026-06-10
    # cutover broke /close and silently degraded bon's session-start hook.
    # What only a developer of the component runs is removed again after the copy
    # (DEV_ONLY, below). CLAUDE.md is not here: Claude Code never loads a plugin's
    # (https://code.claude.com/docs/en/plugins-reference), so it only published our notes.
    # types/ is a hooks module's state contract (the kit manifest names it;
    # `claude plugin validate` holds the module's $.state keys to it).
    for item in commands skills agents hooks scripts types .mcp.json instructions.md; do
      if [ -e "$src/$item" ]; then
        if [ -d "$src/$item" ]; then
          # Same genuinely-anywhere hygiene patterns as the MCP branch:
          # source scripts/ dirs can carry __pycache__ and local secrets.
          # --checksum: defeat the size+mtime skip on same-size bumps (see MCP branch)
          rsync -a --checksum --delete --delete-excluded \
            --exclude __pycache__ --exclude '*.pyc' \
            --exclude token.json --exclude .env \
            "$src/$item/" "$dest/$item/"
        else
          cp "$src/$item" "$dest/$item"
        fi
      else
        rm -rf "${dest:?}/$item" 2>/dev/null || true
      fi
    done

    # Opt-in extra paths: a component may list top-level files or dirs in
    # .claude-plugin/vendor-include, one per line (# comments allowed). dragram
    # needs it: its workbench (drag.js, serve.py, shot.py…) lives at the repo
    # root, where its diagrams load drag.js by relative path, and the copy-list
    # above would leave the tool out of its own plugin (dragram-sicene, 22 Nov 2026).
    # Components without the file are untouched. A listed path that's missing,
    # absolute, or climbing out with .. is a structural fault.
    vendor_include_paths() { sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^$' || true; }
    new_includes=""
    [ -f "$src/.claude-plugin/vendor-include" ] && new_includes=$(vendor_include_paths < "$src/.claude-plugin/vendor-include")
    for inc in $(echo "$old_includes" | vendor_include_paths); do
      grep -qxF -- "$inc" <<<"$new_includes" || rm -rf "${dest:?}/$inc"
    done
    for inc in $new_includes; do
      case "$inc" in
        /*|*..*|.claude-plugin*) echo "FAIL: $plugin vendor-include: '$inc' must be a relative path inside the repo, outside .claude-plugin" >&2; exit 1;;
      esac
      if [ ! -e "$src/$inc" ]; then
        echo "FAIL: $plugin vendor-include names '$inc', which isn't in $src — the component promised it" >&2; exit 1
      fi
      if [ -d "$src/$inc" ]; then
        rsync -a --checksum --delete --delete-excluded --exclude __pycache__ --exclude '*.pyc' \
          --exclude token.json --exclude .env --exclude node_modules "$src/$inc/" "$dest/$inc/"
      else
        mkdir -p "$dest/$(dirname "$inc")"; cp "$src/$inc" "$dest/$inc"
      fi
    done
  fi

  # Take out what only the component's own developers use (both branches).
  for path in $DEV_ONLY; do
    [ "${path%%/*}" = "$plugin" ] || continue
    if [ ! -e "$src/${path#*/}" ]; then
      echo "FAIL: DEV_ONLY names $path, which isn't in $src — it moved or went; fix the list" >&2; exit 1
    fi
    rm -rf "${dest:?}/${path#*/}"
  done
  rm -f "$dest/CLAUDE.md"

  # Wheels after the copy (the MCP branch's rsync --delete clears wheels/, which
  # the source never has) and before the ratchet, so a rebuilt wheel counts as
  # content like everything else (bds-timule).
  build_wheels "$repo" "$dest"

  # Parity guard (BOTH branches): a copy rule must never eat plugin content.
  # Whatever capability dirs the source ships, the vendored package ships.
  # Guarding only the MCP branch is how the lean branch dropped scripts/
  # for a day unnoticed (2026-06-11) — the consuming hook failed open.
  for must in skills hooks commands agents scripts; do
    case " $(echo $DEV_ONLY) " in *" $plugin/$must "*) continue ;; esac
    if [ -d "$src/$must" ] && [ ! -d "$dest/$must" ]; then
      echo "FAIL: $plugin has $must/ in source but not in vendored package — a copy rule is eating content" >&2
      exit 1
    fi
  done

  reroot_markdown "$dest" "$plugin" || exit 1

  # Single-version stamp (bds-suwoho) on the COMPONENT manifest too. Claude
  # Code never reads it (the kit root's is the plugin manifest), but it is the
  # input write_kit_manifest reads hooks and servers from, and the family kit
  # copies mise's — whose version must be the suite's (the coherence check in
  # the family block below). And no shipped file may point at a
  # private repo (bds-juwone), manifests included.
  stamp_version "$dest/.claude-plugin/plugin.json" "$SUITE_VERSION"
  stamp_repository "$dest/.claude-plugin/plugin.json" "$repo"

  # Version + source SHA for the status line below — so any future "why is
  # X stale?" is answerable from the commit message alone (the May 2026
  # drift was undiagnosable because runs logged neither). version now reads
  # the stamped value (== suite version) — a free check the stamp landed.
  version=$(python3 -c "import json; print(json.load(open('$dest/.claude-plugin/plugin.json'))['version'])" 2>/dev/null || echo "?")
  sha=$(git -C "$src" rev-parse --short HEAD 2>/dev/null || echo "?")

  # Suite-level version ratchet (bds-suwoho): the whole suite ships under ONE
  # version. If a plugin's vendored content changed but the suite version
  # wasn't bumped, clients would see "no update available" forever while
  # content drifts under them. So the gate is: this plugin's content changed
  # AND the suite version still equals the last-published suite version → the
  # source forgot to bump the suite. The per-plugin content check stays (so
  # only the drifted plugins are quarantined), but the version comparison is
  # suite-wide, read once above (SUITE_VERSION vs OLD_SUITE_VERSION).
  # git status --porcelain (not git diff) — diff is blind to new files. The
  # stamped plugin.json AND the generated CHANGELOG.md stub are filtered out:
  # both are pure functions of the suite version (rewritten identically every
  # run), so neither is ever "source content drift". Escape hatch for local
  # runs: ASSEMBLE_NO_RATCHET=1.
  #
  # QUARANTINE, don't abort (2026-06-17, bds-pujaki): on a trip we revert THIS
  # plugin's vendored dir to its last-published state and record it, instead
  # of failing the whole run. Healthy plugins still publish; a final
  # assemble.yml step fails the run RED naming the laggards. Reverting to HEAD
  # is safe for the post-loop structural invariants (marketplace, MCP) —
  # last-published already satisfied them. Applies ONLY to the version
  # ratchet; the husk/parity guard above stays a hard exit.
  #
  # Per COMPONENT since the fold (bds-jakemi): the subtree is the unit that
  # reverts, and the kit manifest is generated after this loop from the
  # (possibly reverted) component manifests, so a held-back component's hooks
  # match its held-back files. A component with no last-published copy cannot
  # be held back at all — that is a first appearance, and it needs the suite
  # bump that /batterie:publish brings; fail rather than ship a kit without it.
  quarantined_this=0
  if [ -z "${ASSEMBLE_NO_RATCHET:-}" ]; then
    content_changes=$(git -C "$BATTERIE_DIR" status --porcelain -- "plugins/$KIT/$plugin" \
      | grep -v '\.claude-plugin/plugin\.json' | grep -v 'CHANGELOG\.md' | grep -c . || true)
    if [ -n "$OLD_SUITE_VERSION" ] && [ "$content_changes" -gt 0 ] && [ "$SUITE_VERSION" = "$OLD_SUITE_VERSION" ]; then
      if [ -z "$(git -C "$BATTERIE_DIR" ls-tree -d HEAD "plugins/$KIT/$plugin")" ]; then
        echo "FAIL: component $plugin is new in plugins/$KIT/ but the suite version is still $SUITE_VERSION — a first appearance cannot be quarantined; release it with /batterie:publish" >&2
        exit 1
      fi
      # Restore the laggard's vendored dir to EXACTLY last-published:
      # checkout restores tracked files; clean -fd drops newly-added drift
      # files checkout leaves behind (porcelain counts new files, so the
      # revert must drop them too — else `git add -A` would republish them).
      git -C "$BATTERIE_DIR" checkout HEAD -- "plugins/$KIT/$plugin"
      git -C "$BATTERIE_DIR" clean -fdq -- "plugins/$KIT/$plugin"
      RATCHET_FAILURES="${RATCHET_FAILURES}  $plugin: $content_changes content change(s) but suite version still $SUITE_VERSION — bump the suite version ($BATTERIE_SRC_REPO/.claude-plugin/plugin.json)\n"
      QUARANTINED="${QUARANTINED}${plugin}\n"
      quarantined_this=1
    fi
  fi

  # Exactly one status line per plugin, AFTER the ratchet, so the committed
  # commit message tells the truth about what shipped: OK = vendored and
  # published; QUARANTINE = reverted to last-published for a missing bump.
  if [ "$quarantined_this" = 1 ]; then
    echo "  QUARANTINE $plugin ← $repo (held at last-published $version — $repo content drifted, version not bumped)"
  else
    echo "  OK $plugin ← $repo ($version @ $sha)"
  fi
done

# The public face (bds-mokava, 2026-09-23): most source repos are private, so
# this repo's README is the only place a stranger or teammate can read what the
# suite is. It is authored in batterie-de-savoir (marketplace/README.md, plugin
# table rendered from brigade.toml) and copied verbatim — a hand edit here is
# overwritten. Outside plugins/, so the ratchet never sees it; a missing source
# is a failed checkout, not something to paper over.
MARKETPLACE_README="$SOURCE_DIR/batterie-de-savoir/marketplace/README.md"
if [ ! -f "$MARKETPLACE_README" ]; then
  echo "FAIL: $MARKETPLACE_README missing — the marketplace README is generated there" >&2
  exit 1
fi
cp "$MARKETPLACE_README" "$BATTERIE_DIR/README.md"

# Prune: plugins/ holds the kit and nothing else, and the kit holds its
# components, its generated manifest and its changelog stub and nothing else.
# The first pass is what removes the eight pre-fold plugin dirs; the second
# removes a retired component's subtree and the pre-fold batterie plugin's own
# top-level skills/, hooks/ and scripts/ (now under suite/).
COMPONENT_NAMES=$(for e in $COMPONENTS; do echo "${e%%:*}"; done)
# The component vendored from mise-en-space, by SOURCE repo rather than by name, so
# renaming the component cannot slip its server into the public kit (bds-jasuha).
MISE_COMP=$(for e in $COMPONENTS; do if [ "${e##*:}" = mise-en-space ]; then echo "${e%%:*}"; fi; done)
case "$(printf '%s' "$MISE_COMP" | grep -c .)" in
  1) ;;
  0) echo "FAIL: no component is vendored from mise-en-space — the family kit and the unwired-server rule both need it" >&2; exit 1 ;;
  *) echo "FAIL: more than one component is vendored from mise-en-space ($(echo $MISE_COMP)) — exactly one may carry the engine" >&2; exit 1 ;;
esac
for d in "$BATTERIE_DIR"/plugins/*/; do
  n=$(basename "$d")
  if [ "$n" != "$KIT" ]; then
    rm -rf "$d"
    echo "  PRUNED plugins/$n (folded into $KIT@$KIT)"
  fi
done
for d in "$KIT_DIR"/* "$KIT_DIR"/.[!.]*; do
  [ -e "$d" ] || continue
  n=$(basename "$d")
  case "$n" in .claude-plugin|CHANGELOG.md|hooks) continue ;; esac  # hooks/: write_kit_manifest writes or removes it
  if ! grep -qxF -- "$n" <<<"$COMPONENT_NAMES"; then
    rm -rf "$d"
    echo "  PRUNED plugins/$KIT/$n (not a component)"
  fi
done

# The kit manifest is GENERATED from the component manifests (bds-jakemi),
# after the loop so a quarantined component contributes its held-back hooks.
# Identity (name, displayName, description, author, license, keywords) comes
# from the suite component; version and repository are stamped below like any
# plugin.json. Three merges, each deny-by-default so a manifest feature the
# fold does not yet carry fails the run instead of being dropped in silence:
#   skills      — an array of ./<component>/skills/ (adds to the default skills/)
#   hooks       — the union of every component's hooks. Each command is
#                 re-rooted and prefixed CLAUDE_PLUGIN_ROOT="…/<component>", so a
#                 hook reading that variable sees its own subtree, as before the
#                 fold. Hook commands are shell-form, which is what makes the
#                 prefix an environment assignment.
#   mcpServers  — every component's servers, strings re-rooted; a duplicate
#                 server name across components fails (it would change a tool id).
#                 Except those of UNWIRED_COMPONENTS (bds-jasuha): mise's server line
#                 stays in its component manifest (it makes the assembler vendor
#                 full source, and the family kit reads it as the template for its
#                 own), but the public kit runs no Google server — a ring kit
#                 (mit, family) does, with its own OAuth client. Skipped even for a
#                 held-back component, so a quarantine never brings it back.
#   userConfig  — the union of every component's options; a key declared twice
#                 fails (one settings row, one meaning). Options reach the kit's
#                 hooks module as `register`'s second argument.
#   hooks module — a component's hooks/hooks.json may carry `modules` and
#                 nothing else (an empty classic `hooks` record, which builds that
#                 predate hooks modules need in order not to refuse the file —
#                 measured on 2.1.150, 7 Nov 2026). Claude Code reads hooks.json
#                 only at the plugin root and takes ONE module per plugin, so the
#                 kit carries at most one: written to the kit's hooks/hooks.json
#                 with the path re-rooted, and a second component with a module
#                 fails until someone writes a kit-level module that imports both.
#   types       — the module's state contract, re-rooted; at most one, for the
#                 same reason.
write_kit_manifest() {
  BATTERIE_DIR="$BATTERIE_DIR" MISE_COMP="$MISE_COMP" python3 - "$KIT_DIR" "$KIT" "$COMPONENT_NAMES" <<'PYEOF'
import json, os, re, sys
from pathlib import Path
sys.dont_write_bytecode = True  # no __pycache__/ in this repo for the workflow's git add -A
sys.path.insert(0, os.environ["BATTERIE_DIR"])
from kitlib import reroot, reroot_tree

kit_dir, kit, comps = Path(sys.argv[1]), sys.argv[2], sys.argv[3].split()
ROOT = "${CLAUDE_PLUGIN_ROOT}"
# Keys a component manifest may carry. Anything else (channels, dependencies,
# monitors, lspServers, commands, agents, skills, settings…) needs a designed
# merge first; agents/ and skills/ are wired from their directories instead.
ALLOWED = {"name", "displayName", "identity", "version", "description", "author",
           "repository", "homepage", "license", "keywords", "hooks", "mcpServers",
           "userConfig", "types"}
fails = []
UNWIRED_COMPONENTS = {os.environ["MISE_COMP"]}  # the mise-en-space component: the public kit never wires its servers

suite = json.load(open(kit_dir / "suite/.claude-plugin/plugin.json"))
manifest = {"name": kit}
for k in ("displayName", "version", "description", "author", "repository", "license", "keywords"):
    if k in suite:
        manifest[k] = suite[k]
skills, hooks, servers, owner = [], {}, {}, {}
agents, agent_owner = [], {}
user_config, uc_owner, modules, types = {}, {}, [], []

for comp in comps:
    cdir = kit_dir / comp
    pj = json.load(open(cdir / ".claude-plugin/plugin.json"))
    extra = set(pj) - ALLOWED
    if extra:
        fails.append(f"{comp}: manifest keys {sorted(extra)} have no fold merge yet")
    if (cdir / "commands").is_dir():
        fails.append(f"{comp}: ships commands/, which the fold does not wire yet")
    # agents/ (trousse-lokafi, 13 Dec 2026): each file is listed by path, since
    # Claude Code reads a default agents/ only at the plugin root. The agent
    # registers as <kit>:<name>, so names must be unique across components.
    for md in sorted((cdir / "agents").glob("*.md")) if (cdir / "agents").is_dir() else []:
        if md.stem in agent_owner:
            fails.append(f"{comp}: agent '{md.stem}' already shipped by {agent_owner[md.stem]}")
            continue
        agent_owner[md.stem] = comp
        agents.append(f"./{comp}/agents/{md.name}")
    if (cdir / ".mcp.json").exists():
        fails.append(f"{comp}: ships .mcp.json, which only loads at a plugin root")
    hj = cdir / "hooks/hooks.json"
    if hj.exists():
        doc = json.load(open(hj))
        if set(doc) - {"description", "hooks", "modules"} or doc.get("hooks") or not doc.get("modules"):
            fails.append(f"{comp}: hooks/hooks.json may carry only `modules` (classic hooks stay inline in plugin.json)")
        else:
            for rel in doc["modules"]:
                target = (hj.parent / rel).resolve()
                if not target.is_file() or kit_dir.resolve() / comp not in target.parents:
                    fails.append(f"{comp}: hooks module {rel} is not a file inside the component")
                    continue
                modules.append((comp, os.path.relpath(target, (kit_dir / "hooks").resolve())))
    if "types" in pj:
        t = (cdir / pj["types"]).resolve()
        if not t.is_file() or kit_dir.resolve() / comp not in t.parents:
            fails.append(f"{comp}: types {pj['types']} is not a file inside the component")
        else:
            types.append((comp, "./" + os.path.relpath(t, kit_dir.resolve())))
    for key, field in (pj.get("userConfig") or {}).items():
        if key in user_config:
            fails.append(f"{comp}: userConfig option '{key}' already declared by {uc_owner[key]}")
            continue
        user_config[key], uc_owner[key] = field, comp
    if (cdir / "skills").is_dir():
        skills.append(f"./{comp}/skills/")

    h = pj.get("hooks") or {}
    if not isinstance(h, dict):
        fails.append(f"{comp}: hooks must be inline in plugin.json for the fold")
        h = {}
    for event, groups in h.items():
        for g in groups:
            new_hooks = []
            for hk in g.get("hooks", []):
                if hk.get("type") != "command" or "args" in hk:
                    fails.append(f"{comp}: {event} hook is not a shell-form command")
                    continue
                cmd = reroot(hk["command"], comp)
                m = re.match(r"^(\$\{CLAUDE_PLUGIN_ROOT\}/\S+)(.*)$", cmd)
                if not m:
                    fails.append(f"{comp}: {event} hook command does not start with its plugin root: {hk['command']}")
                    continue
                new_hooks.append({**hk, "command":
                    f'CLAUDE_PLUGIN_ROOT="{ROOT}/{comp}" "{m.group(1)}"{m.group(2)}'})
            hooks.setdefault(event, []).append({**g, "hooks": new_hooks})

    for name, cfg in (pj.get("mcpServers") or {}).items():
        if comp in UNWIRED_COMPONENTS:
            continue
        if name in servers:
            fails.append(f"{comp}: MCP server '{name}' already declared by {owner[name]}")
            continue
        servers[name], owner[name] = reroot_tree(cfg, comp), comp

if len(modules) > 1:
    fails.append("more than one hooks module (" + ", ".join(f"{c}: {m}" for c, m in modules) + ") — Claude Code loads one per plugin; write a kit-level module that imports them")
if len(types) > 1:
    fails.append("more than one types contract (" + ", ".join(c for c, _ in types) + ") — the kit names one")
if skills: manifest["skills"] = skills
if agents: manifest["agents"] = agents
if types: manifest["types"] = types[0][1]
if user_config: manifest["userConfig"] = user_config
if hooks: manifest["hooks"] = hooks
if servers: manifest["mcpServers"] = servers
for f in fails:
    print(f"FAIL: kit manifest — {f}", file=sys.stderr)
if fails:
    sys.exit(1)
(kit_dir / ".claude-plugin").mkdir(exist_ok=True)
with open(kit_dir / ".claude-plugin/plugin.json", "w") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
    f.write("\n")
kit_hooks = kit_dir / "hooks"
if modules:
    kit_hooks.mkdir(exist_ok=True)
    for stray in kit_hooks.iterdir():
        if stray.name != "hooks.json":
            fails.append(f"kit-root hooks/ holds {stray.name}; only the generated hooks.json belongs there")
    with open(kit_hooks / "hooks.json", "w") as f:
        json.dump({"description": f"GENERATED by assemble.sh: the hooks module of the {modules[0][0]} component. "
                   "Classic hooks are inline in plugin.json; the empty hooks record keeps builds that predate hooks modules from refusing this file.",
                   "hooks": {}, "modules": [modules[0][1]]}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    for f_ in fails:
        print(f"FAIL: kit manifest — {f_}", file=sys.stderr)
    if fails:
        sys.exit(1)
elif kit_hooks.exists():
    import shutil
    shutil.rmtree(kit_hooks)
PYEOF
}
write_kit_manifest || exit 1
# The public kit binds no Google Workspace (bds-jasuha): no mise server in its
# manifest, and no bundled OAuth client anywhere in it. A held-back (quarantined)
# mise is exempt from the file check: it is last-published bytes by design, and
# the next suite bump replaces it.
python3 - "$KIT_DIR" "$SOURCE_DIR/mise-en-space/server.py" <<'PYEOF' || { echo "FAIL: the public kit wires a server that runs the mise engine — a ring kit (mit, family) owns it" >&2; exit 1; }
import json, re, sys
from pathlib import Path
# By what the server RUNS, not its key or its component's name: any kit server
# naming a file under the kit that is byte-identical to mise-en-space's server.py
# fails, whatever the key (mise-itv) or the component dir (gws) is called.
kit, engine = Path(sys.argv[1]), Path(sys.argv[2]).read_bytes()
servers = json.load(open(kit / ".claude-plugin/plugin.json")).get("mcpServers") or {}
bad = []
for n, cfg in servers.items():
    for rel in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\s\"']+)", json.dumps(cfg)):
        f = kit / rel
        if f.is_file() and f.read_bytes() == engine:
            bad.append(f"kit server '{n}' runs {rel}, the mise engine")
for b in bad:
    print(f"  {b}", file=sys.stderr)
sys.exit(1 if bad else 0)
PYEOF
if ! grep -qxF -- "$MISE_COMP" < <(printf '%b' "$QUARANTINED"); then
  stray=$(find "$KIT_DIR" -name credentials.json -not -path '*/.venv/*' | head -1)
  if [ -n "$stray" ]; then
    echo "FAIL: the public kit ships a bundled OAuth client ($stray) — it binds no Workspace" >&2; exit 1
  fi
fi
stamp_version "$KIT_DIR/.claude-plugin/plugin.json" "$SUITE_VERSION"
stamp_repository "$KIT_DIR/.claude-plugin/plugin.json" "batterie"
# Shipped CHANGELOG is a generated stub pointing at the canonical suite
# changelog (bds-mawitu) — one, at the kit root. Like the stamped manifests it
# is filtered out of the ratchet's content-drift check.
write_changelog_stub "$KIT_DIR" "$SUITE_VERSION"

# Bare skill names must be unique inside the kit and must not shadow a Claude
# Code built-in: a built-in wins the bare name and the kit's skill then answers
# only to its prefix (measured headless 2026-09-27: /code-review ran the
# built-in 3/3). The built-in list is a pinned file beside this script, because
# the names come from the harness, not from anything this repo can read. A
# skill directory whose frontmatter name disagrees fails too — the directory is
# what Claude Code surfaces.
check_skill_names() {
  python3 - "${1:-$KIT_DIR}" "$BATTERIE_DIR/builtin-names.txt" <<'PYEOF'
import re, sys
from pathlib import Path
kit_dir, builtin_file = Path(sys.argv[1]), Path(sys.argv[2])
builtins = {l.split("#")[0].strip() for l in builtin_file.read_text().splitlines()} - {""}
seen, fails = {}, []
for sk in sorted(kit_dir.glob("*/skills/*/SKILL.md")):
    comp, name = sk.parts[-4], sk.parent.name
    m = re.search(r"^name:\s*(\S+)\s*$", sk.read_text(), re.M)
    if not m or m.group(1) != name:
        fails.append(f"{comp}/skills/{name}: frontmatter name {m.group(1) if m else 'missing'} ≠ directory")
    if name in seen:
        fails.append(f"bare name '{name}' shipped by both {seen[name]} and {comp}")
    seen.setdefault(name, comp)
    if name in builtins:
        fails.append(f"bare name '{name}' ({comp}) shadows a Claude Code built-in")
for f in fails:
    print(f"FAIL: skill names — {f}", file=sys.stderr)
if fails:
    sys.exit(1)
print(f"  OK {len(seen)} skill names unique, none a built-in: {' '.join(sorted(seen))}")
PYEOF
}
check_skill_names || exit 1

# marketplace.json is GENERATED (bds-dekava), never hand-kept: one entry, the
# kit, read from its just-generated manifest.
write_public_marketplace() {
  python3 - "$1" "$KIT" "$KIT_CATEGORY" <<'PYEOF'
import json, sys
root, kit, category = sys.argv[1], sys.argv[2], sys.argv[3]
pj = json.load(open(f"{root}/plugins/{kit}/.claude-plugin/plugin.json"))
entry = {"name": kit, "source": f"./plugins/{kit}",
         "description": pj["description"], "category": category}
if pj.get("repository"):
    entry["homepage"] = pj["repository"]
if pj.get("keywords"):
    entry["keywords"] = pj["keywords"]
manifest = {
    "$schema": "https://anthropic.com/claude-code/marketplace.schema.json",
    "name": kit,
    "description": "Kitchen tools for knowledge work — one plugin for GTD tracking, session rituals, Google Workspace, browser automation, cross-session messaging and more",
    "owner": {"name": "Sameer Modha", "email": "sameer@modha.dev"},
    "plugins": [entry],
}
with open(f"{root}/.claude-plugin/marketplace.json", "w") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
    f.write("\n")
PYEOF
}
write_public_marketplace "$BATTERIE_DIR"

# Invariant check 1 (fail): every relative-source plugin in marketplace.json
# must have vendored content — a manifest entry over nothing is how the
# gueridon "could not sync" and the batterie-0.1.6 husk happened.
# Parameterised over the marketplace ROOT (a dir holding .claude-plugin/
# marketplace.json + plugins/) so both outputs run the same guard.
check_manifest() {
  local mroot="$1"
  while read -r mp; do
    if [ ! -f "$mroot/plugins/$mp/.claude-plugin/plugin.json" ]; then
      echo "FAIL: marketplace.json declares '$mp' but plugins/$mp has no plugin.json (in $mroot)" >&2
      exit 1
    fi
  done < <(python3 -c "
import json
m = json.load(open('$mroot/.claude-plugin/marketplace.json'))
for p in m['plugins']:
    src = p.get('source')
    if isinstance(src, str) and src.startswith('./plugins/'):
        print(src.removeprefix('./plugins/'))
")
}
check_manifest "$BATTERIE_DIR"

# Invariant check 3 (fail): MCP entry points must resolve. The manifest
# invariant above only proves plugin.json exists — the mise-0.7.4 husk
# shipped a valid plugin.json whose mcpServers pointed at files that were
# never vendored, and every Cowork session got a dead server. For each
# vendored plugin.json declaring mcpServers: every ${CLAUDE_PLUGIN_ROOT}-
# relative path in command/args must exist; `uv run --project|--directory`
# requires a vendored pyproject.toml; `python -m pkg.mod` must resolve to
# a module under the plugin root. Kills the class at build time.
# Also a function of the marketplace root, reused by the private output.
check_mcp_entrypoints() {
python3 - "$1" <<'PYEOF'
import json, re, sys
from pathlib import Path

root = Path(sys.argv[1]) / "plugins"
failures = []
for pj in sorted(root.glob("*/.claude-plugin/plugin.json")):
    plugin_dir = pj.parent.parent
    servers = (json.load(open(pj)).get("mcpServers") or {})
    for name, cfg in servers.items():
        tokens = [str(cfg.get("command", ""))] + [str(a) for a in (cfg.get("args") or [])]
        where = f"{plugin_dir.name}: mcpServers[{name}]"

        for tok in tokens:
            for m in re.finditer(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\s\"']+)", tok):
                rel = m.group(1)
                if not (plugin_dir / rel).exists():
                    failures.append(f"{where} references {rel} — not vendored")

        # The project dir is the token after the flag, resolved against the
        # plugin root — since the fold it is a component subtree (…/mise), not
        # the plugin root itself.
        for i, t in enumerate(tokens):
            if t in ("--project", "--directory") and i + 1 < len(tokens):
                proj = tokens[i + 1].replace("${CLAUDE_PLUGIN_ROOT}", str(plugin_dir))
                if not (Path(proj) / "pyproject.toml").exists():
                    failures.append(f"{where} uses uv {t} {tokens[i+1]} but no pyproject.toml is vendored there")

        for i, t in enumerate(tokens):
            if t == "-m" and i + 1 < len(tokens):
                mod = tokens[i + 1].replace(".", "/")
                bases = [plugin_dir] + [d for d in plugin_dir.iterdir() if d.is_dir()]
                if not any((b / f"{mod}.py").exists() or (b / mod / "__init__.py").exists()
                           or (b / "src" / f"{mod}.py").exists() or (b / "src" / mod / "__init__.py").exists()
                           for b in bases):
                    failures.append(f"{where} runs -m {tokens[i+1]} — module not vendored")

for f in failures:
    print(f"FAIL: {f}", file=sys.stderr)
if failures:
    sys.exit(1)
PYEOF
}
check_mcp_entrypoints "$BATTERIE_DIR"

# goûteur gate (2026-11-08, batterie-de-savoir-busoko): the guard hook runs on
# every Bash call of every teammate, and its --pre gate fails CLOSED on a
# crash, so a broken engine would deny all their Bash. The source repo's own CI
# runs after the push and gates nothing, and this script auto-ships pushed
# content (bds-hajeli), so the gate has to live HERE: run the vendored copy's
# self-test with no personal extensions and refuse to publish on red. Hard
# fail, like the leak scan: a crashing guard is corruption, not a lag.
GOUTEUR="$BATTERIE_DIR/plugins/batterie/suite/hooks/gouteur.py"
if [ -f "$GOUTEUR" ]; then
  _gst=$(mktemp -d)
  if GOUTEUR_EXTENSIONS= GOUTEUR_STATE_DIR="$_gst" python3 "$GOUTEUR" --self-test > "$_gst/log" 2>&1; then
    echo "  OK goûteur self-test: $(tail -1 "$_gst/log" | cut -d' ' -f1)"
  else
    grep -v '^PASS' "$_gst/log" >&2
    echo "FAIL: goûteur self-test failed on the vendored engine — refusing to publish a guard that may deny every Bash call" >&2
    exit 1
  fi
  rm -rf "$_gst"
fi

# Leak scan (bds-tevuhe): nothing private reaches the public shelf. Every text
# file in the assembled kit is scanned for email addresses, OAuth client ids
# and secrets, tokens, private keys, ITV hostnames and the private personal-term
# list (LEAK_SCAN_TERMS); leak-scan.py fires a canary through every class first
# and fails if any class misses it, and every accepted hit carries a reason in
# leak-scan-allow.txt. Hard fail, like the husk guards: a leak is corruption,
# not a lag to quarantine.
# (Run once, after the family output below, over both trees — one allowlist, one
# stale-entry report.)

# ---- FAMILY marketplace: family@family (bds-cofico) --------------------------
# A second kit, standing alone (no dependency on batterie@batterie): one
# marketplace and one plugin, both named `family`, holding
#   mise/  the public kit's just-vendored mise component, its engine UNMODIFIED.
#          Six deltas: the bundled ITV client (credentials.json), mise's own
#          hooks/, its developer CLAUDE.md (which names both kits' tool ids,
#          and no plugin loads) and its component .claude-plugin/ (claude.ai's
#          validator refuses a nested plugin.json) are dropped, the Planet Modha client lands beside the
#          engine as planetmodha-client.json, the skill's tool ids follow
#          the plugin (mcp__plugin_family_mise__), and pyproject.toml's version
#          is pinned statically (hatch read it from the dropped manifest).
#   home/  the kit's own SessionStart hook and more-tools skill, from family/kit/.
# The engine is told which Workspace it serves through mcpServers.mise.env
# (the mise-nujina seam) rather than by rewriting its strings, so this retires
# transforms/make-mise-flavour.sh. mise's own SessionStart hooks are not wired
# (they carry ITV identity and never see the server's env), and not shipped
# either — an unwired hook naming the wrong kit's tool ids is a trap for
# whoever wires it next. home/hooks does the shard, the dependency sync and the
# no-sign-in notice instead.
# Dropping the ITV client is deny by default: a surface that ever launches the
# server without the env would otherwise sign a family member in to ITV's
# client, where "no OAuth client configured" is the honest answer.
# Derived from the just-vendored public mise, so both kits carry identical
# engine bytes and the same suite version. Gated on FAMILY_OAUTH_CLIENT.
if [ -n "${FAMILY_OAUTH_CLIENT:-}" ]; then
  echo ""
  echo "Assembling family marketplace '$FAMILY_NAME' → $FAMILY_OUT"
  [ -f "$FAMILY_OAUTH_CLIENT" ] || { echo "FAIL: FAMILY_OAUTH_CLIENT=$FAMILY_OAUTH_CLIENT not found" >&2; exit 1; }
  FAMILY_KIT="$FAMILY_OUT/plugins/$FAMILY_NAME"
  rm -rf "$FAMILY_OUT"
  mkdir -p "$FAMILY_KIT/.claude-plugin" "$FAMILY_OUT/.claude-plugin"
  [ -f "$KIT_DIR/$MISE_COMP/server.py" ] || { echo "FAIL: family — no mise engine at plugins/$KIT/$MISE_COMP/server.py to build the family kit from" >&2; exit 1; }
  rsync -a --exclude .venv --exclude __pycache__ --exclude '*.pyc' --exclude /credentials.json --exclude /hooks --exclude /CLAUDE.md --exclude /.claude-plugin \
    "$KIT_DIR/$MISE_COMP/" "$FAMILY_KIT/mise/"
  cp "$FAMILY_OAUTH_CLIENT" "$FAMILY_KIT/mise/planetmodha-client.json"
  rsync -a "$BATTERIE_DIR/family/kit/" "$FAMILY_KIT/home/"
  for entry in $FAMILY_COMPONENTS; do
    comp="${entry%%:*}"; repo="${entry##*:}"
    [ -f "$SOURCE_DIR/$repo/.claude-plugin/plugin.json" ] || { echo "FAIL: family — component $comp has no source at $SOURCE_DIR/$repo" >&2; exit 1; }
    # Its .claude-plugin/ is read below for the server line, then left behind:
    # claude.ai's validator refuses a nested plugin.json.
    # /handoffs + /HANDOFF.md: session handoffs are internal work notes and
    # never ship, here as in the public kit's vendor step above. This loop
    # lacked them until coursier's first handoff (22 Oct 2026) tripped the
    # leak scan on its personal terms.
    rsync -a --exclude .git --exclude .bon --exclude .venv --exclude __pycache__ --exclude '*.pyc' \
      --exclude .pytest_cache --exclude /tests --exclude /CLAUDE.md --exclude /.claude-plugin \
      --exclude /handoffs --exclude /HANDOFF.md \
      "$SOURCE_DIR/$repo/" "$FAMILY_KIT/$comp/"
  done
  cp "$BATTERIE_DIR/family/repo/README.md" "$BATTERIE_DIR/family/repo/CLAUDE.md" "$FAMILY_OUT/"
  write_changelog_stub "$FAMILY_KIT" "$SUITE_VERSION"

  # Manifest + skill ids. The server entry is read from the vendored mise
  # component's manifest (not retyped, so the launch command cannot drift from
  # the engine) and re-rooted under mise/, plus the env. It used to be read from
  # the public kit's generated manifest, which since bds-jasuha wires no mise
  # server. The tool-id rewrite and the skill's picker marker are the only text
  # edits, each asserted.
  BATTERIE_DIR="$BATTERIE_DIR" MISE_COMP="$MISE_COMP" FAMILY_COMPONENTS="$FAMILY_COMPONENTS" SOURCE_DIR="$SOURCE_DIR" \
  python3 - "$KIT_DIR" "$FAMILY_KIT" "$FAMILY_NAME" "$SUITE_VERSION" "$MARKETPLACE_HOME" <<'PYEOF' || exit 1
import json, os, re, sys
from pathlib import Path
sys.dont_write_bytecode = True  # no __pycache__/ in this repo for the workflow's git add -A
sys.path.insert(0, os.environ["BATTERIE_DIR"])
from kitlib import ROOT, reroot_tree
pub_kit, fam, name, version, home = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
fails = []
pub = json.load(open(pub_kit / ".claude-plugin/plugin.json"))
comp = json.load(open(pub_kit / os.environ["MISE_COMP"] / ".claude-plugin/plugin.json"))
srv = comp.get("mcpServers", {}).get("mise")
if not srv or "env" in srv:
    sys.exit("FAIL: family — the mise component's mcpServers.mise is missing or already carries env; the family wiring needs a designed merge")
srv = reroot_tree(srv, "mise")
if ROOT + "/mise/server.py" not in json.dumps(srv):
    sys.exit("FAIL: family — the re-rooted server line does not run mise/server.py")
srv = {**srv, "env": {
    "MISE_EN_SPACE_OAUTH_CLIENT": "${CLAUDE_PLUGIN_ROOT}/mise/planetmodha-client.json",
    "MISE_EN_SPACE_DATA_DIR": "${CLAUDE_PLUGIN_DATA}",
}}
servers = {"mise": srv}
skills = ["./mise/skills/", "./home/skills/"]
for entry in os.environ["FAMILY_COMPONENTS"].split():
    comp, repo = entry.split(":", 1)
    cman = json.load(open(Path(os.environ["SOURCE_DIR"]) / repo / ".claude-plugin/plugin.json"))
    for sname, scfg in (cman.get("mcpServers") or {}).items():
        if sname in servers:
            sys.exit(f"FAIL: family — component {comp} wires a server named {sname!r}, which the kit already has")
        servers[sname] = reroot_tree(scfg, comp)
    if (fam / comp / "skills").is_dir():
        skills.append(f"./{comp}/skills/")
manifest = {
    "name": name,
    "displayName": "Family",
    "version": version,
    "description": "Tools for the Planet Modha family — Google Workspace (Drive, Gmail, documents, calendars) on the family's own Google account, and Apple Mail on a Mac for mail accounts with no cloud connector",
    "author": pub.get("author", {"name": "Sameer Modha"}),
    "repository": home,
    "license": pub.get("license", "MIT"),
    "keywords": ["google", "workspace", "mail", "mcp", "family"],
    "skills": skills,
    "hooks": {"SessionStart": [{"matcher": "", "hooks": [
        {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/home/hooks/session-start.sh"}]}]},
    "mcpServers": servers,
}
with open(fam / ".claude-plugin/plugin.json", "w") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
    f.write("\n")

skill = fam / "mise/skills/mise/SKILL.md"
text = skill.read_text()
# The skill names the ITV kit's tools: mit's since bds-jasuha (batterie's in a
# held-back pre-switch component).
text, n = re.subn(r"mcp__plugin_(?:mit|batterie)_mise__", f"mcp__plugin_{name}_mise__", text)
if n == 0:
    fails.append("mise skill names no mcp__plugin_mit_mise__ tool id to rewrite — its allowed-tools would not match this kit")
marker = ("[Planet Modha (planetmodha.com) — the family Google Workspace; an ITV (itv.com) "
          "mise, if also installed, acts on a different Workspace.] ")
text, m = re.subn(r"(?m)^description:\s*", lambda _: "description: " + marker, text, count=1)
if m != 1:
    fails.append("mise skill has no description: line to mark")
skill.write_text(text)

# mise's pyproject reads its version from .claude-plugin/plugin.json beside it,
# which this kit drops (above), so uv's editable build of the server died on
# every family machine from 2.0.2 (found 28 Sep, bds-vezafu follow-up). Pin the
# suite version statically instead of pointing hatch at the kit root, so the
# engine builds whatever directory it lands in.
pp = fam / "mise/pyproject.toml"
t = pp.read_text()
t2 = t.replace('dynamic = ["version"]', f'version = "{version}"', 1)
t2 = re.sub(r'\[tool\.hatch\.version\]\n(?:[^\[\n][^\n]*\n|\n)*?(?=\[)', "", t2, count=1)
if 'dynamic = ["version"]' in t2 or "[tool.hatch.version]" in t2 or f'version = "{version}"' not in t2:
    fails.append("mise/pyproject.toml — could not pin the version statically; the server would not build without the nested manifest")
pp.write_text(t2)
for pp in fam.rglob("pyproject.toml"):
    m = re.search(r'\[tool\.hatch\.version\][^\[]*?\bpath\s*=\s*"([^"]+)"', pp.read_text())
    if m and not (pp.parent / m.group(1)).is_file():
        fails.append(f"{pp.relative_to(fam)} takes its version from {m.group(1)}, which the kit does not ship — uv cannot build it")
for p in fam.rglob("*"):
    if p.is_file() and p.suffix in (".md", ".json", ".py", ".sh"):
        if re.search(r"mcp__plugin_(?:batterie|mit)_", p.read_text(errors="ignore")):
            fails.append(f"{p.relative_to(fam)} still names another kit's tool id")
for d in fam.rglob(".claude-plugin"):
    if d.parent != fam:
        fails.append(f"{d.relative_to(fam)} is a nested manifest dir — claude.ai's validator refuses a plugin.json below the plugin root")
for f in fails:
    print(f"FAIL: family — {f}", file=sys.stderr)
sys.exit(1 if fails else 0)
PYEOF

  python3 - "$FAMILY_OUT" "$FAMILY_NAME" <<'PYEOF'
import json, sys
out, name = sys.argv[1], sys.argv[2]
pj = json.load(open(f"{out}/plugins/{name}/.claude-plugin/plugin.json"))
manifest = {
    "$schema": "https://anthropic.com/claude-code/marketplace.schema.json",
    "name": name,
    "description": "The Planet Modha family's private kit: Google Workspace tools on the family's own Google account, and Apple Mail on a Mac",
    "owner": {"name": "Sameer Modha", "email": "sameer@modha.dev"},
    "plugins": [{"name": name, "displayName": pj["displayName"], "source": f"./plugins/{name}",
                 "description": pj["description"], "category": "integration",
                 "keywords": pj["keywords"]}],
}
with open(f"{out}/.claude-plugin/marketplace.json", "w") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
    f.write("\n")
PYEOF

  # The same guards as the public output, from the same code.
  check_manifest "$FAMILY_OUT"
  check_mcp_entrypoints "$FAMILY_OUT"
  check_skill_names "$FAMILY_KIT" || exit 1
  [ -x "$FAMILY_KIT/home/hooks/session-start.sh" ] || { echo "FAIL: family hook not executable" >&2; exit 1; }
  if [ -e "$FAMILY_KIT/mise/credentials.json" ]; then
    echo "FAIL: family kit still ships the bundled ITV client" >&2; exit 1
  fi
  fam_v=$(python3 -c "import json; print(json.load(open('$FAMILY_KIT/.claude-plugin/plugin.json'))['version'])")
  [ "$fam_v" = "$SUITE_VERSION" ] || { echo "FAIL: version skew — family kit $fam_v vs suite $SUITE_VERSION" >&2; exit 1; }
  echo "  OK $FAMILY_NAME ← plugins/$KIT/$MISE_COMP + family/ ($SUITE_VERSION, client: $(basename "$FAMILY_OAUTH_CLIENT"))"
else
  echo "  SKIP family marketplace '$FAMILY_NAME' — FAMILY_OAUTH_CLIENT not set (public-only run)"
fi

# No shipped uv project may fetch from a spm1001 git repo (bds-jasuha, E4): those
# repos are private, so a consumer's `uv run` would fail to resolve — and the
# build would still be green. repoint_uv_source checks the lock it rewrites;
# this checks every vendored lock and pyproject, whatever keyed the wheel.
git_srcs=$(grep -rlE 'git = "https://github\.com/spm1001/|git\+https://github\.com/spm1001/' \
  --include=uv.lock --include=pyproject.toml "$BATTERIE_DIR/plugins" \
  $( [ -n "${FAMILY_OAUTH_CLIENT:-}" ] && echo "$FAMILY_OUT" ) 2>/dev/null || true)
if [ -n "$git_srcs" ]; then
  echo "FAIL: shipped uv projects fetch from a private spm1001 git repo — ship the wheel instead:" >&2
  printf '  %s\n' $git_srcs >&2
  exit 1
fi

# Every uv path source in a shipped project must resolve INSIDE that project
# (mise-en-space-ripubi): mise's jeton is `jeton = { path = "jeton" }`, which
# works only because jeton/ is vendored with mise. A path pointing outside the
# vendored dir, or at something an exclude ate, would ship a plugin whose
# `uv run` cannot resolve while this build stays green.
bad_paths=$(python3 - "$BATTERIE_DIR/plugins" $( [ -n "${FAMILY_OAUTH_CLIENT:-}" ] && echo "$FAMILY_OUT" ) <<'PYEOF'
import os, sys, tomllib
from pathlib import Path
bad = []
for root in sys.argv[1:]:
    for pp in Path(root).rglob("pyproject.toml"):
        if ".venv" in pp.parts:
            continue
        srcs = tomllib.loads(pp.read_text()).get("tool", {}).get("uv", {}).get("sources", {})
        for name, spec in srcs.items():
            for s in (spec if isinstance(spec, list) else [spec]):
                if not isinstance(s, dict) or "path" not in s:
                    continue
                target = (pp.parent / s["path"]).resolve()
                inside = str(target).startswith(str(pp.parent.resolve()) + os.sep)
                # A folder target must still hold its project (an exclude
                # that ate jeton/pyproject.toml would leave the dir standing).
                if not inside or not target.exists() or (target.is_dir() and not (target / "pyproject.toml").is_file()):
                    bad.append(f"{pp}: {name} -> {s['path']}")
print("\n".join(bad))
PYEOF
) || { echo "FAIL: path-source guard crashed" >&2; exit 1; }
if [ -n "$bad_paths" ]; then
  echo "FAIL: shipped uv projects have path sources that do not resolve inside the vendored tree:" >&2
  printf '  %s\n' "$bad_paths" >&2
  exit 1
fi

SCAN_DIRS="$BATTERIE_DIR/plugins $BATTERIE_DIR/README.md $BATTERIE_DIR/.claude-plugin/marketplace.json"
[ -n "${FAMILY_OAUTH_CLIENT:-}" ] && SCAN_DIRS="$SCAN_DIRS $FAMILY_OUT"
uv run --quiet --script "$BATTERIE_DIR/leak-scan.py" $SCAN_DIRS || { echo "FAIL: leak scan" >&2; exit 1; }

# Invariant check 2 (warn only): vendored content not in the manifest is
# assembled-but-unpublished — probably an oversight, but listing it is a
# publishing decision for a human, not this script.
for d in "$BATTERIE_DIR"/plugins/*/; do
  name=$(basename "$d")
  python3 -c "
import json, sys
m = json.load(open('$BATTERIE_DIR/.claude-plugin/marketplace.json'))
sys.exit(0 if any(p.get('source') == './plugins/$name' for p in m['plugins']) else 1)
" || echo "  WARN $name vendored in plugins/ but absent from marketplace.json — unpublished"
done

# Version-ratchet laggards are QUARANTINED, not fatal: their vendored dirs
# were reverted to last-published in the loop, so the healthy plugins still
# publish this run. Emit the laggard list to a sentinel file; the final
# assemble.yml step fails the run RED (after commit/push) naming them —
# loud, but blast-radius-isolated, so one missed bump no longer wedges the
# whole bus (bds-pujaki 2026-06-17). The structural/husk guards above
# already exit hard; only the ratchet reaches here.
QUARANTINE_FILE="${ASSEMBLE_QUARANTINE_FILE:-/tmp/assemble-quarantine.txt}"
rm -f "$QUARANTINE_FILE"
if [ -n "$QUARANTINED" ]; then
  echo "" >&2
  echo "QUARANTINE: version-ratchet drift without a bump — reverted to last-published, healthy plugins still ship:" >&2
  printf "%b" "$RATCHET_FAILURES" >&2
  printf "%b" "$QUARANTINED" > "$QUARANTINE_FILE"
fi

echo "Done. Review with: git status"
