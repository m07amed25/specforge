---
description: "Initialize SpecForge end-to-end: scaffold factory/ + .impeccable.md + constitution, detect Git/Spec Kit/Impeccable/stack, install missing prerequisites, and report Agent Readiness (--doctor)"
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
3. Detect and install missing prerequisites reported in `prerequisites.checks` and `impeccable`:
   - **Git**: If `git.isRepo` or `git.hasCommits` is `false`, initialize Git and create an initial commit (confirming with the user if existing files are uncommitted).
   - **GitHub Spec Kit (`.specify/`)**: If `speckit.installed` is `false`, install `specify-cli` if needed (`uv tool install specify-cli --from git+https://github.com/github/spec-kit.git`) and run `specify init --here --integration <detected-agent>`.
   - **Impeccable UI/UX (`pbakaus/impeccable`)**: If `impeccable.enabled` is `true` and `impeccable.installed` is `false`, run:
     ```bash
     python3 "<PATH_TO_INIT_FACTORY_PY>" --target . --install-impeccable || python "<PATH_TO_INIT_FACTORY_PY>" --target . --install-impeccable
     ```
     Then run or guide `/impeccable init` so `.impeccable.md` is tailored to the repository's users, brand personality, and design system.
   - **Factory Config (`factory/config.json`)**: If missing, generate `factory/config.json` with auto-discovered `doctor.detectedChecks`, `impeccable` defaults, and stack-appropriate specialist roles.
4. Re-run `--prereqs` and `--check-only --doctor`, then report concisely: final prerequisites checklist, Impeccable status, created/skipped files, detected default Git branch, detected Spec Kit commands, loaded config, Agent Readiness doctor score & recommendations, and how to launch the dashboard (`python3 "<SKILL_DIR>/scripts/serve_dashboard.py" --target .`).
