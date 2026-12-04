# SpecForge — Full-SDLC Visual Software Factory

A lightweight, agent-agnostic autonomous software factory powered by **GitHub Spec Kit**, **12 least-privilege role playbooks** (4 core + 4 default reviewers + 4 plug-in specialists), **Git feature branches & worktrees**, a **programmatically guarded JSON state board**, **deterministic checks & safety guardrails**, **local merge or Pull Request delivery**, and a **single-file live HTML dashboard**.

```mermaid
flowchart LR
    Req([Feature / Fix / Refactor / Quick]) --> Prep[Spec Kit SDD · RCA · Characterize]
    Prep --> Impl[Implement on factory/job-id]
    Impl --> Checks[run_checks.py<br/>Tests · Secrets · Blast Radius · Merge Dry-Run]
    Checks --> Rev[Parallel + Auto-Routed Specialist Reviews]
    Rev --> Gate{WAIT FOR ALL<br/>validate_round.py}
    Gate -->|All PASS| App[Approver<br/>Independent Verification]
    Gate -->|CHANGES &amp; round &lt; max| Rework[Conflict Precedence &amp;<br/>Resume Same Builder]
    Rework --> Checks
    Gate -->|CHANGES &amp; round &gt;= max| Human([needs-human])
    App -->|APPROVE| Deliver([Safe --no-ff Merge OR<br/>Open PR + Lessons Memory])
    App -->|ESCALATE| Human

    style Req fill:#111827,stroke:#334155,color:#F8FAFC
    style Impl fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style Checks fill:#0F172A,stroke:#38BDF8,color:#F8FAFC
    style Gate fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style Deliver fill:#059669,stroke:#047857,color:#FFFFFF
    style Human fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

---

## Quick Start (3 Minutes)

### 1. Run Any Engineering Workflow

Open any compatible coding agent (Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, Copilot, OpenCode, Windsurf, Cline, etc.) in this repository and invoke `/specforge` (or `/speckit-specforge-run` / `/speckit.specforge.run`):

| Command | Action |
|---|---|
| `/specforge Add API rate limiting` | Full Spec Kit SDD → build → `run_checks.py` → parallel reviews → approval → merge or PR |
| `/specforge fix Login timeout on retry` | Root-cause-first bugfix: reproduce → `rca.md` → failing regression test → minimal fix → review → deliver |
| `/specforge refactor Extract auth middleware` | Behavior-preserving refactor: characterization tests first → incremental refactor → review → deliver |
| `/specforge quick Bump timeout to 30s` | Fast track for small chores/hotfixes with targeted tests & fast review profile |
| `/specforge next` | Pulls the first eligible `- [ ]` item from `factory/backlog.md` (honoring `[depends: <id>]` & `[bugfix]`/`[refactor]`/`[quick]` tags) |
| `/specforge doctor` / `/specforge onboard` | Inspects stack, auto-discovers lint/typecheck/test/build commands, and scores Agent Readiness (0–100) |
| `/specforge status` / `/specforge resume <id>` | Prints board summary and runs worktree-aware crash recovery (`board.py recover`) |
| `/specforge rework <id> <note>` | Logs timestamped rework notes, resumes `builder-<id>`, re-runs checks, and runs a fresh review round |
| `/specforge approve <id>` | Surfaces every unresolved risk from a `needs-human` job and delivers only after explicit confirmation |
| `/specforge cancel <id> [reason]` | Cancels a non-merged job cleanly and preserves its audit trail |
| `/specforge release [since]` | Generates grouped Markdown release notes / `CHANGELOG.md` from merged jobs |

### 2. Launch the Live Dashboard

Use the zero-dependency SpecForge dashboard launcher (serves from repo root, transparently reads active worktree artifacts, and enables the **Live Git Diff** tab):

```bash
python3 skills/specforge/scripts/serve_dashboard.py --target .
# On Windows: python skills/specforge/scripts/serve_dashboard.py --target .
# Open http://127.0.0.1:8000/factory/dashboard.html
```

*(Or use plain `python3 -m http.server` from the repository root → `http://localhost:8000/factory/dashboard.html`.)*

The dashboard polls `board.json` every 5 seconds with zero flicker, adapts to light & dark themes, tracks job tracks (`feature`/`bugfix`/`refactor`/`quick`), **Blast-Radius Risk badges** (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), `auto`-routed specialist tags, **HITL Gate & Token/Cost Budget pills**, PR links, programmatic check status, live `backlog.md`, **Factory Analytics** (first-pass rate, rework rate, token/cost spend, reviewer catch rate, stage durations), keyboard shortcuts (`/` search, `r` refresh, `Esc` close), and renders Markdown & diffs safely inline.

---

## Roles & Least-Privilege Boundaries

Only the **orchestrator** may mutate `factory/board.json` (via `scripts/board.py`) or merge/push branches.

