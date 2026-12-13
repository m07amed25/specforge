# Commands & Workflow Guide

SpecForge works across 40+ coding agents. Use whichever invocation style matches how you installed it:

| Install Method | Format | Example |
|---|---|---|
| **Open Agent Skill (`npx skills`)** | `/specforge <command>` | `/specforge fix Login timeout on retry` |
| **Spec Kit Extension (hyphen)** | `/speckit-specforge-run <command>` | `/speckit-specforge-run doctor` |
| **Spec Kit Extension (dot)** | `/speckit.specforge.run <command>` | `/speckit.specforge.run status` |
| **Agents without slash commands** | Natural language in chat | `Use the specforge skill to fix Login timeout on retry` |

---

## Command Reference

| Command | What It Does |
|---|---|
| `/specforge <feature>` | **Feature track:** Prompt Refiner (review cases + confirm with user) → Spec Kit SDD → build → checks → parallel reviews → approve → merge/PR |
| `/specforge fix <bug>` | **Bugfix track:** reproduce → `rca.md` → failing regression test first → minimal fix → review → deliver |
| `/specforge refactor <scope>` | **Refactor track:** characterization tests first → behavior-preserving refactor → review → deliver |
| `/specforge quick <task>` | **Fast track:** minimal scope brief → targeted tests → 1-round streamlined review → deliver |
| `/specforge add <item>` | Append a task to `factory/backlog.md` (supports `[bugfix]`, `[refactor]`, `[quick]`, `[depends: <id>]`) |
| `/specforge next` | Pick and run the first eligible unchecked item in `factory/backlog.md` |
| `/specforge status` | Show live pipeline status and detect interrupted jobs |
| `/specforge resume <job-id>` | Resume an interrupted job from its last verified on-disk checkpoint |
| `/specforge rework <job-id> <note>` | Send a job back to its original builder with feedback for a fresh review round |
| `/specforge approve <job-id>` | Review unresolved risks on a `needs-human` job and deliver after confirmation |
| `/specforge cancel <job-id> [reason]` | Cancel a non-merged job cleanly while keeping its audit trail and cleaning up worktrees |
| `/specforge doctor` / `onboard` | Audit prerequisites, discover test/lint/build commands, and score Agent Readiness (0–100) |
| `/specforge release [since]` | Generate grouped Markdown release notes / `CHANGELOG.md` from merged jobs |
| `/speckit-specforge-init` | *(Extension command)* Scaffold `factory/` and run `--doctor` in one step |

---

## Copy-Paste Examples

### 1. Build & Ship Code

```text
# Full Spec Kit feature
/specforge Add sliding-window API rate limiting for /api/v1/* endpoints

# Root-cause bugfix (writes rca.md + failing test before patching)
/specforge fix Checkout crashes with TypeError when cart has 0 items

# Behavior-preserving refactor (locks behavior with tests first)
/specforge refactor Extract JWT validation into reusable auth middleware

# Small hotfix or chore (fast 1-round review)
/specforge quick Increase webhook retry timeout from 5s to 15s
```

### 2. Queue & Process a Backlog

```text
# Queue tasks into factory/backlog.md
/specforge add Add dark mode toggle to settings page
/specforge add [bugfix] Fix OAuth callback redirect loop on Safari
/specforge add [refactor] Consolidate database pool helpers
/specforge add [quick] Update copyright year in footer
/specforge add [depends: 001-sliding-window-api-rate] Add rate-limit chart to admin panel

# Run the next eligible item in the backlog
/specforge next
```

### 3. Inspect, Recover & Resolve Escalations

```text
# Check active jobs and interrupted runs
/specforge status

# Resume an interrupted job from its verified checkpoint
/specforge resume 001-sliding-window-api-rate

# Request changes on an escalated or open job (resumes the same builder)
/specforge rework 001-sliding-window-api-rate Return HTTP 429 with Retry-After header and add unit tests

# Approve an escalated (needs-human) job after reviewing the reported risks
/specforge approve 001-sliding-window-api-rate

# Cancel a job cleanly
/specforge cancel 001-sliding-window-api-rate Superseded by gateway-level rate limiting
```

### 4. Diagnostics & Release Notes

```text
# Check prerequisites + score Agent Readiness (0-100)
/specforge doctor

# Generate release notes from all merged jobs (or since a tag/date)
/specforge release
/specforge release v2.0.0
```

---

## What SpecForge Creates for a Single Job

Running `/specforge Add sliding-window API rate limiting` creates job `001-sliding-window-api-rate` on branch `factory/001-sliding-window-api-rate`:

```text
specs/001-sliding-window-api-rate/             # GitHub Spec Kit artifacts
├── spec.md                                    # Clarified requirements & acceptance scenarios
├── plan.md                                    # Architecture, design & verification strategy
├── tasks.md                                   # Dependency-ordered tasks (- [ ] T001 ...)
├── checklists/requirements.md                 # Requirements & optional domain checklists
└── contracts/                                 # Conditional API/schema contracts

factory/jobs/001-sliding-window-api-rate/      # Orchestration, checks, reviews & audit trail
├── request.md                                 # Verbatim user request + metadata
├── refined-request.md                         # Prompt Refiner's user-confirmed enhanced prompt & edge-case matrix
├── build.md                                   # Implementation summary, commits & rework log
├── checks.json / checks.md                    # Deterministic checks, secret scan & merge dry-run
├── round-1/
│   ├── review-security.md                     # VERDICT: PASS | PASS (N/A) | CHANGES + evidence
│   ├── review-ux.md
│   ├── review-ui.md
│   └── review-code.md
└── decision.md                                # APPROVE | ESCALATE + independent verification
```

### Pre-Spec-Kit Feature Review (Prompt Refiner)

Before Spec Kit runs on any `/specforge <feature>` job (unless `--skip-refine` is passed or `promptRefiner.enabled` is set to `false` in `factory/config.json`):

1. **Prompt Refiner** (`prompt-refiner`) inspects your raw `request.md` against the codebase, constitution, and `factory/lessons.md`, then drafts `factory/jobs/<job-id>/refined-request.md` covering happy paths, edge/boundary cases, error/empty/loading states, security/auth, data/compatibility, non-goals, and testable acceptance criteria.
2. **User Confirmation Gate (`refine`)**: SpecForge presents the enhanced brief and any open questions, pauses for your confirmation, updates `refined-request.md` to `STATUS: READY`, records `board.py approve-gate --gate refine`, and only then transitions `refining → specifying` to start Spec Kit.

### Clean Git Delivery

1. Code, tests, `specs/<job-id>/`, and `factory/jobs/<job-id>/` are committed on `factory/<job-id>`.
2. After `approver` outputs `APPROVE` and passes validation, SpecForge either merges into your base branch (`git merge --no-ff`) or pushes and opens a PR (`deliveryMode: "pr"`).
3. Updated `factory/board.json`, `factory/backlog.md`, and `factory/lessons.md` are committed cleanly on your base branch.
