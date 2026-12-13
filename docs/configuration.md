# Configuration (`factory/config.json`)

SpecForge works out of the box with **zero configuration**.

To customize reviewer roles, checks, protected paths, PR delivery, worktree isolation, blast-radius thresholds, HITL gates, or budgets, create an optional `factory/config.json` in your repository.

---

## Full Example

```json
{
  "roles": ["security", "ux", "ui", "code"],
  "maxRounds": 2,
  "worktreeMode": "auto",
  "deliveryMode": "local",
  "conflictPrecedence": ["constitution", "security", "spec", "code", "ux", "ui"],
  "checks": {
    "lint": "ruff check .",
    "test": "python -m unittest discover -s tests -v"
  },
  "protectedPaths": [".github/workflows/", "migrations/"],
  "profiles": {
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
    "requireBugfixTddEvidence": true,
    "requireAcSatisfaction": true
  },
  "holdouts": {
    "enabled": true,
    "path": "../external-holdouts",
    "command": "python -m unittest discover -s \"$SPECFORGE_HOLDOUT_DIR\"",
    "failOnMissing": true,
    "timeout": 120
  },
  "mutation": {
    "enabled": true,
    "command": "python -m unittest discover -s tests",
    "minDiffMutationScore": 80,
    "maxMutants": 20,
    "timeoutPerMutant": 30
  },
  "architectureRules": {
    "forbiddenImports": [
      {
        "from": "src/ui/",
        "disallow": ["src/db/", "sqlalchemy"],
        "reason": "UI layer must not access DB directly"
      }
    ],
    "forbiddenDependencies": ["moment"],
    "maxNewDependencies": 3
  },
  "runtimeChecks": {
    "smoke": "npx playwright test --grep @smoke",
    "health": {
      "url": "http://127.0.0.1:3000/health",
      "expectStatus": 200,
      "expectBody": "ok"
    }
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
  "context": {
    "enabled": true,
    "budgetChars": 24000,
    "maxCallersPerFile": 5,
    "includeLessons": true
  },
  "reviewPolicy": {
    "blindToBuildNarrative": true,
    "requireFalsificationHypotheses": false,
    "requireFalsificationOnHighRisk": true,
    "minFalsificationHypotheses": 2,
    "councilOnCritical": true
  },
  "modelPolicy": {
    "builder": "default",
    "security": "high-reasoning-alt",
    "approver": "alt-vendor"
  }
}
```

---

## Option Reference

| Option | Default | What It Controls |
|---|---|---|
| `roles` | `["security", "ux", "ui", "code"]` | Default reviewer roles. Plug-in playbooks also ship for `qa`, `perf`, `data`, and `devops`. |
| `maxRounds` | `2` | Maximum review rounds before unresolved `VERDICT: CHANGES` escalates to `needs-human`. |
| `worktreeMode` | `"auto"` | `"auto"` (use `../wt-<job-id>` on concurrent jobs), `"always"`, or `"never"`. |
| `deliveryMode` | `"local"` | `"local"` (`git merge --no-ff`) or `"pr"` (push branch, write `pr-body.md`, open PR via `gh`/`glab`). |
| `conflictPrecedence` | `["constitution", "security", "spec", "code", "ux", "ui"]` | Tie-breaker hierarchy when two reviewers disagree during rework. |
| `checks` | `{}` | Verification commands (`lint`, `typecheck`, `test`, `build`) run by `run_checks.py` and gated before merge/PR. |
| `protectedPaths` | `[]` | Paths/globs that trigger a guardrail alert when modified. |
| `profiles` | Built-in track defaults | Per-track overrides (`feature`, `bugfix`, `refactor`, `quick`) for `roles` and `maxRounds`. |
| `blastRadius` | Enabled (`25/50/75`) | Diff risk scoring (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in hotspots, `autoRouteRoles` into `WAIT FOR ALL`, `escalateOnCritical` human gate, and `customRoleTriggers`. |
| `verification` | TDD on for `bugfix` | Diff-aware coverage (`minDiffCoverage` on LCOV/Cobertura XML), bugfix Red-to-Green TDD proof in `build.md`, and optional `requireAcSatisfaction` rubric in `decision.md`. |
| `holdouts` | Disabled | Isolated holdout scenario suite (`path`, `command`, `failOnMissing`, `timeout`) hidden from the Builder and executed by `run_checks.py` with sanitized failure summaries. |
| `mutation` | Disabled | Zero-dependency diff-scoped mutation testing (`mutate.py`) targeting changed non-test Python lines (`command`, `minDiffMutationScore`, `maxMutants`, `timeoutPerMutant`). |
| `architectureRules` | `{}` | Deterministic layer boundaries (`forbiddenImports`) and dependency governance (`forbiddenDependencies`, `maxNewDependencies`). |
| `runtimeChecks` | `{}` | Live UI/API smoke commands (with console-error detection) or HTTP contract probes, plus `factory/jobs/<job-id>/evidence/` artifact indexing. |
| `gates` | All `false` | Configurable human-in-the-loop checkpoints (`afterPlan`, `afterTasks`, `beforeMerge`, or `--pause-after refine\|plan`) approved via `board.py approve-gate`. |
| `promptRefiner` | Enabled for `feature` | Pre-Spec-Kit **Prompt Refiner** (`enabled`, `tracks`, `requireUserConfirmation`): reviews requests against the codebase, covers all edge/error/security/compatibility cases in `refined-request.md`, and gates `specifying` until the user confirms (`approve-gate --gate refine`). |
| `budgets` | Uncapped (`warnAtPct: 80`) | Per-job token/USD caps (`maxTokensPerJob`, `maxCostUsdPerJob`, `haltOnExceed`) tracked via `board.py record-usage` and shown on `dashboard.html`. |
| `context` | Enabled (`budgetChars: 24000`) | Role-scoped Context Packer (`context_pack.py`) generating AST/symbol repo-maps, 1-hop callers, and path/role-matched lessons under `factory/jobs/<job-id>/context/`. |
| `reviewPolicy` | Falsification on `HIGH`/`CRITICAL` | Anti-sycophancy controls: `blindToBuildNarrative`, `requireFalsificationHypotheses`, `requireFalsificationOnHighRisk`, `minFalsificationHypotheses`, and `councilOnCritical`. |
| `modelPolicy` | `{}` | Optional per-role model routing hints (`builder`, `security`, `code`, `approver`, etc.) surfaced by `board.py start-round` and `context_pack.py`. |
| `dashboard` | `autoOpen: true`, `127.0.0.1:8000` | Auto-starts/reuses the localhost dashboard server (`serve_dashboard.py --ensure`), opens the browser once, and surfaces the live dashboard URL to the user (`--no-dashboard` to skip). |

For the complete `board.json` and `config.json` schema, see [`skills/specforge/references/board-schema.md`](../skills/specforge/references/board-schema.md).
