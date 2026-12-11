# Frontend-Gated Impeccable Setup in `/specforge init` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gate Impeccable (`pbakaus/impeccable`) installation, `.impeccable.md` scaffolding, and `/impeccable init` in SpecForge's `init` phase behind frontend/UI detection + interactive user project-type confirmation.

**Architecture:** `init_factory.py` adds deterministic, zero-dependency `detect_frontend_info(target)` scanning root and common monorepo directories for web, mobile, and desktop UI signals (excluding SpecForge's own `factory/` and `skills/specforge/assets/`). `DEFAULT_IMPECCABLE` adds `onlyForFrontend: True`, and CLI adds `--force-impeccable` for greenfield frontend opt-in. Workflow K (`skills/specforge/SKILL.md`) and `commands/speckit.specforge.init.md` ask the user to confirm the project type (pre-seeded with `frontend.kinds`/`signals`), persist the choice to `factory/config.json`, and run `--install-impeccable --force-impeccable` + `/impeccable init` only for frontend/UI projects.

**Tech Stack:** Python 3.9+ (stdlib only), `unittest`, Markdown skill/command specs.

**Spec:** `docs/superpowers/specs/2026-12-11-frontend-gated-impeccable-init-design.md`

## Global Constraints
- Zero external Python dependencies in `skills/specforge/scripts/init_factory.py` (stdlib only, Python 3.9+, cross-platform).
- Default `init_factory.py` invocation remains offline-safe (no network calls unless `--install-impeccable` is passed).
- `factory/dashboard.html` and `skills/specforge/assets/` must never cause false-positive frontend detection on backend repos.
- Existing `factory/config.json` keys (`impeccable.enabled`, `autoScaffold`, `contextFile`, `requireForUi`) remain backwards-compatible.
- All template sync pairs and `check_integrity.py` checks must pass.

## Review Focus
- `factory/dashboard.html` present in a pure Python/Go/Node backend repo must NOT trigger `frontend.detected == True`.
- Malformed or unreadable `package.json` / `pubspec.yaml` must never crash `detect_frontend_info()`.
- Monorepo layout (`apps/web/package.json` with `next` or `mobile/pubspec.yaml` with `flutter`) must detect `frontend.detected == True` with accurate `kinds` and `signals`.
- Greenfield frontend repo (no UI files yet) with `--install-impeccable --force-impeccable` must scaffold `.impeccable.md` and run `install_impeccable`.
- Pure backend repo with `--install-impeccable` (without `--force-impeccable`) must skip installing Impeccable cleanly with `ok: True` and `skipped: True` rather than failing or polluting the repo.

---

### Task 1: Add `detect_frontend_info()` and frontend-gated Impeccable logic to `init_factory.py`

**Files:**
- Modify: `skills/specforge/scripts/init_factory.py`
- Test: `tests/test_init_factory.py`

**Interfaces:**
- Produces:
  - `detect_frontend_info(target: Path) -> dict` returning `{"detected": bool, "kinds": list[str], "signals": list[str]}`
  - `DEFAULT_IMPECCABLE["onlyForFrontend"] = True`
  - `detect_impeccable_info(target, config_info, home_dir=None, frontend_info=None) -> dict` including `"applicable": bool`, `"onlyForFrontend": bool`, `"frontendDetected": bool`
  - CLI flag `--force-impeccable`
  - Top-level `"frontend": frontend_info` in `init_factory.py` JSON output.

- [ ] **Step 1: Add failing unit tests in `tests/test_init_factory.py`** covering:
  - Backend-only repo (even with `factory/dashboard.html`) → `frontend.detected == False`, `.impeccable.md` NOT scaffolded, `--prereqs` shows `[INFO]` for Impeccable, `--install-impeccable` (without `--force-impeccable`) skips install.
  - Web frontend repo (`package.json` with `react`/`vite`/etc.) → `frontend.detected == True`, `"web"` in `kinds`, `.impeccable.md` scaffolded cleanly without `dirtyUserFiles`.
  - Mobile repo (`pubspec.yaml` with `flutter`, or `package.json` with `react-native`/`expo`, or `AndroidManifest.xml`, or `*.xcodeproj`) → `frontend.detected == True`, `"mobile"` in `kinds`.
  - Desktop GUI repo (`package.json` with `electron`, or `src-tauri/tauri.conf.json`) → `frontend.detected == True`, `"desktop"` in `kinds`.
  - Monorepo (`apps/web/package.json` with `next`) → `frontend.detected == True`, `"web"` in `kinds`.
  - Greenfield override (`--force-impeccable` or `impeccable.onlyForFrontend: false`) → scaffolds `.impeccable.md` and applies Impeccable even with no frontend files.
  - Malformed `package.json` handled safely without exception.
- [ ] **Step 2: Run `python -m unittest tests/test_init_factory.py -v`** to verify new tests fail.
- [ ] **Step 3: Implement `detect_frontend_info()`, `onlyForFrontend`, `--force-impeccable`, and updated `detect_impeccable_info()` / `detect_prerequisites()` / `run_doctor()` / `main()` in `skills/specforge/scripts/init_factory.py`**.
- [ ] **Step 4: Run `python -m unittest tests/test_init_factory.py -v`** and verify all tests pass.

---

### Task 2: Update `/specforge init` workflow, command, and schema docs to ask user project type and gate Impeccable

**Files:**
- Modify: `skills/specforge/SKILL.md` (Workflow K & Pre-Flight)
- Modify: `commands/speckit.specforge.init.md`
- Modify: `skills/specforge/references/board-schema.md`
- Modify: `README.md`

**Interfaces:**
- Documents interactive project-type question in `/specforge init` (using `frontend.detected` / `frontend.kinds` / `frontend.signals` as a suggested default).
- Documents running `--install-impeccable --force-impeccable` + `/impeccable init` only when the user confirms a frontend/UI project (web, mobile, desktop, full-stack), and persisting `impeccable.enabled` + `onlyForFrontend` to `factory/config.json`.

- [ ] **Step 1: Update `skills/specforge/SKILL.md`**, `commands/speckit.specforge.init.md`, `skills/specforge/references/board-schema.md`, and `README.md`.
- [ ] **Step 2: Run full verification suite**:
  - `python -m unittest discover -s tests -v`
  - `python skills/specforge/scripts/check_integrity.py --root .`
  - `python skills/specforge/scripts/init_factory.py --target . --check-only --doctor --prereqs`
