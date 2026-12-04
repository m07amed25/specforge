# AGENTS.md — Universal Agent Instructions

This repository is a **cross-agent Spec Kit–Powered Visual Software Factory** packaged simultaneously as:
1. **Open Agent Skill (`agentskills.io` / `npx skills`)**: `skills/factory/` (canonical single source of truth).
2. **GitHub Spec Kit Extension (`specify extension add`)**: `extension.yml` + `commands/`.
3. **Working Local Factory Instance**: `factory/`, `.specify/`, and `.claude/`.

## Canonical Architecture

- `skills/factory/SKILL.md` — Agent-agnostic orchestrator skill (auto-adapts to Claude Code, Antigravity, Codex, Cursor, Gemini CLI, Copilot, OpenCode, etc.).
- `skills/factory/references/roles/*.md` — 7 portable role playbooks (`spec-coordinator`, `builder`, `reviewer-security`, `reviewer-ux`, `reviewer-ui`, `reviewer-code`, `approver`).
- `skills/factory/references/board-schema.md` — Canonical `factory/board.json` state machine, optional `factory/config.json` schema, and recovery rules.
- `skills/factory/scripts/init_factory.py` — Zero-dependency Python 3 bootstrapper that scaffolds `factory/`, separates `dirtyUserFiles` from `dirtyFactoryFiles`, detects Git + Spec Kit settings, and loads optional `factory/config.json`.
- `skills/factory/scripts/board.py` — Zero-dependency Python 3 sole-writer CLI for atomic `factory/board.json` transitions, collision-free ID allocation, stage history, commit/task metrics, backlog completion, and on-disk recovery.
- `skills/factory/scripts/validate_round.py` — Zero-dependency Python 3 `WAIT FOR ALL` anti-rubber-stamp review barrier and `decision.md` validator (`--check-freshness`, `--validate-decision`).
- `skills/factory/scripts/check_integrity.py` — Repository integrity checker (template sync, `node --check` on dashboard JS, board JSON schema, role contracts).
- `skills/factory/assets/` — Self-contained `dashboard.html`, `board.json`, `backlog.md`, `constitution.md`, and `README.md` templates.
- `extension.yml` + `commands/` — GitHub Spec Kit extension wrapping `skills/factory/` for all 30+ Spec Kit agent integrations.
- `tests/` + `.github/workflows/ci.yml` — Zero-dependency `unittest` suite and cross-OS CI verification.

## Non-Negotiable Factory Rules

1. **Sole Board Writer (Programmatic)**: Only the orchestrator writes `factory/board.json`, using `skills/factory/scripts/board.py` (UTF-8 without BOM, atomic replace, transition guards).
2. **Native Spec Kit Only**: Never replace or duplicate Spec Kit artifacts (`specs/<job-id>/`). Auto-detect command separator (`-` vs `.`) and script type (`ps`/`sh`/`py`) from `.specify/integration.json`.
3. **Programmatic WAIT FOR ALL & Approval Gates**: Run `board.py record-round --check-freshness` after every review round and `validate_round.py --validate-decision` after approval.
4. **Bounded Rework & Conflict Precedence**: Respect `config.maxRounds` (default 2) and resolve reviewer disagreements in `config.conflictPrecedence` order (`Constitution > Security > Spec > Code > UX > UI`).
5. **Git Safety & Clean Commits**: Never overwrite uncommitted user work (`dirtyUserFiles`), never force-push, never assume `main`, commit job reports on `factory/<job-id>` before merge, and commit `factory/board.json` + `factory/backlog.md` on `<DEFAULT_BRANCH>` after merge.

## Keeping Files in Sync & Verification

When updating the dashboard, constitution, or factory workflow:
- Keep `skills/factory/assets/dashboard.html` == `factory/dashboard.html`, `skills/factory/assets/README.md` == `factory/README.md`, and `skills/factory/assets/constitution.md` == `.specify/memory/constitution.md`.
- Run the full verification suite:
  ```bash
  python -m unittest discover -s tests -v
  python skills/factory/scripts/check_integrity.py --root .
  python skills/factory/scripts/init_factory.py --target . --check-only
  ```
