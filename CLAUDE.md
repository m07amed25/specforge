# CLAUDE.md — Repository & Software Factory Guide

See [`AGENTS.md`](AGENTS.md) for universal cross-agent instructions and package structure (`skills/factory/` + `extension.yml`). This repository hosts **SpecForge v3** — a **Full-SDLC Spec Kit–Powered Visual Software Factory** usable across any coding agent as an Open Agent Skill (`npx skills`), a GitHub Spec Kit extension (`specify extension add`), or locally via Claude Code.

## Repository Layout

- `.claude/skills/factory/SKILL.md` — Thin Claude Code wrapper delegating to canonical `skills/factory/SKILL.md` (single source of truth).
- `skills/factory/scripts/` — Zero-dependency Python 3 CLIs: `init_factory.py`, `board.py`, `validate_round.py`, `run_checks.py`, `serve_dashboard.py`, and `check_integrity.py`.
- `skills/factory/references/roles/` — 12 portable role playbooks (core delivery + 4 default reviewers + 4 plug-in specialists: `qa`, `perf`, `data`, `devops` + `bug-investigator`).
- `.claude/skills/speckit-*/SKILL.md` — Native GitHub Spec Kit v1.4.3 skills installed via `specify init`.
- `.claude/agents/` — Specialized Claude Code subagents.
- `.specify/` — Spec Kit v1.4.3 templates, scripts, and project constitution (`.specify/memory/constitution.md`).
- `specs/<job-id>/` — Canonical Spec Kit feature artifacts (`spec.md`, `plan.md`, `tasks.md`, `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `checklists/`).
- `factory/` — Durable factory state (`board.json`), backlog (`backlog.md`), institutional lessons (`lessons.md`), optional `config.json`, self-contained dashboard (`dashboard.html`), docs (`README.md`), and per-job reports (`jobs/<job-id>/`).
- `tests/` — Zero-dependency Python `unittest` suite covering all factory scripts and repository integrity.

## Factory Rules (Non-Negotiable)

1. **Sole Board Writer**: Only the `/factory` orchestrator modifies `factory/board.json`, via `skills/factory/scripts/board.py`.
2. **Track Discipline**: Full features run native Spec Kit (`specs/<job-id>/`); bugfixes (`/factory fix`) isolate root cause in `rca.md` and write a failing regression test first; refactors (`/factory refactor`) establish characterization tests first.
3. **Programmatic Gates**: Enforce `run_checks.py` (checks + secret scan + protected paths + merge dry-run), `board.py record-round --check-freshness` (WAIT FOR ALL barrier), and `validate_round.py --validate-decision --check-freshness`.
4. **Bounded Rework & Lessons**: Respect profile/config `maxRounds`, resume `builder-<job-id>` on rework, and record recurring lessons in `factory/lessons.md`.
5. **Git Safety & Flexible Delivery**: Never discard uncommitted user changes, never force-push, never assume `main`, and support both `local` (`--no-ff` merge) and `pr` (`pr-body.md` + `gh`/`glab`) delivery modes.

## Environment & Validation Commands

- **Factory Integrity & Tests**:
  - `python -m unittest discover -s tests -v`
  - `python skills/factory/scripts/check_integrity.py --root .`
  - `python skills/factory/scripts/init_factory.py --target . --check-only --doctor`
- **Live Dashboard**:
  - `python skills/factory/scripts/serve_dashboard.py --target .` (serves from repo root with worktree artifact resolution & live Git diff)
  - Or `python -m http.server` -> `http://localhost:8000/factory/dashboard.html`
