# AGENTS.md — Universal Agent Instructions

This repository is **SpecForge** — a **cross-agent Full-SDLC Spec Kit–Powered Visual Software Factory** packaged simultaneously as:
1. **Open Agent Skill (`agentskills.io` / `npx skills`)**: `skills/specforge/` (canonical single source of truth — invoked as `/specforge`).
2. **GitHub Spec Kit Extension (`specify extension add`)**: `extension.yml` + `commands/`.
3. **Working Local Factory Instance**: `factory/`, `.specify/`, and `.claude/`.

## Canonical Architecture

- `skills/specforge/SKILL.md` — Agent-agnostic full-SDLC orchestrator skill (`/specforge`: `feature`, `fix`, `refactor`, `quick`, `next`, `approve`, `rework`, `cancel`, `resume`, `onboard`/`doctor`, `release`, `status`).
- `skills/specforge/references/roles/*.md` — 13 portable role playbooks (`prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, `reviewer-security`, `reviewer-ux`, `reviewer-ui`, `reviewer-code`, `reviewer-qa`, `reviewer-perf`, `reviewer-data`, `reviewer-devops`, `approver`).
- `skills/specforge/references/board-schema.md` — Canonical `factory/board.json` state machine, `factory/config.json` schema (`roles`, `profiles`, `checks`, `protectedPaths`, `deliveryMode`), and recovery rules.
- `skills/specforge/scripts/init_factory.py` — Zero-dependency Python 3 bootstrapper, Spec Kit / Git / stack / `obra/superpowers` (`--install-superpowers`) / `pbakaus/impeccable` detector, `config.json` validator, and `--doctor` Agent Readiness scorer.
- `skills/specforge/scripts/board.py` — Zero-dependency Python 3 sole-writer CLI for atomic `factory/board.json` transitions, worktree resolution, job profiles, checks/review/decision gates, PR tracking, cancellation, backlog management, changelog generation, and on-disk recovery.
- `skills/specforge/scripts/validate_round.py` — Zero-dependency Python 3 `WAIT FOR ALL` anti-rubber-stamp review barrier, `refined-request.md` validator (`--validate-refined-request`), and `decision.md` validator (branch/worktree-aware `--check-freshness`, `--validate-decision`).
- `skills/specforge/scripts/blast_radius.py` — Zero-dependency Python 3 deterministic blast-radius risk scorer (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in analyzer, public signature change detector, specialist auto-role router, and Spec-to-Code Traceability Matrix builder.
- `skills/specforge/scripts/verify_rules.py` — Zero-dependency Python 3 deterministic diff-aware coverage (LCOV/Cobertura), bugfix Red-to-Green TDD evidence verifier, architectural boundary & dependency rules checker, and live UI/API runtime smoke-check runner.
- `skills/specforge/scripts/run_checks.py` — Zero-dependency Python 3 deterministic verification runner, hardcoded secret scanner, protected-path guardrail, blast-radius & traceability analyzer, architecture/coverage/TDD/runtime verifier, and non-destructive `git merge-tree` conflict dry-run (`checks.json` + `checks.md`).
- `skills/specforge/scripts/serve_dashboard.py` — Zero-dependency localhost HTTP server for `dashboard.html` with transparent worktree artifact resolution and read-only `/api/diff/<job-id>`.
- `skills/specforge/scripts/check_integrity.py` — Repository integrity checker (template sync, Python script compilation, `node --check` on dashboard JS, board JSON schema, all 13 role contracts).
- `skills/specforge/scripts/mutate.py` — Zero-dependency Python 3 diff-scoped mutation-testing engine (comparison/arithmetic/boolean operator swaps on added/modified non-test lines; restores bytes on timeout/error; enforces minDiffMutationScore).
- `skills/specforge/scripts/context_pack.py` — Zero-dependency Python 3 role-scoped context packer (`factory/jobs/<id>/context/`, AST/regex symbol map + 1-hop reverse-import callers, lessons matching, blind-review + holdout enforcement, and budget-capped `obra/superpowers` Thinking Protocol injection for all roles via `--roles` / `--all-roles`).
- `skills/specforge/scripts/supply_chain.py` — Zero-dependency Python 3 supply-chain lockfile/CVE audit gate, database migration DDL hazard/rollback/dry-run checker, and OpenAPI/GraphQL/Protobuf breaking-contract detector.
- `skills/specforge/scripts/pr_loop.py` — Zero-dependency Python 3 post-push PR/CI status triage (`ci-triage.json`/`md` with `<untrusted-ci-log>` fences), non-force-push safe base-branch merge-sync, and `board.json` PR advancement.
- `skills/specforge/assets/` — Self-contained `dashboard.html`, `board.json`, `backlog.md`, `lessons.md`, `constitution.md`, and `README.md` templates.
- `extension.yml` + `commands/` — GitHub Spec Kit extension wrapping `skills/specforge/` for all 30+ Spec Kit agent integrations.
- `tests/` + `.github/workflows/ci.yml` — Zero-dependency `unittest` suite and cross-OS CI verification.

## Non-Negotiable Factory Rules

1. **Sole Board Writer (Programmatic)**: Only the orchestrator writes `factory/board.json`, using `skills/specforge/scripts/board.py` (UTF-8 without BOM, atomic replace, transition & `start-round` guards).
2. **Track-Appropriate Upfront Rigor**: Feature tracks run `prompt-refiner` first (`refined-request.md` + user confirmation gate `refine`) before native Spec Kit (`specs/<job-id>/`); bugfixes use root-cause-first `rca.md` + failing regression tests; refactors establish characterization tests first.
3. **Programmatic WAIT FOR ALL, Checks & Approval Gates**: Run `run_checks.py`, `board.py record-round --check-freshness`, and `validate_round.py --validate-decision --check-freshness`.
4. **Bounded Rework, Conflict Precedence & Lessons Memory**: Respect profile/config `maxRounds`, resolve reviewer disagreements in `config.conflictPrecedence` order (`Constitution > Security > Spec > Code > UX > UI`), and capture recurring rework lessons in `factory/lessons.md`.
5. **Git Safety & Clean Delivery**: Never overwrite uncommitted user work (`dirtyUserFiles`), never force-push, never assume `main`, support both `deliveryMode: "local"` (`--no-ff` merge) and `deliveryMode: "pr"`, commit job reports on `factory/<job-id>`, and commit `factory/board.json` + `factory/backlog.md` + `factory/lessons.md` on `<DEFAULT_BRANCH>` after merge.

## Keeping Files in Sync & Verification

When updating templates or factory workflow:
- Keep these four pairs byte-identical (enforced by `check_integrity.py`):
  - `skills/specforge/assets/dashboard.html` == `factory/dashboard.html`
  - `skills/specforge/assets/README.md` == `factory/README.md`
  - `skills/specforge/assets/lessons.md` == `factory/lessons.md`
  - `skills/specforge/assets/constitution.md` == `.specify/memory/constitution.md`
- Run the full verification suite:
  ```bash
  python -m unittest discover -s tests -v
  python skills/specforge/scripts/check_integrity.py --root .
  python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
  ```
