---
name: "factory"
description: "SpecForge — Cross-Agent Spec Kit Visual Software Factory orchestrator (thin Claude Code wrapper delegating to canonical skills/factory/SKILL.md)."
argument-hint: "<feature description> | next | approve <job-id> | rework <job-id> <note> | status"
compatibility: "Requires Git, Python 3, and GitHub Spec Kit (.specify/ initialized in the target repository)"
user-invocable: true
disable-model-invocation: false
---

# `/factory` — SpecForge Orchestrator (Claude Code Wrapper)

This skill is a thin Claude Code entry point that delegates directly to the canonical cross-agent skill in `skills/factory/SKILL.md` so there is a **single source of truth** across all coding agents.

## Execution

1. Locate the canonical skill file (check in order):
   - `skills/factory/SKILL.md`
   - `.agents/skills/factory/SKILL.md`
   - `~/.agents/skills/factory/SKILL.md`
   - `.specify/extensions/factory/skills/factory/SKILL.md`
2. Read that `SKILL.md` in full and execute its exact workflow for `$ARGUMENTS`, using the scripts in `<SKILL_DIR>/scripts/` (`init_factory.py`, `board.py`, `validate_round.py`) and the role playbooks in `<SKILL_DIR>/references/roles/` (or local `.claude/agents/*.md` subagents when invoking Claude Code's `Agent` + `SendMessage` tools).
3. Strictly enforce every invariant defined in `skills/factory/SKILL.md`:
   - Sole board writer via `scripts/board.py` (atomic UTF-8 no-BOM writes, state-machine guards)
   - Native GitHub Spec Kit commands only (auto-detected from `.specify/integration.json`)
   - Programmatic `WAIT FOR ALL` anti-rubber-stamp barrier via `scripts/board.py record-round --check-freshness`
   - Bounded rework (`config.maxRounds`, default 2) with reviewer conflict precedence
   - Independent check execution by `approver` + `validate_round.py --validate-decision`
   - Clean Git commit & worktree isolation policy
