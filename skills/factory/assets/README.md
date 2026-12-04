# Visual Software Factory

A lightweight, repository-aware autonomous software factory powered by **Claude Code skills**, **specialized subagents**, **GitHub Spec Kit (v1.4.3)**, **Git feature branches**, a **JSON state board**, and a **self-contained HTML dashboard**.

```mermaid
flowchart TD
    REQ(["Feature Request"]) --> SPEC["1. Specify"]
    SPEC --> CLAR["2. Clarify"]
    CLAR --> PLAN["3. Plan & Checklist"]
    PLAN --> TASKS["4. Tasks"]
    TASKS --> ANALYZE["5. Analyze"]
    ANALYZE --> BUILD["6. Implement (builder-job-id)"]

    BUILD --> REV_SEC["Security Review"]
    BUILD --> REV_UX["UX Review"]
    BUILD --> REV_UI["UI Design Review"]
    BUILD --> REV_CODE["Code Quality Review"]

    REV_SEC --> BARRIER{"WAIT FOR ALL Barrier"}
    REV_UX --> BARRIER
    REV_UI --> BARRIER
    REV_CODE --> BARRIER

    BARRIER -- "All 4 PASS" --> APPROVER{"Approver Gate"}
    BARRIER -- "Any CHANGES (Round 1)" --> REWORK["Update SDD & Resume Same Builder"]
    REWORK --> BUILD
    BARRIER -- "Any CHANGES (Round 2)" --> HUMAN(["needs-human"])

    APPROVER -- "APPROVE" --> MERGE(["Safe Merge to Default Branch"])
    APPROVER -- "ESCALATE" --> HUMAN

    style REQ fill:#111827,stroke:#334155,color:#F8FAFC
    style BUILD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style BARRIER fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style MERGE fill:#059669,stroke:#047857,color:#FFFFFF
    style HUMAN fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

---

## Quick Start (3 Minutes)

### 1. Run a Feature

Open Claude Code in this repository and invoke `/factory`:

- **New feature**: `/factory Add API rate limiting for public endpoints`
- **Pull from backlog**: `/factory next` (takes the first `- [ ]` item in `factory/backlog.md`; marks `- [x]` only when `merged`)
- **Approve an escalated job**: `/factory approve 001-rate-limiting` (displays all unresolved risks and requires explicit confirmation before merging)
- **Request targeted rework**: `/factory rework 001-rate-limiting Handle burst traffic with sliding window`
- **Check status / recover interrupted jobs**: `/factory status`

### 2. Launch the Live Dashboard

Serve from `factory/` (loads `board.json` and `factory/jobs/*` reports):

```bash
cd factory
python3 -m http.server
# On Windows, use: python -m http.server
# Open http://localhost:8000/dashboard.html
```

Or serve from the **repository root** (recommended — allows the dashboard to load both `factory/jobs/*` and `specs/*` Markdown files inline over HTTP):

```bash
python3 -m http.server
# On Windows, use: python -m http.server
# Open http://localhost:8000/factory/dashboard.html
```

The dashboard polls `board.json` automatically every 5 seconds (with manual refresh and pause controls) and renders Markdown artifacts safely without executing embedded HTML or scripts.

---

## How GitHub Spec Kit Integrates

This repository is initialized with **GitHub Spec Kit v1.4.3** (`specify init --here --integration claude`, PowerShell scripts under `.specify/scripts/powershell/`).

- **Native skills used** (hyphenated syntax per `.specify/integration.json`):
  `/speckit-specify`, `/speckit-clarify`, `/speckit-plan`, `/speckit-checklist`, `/speckit-tasks`, `/speckit-analyze`, `/speckit-implement`, and `/speckit-constitution`.
- **Canonical artifacts** live solely in `specs/<job-id>/` (`spec.md`, `plan.md`, `tasks.md`, plus conditional `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `checklists/`). They are **never** duplicated into `factory/jobs/`.
- **Project constitution** lives in `.specify/memory/constitution.md` and applies across all jobs.
- **Branch decoupling**: Spec Kit tracks the active spec directory via `SPECIFY_FEATURE_DIRECTORY` / `.specify/feature.json` (gitignored), allowing Git branches to use `factory/<job-id>` cleanly.

If Spec Kit is ever missing on a fresh clone/environment, run:

```bash
specify init --here --integration claude
```

---

## Where Files Live

| Path                              | Ownership & Purpose                                                                                                                     |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `.claude/skills/factory/SKILL.md` | `/factory` orchestrator skill (sole writer of `factory/board.json`)                                                                     |
| `.claude/agents/*.md`             | 7 specialized subagents (`spec-coordinator`, `builder`, `reviewer-security`, `reviewer-ux`, `reviewer-ui`, `reviewer-code`, `approver`) |
| `.specify/`                       | Spec Kit v1.4.3 constitution, templates, and scripts                                                                                    |
| `specs/<job-id>/`                 | Canonical Spec Kit artifacts (`spec.md`, `plan.md`, `tasks.md`, etc.)                                                                   |
| `factory/board.json`              | Canonical durable job state (atomic JSON writes by `/factory` only)                                                                     |
| `factory/backlog.md`              | Simple Markdown checkbox queue for `/factory next`                                                                                      |
| `factory/dashboard.html`          | Self-contained HTML/CSS/JS live visual dashboard                                                                                        |
| `factory/jobs/<job-id>/`          | Job-specific reports: `request.md`, `build.md`, `decision.md`, `round-1/review-*.md`, `round-2/review-*.md`                             |

---

## Agent Architecture & Communication

| Agent                      | Model   | Exclusive Write Scope                                                                                 |
| -------------------------- | ------- | ----------------------------------------------------------------------------------------------------- |
| `/factory` (Orchestrator)  | Session | `factory/board.json`, `factory/backlog.md`, `factory/jobs/<id>/request.md`, Git branches & merges     |
| `spec-coordinator`         | Opus    | `specs/<id>/` (via native `/speckit-*` skills)                                                        |
| `builder` (`builder-<id>`) | Opus    | Implementation code, tests, task `[X]` markers in `specs/<id>/tasks.md`, `factory/jobs/<id>/build.md` |
| `reviewer-security`        | Opus    | `factory/jobs/<id>/round-<N>/review-security.md`                                                      |
| `reviewer-ux`              | Sonnet  | `factory/jobs/<id>/round-<N>/review-ux.md`                                                            |
| `reviewer-ui`              | Sonnet  | `factory/jobs/<id>/round-<N>/review-ui.md`                                                            |
| `reviewer-code`            | Sonnet  | `factory/jobs/<id>/round-<N>/review-code.md`                                                          |
| `approver`                 | Opus    | `factory/jobs/<id>/decision.md`                                                                       |

- **File-backed handoffs**: Every agent receives explicit file paths rather than relying on implicit chat context.
- **Strict WAIT FOR ALL**: All four reviewers spawn in parallel. The orchestrator waits until all four files exist and start with `VERDICT: PASS` or `VERDICT: CHANGES` before updating the board or transitioning.
- **Builder resumption**: On rework (max **2** rounds), the orchestrator updates any needed Spec Kit artifacts and resumes the **same** named builder (`builder-<job-id>`) via `SendMessage`. If the original session has terminated across restarts, the orchestrator logs the continuity handoff and spawns a replacement `builder-<job-id>` pointed at `build.md`, branch history, and all prior reviews.

---

## Board Schema (`factory/board.json`)

- **`stage`**: `specifying` | `clarifying` | `planning` | `tasks` | `analyzing` | `implementing` | `review` | `rework` | `approving` | `merging` | `merged` | `needs-human`
- **`sddPhase`**: `specify` | `clarify` | `plan` | `checklist` | `tasks` | `analyze` | `implement`
- **`reviews.<role>`** (`security`, `ux`, `ui`, `code`): `pending` | `PASS` | `CHANGES`
- **`decision`**: `pending` | `APPROVE` | `ESCALATE`
- **Terminal states**: `merged` (completed), `needs-human` (paused for human action)

State transitions are strictly forward through SDD -> `implementing` -> `review`, with a bounded loop `review -> rework -> review` (max 2 rounds), then `review -> approving -> merging -> merged`. Any blocker or round-2 failure transitions to `needs-human`.

---

## Human Escalation (`needs-human`)

A job halts and transitions to `needs-human` when:

- Round 2 reviews still include `VERDICT: CHANGES` (2-round cap enforced)
- The `approver` outputs `ESCALATE`
- Unresolved security, correctness, or conflicting requirement risks exist
- Git working tree is dirty with unrelated changes or a merge conflict occurs
- Spec Kit or required repository tooling is missing

Resolve escalated jobs by inspecting the artifacts in the dashboard (or `factory/jobs/<job-id>/`) and running either `/factory rework <job-id> <note>` or `/factory approve <job-id>`.

---

## Recovering Interrupted Jobs

If a Claude Code session disconnects mid-job:

1. Run `/factory status` to inspect `factory/board.json` alongside on-disk artifacts (`specs/<id>/`, `factory/jobs/<id>/`, and Git branch `factory/<id>`).
2. Because all Spec Kit specs, commits, build reports, and review files are durable on disk, the orchestrator determines the last verified checkpoint and resumes without re-running completed phases or losing committed code.
3. Backlog items remain unchecked (`- [ ]`) until `stage` reaches `merged`.

---

## Modifying the Review Workflow

- **Adjust review criteria**: Edit `.claude/agents/reviewer-security.md`, `reviewer-ux.md`, `reviewer-ui.md`, or `reviewer-code.md`. Keep line-1 `VERDICT: PASS` / `VERDICT: CHANGES` intact so the WAIT FOR ALL parser stays compatible.
- **Add/remove a reviewer**: Add a new `.claude/agents/reviewer-<role>.md`, register the role in `.claude/skills/factory/SKILL.md` (parallel spawn + WAIT FOR ALL list + `board.json` `reviews` map), and add the role key to `REVIEW_ROLES` in `factory/dashboard.html`.
- **Change project-wide rules**: Amend `.specify/memory/constitution.md` with a version bump.
