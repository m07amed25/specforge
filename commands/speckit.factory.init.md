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
2. Run:
   ```bash
   python "<PATH_TO_INIT_FACTORY_PY>" --target .
   ```
3. Report the JSON output concisely: created/skipped files, detected default Git branch, detected Spec Kit commands, and how to launch the dashboard (`python -m http.server` -> `http://localhost:8000/factory/dashboard.html`).
