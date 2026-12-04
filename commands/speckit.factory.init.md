---
description: "Scaffold factory/ (board.json, dashboard.html, backlog.md, README.md) into the current repository without overwriting existing files"
---

## User Input

```text
$ARGUMENTS
```

## Execution

1. Locate `init_factory.py` (check in order):
   - `.specify/extensions/factory/skills/factory/scripts/init_factory.py`
   - `.agents/skills/factory/scripts/init_factory.py`
   - `~/.agents/skills/factory/scripts/init_factory.py`
   - `skills/factory/scripts/init_factory.py`
2. Run (using `python3` on macOS/Linux or `python` on Windows):
   ```bash
   python3 "<PATH_TO_INIT_FACTORY_PY>" --target . || python "<PATH_TO_INIT_FACTORY_PY>" --target .
   ```
   *(Pass `--init-constitution` if the user also wants the starter `.specify/memory/constitution.md`.)*
3. Report the JSON output concisely: created/skipped files, detected default Git branch (and any warning), dirty user vs. factory files, detected Spec Kit commands, loaded config (`roles`, `maxRounds`, `worktreeMode`), and how to launch the dashboard (`python3 -m http.server` -> `http://localhost:8000/factory/dashboard.html`).
