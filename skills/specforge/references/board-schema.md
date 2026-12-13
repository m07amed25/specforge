# Factory Board Schema, Config & State Machine (SpecForge v3)

`factory/board.json` is the canonical durable orchestration state for the Spec Kit–Powered Visual Software Factory.

**Sole Writer Invariant**: ONLY the `/specforge` orchestrator may write to `factory/board.json`, using `scripts/board.py` (which writes UTF-8 without BOM atomically via `factory/board.json.tmp` -> JSON validation -> `os.replace`). Subagents and review passes MUST NEVER modify `factory/board.json`.

## Schema (Version 1 — Fully Backward-Compatible with v1/v2/v3)

All v2/v3 fields (`jobType`, `issueRef`, `worktreePath`, `deliveryMode`, `prUrl`, `prStatus`, `checksStatus`, `maxRounds`, `stageHistory`, `metrics`) are optional so existing v1/v2 boards remain 100% compatible.

```json
{
  "version": 1,
  "jobs": [
    {
      "id": "001-rate-limiting",
      "title": "Add API rate limiting",
      "jobType": "feature",
      "branch": "factory/001-rate-limiting",
      "specDir": "specs/001-rate-limiting",
      "builderName": "builder-001-rate-limiting",
      "backlogItem": null,
      "issueRef": "#42",
      "worktreePath": null,
      "deliveryMode": "local",
      "prUrl": null,
      "prStatus": null,
      "checksStatus": "PASS",
      "stage": "review",
      "sddPhase": "implement",
      "round": 1,
      "maxRounds": 2,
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

Repositories may optionally create `factory/config.json` to customize reviewer roles, verification checks, protected paths, delivery mode, job profiles, round limits, worktree mode, or reviewer conflict precedence without modifying scripts or the dashboard:

```json
{
  "roles": ["security", "ux", "ui", "code"],
  "maxRounds": 2,
  "worktreeMode": "auto",
  "deliveryMode": "local",
  "conflictPrecedence": ["constitution", "security", "spec", "code", "ux", "ui"],
  "checks": {
    "lint": "ruff check .",
    "typecheck": "mypy .",
    "test": "python -m unittest discover -s tests -v"
  },
  "protectedPaths": [".github/workflows/", "migrations/"],
  "profiles": {
    "feature": { "roles": ["security", "ux", "ui", "code"], "maxRounds": 2 },
    "bugfix": { "roles": ["security", "code", "qa"], "maxRounds": 2 },
    "refactor": { "roles": ["code", "security"], "maxRounds": 2 },
    "quick": { "roles": ["code", "security"], "maxRounds": 1 }
  },
  "blastRadius": {
    "enabled": true,
    "autoRouteRoles": true,
    "escalateOnCritical": true,
    "mediumThreshold": 25,
    "highThreshold": 50,
    "criticalThreshold": 75,
    "customRoleTriggers": {
      "devops": ["infra/", "scripts/deploy*"]
    }
  },
  "verification": {
    "minDiffCoverage": 80,
    "coverageReportPath": "coverage/lcov.info",
    "requireCoverageReport": false,
    "requireBugfixTddEvidence": true
  },
  "architectureRules": {
    "forbiddenImports": [
      { "from": "src/ui/", "disallow": ["src/db/", "sqlalchemy"], "reason": "UI layer must not access DB directly" }
    ],
    "forbiddenDependencies": ["moment"],
    "maxNewDependencies": 3
  },
  "runtimeChecks": {
    "smoke": "npx playwright test --grep @smoke",
    "health": { "url": "http://127.0.0.1:3000/health", "expectStatus": 200, "expectBody": "ok" }
  },
  "gates": {
    "afterPlan": false,
    "afterTasks": false,
    "beforeMerge": false
  },
  "promptRefiner": {
    "enabled": true,
    "tracks": ["feature"],
    "requireUserConfirmation": true
  },
  "budgets": {
    "maxTokensPerJob": 500000,
    "maxCostUsdPerJob": 5.0,
    "warnAtPct": 80,
    "haltOnExceed": true
  },
  "impeccable": {
    "enabled": true,
    "onlyForFrontend": true,
    "autoScaffold": true,
    "contextFile": ".impeccable.md",
    "requireForUi": false
  },
  "superpowers": {
    "enabled": true,
    "injectMode": "auto",
    "maxSkillChars": 4000,
    "requireInstalled": false,
    "roleSkills": {}
  },
  "dashboard": {
    "autoOpen": true,
    "host": "127.0.0.1",
    "port": 8000
  }
}
```

- **`superpowers`**: Configures universal [`obra/superpowers`](https://github.com/obra/superpowers) thinking-skill injection across all roles (`orchestrator`, `prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, all `reviewer-*` roles, and `approver`).
  - `injectMode`: `"auto"` (trimmed live `SKILL.md` excerpts when installed + compact built-in fallback directives when offline/uninstalled), `"inline"`, `"reference"` (skill names & paths only), or `"off"`.
  - `maxSkillChars`: Character cap (`500..20000`, default `4000`) for `## Superpowers Thinking Protocol` inside each context pack (also capped at `context.budgetChars / 2`).
  - `requireInstalled`: When `true`, `init_factory.py --prereqs` fails if `obra/superpowers` is not detected.
  - `roleSkills`: Optional per-role skill slug override map (e.g. `{"builder": ["test-driven-development", "verification-before-completion"]}`, or `[]` to disable for one role). Resolved `roleSkills` are emitted by `board.py create-job` and `board.py start-round`.

