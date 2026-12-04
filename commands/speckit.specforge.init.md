---
description: "Scaffold factory/ (board.json, dashboard.html, backlog.md, lessons.md, README.md) and inspect Git, Spec Kit, and Agent Readiness (--doctor)"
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
2. Run (using `python3` on macOS/Linux or `python` on Windows):
   ```bash
   python3 "<PATH_TO_INIT_FACTORY_PY>" --target . --doctor || python "<PATH_TO_INIT_FACTORY_PY>" --target . --doctor
   ```
   *(Pass `--init-constitution` if the user also wants the starter `.specify/memory/constitution.md`.)*
3. Report the JSON output concisely: **prerequisites check** (`prerequisites.ok`, `featureReady`, and any `fix` commands for failed/warned checks), created/skipped files, detected default Git branch (and any warning), dirty user vs. factory files, detected Spec Kit commands, loaded config (`roles`, `maxRounds`, `worktreeMode`, `deliveryMode`, `checks`, `protectedPaths`), Agent Readiness doctor score & recommendations, and how to launch the dashboard (`python3 "<SKILL_DIR>/scripts/serve_dashboard.py" --target .` or `python3 -m http.server`).
