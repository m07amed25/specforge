# Factory Board Schema, Config & State Machine

`factory/board.json` is the canonical durable orchestration state for the Spec Kit–Powered Visual Software Factory.

**Sole Writer Invariant**: ONLY the `/factory` orchestrator may write to `factory/board.json`, using `scripts/board.py` (which writes UTF-8 without BOM atomically via `factory/board.json.tmp` -> JSON validation -> `os.replace`). Subagents and review passes MUST NEVER modify `factory/board.json`.

## Schema (Version 1 — Backward-Compatible)

All new v2 fields (`worktreePath`, `stageHistory`, `metrics`) are optional so existing v1 boards remain 100% compatible.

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
      "worktreePath": null,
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
      "stageHistory": [
        {
          "stage": "specifying",
          "enteredAt": "2026-12-04T12:00:00Z",
          "exitedAt": "2026-12-04T12:02:00Z"
        },
        {
          "stage": "review",
          "enteredAt": "2026-12-04T12:05:00Z",
          "exitedAt": null
        }
      ],
      "metrics": {
        "reworkCount": 0,
        "commits": 3,
        "filesChanged": 6,
        "tasksTotal": 8,
        "tasksDone": 8
      },
      "createdAt": "2026-12-04T12:00:00Z",
      "updatedAt": "2026-12-04T12:05:00Z"
    }
  ]
}
```

## Optional Factory Configuration (`factory/config.json`)

Repositories may optionally create `factory/config.json` to customize reviewer roles, round limits, worktree mode, or reviewer conflict precedence without modifying scripts or the dashboard:

```json
{
  "roles": ["security", "ux", "ui", "code"],
  "maxRounds": 2,
  "worktreeMode": "auto",
  "conflictPrecedence": ["constitution", "security", "spec", "code", "ux", "ui"]
}
```

- `roles`: Non-empty list of reviewer role keys (`review-<role>.md`). Defaults to `["security", "ux", "ui", "code"]`.
- `maxRounds`: Positive integer maximum review rounds before `needs-human`. Defaults to `2`.
- `worktreeMode`: `"auto"` (use worktree when another job is active), `"always"` (always isolate jobs in `../wt-<job-id>`), or `"never"`. Defaults to `"auto"`.
- `conflictPrecedence`: Resolution priority when reviewers give contradictory feedback during rework.

## Valid Enum Values

| Field | Allowed Values |
|---|---|
| `stage` | `specifying`, `clarifying`, `planning`, `tasks`, `analyzing`, `implementing`, `review`, `rework`, `approving`, `merging`, `merged`, `needs-human` |
| `sddPhase` | `specify`, `clarify`, `plan`, `checklist`, `tasks`, `analyze`, `implement` |
| `reviews.<role>` | `pending`, `PASS`, `CHANGES` |
| `decision` | `pending`, `APPROVE`, `ESCALATE` |

## Allowed Transitions (Enforced by `scripts/board.py`)

1. `specifying` -> `clarifying` -> `planning` -> `tasks` -> `analyzing` -> `implementing` -> `review`
2. `review` -> `approving` *(programmatically blocked unless `validate_round.py` confirms all configured roles = `PASS`)*
3. `review` -> `rework` *(when >= 1 verdict = `CHANGES` and `round < maxRounds`, unless `--override`)*
4. `review` -> `needs-human` *(when >= 1 verdict = `CHANGES` and `round >= maxRounds`)*
5. `rework` -> `review` *(via `board.py start-round`: increments `round`, resets `reviews` to `pending`, appends `roundHistory`)*
6. `approving` -> `merging` *(programmatically blocked unless `decision.md` passes `--validate-decision` with `APPROVE`, unless `--override`)*
7. `approving` -> `needs-human` *(when `decision.md` starts with `ESCALATE`)*
8. `merging` -> `merged` *(only after Git confirms merge commit on `<DEFAULT_BRANCH>`)*
9. Any active stage -> `needs-human` *(unsafe Git state, unrecoverable blocker, or merge conflict)*
10. `needs-human` -> `merging` -> `merged` *(via `approve <job-id>` after explicit human risk confirmation + `--override`)*
11. `needs-human` -> `rework` *(via `rework <job-id> <note>`)*

## Terminal States

- `merged` — Feature safely merged to default branch; all artifacts preserved; backlog checkbox marked `[x]` via `board.py complete-backlog` if sourced from `factory/backlog.md`.
- `needs-human` — Automation paused awaiting explicit human action (`approve <job-id>` or `rework <job-id> <note>`).

## Interrupted Job Recovery (`scripts/board.py recover`)

`scripts/board.py recover --target .` deterministically inspects on-disk artifacts and Git state to report the true checkpoint:
- `specs/<id>/spec.md` populated with `[NEEDS CLARIFICATION]` -> `specifying_complete` (`clarifying`)
- `specs/<id>/spec.md` populated with zero `[NEEDS CLARIFICATION]` -> `clarifying_complete` (`planning`)
- `specs/<id>/plan.md` non-empty -> `planning_complete` (`tasks`)
- `specs/<id>/tasks.md` populated -> `tasks_complete` (`analyzing`)
- `factory/jobs/<id>/build.md` populated -> `implementing_complete` (`review`)
- `validate_round.py` returns `complete: true` -> `review_round_<N>_complete` (`approving` / `rework` / `needs-human`)
- `validate_round.py --validate-decision` returns `valid: true` -> `approving_complete_<decision>` (`merging` / `needs-human`)
- `git merge-base --is-ancestor factory/<id> <DEFAULT_BRANCH>` with `decision.md` -> `merged`
