# Trousse — Instruction Shard

Auto-loaded via `~/.claude/rules/trousse.md`.

## Skill Loading

- When writing or editing a SKILL.md, invoke `Skill(skill-forge)` first — it has the quality framework and lint criteria.
- When making a repo public, run skill-forge's sharing scan first (`references/sharing-scan.md`) — it checks for leaked secrets and sensitive content.

## Isolated Claude

- **Context isolation:** skill-forge's probe mode (`references/probe.md`; engine `scripts/ardoise.sh` in trousse, and the `fresh` skill until Dec 2026). Interactive (default) or print (`-p`). No containers needed.
- **Security/VM isolation:** Apple Container CLI. See skill-forge's `references/apple-containers.md`.
