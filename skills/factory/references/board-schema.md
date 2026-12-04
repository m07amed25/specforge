# Factory Board Schema & State Machine

`factory/board.json` is the canonical durable orchestration state for the Spec Kit–Powered Visual Software Factory.

**Sole Writer Invariant**: ONLY the `/factory` orchestrator may write to `factory/board.json`. Subagents and review passes MUST NEVER modify it. Always write UTF-8 (no BOM) atomically via a temporary file (`factory/board.json.tmp` -> validate JSON -> replace `factory/board.json`).

## Schema (Version 1)

```json
{
  "version": 1,
  "jobs": [
    {
      "id": "001-rate-limiting",
      "title": "Add API rate limiting",
      "branch": "factory/001-rate-limiting",
      "specDir": "specs/001-rate-limiting",
      "builderName": "builder-001-rate-limiting",
      "backlogItem": null,
      "stage": "review",
      "sddPhase": "implement",
      "round": 1,
      "reviews": {
        "security": "PASS",
        "ux": "PASS",
        "ui": "pending",
        "code": "CHANGES"
      },
      "roundHistory": [
        {
          "round": 1,
          "reviews": {
            "security": "PASS",
            "ux": "PASS",
            "ui": "pending",
            "code": "CHANGES"
          },
          "completedAt": null
        }
      ],
      "decision": "pending",
      "escalationReason": null,
      "createdAt": "2026-12-04T12:00:00Z",
      "updatedAt": "2026-12-04T12:05:00Z"
    }
  ]
}
```

## Valid Enum Values

| Field | Allowed Values |
|---|---|
| `stage` | `specifying`, `clarifying`, `planning`, `tasks`, `analyzing`, `implementing`, `review`, `rework`, `approving`, `merging`, `merged`, `needs-human` |
| `sddPhase` | `specify`, `clarify`, `plan`, `checklist`, `tasks`, `analyze`, `implement` |
| `reviews.<role>` (`security`, `ux`, `ui`, `code`) | `pending`, `PASS`, `CHANGES` |
| `decision` | `pending`, `APPROVE`, `ESCALATE` |

## Allowed Transitions

1. `specifying` -> `clarifying` -> `planning` -> `tasks` -> `analyzing` -> `implementing` -> `review`
2. `review` -> `approving` *(only after `validate_round.py` confirms all 4 verdicts = `PASS`)*
3. `review` -> `rework` *(when >= 1 verdict = `CHANGES` and `round < 2`)*
4. `review` -> `needs-human` *(when >= 1 verdict = `CHANGES` and `round >= 2`)*
5. `rework` -> `review` *(increment `round` to `2`, reset current `reviews` to `pending`, append new round to `roundHistory`)*
6. `approving` -> `merging` *(only when `decision.md` line 1 is `APPROVE`)*
7. `approving` -> `needs-human` *(when `decision.md` line 1 is `ESCALATE`)*
8. `merging` -> `merged` *(only after Git confirms merge commit on `<DEFAULT_BRANCH>`)*
9. Any active stage -> `needs-human` *(unsafe Git state, unrecoverable blocker, or merge conflict)*
10. `needs-human` -> `merging` -> `merged` *(via `approve <job-id>` after explicit human risk confirmation)*
11. `needs-human` -> `rework` *(via `rework <job-id> <note>`)*

## Terminal States

- `merged` — Feature safely merged to default branch; all artifacts preserved; backlog checkbox marked `[x]` if sourced from `factory/backlog.md`.
- `needs-human` — Automation paused awaiting explicit human action (`approve <job-id>` or `rework <job-id> <note>`).

## Interrupted Job Recovery

When recovering an interrupted non-terminal job, determine the true checkpoint strictly from on-disk artifacts and Git state:
- `specs/<id>/spec.md` populated -> `specifying` complete
- Zero `[NEEDS CLARIFICATION]` markers in `spec.md` -> `clarifying` complete
- `specs/<id>/plan.md` non-empty -> `planning` complete
- `specs/<id>/tasks.md` populated -> `tasks` complete
- `factory/jobs/<id>/build.md` + commits on `factory/<id>` -> `implementing` complete
- `validate_round.py` returns `complete: true` -> `review` round complete
- `factory/jobs/<id>/decision.md` starts with `APPROVE` or `ESCALATE` -> `approving` complete
- `git merge-base --is-ancestor factory/<id> <DEFAULT_BRANCH>` -> `merged`