- `roles`: Default reviewer role keys (`review-<role>.md`). Built-in playbooks exist for `security`, `ux`, `ui`, `code`, `qa`, `perf`, `data`, and `devops`.
- `maxRounds`: Default maximum review rounds before `needs-human`. Defaults to `2`.
- `worktreeMode`: `"auto"` (worktree when another job is active), `"always"` (always isolate in `../wt-<job-id>`), or `"never"`. Defaults to `"auto"`.
- `deliveryMode`: `"local"` (`git merge --no-ff` into default branch) or `"pr"` (push branch + open Pull Request with `pr-body.md`). Defaults to `"local"`.
- `conflictPrecedence`: Resolution priority when reviewers give contradictory feedback during rework.
- `checks`: Named deterministic verification commands run by `scripts/run_checks.py` and enforced before `merging` / `pr-open`.
- `protectedPaths`: Directory prefixes (ending with `/`) or glob patterns that trigger a guardrail escalation when modified.
- `profiles`: Per-track overrides (`feature`, `bugfix`, `refactor`, `quick`) for `roles` and `maxRounds`.
- `blastRadius`: Controls deterministic diff impact scoring (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in analysis, public signature change detection, automatic specialist role routing (`autoRouteRoles`) into the `WAIT FOR ALL` barrier (`effectiveRoles` + `autoRoutedRoles` on the job), and mandatory human approval on `CRITICAL` risk (`escalateOnCritical`). Optional `customRoleTriggers` maps role keys to glob/prefix patterns.
- `verification`: Configures diff-aware coverage thresholds (`minDiffCoverage`, `coverageReportPath`, `requireCoverageReport` supporting LCOV `lcov.info` & Cobertura `coverage.xml`) and `requireBugfixTddEvidence` (verifies regression test changes + `## Red-to-Green TDD Evidence` in `build.md` for `bugfix` tracks).
- `architectureRules`: Deterministic layer/dependency guardrails enforced by `run_checks.py` (`forbiddenImports`, `forbiddenDependencies`, `maxNewDependencies`).
- `runtimeChecks`: Optional command-based (Playwright/smoke tests with console-error detection) or HTTP contract probes (`url`, `expectStatus`, `expectBody`) run by `run_checks.py` alongside `factory/jobs/<job-id>/evidence/` artifact inventorying.
- `gates`: Optional human-in-the-loop checkpoints (`afterPlan`, `afterTasks`, `beforeMerge`; also configurable per-job via `create-job --pause-after refine|plan|tasks|merge`). `board.py transition` programmatically blocks progression until `board.py approve-gate --job <id> --gate <gate>` (or `--override`).
- `promptRefiner`: Controls the pre-Spec-Kit **Prompt Refiner** (`references/roles/prompt-refiner.md`) that reviews raw requests against the codebase, covers all edge/error/security/compatibility cases in `factory/jobs/<id>/refined-request.md`, and confirms alignment with the user before Spec Kit starts. Defaults to `enabled: true`, `tracks: ["feature"]`, `requireUserConfirmation: true`. Can be overridden per-job with `create-job --skip-refine`.
- `budgets`: Optional per-job token/USD cost caps (`maxTokensPerJob`, `maxCostUsdPerJob`, `warnAtPct`, `haltOnExceed`). Usage is recorded via `board.py record-usage` and surfaced in `dashboard.html`; when exceeded with `haltOnExceed: true`, `board.py transition` blocks forward active stages until human escalation/override.
- `impeccable`: Controls **Impeccable** (`pbakaus/impeccable`) UI/UX integration during `init_factory.py` and UI/UX roles: `enabled` (default `true`), `onlyForFrontend` (default `true` — only scaffolds `.impeccable.md`, warns in `--prereqs`, and installs Impeccable when a web/mobile/desktop frontend is detected or `--force-impeccable` is passed), `autoScaffold` (default `true` — copies starter `assets/impeccable.md` if missing), `contextFile` (default `".impeccable.md"`), and `requireForUi` (default `false` — when `true`, `--prereqs` fails if Impeccable is not installed on applicable repos).
- `dashboard`: Controls automatic launch of the live visual dashboard (`serve_dashboard.py --ensure`): `autoOpen` (default `true` — starts/reuses a localhost-only server, opens the browser once on first start, and prompts the user to open the returned link on `init`, active job runs, and `status`; opt out per run with `--no-dashboard`), `host` (default `"127.0.0.1"`; restricted to localhost bindings `127.0.0.1`, `localhost`, `::1`), and `port` (default `8000`; automatically falls back to the next free port if busy).

## Valid Enum Values

| Field | Allowed Values |
|---|---|
| `jobType` | `feature`, `bugfix`, `refactor`, `quick` |
| `deliveryMode` | `local`, `pr` |
| `stage` | `refining`, `specifying`, `clarifying`, `planning`, `tasks`, `analyzing`, `implementing`, `review`, `rework`, `approving`, `pr-open`, `merging`, `merged`, `needs-human`, `cancelled` |
| `sddPhase` | `refine`, `specify`, `clarify`, `plan`, `checklist`, `tasks`, `analyze`, `implement`, `reproduce`, `rca`, `characterize` |
| `reviews.<role>` | `pending`, `PASS`, `CHANGES` |
| `decision` | `pending`, `APPROVE`, `ESCALATE` |
| `checksStatus` | `pending`, `PASS`, `FAIL` |
| `prStatus` | `open`, `ci-running`, `ci-passed`, `ci-failed`, `merged`, `closed` |

## Allowed Transitions (Enforced by `scripts/board.py`)

1. **Feature track (strict)**: `refining` *(when `promptRefiner` is active)* -> `specifying` -> `clarifying` -> `planning` -> `tasks` -> `analyzing` -> `implementing` -> `review`
   - Leaving `refining` is programmatically blocked unless `validate_round.py --validate-refined-request` confirms `factory/jobs/<id>/refined-request.md` has `STATUS: READY` + all required sections AND (when `afterRefine` gate is enabled) `board.py approve-gate --job <id> --gate refine` has been recorded.
2. **Lightweight tracks (`bugfix`, `refactor`, `quick`)**: Also allow `refining` -> `planning` | `implementing`, `specifying` -> `planning` | `implementing`, `planning` -> `implementing`, `tasks` -> `implementing`
3. **`start-round` guard**: Permitted only from `implementing`, `rework`, `review`, or `needs-human` (unless `--override`)
4. `review` -> `approving` *(programmatically blocked unless `validate_round.py --check-freshness` confirms all profile roles = `PASS`)*
5. `review` -> `rework` *(when >= 1 verdict = `CHANGES` and `round < maxRounds`, unless `--override`)*
6. `review` -> `needs-human` *(when >= 1 verdict = `CHANGES` and `round >= maxRounds`)*
7. `rework` -> `review` *(via `board.py start-round`: increments `round`, resets `reviews` to `pending`, appends `roundHistory`)*
8. `approving` -> `merging` | `pr-open` *(programmatically blocked unless `decision.md` passes `--validate-decision --check-freshness` with `APPROVE` AND `checks.json`, if present, has `ok: true`)*
9. `approving` -> `needs-human` *(when `decision.md` starts with `ESCALATE`)*
10. `pr-open` -> `merged` | `rework` | `needs-human` | `cancelled`
11. `merging` -> `merged` *(only after Git confirms merge commit on `<DEFAULT_BRANCH>`)*
12. Any non-terminal stage -> `needs-human` | `cancelled`
13. `needs-human` -> `merging` | `pr-open` | `rework` | active stages | `cancelled`

## Terminal States

- `merged` — Change safely merged to default branch; all artifacts preserved; backlog checkbox marked `[x]` via `board.py complete-backlog` if sourced from `factory/backlog.md`.
- `cancelled` — Job intentionally cancelled via `board.py cancel-job`; audit trail preserved.
- `needs-human` — Automation paused awaiting explicit human action (`approve`, `rework`, or `cancel`).

## Interrupted Job Recovery (`scripts/board.py recover`)

`scripts/board.py recover --target .` transparently inspects `worktreePath` (if active on disk) or primary repo root to pinpoint the true checkpoint:
- `factory/jobs/<id>/refined-request.md` valid (`STATUS: READY`) awaiting `refine` gate -> `refining_awaiting_confirmation` (`refining`)
- `factory/jobs/<id>/refined-request.md` valid and confirmed -> `refining_complete` (`specifying`)
- `specs/<id>/spec.md` with `[NEEDS CLARIFICATION]` -> `specifying_complete` (`clarifying`)
- `specs/<id>/spec.md` with zero `[NEEDS CLARIFICATION]` -> `clarifying_complete` (`planning`)
- `factory/jobs/<id>/rca.md` (for `bugfix`) -> `rca_complete` (`implementing`)
- `specs/<id>/plan.md` non-empty -> `planning_complete` (`tasks`)
- `specs/<id>/tasks.md` populated -> `tasks_complete` (`analyzing`)
- `factory/jobs/<id>/build.md` populated -> `implementing_complete` (`review`)
- `validate_round.py` returns `complete: true` -> `review_round_<N>_complete` (`approving` / `rework` / `needs-human`)
- `validate_round.py --validate-decision` returns `valid: true` -> `approving_complete_<decision>` (`merging` / `pr-open` / `needs-human`)
- `git merge-base --is-ancestor factory/<id> <DEFAULT_BRANCH>` with `decision.md` -> `merged`
