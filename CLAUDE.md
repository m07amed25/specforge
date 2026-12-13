# CLAUDE.md — Claude Code Guide

Read [`AGENTS.md`](AGENTS.md) first for the full repository architecture, non-negotiable factory rules, template sync pairs, and verification commands.

## Claude Code–Specific Setup

- **Skill entry point:** `.claude/skills/specforge/SKILL.md` is a thin wrapper delegating to the canonical `skills/specforge/SKILL.md`.
- **Subagents:** `.claude/agents/` defines specialized Claude Code subagents (`prompt-refiner`, `spec-coordinator`, `builder`, `reviewer-*`, `approver`).
- **Native Spec Kit skills:** `.claude/skills/speckit-*/SKILL.md` are installed via `specify init`.

## Quick Verification

```bash
python -m unittest discover -s tests -v
python skills/specforge/scripts/check_integrity.py --root .
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```

## Additional Engines

- `skills/specforge/scripts/mutate.py` runs diff-scoped mutation testing.
- `skills/specforge/scripts/context_pack.py` generates role-scoped context packs (including `obra/superpowers` Thinking Protocol injection for all roles via `--roles` / `--all-roles`).
