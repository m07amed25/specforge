---
description: "Run SpecForge (init | <feature> | fix <bug> | refactor <scope> | quick <task> | next | approve <id> | rework <id> <note> | cancel <id> | resume <id> | onboard | doctor | release | status)"
---

## User Input

```text
$ARGUMENTS
```

## Execution

This Spec Kit extension command delegates to the canonical cross-agent `specforge` skill bundled with this extension so there is a single source of truth across all coding agents.

1. Locate the bundled skill directory (check in order):
   - `.specify/extensions/specforge/skills/specforge/SKILL.md`
   - `.agents/skills/specforge/SKILL.md`
   - `~/.agents/skills/specforge/SKILL.md`
   - `skills/specforge/SKILL.md` (when running inside the SpecForge source repo)
2. Read that `SKILL.md` in full and execute its exact workflow for `$ARGUMENTS`, using the bundled scripts (`scripts/init_factory.py`, `scripts/board.py`, `scripts/validate_round.py`, `scripts/run_checks.py`, `scripts/serve_dashboard.py`) and portable role playbooks (`references/roles/*.md`) from the same `<SKILL_DIR>`.
3. Strictly enforce all invariants: sole writer of `factory/board.json` via `scripts/board.py`, auto-launch the live dashboard via `scripts/serve_dashboard.py --target . --ensure --json` (for `init`, active job runs, and `status` unless `--no-dashboard` or `config.dashboard.autoOpen == false`) and explicitly tell the user to open the returned dashboard link, Superpowers thinking discipline injection (`obra/superpowers` via `scripts/context_pack.py` and role playbooks, bounded by the SpecForge Boundary Adapter), pre-Spec-Kit feature review & user confirmation (`prompt-refiner` -> `refined-request.md` + `approve-gate --gate refine`) before native Spec Kit commands for feature tracks, root-cause-first bugfixes (`rca.md`), programmatic `WAIT FOR ALL` barrier via `board.py record-round --check-freshness`, programmatic check/secret/protected-path/merge guardrails via `run_checks.py`, bounded rework with conflict precedence, independent approver verification + `validate_round.py --validate-decision --check-freshness`, and clean Git branch/worktree/merge or PR delivery safety.
