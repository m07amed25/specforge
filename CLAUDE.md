# CLAUDE.md — Repository & Software Factory Guide

See [`AGENTS.md`](AGENTS.md) for universal cross-agent instructions and package structure (`skills/factory/` + `extension.yml`). This repository hosts a **Spec Kit–Powered Visual Software Factory** usable across any coding agent as an Open Agent Skill (`npx skills`), a GitHub Spec Kit extension (`specify extension add`), or locally via Claude Code.

## Repository Layout

- `.claude/skills/factory/SKILL.md` — Thin Claude Code wrapper delegating to canonical `skills/factory/SKILL.md` (single source of truth).
- `skills/factory/scripts/` — Zero-dependency Python 3 CLIs: `init_factory.py`, `board.py`, `validate_round.py`, and `check_integrity.py`.
- `.claude/skills/speckit-*/SKILL.md` — Native GitHub Spec Kit v1.4.3 skills installed via `specify init`.
- `.claude/agents/` — Specialized subagents (`spec-coordinator`, `builder`, `reviewer-security`, `reviewer-ux`, `reviewer-ui`, `reviewer-code`, `approver`).
- `.specify/` — Spec Kit v1.4.3 templates, PowerShell scripts (`.specify/scripts/powershell/`), and project constitution (`.specify/memory/constitution.md`).
- `specs/<job-id>/` — Canonical Spec Kit feature artifacts (`spec.md`, `plan.md`, `tasks.md`, `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `checklists/`). Created on demand per feature.
- `factory/` — Durable factory state (`board.json`), backlog (`backlog.md`), optional `config.json`, self-contained dashboard (`dashboard.html`), docs (`README.md`), and per-job orchestration reports (`jobs/<job-id>/`).
- `tests/` — Zero-dependency Python `unittest` suite covering all factory scripts and repository integrity.

## Installed GitHub Spec Kit Integration

- **CLI Version**: `specify-cli` 1.4.3 (`--integration claude`, `--script ps`).
- **Command Invocation Syntax**: Hyphenated Claude Code skills (configured in `.specify/integration.json` with `invoke_separator: "-"`):
  - `/speckit-constitution`
  - `/speckit-specify`
  - `/speckit-clarify`
  - `/speckit-plan`
  - `/speckit-checklist`
  - `/speckit-tasks`
  - `/speckit-analyze`
  - `/speckit-implement`
- **Feature Context Resolution**: Spec Kit v1.4.3 resolves the active feature directory via `SPECIFY_FEATURE_DIRECTORY` (env var) or `.specify/feature.json` (gitignored). Git branch names (`factory/<job-id>`) are decoupled from `specs/<job-id>/`.

## Factory Rules (Non-Negotiable)

1. **Sole Board Writer**: Only the `/factory` orchestrator modifies `factory/board.json`. Subagents MUST NEVER edit `factory/board.json`.
2. **No Duplicate SDD Artifacts**: Canonical specifications, plans, and tasks live exclusively in `specs/<job-id>/`. Do not copy them into `factory/jobs/<job-id>/`.
3. **Strict Review Synchronization (WAIT FOR ALL)**: All four reviewers (`security`, `ux`, `ui`, `code`) run in parallel and must all produce valid `VERDICT: PASS` or `VERDICT: CHANGES` files before any transition.
4. **Bounded Rework**: Maximum **2** review rounds. On rework, resume the same named builder (`builder-<job-id>`) via `SendMessage`. After round 2 fails, transition to `needs-human`.
5. **Git Safety**: Never discard uncommitted user changes, never force-push, never assume `main` (always detect default branch dynamically), and never merge without approver `APPROVE` (or explicit human confirmation via `/factory approve <job-id>`).

## Environment & Validation Commands

- **OS / Shell**: Windows / PowerShell (Python 3.12, Node.js, Git, and `specify` CLI available).
- **Repository Checks**: Because application code may be added over time via `/factory`, agents MUST inspect the repo root before running checks (e.g., `package.json` scripts, `pyproject.toml`/`pytest`, `go.mod`/`go test`, etc.) and run whatever test, lint, type-check, and build commands exist.
- **Factory Integrity Checks**:
  - Run `python -m unittest discover -s tests -v`
  - Run `python skills/factory/scripts/check_integrity.py --root .` (validates template sync, `board.json`, role contracts, and `node --check` on inline dashboard JS)
  - Serve dashboard from repo root (`python -m http.server` -> `http://localhost:8000/factory/dashboard.html`) or from `factory/` (`cd factory && python -m http.server`).
