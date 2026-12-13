# SpecForge — Local Factory Guide

This folder stores SpecForge's live job state (`board.json`), task queue (`backlog.md`), institutional memory (`lessons.md`), optional configuration (`config.json`), and visual dashboard (`dashboard.html`).

```mermaid
flowchart LR
    Req([Feature / Fix / Refactor / Quick]) --> Ref["Refine & Confirm<br/>Prompt Refiner (Features)"]
    Ref --> Prep[Spec Kit / RCA / Plan]
    Prep --> Impl[Build on factory/job-id]
    Impl --> Checks[Automated Checks<br/>Tests · Secrets · Risk]
    Checks --> Rev[Parallel Read-Only Reviews]
    Rev -->|Changes needed| Impl
    Rev -->|All pass| App[Independent Approver]
    App -->|APPROVE| Deliver([Merge or Open PR])
    App -->|ESCALATE| Human([needs-human])

    style Req fill:#111827,stroke:#334155,color:#F8FAFC
    style Ref fill:#1E293B,stroke:#F59E0B,color:#F8FAFC
    style Impl fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style Checks fill:#0F172A,stroke:#38BDF8,color:#F8FAFC
    style Deliver fill:#059669,stroke:#047857,color:#FFFFFF
    style Human fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

---

## Quick Start

### 1. Run a Workflow in Your Coding Agent

Invoke `/specforge` (or `/speckit-specforge-run` / `/speckit.specforge.run`):

| Command | What It Does |
|---|---|
| `/specforge init` | Confirm project type, scaffold `factory/` + constitution, detect & install Git/Spec Kit + Superpowers (`obra/superpowers`, + Impeccable & `.impeccable.md` for frontend/UI projects only), and configure `config.json` |
| `/specforge <feature>` | Prompt Refiner (review cases + confirm with user) → Spec Kit plan → build → checks → parallel reviews → approve → merge/PR |
| `/specforge fix <bug>` | Reproduce → `rca.md` → failing regression test first → minimal fix → review |
| `/specforge refactor <scope>` | Characterization tests first → behavior-preserving refactor → review |
| `/specforge quick <task>` | Fast track for small chores/hotfixes with targeted tests & 1-round review |
| `/specforge add <item>` / `next` | Queue tasks in `factory/backlog.md` and run the next eligible item |
| `/specforge doctor` | Discover lint/test/build commands and score Agent Readiness (0–100) |
| `/specforge status` / `resume <id>` | Show board status and recover interrupted jobs from disk |
| `/specforge rework <id> <note>` | Send feedback back to the job's builder for a fresh review round |
| `/specforge pr-sync <id>` | Poll PR/CI status, triage failed CI logs (`ci-triage.md`), safely merge-sync base branch (no force-push), or auto-complete merged PRs |
| `/specforge approve <id>` | Review unresolved risks on a `needs-human` job and deliver |
| `/specforge cancel <id> [reason]` | Cancel a non-merged job cleanly and keep its audit trail |
| `/specforge release [since]` | Generate grouped Markdown release notes from merged jobs |

### 2. Live Dashboard (Auto-Opens Automatically)

SpecForge automatically starts the localhost dashboard server, opens your browser, and prints the dashboard link on `/specforge init`, active job runs, and `/specforge status` (opt out via `--no-dashboard` or `"dashboard": { "autoOpen": false }` in `factory/config.json`).

To launch, check, or stop it manually:

```bash
python3 skills/specforge/scripts/serve_dashboard.py --target . --ensure
# Windows: python skills/specforge/scripts/serve_dashboard.py --target . --ensure
# Stop background server: python3 skills/specforge/scripts/serve_dashboard.py --target . --stop
```

*(You can also run `python3 -m http.server` from the repo root, though `serve_dashboard.py` adds active worktree artifact resolution and the **Live Git Diff** tab.)*

---

## Files in This Folder

| Path | Purpose |
|---|---|
| `factory/board.json` | Durable job state — mutated **only** by the orchestrator via `scripts/board.py` |
| `factory/backlog.md` | Markdown task queue supporting `[bugfix]`/`[refactor]`/`[quick]` & `[depends: <id>]` |
| `factory/lessons.md` | Engineering lessons captured from rework so future jobs avoid repeat mistakes |
| `factory/config.json` | *(Optional)* Customize `roles`, `profiles`, `checks`, `protectedPaths`, `deliveryMode`, `blastRadius`, `prLoop`, `supplyChain`, `migrations`, `contracts`, `gates`, `promptRefiner`, `budgets`, `superpowers`, `impeccable`, and `dashboard` |
| `.impeccable.md` | *(Frontend/UI projects only)* Project design context scaffolded & initialized via `/impeccable init` during `/specforge init` for `builder`, `reviewer-ui`, and `reviewer-ux` with `pbakaus/impeccable` |
| `factory/dashboard.html` | Self-contained HTML/CSS/JS live dashboard (zero build steps, zero external CDNs) |
| `factory/jobs/<job-id>/` | Per-job audit trail: `request.md`, `refined-request.md`, `rca.md`, `build.md`, `checks.json`/`checks.md`, `ci-triage.md`, `round-<N>/review-*.md`, `decision.md` |

---

## Optional `factory/config.json` Starter

SpecForge works with zero config. Add `factory/config.json` when you want custom checks, PR delivery, extra specialist reviewers (`qa`, `perf`, `data`, `devops`), protected paths, HITL gates, or budgets:

```json
{
  "roles": ["security", "ux", "ui", "code"],
  "maxRounds": 2,
  "worktreeMode": "auto",
  "deliveryMode": "local",
  "checks": {
    "lint": "ruff check .",
    "test": "python -m unittest discover -s tests -v"
  },
  "protectedPaths": [".github/workflows/", "migrations/"],
  "profiles": {
    "bugfix": { "roles": ["security", "code", "qa"], "maxRounds": 2 },
    "refactor": { "roles": ["code", "security"], "maxRounds": 2 },
    "quick": { "roles": ["code", "security"], "maxRounds": 1 }
  }
}
```

- Set `"deliveryMode": "pr"` on repos with protected base branches to push `factory/<job-id>` and open a Pull Request with an auto-generated `pr-body.md`.
- Any failing check, leaked secret, protected-path alert, merge conflict, or `CRITICAL` blast-radius score blocks delivery until fixed or explicitly approved via `/specforge approve <job-id>`.
