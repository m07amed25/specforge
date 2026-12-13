---
description: "Initialize SpecForge end-to-end: ask project type, scaffold factory/ + constitution, install obra/superpowers for all repos (+ .impeccable.md & Impeccable install/init for frontend/UI projects only), detect Git/Spec Kit/stack, and report Agent Readiness (--doctor)"
---

## User Input

```text
$ARGUMENTS
```

## Execution

1. Locate `init_factory.py` (check in order):
   - `.specify/extensions/specforge/skills/specforge/scripts/init_factory.py`
   - `.agents/skills/specforge/scripts/init_factory.py`
   - `~/.agents/skills/specforge/scripts/init_factory.py`
   - `skills/specforge/scripts/init_factory.py`
2. Run initial bootstrap & full detection (using `python3` on macOS/Linux or `python` on Windows):
   ```bash
   python3 "<PATH_TO_INIT_FACTORY_PY>" --target . --doctor --init-constitution || python "<PATH_TO_INIT_FACTORY_PY>" --target . --doctor --init-constitution
   ```
3. **Ask the user about the project type** (unless explicitly answered in `$ARGUMENTS` or already configured in `factory/config.json`):
   - Share any auto-detected `frontend.kinds` / `frontend.signals` from step 2 as a hint, and ask whether this project is a **Frontend / UI project** (Web, Mobile, Desktop UI, or Full-Stack with UI) or a **Non-Frontend project** (Backend API, CLI, Library, Data/Infra, etc.).
4. Detect and install missing prerequisites reported in `prerequisites.checks`, `frontend`, `superpowers`, and `impeccable`:
   - **Git**: If `git.isRepo` or `git.hasCommits` is `false`, initialize Git and create an initial commit (confirming with the user if existing files are uncommitted).
   - **GitHub Spec Kit (`.specify/`)**: If `speckit.installed` is `false`, install `specify-cli` if needed (`uv tool install specify-cli --from git+https://github.com/github/spec-kit.git`) and run `specify init --here --integration <detected-agent>`.
   - **Superpowers Thinking Skills (`obra/superpowers`) — All Repositories**:
     - If `superpowers.enabled` is `true` and `superpowers.installed` is `false`, install via:
       ```bash
       "<PY>" "<PATH_TO_INIT_FACTORY_PY>" --target . --install-superpowers
       ```
   - **Impeccable UI/UX (`pbakaus/impeccable`) — ONLY if the user confirmed a frontend/UI project**:
     - Run (using the resolved `python` path `<PY>` returned in step 2):
       ```bash
       "<PY>" "<PATH_TO_INIT_FACTORY_PY>" --target . --install-impeccable --force-impeccable
       ```
     - Immediately run `/impeccable init` so `.impeccable.md` is tailored to the repository's users, brand personality, and design system.
     - If the user confirmed a **non-frontend** project, skip installing Impeccable, skip `.impeccable.md`, and skip `/impeccable init`.
   - **Factory Config (`factory/config.json`)**: If missing, generate `factory/config.json` with auto-discovered `doctor.detectedChecks`, `superpowers` (`enabled: true, injectMode: "auto"`), `impeccable` configured for the confirmed project type (`enabled: true, onlyForFrontend: false` for frontend/UI; `enabled: false, onlyForFrontend: true` for non-frontend), and stack-appropriate specialist roles.
5. Re-run `--prereqs` and `--check-only --doctor`, then launch the live dashboard automatically (unless `--no-dashboard` was passed or `config.dashboard.autoOpen` is `false`):
   ```bash
   "<PY>" "<SKILL_DIR>/scripts/serve_dashboard.py" --target . --ensure --json
   ```
   Report concisely: confirmed project type, final prerequisites checklist, Superpowers & Impeccable status, created/skipped files, detected default Git branch, detected Spec Kit commands, loaded config, Agent Readiness doctor score & recommendations, and **explicitly tell the user to open the live dashboard link** using the clickable `url` returned by `serve_dashboard.py --ensure --json`.
