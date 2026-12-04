---
description: "Run the Spec Kit visual software factory (<feature> | next | approve <job-id> | rework <job-id> <note> | status)"
---

## User Input

```text
$ARGUMENTS
```

## Execution

This Spec Kit extension command delegates to the canonical cross-agent `factory` skill bundled with this extension so there is a single source of truth across all coding agents.

1. Locate the bundled skill directory (check in order):
   - `.specify/extensions/factory/skills/factory/SKILL.md`
   - `.agents/skills/factory/SKILL.md`
   - `~/.agents/skills/factory/SKILL.md`
   - `skills/factory/SKILL.md` (when running inside the factory source repo)
2. Read that `SKILL.md` in full and execute its exact workflow for `$ARGUMENTS`, using the bundled scripts (`scripts/init_factory.py`, `scripts/board.py`, and `scripts/validate_round.py`) and portable role playbooks (`references/roles/*.md`) from the same `<SKILL_DIR>`.
3. Strictly enforce all invariants: sole writer of `factory/board.json` via `scripts/board.py`, native Spec Kit commands, programmatic `WAIT FOR ALL` barrier via `board.py record-round --check-freshness`, bounded rework with conflict precedence, independent approver check verification + `validate_round.py --validate-decision`, and clean Git branch/worktree/merge safety.
