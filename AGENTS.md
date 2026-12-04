# AGENTS.md — Universal Agent Instructions

This repository is a **cross-agent Spec Kit–Powered Visual Software Factory** packaged simultaneously as:
1. **Open Agent Skill (`agentskills.io` / `npx skills`)**: `skills/factory/` (canonical single source of truth).
2. **GitHub Spec Kit Extension (`specify extension add`)**: `extension.yml` + `commands/`.
3. **Working Local Factory Instance**: `factory/`, `.specify/`, and `.claude/`.

## Canonical Architecture

- `skills/factory/SKILL.md` — Agent-agnostic orchestrator skill (auto-adapts to Claude Code, Antigravity, Codex, Cursor, Gemini CLI, Copilot, OpenCode, etc.).
- `skills/factory/references/roles/*.md` — 7 portable role playbooks (`spec-coordinator`, `builder`, `reviewer-security`, `reviewer-ux`, `reviewer-ui`, `reviewer-code`, `approver`).
- `skills/factory/references/board-schema.md` — Canonical `factory/board.json` state machine and recovery rules.
- `skills/factory/scripts/init_factory.py` — Zero-dependency Python 3 bootstrapper that scaffolds `factory/` in any target repository and detects Git + Spec Kit settings.
- `skills/factory/scripts/validate_round.py` — Zero-dependency Python 3 `WAIT FOR ALL` review barrier validator.
- `skills/factory/assets/` — Self-contained `dashboard.html`, `board.json`, `backlog.md`, `constitution.md`, and `README.md` templates.
- `extension.yml` + `commands/` — GitHub Spec Kit extension wrapping `skills/factory/` for all 30+ Spec Kit agent integrations.

## Non-Negotiable Factory Rules

1. **Sole Board Writer**: Only the orchestrator writes `factory/board.json` (UTF-8 without BOM, atomic replace).
2. **Native Spec Kit Only**: Never replace or duplicate Spec Kit artifacts (`specs/<job-id>/`). Auto-detect command separator (`-` vs `.`) and script type (`ps`/`sh`/`py`) from `.specify/integration.json`.
3. **Programmatic WAIT FOR ALL**: Run `validate_round.py` after every review round before transitioning to rework, approval, or `needs-human`.
4. **Bounded Rework**: Maximum 2 review rounds; escalate to `needs-human` if Round 2 still has `CHANGES`.
5. **Git Safety**: Never overwrite uncommitted user work, never force-push, never assume `main` (always detect default branch dynamically), and never merge without `APPROVE` or explicit human risk confirmation.

## Keeping Files in Sync

When updating the dashboard or factory workflow:
- Keep `skills/factory/assets/dashboard.html` and `factory/dashboard.html` identical.
- Validate with Python 3 and Node.js (`init_factory.py --check-only`, `validate_round.py`, `node --check` on inline dashboard script).
