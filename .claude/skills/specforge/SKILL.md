---
name: "specforge"
description: "SpecForge — Cross-Agent Full-SDLC Spec Kit Visual Software Factory orchestrator (thin Claude Code wrapper delegating to canonical skills/specforge/SKILL.md)."
argument-hint: "<feature> | fix <bug> | refactor <scope> | quick <task> | next | approve <id> | rework <id> <note> | cancel <id> [reason] | resume <id> | onboard | doctor | release [since] | status"
compatibility: "Requires Git, Python 3, and GitHub Spec Kit (.specify/ initialized in the target repository for full SDD features)"
user-invocable: true
disable-model-invocation: false
---

# `/specforge` — SpecForge Orchestrator (Claude Code Wrapper)

This skill is a thin Claude Code entry point that delegates directly to the canonical cross-agent skill in `skills/specforge/SKILL.md` so there is a **single source of truth** across all coding agents.

## Execution

1. Locate the canonical skill file (check in order):
   - `skills/specforge/SKILL.md`
   - `.agents/skills/specforge/SKILL.md`
   - `~/.agents/skills/specforge/SKILL.md`
   - `.specify/extensions/specforge/skills/specforge/SKILL.md`
2. Read that `SKILL.md` in full and execute its exact workflow for `$ARGUMENTS`, using the scripts in `<SKILL_DIR>/scripts/` (`init_factory.py`, `board.py`, `validate_round.py`, `run_checks.py`, `serve_dashboard.py`) and the role playbooks in `<SKILL_DIR>/references/roles/` (or local `.claude/agents/*.md` subagents when invoking Claude Code's `Agent` + `SendMessage` tools).
3. Strictly enforce every invariant defined in `skills/specforge/SKILL.md`:
   - Sole board writer via `scripts/board.py` (atomic UTF-8 no-BOM writes, state-machine guards, worktree resolution)
   - Native GitHub Spec Kit commands for feature tracks; root-cause-first `rca.md` for bugfix tracks; behavior-preserving characterization for refactor tracks
   - Programmatic `WAIT FOR ALL` anti-rubber-stamp barrier via `scripts/board.py record-round --check-freshness`
   - Deterministic verification checks, secret scanner, protected-path guardrail, and merge dry-run via `scripts/run_checks.py`
   - Bounded rework with reviewer conflict precedence and institutional memory in `factory/lessons.md`
   - Independent check execution by `approver` + `validate_round.py --validate-decision --check-freshness`
   - Clean Git branch/worktree/merge or Pull Request (`deliveryMode: "pr"`) delivery safety