| Role | Exclusive Write Boundary | Responsibility |
|---|---|---|
| `spec-coordinator` | `specs/<job-id>/` | Native Spec Kit `Specify → Clarify → Plan → Checklist → Tasks → Analyze` |
| `bug-investigator` | `factory/jobs/<job-id>/rca.md` | Reproduces bugs, traces root cause, and specifies failing-test-first plan |
| `builder` | Feature code, tests, `tasks.md` `[X]`, `build.md` | Implements tasks/fixes/refactors on `factory/<job-id>`, runs checks, commits |
| `reviewer-security` | `round-<N>/review-security.md` | Read-only security audit (injection, auth, secrets, validation, trust boundaries) |
| `reviewer-ux` | `round-<N>/review-ux.md` | Read-only UX & accessibility audit (flows, states, keyboard/ARIA, CLI ergonomics) |
| `reviewer-ui` | `round-<N>/review-ui.md` | Read-only visual & responsive audit (`VERDICT: PASS (N/A)` when no UI changed) |
| `reviewer-code` | `round-<N>/review-code.md` | Read-only correctness, maintainability, architecture & test coverage audit |
| `reviewer-qa` *(plug-in)* | `round-<N>/review-qa.md` | Adversarial QA: boundary cases, test quality, and runtime/E2E verification |
| `reviewer-perf` *(plug-in)* | `round-<N>/review-perf.md` | Performance, N+1/memory leaks, timeouts/retries, and observability |
| `reviewer-data` *(plug-in)* | `round-<N>/review-data.md` | Backward-compatible schema migrations, reversibility, and API contracts |
| `reviewer-devops` *(plug-in)* | `round-<N>/review-devops.md` | Dependencies/lockfiles, Dockerfiles, `.env.example`, and CI/CD portability |
| `approver` | `factory/jobs/<job-id>/decision.md` | Independently verifies checks & guardrails before `APPROVE` or `ESCALATE` |

---

## Where Files Live

| Path | Ownership & Purpose |
|---|---|
| `factory/board.json` | Canonical durable job state (mutated ONLY via `scripts/board.py`) |
| `factory/backlog.md` | Markdown checkbox queue supporting `[bugfix]`/`[refactor]`/`[quick]` & `[depends: <id>]` |
| `factory/lessons.md` | Institutional engineering memory fed into future jobs so rework lessons compound |
| `factory/config.json` | *(Optional)* Customize `roles`, `profiles`, `checks`, `protectedPaths`, `deliveryMode`, `maxRounds`, `worktreeMode` |
| `factory/dashboard.html` | Self-contained HTML/CSS/JS live visual dashboard (zero build steps, zero CDNs) |
| `factory/jobs/<job-id>/` | Audit trail: `request.md`, `rca.md`, `build.md`, `checks.json`, `checks.md`, `pr-body.md`, `rework-note.md`, `decision.md`, `round-<N>/review-*.md` |
| `specs/<job-id>/` | Canonical GitHub Spec Kit artifacts (`spec.md`, `plan.md`, `tasks.md`, etc.) |
| `.specify/memory/constitution.md` | Project-wide engineering & quality constitution |

---

## Customizing the Factory (`factory/config.json`)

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
    "requireBugfixTddEvidence": true
  },
  "architectureRules": {
    "forbiddenImports": [
      { "from": "src/ui/", "disallow": ["src/db/"], "reason": "UI must not import DB layer" }
    ],
    "forbiddenDependencies": ["moment"],
    "maxNewDependencies": 3
  },
  "runtimeChecks": {
    "smoke": "npx playwright test --grep @smoke"
  },
  "gates": { "afterPlan": false, "afterTasks": false, "beforeMerge": false },
  "budgets": { "maxTokensPerJob": 500000, "maxCostUsdPerJob": 5.0, "warnAtPct": 80, "haltOnExceed": true }
}
```

- Set `"deliveryMode": "pr"` on repositories with protected `main` branches to push `factory/<job-id>`, auto-generate `pr-body.md` via `board.py generate-pr-body` (including Blast-Radius Impact, **Spec-to-Code Traceability Matrix**, checks, review verdicts, and rollback plan), and open a Pull Request instead of local merging.
- Add plug-in specialists (`"qa"`, `"perf"`, `"data"`, `"devops"`) to `"roles"` or per-track `"profiles"` with zero code edits — or let `blastRadius.autoRouteRoles` automatically add them to `WAIT FOR ALL` when diffs touch migrations, CI/Docker, auth/dependencies, UI/UX, high-fan-in hubs, or leave source edits untested.
- Any failing check, diff-coverage drop, missing bugfix Red-to-Green TDD proof, architectural/dependency violation, failing live runtime/UI smoke check, leaked secret, unapproved protected-path edit, merge-conflict dry-run, or `CRITICAL` blast-radius risk score detected by `scripts/run_checks.py` programmatically blocks `approving -> merging|pr-open` in `scripts/board.py` (unless explicitly overridden via `/specforge approve <job-id>`).
