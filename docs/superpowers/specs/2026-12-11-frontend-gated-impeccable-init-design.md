# Frontend-Gated Impeccable Setup in `/specforge init`

**Date:** 2026-12-11
**Status:** Approved

## Intent & Why
SpecForge's `init` phase should only install `pbakaus/impeccable`, scaffold `.impeccable.md`, and run `/impeccable init` when the project actually has a UI/frontend surface (web, mobile, desktop GUI, or full-stack). Backend-only, CLI, library, and infrastructure repos should skip Impeccable cleanly without unwanted files, installs, or prerequisite warnings. Because greenfield or mixed repos cannot always be classified reliably from files alone, `/specforge init` should ask the user to confirm the project type (pre-seeded with auto-detected signals when present).

## Goals
- Detect existing frontend/UI signals deterministically in `init_factory.py` (web, mobile, desktop GUI; root + common monorepo subdirs) while excluding SpecForge's own `factory/` and `skills/specforge/assets/` files.
- During `/specforge init` (Workflow K & `commands/speckit.specforge.init.md`), ask the user to confirm the project type (Frontend/Web, Mobile, Desktop UI, Full-Stack, or Backend/CLI/Library/Other) using auto-detection as a hint, unless already configured in `factory/config.json`.
- Only scaffold `.impeccable.md`, install `pbakaus/impeccable` (`--install-impeccable`), and execute `/impeccable init` when the project is a UI/frontend project (or explicitly opted in).
- Persist the confirmed choice in `factory/config.json` (`impeccable.enabled` + `impeccable.onlyForFrontend`) so subsequent runs (`--prereqs`, `--doctor`, and jobs) behave consistently without re-asking.

## Non-Goals / Anti-Goals
- Do not break offline-safe default behavior of `init_factory.py` (no network calls unless `--install-impeccable` is passed).
- Do not falsely classify backend repos as frontend due to `factory/dashboard.html`.
- Do not break existing `factory/config.json` schemas (`impeccable.enabled`, `autoScaffold`, `contextFile`, `requireForUi`).

## Constraints
- Zero external Python dependencies in `init_factory.py` (stdlib only, Python 3.9+, Windows/macOS/Linux).
- Existing integrity checks (`check_integrity.py`) and unit tests (`tests/test_init_factory.py`) must pass.

## Approaches Considered
1. **Pure file auto-detection only**: Fails on greenfield frontend repos with no UI files yet and cannot capture user intent.
2. **Pure interactive prompt with no detection**: Misses obvious existing stack signals and adds friction when files already make the stack clear.
3. **Hybrid (Selected)**: Deterministic `detect_frontend_info()` in `init_factory.py` (gating default scaffolding/prereqs via `impeccable.onlyForFrontend: true`) + explicit user confirmation question in `/specforge init` (Workflow K & `commands/speckit.specforge.init.md`) that persists the choice to `factory/config.json` and runs `--install-impeccable` + `/impeccable init` only for frontend/UI projects.

## Design Decisions
- **Frontend detection (`detect_frontend_info(target)`)**: Scans root and shallow workspace dirs (`apps/*`, `packages/*`, `frontend`, `web`, `client`, `mobile`, `app`, `ui`) ignoring `factory/`, `.git/`, `node_modules/`, `skills/specforge/assets/`. Detects web (React/Next/Vue/Nuxt/Svelte/Angular/Astro/Vite/Tailwind/HTML+CSS/JSX/TSX), mobile (React Native/Expo/Flutter/iOS/Android/Capacitor/Ionic), and desktop GUI (Electron/Tauri/PySide/PyQt/Tkinter). Exposes `frontend: { detected, kinds, signals }` in `init_factory.py` JSON output.
- **Config & CLI**:
  - `DEFAULT_IMPECCABLE` adds `"onlyForFrontend": True`.
  - When `impeccable.onlyForFrontend` is `True` and `frontend.detected` is `False`: `init_factory.py` skips scaffolding `.impeccable.md`, skips `--install-impeccable` unless `--force-impeccable` is passed, and reports Impeccable as `[INFO]` (skipped — non-frontend project) in `--prereqs` / `--doctor` instead of `[WARN]`.
  - Adding `--force-impeccable` lets `/specforge init` scaffold `.impeccable.md` and install `pbakaus/impeccable` even on a greenfield frontend repo with no UI files yet.
- **Interactive `/specforge init` Flow (Workflow K & `commands/speckit.specforge.init.md`)**:
  1. Run `init_factory.py --target . --doctor --init-constitution`.
  2. Ask the user what type of project this is (Frontend Web, Mobile, Desktop UI, Full-Stack, or Backend/CLI/Library/Other), showing any auto-detected `frontend.kinds` / `frontend.signals` as the suggested default (skip asking only if `factory/config.json` already explicitly configured `impeccable.enabled` or the user specified it in `$ARGUMENTS`).
  3. If UI/frontend: run `init_factory.py --target . --install-impeccable --force-impeccable` (scaffolding `.impeccable.md` + installing `pbakaus/impeccable`), run `/impeccable init` to tailor `.impeccable.md`, and write `factory/config.json` with `impeccable.enabled: true` and `onlyForFrontend: false` (so greenfield repos stay enabled before UI files exist).
  4. If non-frontend: skip Impeccable install, `.impeccable.md`, and `/impeccable init`, and write `factory/config.json` with `impeccable.enabled: false`.
