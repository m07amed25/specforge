<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/specforge-banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/specforge-banner-light.svg" />
    <img alt="SpecForge — Turn any coding agent into a Spec Kit-powered visual software factory" src="assets/brand/specforge-banner-dark.svg" width="100%" />
  </picture>

  <h3>Turn any coding agent into a Spec Kit–powered, parallel-reviewed, visually observable software factory.</h3>

  <p>
    <a href="https://github.com/m07amed25/specforge/actions/workflows/ci.yml"><img src="https://github.com/m07amed25/specforge/actions/workflows/ci.yml/badge.svg" alt="SpecForge CI" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-111827?style=flat-square" alt="MIT License" /></a>
    <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Standard-agentskills.io-EA580C?style=flat-square" alt="Agent Skills Standard" /></a>
    <a href="https://github.com/github/spec-kit"><img src="https://img.shields.io/badge/GitHub%20Spec%20Kit-v1.4%2B-059669?style=flat-square" alt="GitHub Spec Kit v1.4+" /></a>
    <img src="https://img.shields.io/badge/Dependencies-Zero%20(Python%203)-334155?style=flat-square" alt="Zero Dependencies" />
    <img src="https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0F172A?style=flat-square" alt="Cross-OS" />
  </p>

  <p>
    <a href="#prerequisites--installation">Install</a> &middot;
    <a href="#getting-started-in-3-steps">Quick Start</a> &middot;
    <a href="#skill-commands-guide">Commands</a> &middot;
    <a href="#live-visual-dashboard">Dashboard</a> &middot;
    <a href="#how-it-works">How It Works</a> &middot;
    <a href="#configuration">Configuration</a> &middot;
    <a href="#under-the-hood">CLI &amp; Architecture</a>
  </p>
</div>

---

**SpecForge** gives your coding agent a disciplined, end-to-end engineering workflow instead of ad-hoc single-prompt coding. For every task, it creates an isolated Git branch (or worktree), writes specs or a root-cause analysis first, implements the change, runs deterministic checks and secret scans, dispatches **parallel independent read-only reviewers**, and only merges or opens a PR after an independent **Approver** verifies everything — all tracked in a **zero-build live HTML dashboard**.

Packaged as both a universal **`agentskills.io` skill** (`/specforge`) and a **GitHub Spec Kit extension** (`specify extension add`), it works across **Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Windsurf, Cline**, and more — with **zero runtime dependencies**.

<div align="center">
  <br />
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/dashboard-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/dashboard-light.png" />
    <img alt="SpecForge Live Visual Dashboard showing active review rounds, human escalation card, merged pipeline, KPI metrics, and backlog queue" src="assets/screenshots/dashboard-dark.png" width="100%" />
  </picture>
  <sub><em><code>factory/dashboard.html</code> — zero-build, single-file live board tracking the pipeline, parallel reviews, worktrees, analytics, live Git diffs, and one-click escalation commands in adaptive dark &amp; light mode.</em></sub>
</div>

---

## Why SpecForge?

Ad-hoc agent runs often skip design, edit directly on `main`, review their own diff, and claim "tests pass" without proof. SpecForge replaces prompt-only promises with **programmatic gates and isolated roles**:

| Common Problem                           | How SpecForge Solves It                                                                                                                                                                                                                                                                                  |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Skipped design & spec drift**          | Full features run **GitHub Spec Kit** (`Specify → Clarify → Plan → Tasks → Analyze`) in `specs/<job-id>/` before writing application code. Bugfixes require `rca.md` + a failing regression test first; refactors require characterization tests first.                                                  |
| **Self-review & rubber-stamping**        | Dispatches **independent read-only reviewers** (`security`, `ux`, `ui`, `code`, plus auto-routed/plug-in `qa`, `perf`, `data`, `devops`) in parallel and blocks progression via `validate_round.py` unless every review is fresh, complete, and backed by evidence.                                      |
| **Hidden blast radius & review fatigue** | `blast_radius.py` + `run_checks.py` score every diff (`0–100` → `LOW`/`MEDIUM`/`HIGH`/`CRITICAL`) using **reverse-import fan-in**, public signature changes, test gaps, and domain surfaces — **auto-routing specialist reviewers** into `WAIT FOR ALL`, requiring human sign-off on `CRITICAL` risk, and generating a **Spec-to-Code Traceability Matrix** (`FR-*`/`T00*` → exact files & proving tests) in `build.md`, `checks.md`, and `pr-body.md`. |
| **Endless rework loops**                 | Caps rework at `maxRounds` (default **2**), resumes the **same builder** with full context, resolves reviewer conflicts by **`Constitution > Security > Spec > Code > UX > UI`**, and halts cleanly to `needs-human` if unresolved.                                                                      |
| **Unverified "all tests pass" claims**   | Runs `run_checks.py` + `verify_rules.py` (tests, lint, typecheck, build, **diff-aware coverage**, **bugfix Red-to-Green TDD proof**, **architectural/dependency boundaries**, **live UI/API runtime smoke checks**, hardcoded-secret scan, protected paths, merge-conflict dry-run) and an independent read-only **Approver** before any merge or PR is allowed. |
| **Dirty Git trees & lock-in**            | Isolates concurrent jobs with `git worktree`, never touches your uncommitted files, enforces atomic `board.json` writes via `board.py`, and works across 40+ coding agents on Linux, macOS, and Windows.                                                                                                 |

---

## Prerequisites & Installation

### Prerequisites

- **Required for all tracks**:
  - **Git** (`git` on `PATH`; Git 2.38+ recommended for non-destructive merge-conflict dry-runs)
  - **Python 3.9+** (`python3` on macOS/Linux or `python` on Windows — standard library only, no `pip install`)
  - A **Git repository** with at least one commit and a base branch (e.g., `main` or `master`)
- **Required for full SDD features (`/specforge <feature>`)**:
  - **[GitHub Spec Kit](https://github.com/github/spec-kit)** initialized in the target repo (`.specify/`)
  - _(Bugfixes, refactors, and quick hotfixes work without `.specify/`.)_
- **Optional**:
  - **`gh` or `glab` CLI** (only required if you set `"deliveryMode": "pr"` in `factory/config.json`)

### Install SpecForge

#### Option 1 — Universal Agent Skill (`npx skills`) · Recommended

Installs `/specforge` across **40+ `agentskills.io`-compatible coding agents**:

```bash
# Install globally for all projects and agents
npx skills add m07amed25/specforge -g

# Or install into a single repository
npx skills add m07amed25/specforge
```

#### Option 2 — GitHub Spec Kit Extension (`specify extension add`)

Registers `/speckit-specforge-run` and `/speckit-specforge-init` (or dotted equivalents matching `.specify/integration.json`):

```bash
specify extension add --from https://github.com/m07amed25/specforge
```

#### Option 3 — Manual Global Install

<details>
<summary>macOS / Linux (Bash)</summary>

```bash
git clone https://github.com/m07amed25/specforge.git /tmp/specforge
mkdir -p ~/.agents/skills
cp -r /tmp/specforge/skills/specforge ~/.agents/skills/specforge
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
git clone https://github.com/m07amed25/specforge.git "$env:TEMP\specforge"
New-Item -ItemType Directory -Force -Path "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\specforge\skills\specforge" "$HOME\.agents\skills\specforge"
```

</details>

### Verify Prerequisites After Installing

SpecForge automatically checks prerequisites on your **first `/specforge` run** and stops with exact fix commands if anything required is missing. You can also check your environment immediately in the terminal:

```bash
# macOS / Linux
python3 ~/.agents/skills/specforge/scripts/init_factory.py --target . --prereqs

# Windows (PowerShell)
python "$HOME\.agents\skills\specforge\scripts\init_factory.py" --target . --prereqs
```

---

## Getting Started in 3 Steps

### Step 1 — Initialize Spec Kit in Your Repo _(for full feature jobs)_

```bash
specify init --here --integration claude   # or codex, cursor-agent, gemini, copilot, opencode, generic
```

_(Skip this step if you only want to run `fix`, `refactor`, `quick`, or `doctor` first.)_

### Step 2 — Run Your First Command

Pick the track that matches what you're doing:

```mermaid
flowchart LR
    START(["What are you working on?"]) --> FEAT["New feature"]
    START --> BUG["Bug or crash"]
    START --> REF["Refactor / cleanup"]
    START --> QUICK["Small tweak or hotfix"]
    START --> OPS["Setup, queue, or release"]

    FEAT --> C_FEAT["/specforge &lt;feature&gt;<br/>Full Spec Kit SDD + 4 Reviews"]
    BUG --> C_BUG["/specforge fix &lt;bug&gt;<br/>RCA + Failing Test First"]
    REF --> C_REF["/specforge refactor &lt;scope&gt;<br/>Characterization Tests First"]
    QUICK --> C_QUICK["/specforge quick &lt;task&gt;<br/>Fast Track + Targeted Tests"]
    OPS --> C_OPS["/specforge doctor · next · status · release"]

    style START fill:#111827,stroke:#334155,color:#F8FAFC
    style C_FEAT fill:#059669,stroke:#047857,color:#FFFFFF
    style C_BUG fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
    style C_REF fill:#2563EB,stroke:#1D4ED8,color:#FFFFFF
    style C_QUICK fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style C_OPS fill:#1E293B,stroke:#64748B,color:#F8FAFC
```

On your first run, SpecForge automatically scaffolds `factory/` (`board.json`, `dashboard.html`, `backlog.md`, `lessons.md`, `README.md`) without overwriting existing files.

### Step 3 — Open the Live Visual Dashboard

```bash
# Recommended: SpecForge zero-dep server (resolves active worktrees & enables Live Git Diff)
python3 ~/.agents/skills/specforge/scripts/serve_dashboard.py --target .
# Open http://127.0.0.1:8000/factory/dashboard.html
```

_(On Windows use `python`. If you cloned SpecForge locally, you can also run `python skills/specforge/scripts/serve_dashboard.py --target .`.)_

---

## Skill Commands Guide

### How to Invoke Commands

Use whichever format matches your agent and installation method:

| Install Method                      | Format                             | Example                                                 |
| ----------------------------------- | ---------------------------------- | ------------------------------------------------------- |
| **Open Agent Skill (`npx skills`)** | `/specforge <command>`             | `/specforge fix Login timeout on retry`                 |
| **Spec Kit Extension (hyphen)**     | `/speckit-specforge-run <command>` | `/speckit-specforge-run doctor`                         |
| **Spec Kit Extension (dot)**        | `/speckit.specforge.run <command>` | `/speckit.specforge.run status`                         |
| **Agents without slash commands**   | Natural language in chat           | `Use the specforge skill to fix Login timeout on retry` |

### Command Quick Reference

| Command                               | Purpose                                                                                                 |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `/specforge <feature>`                | **Feature track**: Spec Kit SDD → build → checks → parallel reviews → approve → merge/PR                |
| `/specforge fix <bug>`                | **Bugfix track**: reproduce → `rca.md` → failing regression test first → minimal fix → review → deliver |
| `/specforge refactor <scope>`         | **Refactor track**: characterization tests first → behavior-preserving refactor → review → deliver      |
| `/specforge quick <task>`             | **Fast track**: minimal scope brief → targeted tests → 1-round streamlined review → deliver             |
| `/specforge add <item>`               | Append a task to `factory/backlog.md` (supports `[bugfix]`, `[refactor]`, `[quick]`, `[depends: <id>]`) |
| `/specforge next`                     | Pick and run the first eligible unchecked item in `factory/backlog.md`                                  |
| `/specforge status`                   | Show live pipeline status and detect interrupted jobs                                                   |
| `/specforge resume <job-id>`          | Resume an interrupted job from its last verified on-disk checkpoint                                     |
| `/specforge rework <job-id> <note>`   | Send a job back to its original builder with feedback for a fresh review round                          |
| `/specforge approve <job-id>`         | Review unresolved risks on a `needs-human` job and deliver after confirmation                           |
| `/specforge cancel <job-id> [reason]` | Cancel a non-merged job cleanly while keeping its audit trail and cleaning up worktrees                 |
| `/specforge doctor` / `onboard`       | Audit prerequisites, discover test/lint/build commands, and score Agent Readiness (0–100)               |
| `/specforge release [since]`          | Generate grouped Markdown release notes / `CHANGELOG.md` from merged jobs                               |
| `/speckit-specforge-init`             | _(Extension command)_ Scaffold `factory/` and run `--doctor` in one step                                |

### Copy-Pasteable Examples

#### 1. Build & Ship Code

```text
# Full Spec Kit SDD feature
/specforge Add sliding-window API rate limiting for /api/v1/* endpoints

# Root-cause bugfix (writes rca.md + failing test before patching)
/specforge fix Checkout crashes with TypeError when cart has 0 items

# Behavior-preserving refactor (locks behavior with tests first)
/specforge refactor Extract JWT validation into reusable auth middleware

# Small hotfix or chore (fast 1-round review)
/specforge quick Increase webhook retry timeout from 5s to 15s
```

#### 2. Queue & Process a Backlog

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

#### 3. Inspect, Recover & Resolve Escalations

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

#### 4. Diagnostics & Release Notes

```text
# Check prerequisites + score Agent Readiness (0-100)
/specforge doctor

# Generate release notes from all merged jobs (or since a tag/date)
/specforge release
/specforge release v2.0.0
```

<details>
<summary><strong>Example: What SpecForge creates on disk &amp; in Git for a single job</strong></summary>

Running `/specforge Add sliding-window API rate limiting` creates job `001-sliding-window-api-rate` on branch `factory/001-sliding-window-api-rate`:

```text
specs/001-sliding-window-api-rate/             # Canonical GitHub Spec Kit artifacts (never duplicated)
├── spec.md                                    # Clarified requirements & acceptance scenarios
├── plan.md                                    # Architecture, design & verification strategy
├── tasks.md                                   # Dependency-ordered tasks (- [ ] T001 ...)
├── checklists/requirements.md                 # Requirements & optional domain checklists
└── contracts/                                 # Conditional API/schema contracts

factory/jobs/001-sliding-window-api-rate/      # Orchestration, checks, reviews & audit trail
├── request.md                                 # Verbatim user request + metadata
├── build.md                                   # Implementation summary, commits & rework log
├── checks.json / checks.md                    # Deterministic checks, secret scan & merge dry-run
├── round-1/
│   ├── review-security.md                     # VERDICT: PASS | PASS (N/A) | CHANGES + evidence
│   ├── review-ux.md
│   ├── review-ui.md
│   └── review-code.md
└── decision.md                                # APPROVE | ESCALATE + independent verification
```

**Clean Git delivery**:

1. Code, tests, `specs/<job-id>/`, and `factory/jobs/<job-id>/` are committed on `factory/<job-id>`.
2. After `approver` outputs `APPROVE` and passes validation, SpecForge either merges into `<DEFAULT_BRANCH>` (`git merge --no-ff`) or pushes and opens a PR (`deliveryMode: "pr"`).
3. Updated `factory/board.json`, `factory/backlog.md`, and `factory/lessons.md` are committed cleanly on `<DEFAULT_BRANCH>`.

</details>

---

## Live Visual Dashboard

`factory/dashboard.html` is a **single self-contained HTML/CSS/JS file** with **0 build steps, 0 frameworks, and 0 external CDNs**.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/dashboard-drawer-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/dashboard-drawer-light.png" />
    <img alt="SpecForge Dashboard slide-over artifact inspector displaying a rendered Security Review with VERDICT: PASS badge and file evidence" src="assets/screenshots/dashboard-drawer-dark.png" width="100%" />
  </picture>
  <sub><em>Slide-over Artifact Inspector — click any job card to read specs, build logs, round-by-round reviews, decisions, and live Git diffs inline.</em></sub>
</div>

<br />

- **Live Sync**: Polls `board.json` and `backlog.md` every 5s with pause/resume controls and keyboard shortcuts (`/` search, `r` refresh, `Esc` close).
- **Pipeline & Badges**: Tracks all 9 stages, track pills (`feature`, `bugfix`, `refactor`, `quick`), `Checks: PASS/FAIL`, clickable PR links, `tasks.md` progress bars, and active worktrees.
- **Artifact Inspector & Live Git Diff**: Renders `specs/`, `rca.md`, `build.md`, `checks.md`, `pr-body.md`, `lessons.md`, reviews, and `decision.md` inline, plus a syntax-tinted **Live Git Diff** tab via `serve_dashboard.py`.
- **Built-in Analytics & Escalations**: Computes first-pass review rate, average lead time, and rework rate by role, and provides one-click copy buttons for `approve`, `rework`, and `cancel` on `needs-human` cards.

---

## How It Works

### Multi-Track Pipeline & Safety Gates

```mermaid
flowchart TD
    REQ(["User Prompt or /specforge next"]) --> TRACK{"Select Track"}

    TRACK -- "feature" --> SDD["Spec Coordinator: Specify → Clarify → Plan → Tasks → Analyze"]
    TRACK -- "fix" --> RCA["Bug Investigator: Reproduce → rca.md → Failing Test Plan"]
    TRACK -- "refactor" --> CHAR["Plan: Invariants + Characterization Tests First"]
    TRACK -- "quick" --> FAST["Minimal Scope Brief"]

    SDD --> BUILD["Builder on factory/job-id or ../wt-job-id"]
    RCA --> BUILD
    CHAR --> BUILD
    FAST --> BUILD

    BUILD --> CHECKS["run_checks.py: Tests · Secret Scan · Protected Paths · Merge Dry-Run"]
    CHECKS -- "Fail or Violation" --> BUILD
    CHECKS -- "All Green" --> REVS

    subgraph REVS["Parallel Independent Reviews (Read-Only)"]
        direction LR
        REV_SEC["Security"]
        REV_UX["UX"]
        REV_UI["UI"]
        REV_CODE["Code"]
        REV_OPT["Plug-ins: QA · Perf · Data · DevOps"]
    end

    REVS --> BARRIER{"WAIT FOR ALL Barrier (validate_round.py)"}

    BARRIER -- "All PASS" --> APPROVER{"Independent Approver (Re-verifies Checks)"}
    BARRIER -- "CHANGES, rounds left" --> REWORK["Conflict Precedence + Resume Same Builder"]
    REWORK --> BUILD
    BARRIER -- "CHANGES, max rounds hit" --> HUMAN(["needs-human: approve · rework · cancel"])

    APPROVER -- "ESCALATE" --> HUMAN
    APPROVER -- "APPROVE + checks.json PASS" --> DELIVER{"deliveryMode"}

    DELIVER -- "local" --> MERGE(["Safe --no-ff Merge + Commit Board"])
    DELIVER -- "pr" --> PR(["Push Branch + pr-body.md + Open PR"])

    MERGE --> MEM(["Capture Lessons in factory/lessons.md"])
    PR --> MEM

    style REQ fill:#111827,stroke:#334155,color:#F8FAFC
    style BUILD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style CHECKS fill:#0F172A,stroke:#38BDF8,color:#F8FAFC
    style BARRIER fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style APPROVER fill:#1E293B,stroke:#38BDF8,color:#F8FAFC
    style MERGE fill:#059669,stroke:#047857,color:#FFFFFF
    style PR fill:#2563EB,stroke:#1D4ED8,color:#FFFFFF
    style HUMAN fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
    style MEM fill:#0F172A,stroke:#10B981,color:#F8FAFC
```

### Least-Privilege Write Boundaries

No specialist role can edit `factory/board.json`, merge branches, or approve its own code:

```mermaid
flowchart LR
    ORCH["Orchestrator (/specforge)"] -->|"sole writer via board.py"| BOARD["factory/board.json · backlog.md · lessons.md · Git Merge/PR"]
    SC["Spec Coordinator"] -->|"write only"| SPECS["specs/job-id/*"]
    BI["Bug Investigator"] -->|"write only"| RCA_F["factory/jobs/job-id/rca.md"]
    BLD["Builder (builder-job-id)"] -->|"write on feature branch"| CODE["App Code · Tests · tasks.md checkmarks · build.md"]
    REV["Parallel Reviewers (Read-Only)"] -->|"write own file only"| RFILE["round-N/review-role.md"]
    APP["Approver (Read-Only)"] -->|"write only"| DEC["factory/jobs/job-id/decision.md"]

    style ORCH fill:#111827,stroke:#F97316,color:#F8FAFC
    style BLD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style REV fill:#1E293B,stroke:#38BDF8,color:#F8FAFC
    style APP fill:#059669,stroke:#047857,color:#FFFFFF
```

<details>
<summary><strong>All 12 Portable Role Playbooks (<code>skills/specforge/references/roles/</code>)</strong></summary>

| Role                            | Playbook                                                                         | Write Boundary                                     | Responsibility                                                                                  |
| ------------------------------- | -------------------------------------------------------------------------------- | -------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| **Spec Coordinator**            | [`spec-coordinator.md`](skills/specforge/references/roles/spec-coordinator.md)   | `specs/<job-id>/`                                  | Runs native Spec Kit `Specify → Clarify → Plan → Checklist → Tasks → Analyze`.                  |
| **Bug Investigator**            | [`bug-investigator.md`](skills/specforge/references/roles/bug-investigator.md)   | `factory/jobs/<job-id>/rca.md`                     | Reproduces bugs, isolates root cause with evidence, and defines the failing-test-first plan.    |
| **Builder**                     | [`builder.md`](skills/specforge/references/roles/builder.md)                     | App code, tests, `tasks.md` checkmarks, `build.md` | Implements changes on `factory/<job-id>`, runs checks, commits cleanly, and resumes on rework.  |
| **Security Reviewer**           | [`reviewer-security.md`](skills/specforge/references/roles/reviewer-security.md) | `round-<N>/review-security.md`                     | Audits injection vectors, auth/privilege boundaries, secrets, SSRF/CSRF/CORS, and dependencies. |
| **UX Reviewer**                 | [`reviewer-ux.md`](skills/specforge/references/roles/reviewer-ux.md)             | `round-<N>/review-ux.md`                           | Audits user journeys, error/empty/loading states, accessibility, and CLI/API ergonomics.        |
| **UI Design Reviewer**          | [`reviewer-ui.md`](skills/specforge/references/roles/reviewer-ui.md)             | `round-<N>/review-ui.md`                           | Audits layout hierarchy, responsiveness, and design tokens (`PASS (N/A)` when no UI changed).   |
| **Code Reviewer**               | [`reviewer-code.md`](skills/specforge/references/roles/reviewer-code.md)         | `round-<N>/review-code.md`                         | Audits correctness, edge cases, architecture vs. `plan.md`, maintainability, and test coverage. |
| **QA Reviewer** _(plug-in)_     | [`reviewer-qa.md`](skills/specforge/references/roles/reviewer-qa.md)             | `round-<N>/review-qa.md`                           | Adversarial QA: boundary values, negative paths, flakiness, and independent E2E checks.         |
| **Perf / SRE** _(plug-in)_      | [`reviewer-perf.md`](skills/specforge/references/roles/reviewer-perf.md)         | `round-<N>/review-perf.md`                         | Audits N+1 queries, leaks, timeouts/retries/idempotency, concurrency, and observability.        |
| **Data & Contract** _(plug-in)_ | [`reviewer-data.md`](skills/specforge/references/roles/reviewer-data.md)         | `round-<N>/review-data.md`                         | Audits schema evolution, expand-contract migrations, rollback safety, and API contracts.        |
| **DevOps** _(plug-in)_          | [`reviewer-devops.md`](skills/specforge/references/roles/reviewer-devops.md)     | `round-<N>/review-devops.md`                       | Audits dependency supply chain, `.env.example`, containers/IaC, cross-OS portability, and CI.   |
| **Approver**                    | [`approver.md`](skills/specforge/references/roles/approver.md)                   | `factory/jobs/<job-id>/decision.md`                | Independent skeptical verifier; re-verifies checks before issuing `APPROVE` or `ESCALATE`.      |

</details>

---

## Works With Any Coding Agent

SpecForge's orchestrator ([`skills/specforge/SKILL.md`](skills/specforge/SKILL.md)) adapts automatically to your host agent and auto-detects `.specify/integration.json` (`-` vs `.` separator, `ps`/`sh`/`py` scripts):

| Capability           | Claude Code                           | Antigravity                      | Codex / Cursor / Gemini CLI / Copilot / OpenCode / Others              |
| -------------------- | ------------------------------------- | -------------------------------- | ---------------------------------------------------------------------- |
| **Spawn specialist** | `Agent` tool (`name: "builder-<id>"`) | `invoke_subagent`                | Native subagent tool when available, or isolated single-role passes    |
| **Resume builder**   | `SendMessage` to `builder-<job-id>`   | `send_message` to builder        | Native resume/message, or file-backed handoff via `build.md` & Git log |
| **Parallel reviews** | Launched in one parallel turn         | Parallel `invoke_subagent` calls | Parallel subagents when supported, always gated by `validate_round.py` |

---

## Configuration

SpecForge works out of the box with zero configuration. To customize reviewer roles, checks, protected paths, PR delivery, worktree isolation, or per-track profiles, create an optional `factory/config.json`:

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
  "budgets": {
    "maxTokensPerJob": 500000,
    "maxCostUsdPerJob": 5.0,
    "warnAtPct": 80,
    "haltOnExceed": true
  }
}
```

| Option               | Default                                                    | What It Controls                                                                                                                                                                                |
| -------------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `roles`              | `["security", "ux", "ui", "code"]`                         | Default reviewer roles. Plug-in playbooks also ship for `qa`, `perf`, `data`, and `devops`.                                                                                                     |
| `maxRounds`          | `2`                                                        | Maximum review rounds before unresolved `VERDICT: CHANGES` escalates to `needs-human`.                                                                                                          |
| `worktreeMode`       | `"auto"`                                                   | `"auto"` (use `../wt-<job-id>` on concurrent jobs), `"always"`, or `"never"`.                                                                                                                   |
| `deliveryMode`       | `"local"`                                                  | `"local"` (`git merge --no-ff`) or `"pr"` (push branch, write `pr-body.md`, open PR).                                                                                                           |
| `conflictPrecedence` | `["constitution", "security", "spec", "code", "ux", "ui"]` | Tie-breaker hierarchy when two reviewers disagree during rework.                                                                                                                                |
| `checks`             | `{}`                                                       | Verification commands (`lint`, `typecheck`, `test`, `build`) run by `run_checks.py` and gated before merge/PR.                                                                                  |
| `protectedPaths`     | `[]`                                                       | Paths/globs that trigger a guardrail alert when modified.                                                                                                                                       |
| `profiles`           | Built-in track defaults                                    | Per-track overrides (`feature`, `bugfix`, `refactor`, `quick`) for `roles` and `maxRounds`.                                                                                                     |
| `blastRadius`        | Enabled (`25/50/75`)                                       | Controls diff risk scoring (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in hotspots, `autoRouteRoles` into `WAIT FOR ALL`, `escalateOnCritical` human gate, and `customRoleTriggers`. |
| `verification`       | TDD on for `bugfix`                                        | Enforces diff-aware coverage (`minDiffCoverage` on LCOV/Cobertura XML) and bugfix Red-to-Green TDD proof in `build.md`.                                                                         |
| `architectureRules`  | `{}`                                                       | Deterministic layer boundaries (`forbiddenImports`) and dependency governance (`forbiddenDependencies`, `maxNewDependencies`).                                                                  |
| `runtimeChecks`      | `{}`                                                       | Live UI/API smoke commands (with console-error detection) or HTTP contract probes, plus `factory/jobs/<job-id>/evidence/` artifact indexing.                                                    |
| `gates`              | All `false`                                                | Configurable HITL checkpoints (`afterPlan`, `afterTasks`, `beforeMerge`, or `--pause-after plan`) that pause for human sign-off via `board.py approve-gate`.                                    |
| `budgets`            | Uncapped (`warnAtPct: 80`)                                 | Per-job token/USD caps (`maxTokensPerJob`, `maxCostUsdPerJob`, `haltOnExceed`) tracked via `board.py record-usage` and displayed on `dashboard.html`.                                           |

---

## Under the Hood

All state transitions, prerequisite checks, blast-radius impact analysis, verification runs, review barriers, dashboard serving, and integrity checks are enforced by **eight zero-dependency Python 3 scripts** in [`skills/specforge/scripts/`](skills/specforge/scripts/):

| Script                                                              | Responsibility                                                                                                                                                                                                                                             |
| ------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`init_factory.py`](skills/specforge/scripts/init_factory.py)       | Non-destructive `factory/` bootstrapper, `--prereqs` checklist, Git/Spec Kit/stack detector, `config.json` validator, and `--doctor` Agent Readiness scorer.                                                                                               |
| [`board.py`](skills/specforge/scripts/board.py)                     | Sole-writer CLI for `factory/board.json` (atomic UTF-8 no-BOM writes, state-machine guards, auto-routed role enforcement, `CRITICAL` risk gate, `generate-pr-body`, worktree resolution, backlog, PR tracking, cancellation, changelog, crash recovery).    |
| [`validate_round.py`](skills/specforge/scripts/validate_round.py)   | Programmatic `WAIT FOR ALL` anti-rubber-stamp barrier + `--validate-decision` with branch/worktree-aware `--check-freshness`.                                                                                                                              |
| [`blast_radius.py`](skills/specforge/scripts/blast_radius.py)       | Deterministic diff blast-radius risk scorer (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in hotspot analyzer, public API signature change detector, specialist auto-role router, and Spec-to-Code Traceability Matrix builder.                   |
| [`verify_rules.py`](skills/specforge/scripts/verify_rules.py)       | Deterministic diff-aware coverage checker (LCOV/Cobertura), bugfix Red-to-Green TDD verifier, architectural boundary & dependency rules checker, and live UI/API runtime smoke-check runner.                                                               |
| [`run_checks.py`](skills/specforge/scripts/run_checks.py)           | Deterministic check runner (`checks.json` + `checks.md`), hardcoded secret & `.env` diff scanner, `protectedPaths` guardrail, blast-radius & traceability report, architecture/coverage/TDD/runtime verifier, and `git merge-tree` conflict dry-run.       |
| [`serve_dashboard.py`](skills/specforge/scripts/serve_dashboard.py) | Localhost-only HTTP server with transparent worktree artifact resolution and read-only `/api/diff/<job-id>`.                                                                                                                         |
| [`check_integrity.py`](skills/specforge/scripts/check_integrity.py) | Verifies template sync, Python script compilation, `board.json` schema/BOM hygiene, all 12 role contracts, and `node --check` on dashboard JS.                                                                                       |

<details>
<summary><strong>Full CLI Script Reference</strong></summary>

```bash
# 1. Check prerequisites, bootstrap, or score Agent Readiness (--doctor)
python3 skills/specforge/scripts/init_factory.py --target . --prereqs
python3 skills/specforge/scripts/init_factory.py --target . [--check-only] [--doctor] [--init-constitution] [--force]

# 2. Sole-writer board.json state machine, backlog, PR, cancel, changelog & recovery
python3 skills/specforge/scripts/board.py allocate-id      --target . --title "<title>" [--slug "<slug>"]
python3 skills/specforge/scripts/board.py create-job       --target . --id "<job-id>" --title "<title>" [--type feature|bugfix|refactor|quick] [--issue "<ref>"] [--delivery-mode local|pr] [--backlog-item "<item>"] [--worktree-path "<path>"]
python3 skills/specforge/scripts/board.py transition       --target . --job "<job-id>" --stage "<stage>" [--sdd-phase "<phase>"] [--decision "<APPROVE|ESCALATE>"] [--escalation-reason "<reason>"] [--override]
python3 skills/specforge/scripts/board.py start-round      --target . --job "<job-id>" [--round <N>]
python3 skills/specforge/scripts/board.py record-round     --target . --job "<job-id>" --round <N> [--check-freshness]
python3 skills/specforge/scripts/board.py update-metrics   --target . --job "<job-id>" [--base-branch "<branch>"]
python3 skills/specforge/scripts/board.py record-pr        --target . --job "<job-id>" --url "<pr-url>" [--status open|ci-running|ci-passed|ci-failed|merged]
python3 skills/specforge/scripts/board.py generate-pr-body --target . --job "<job-id>" [--base-branch "<branch>"] [--output "<path>"]
python3 skills/specforge/scripts/board.py approve-gate     --target . --job "<job-id>" --gate plan|tasks|merge [--note "<note>"]
python3 skills/specforge/scripts/board.py record-usage     --target . --job "<job-id>" [--tokens-in <N>] [--tokens-out <N>] [--cost-usd <F>] [--stage "<stage>"]
python3 skills/specforge/scripts/board.py add-backlog      --target . --item "<text>" [--type feature|bugfix|refactor|quick] [--depends "<job-id>"]
python3 skills/specforge/scripts/board.py complete-backlog --target . --job "<job-id>"
python3 skills/specforge/scripts/board.py cancel-job       --target . --job "<job-id>" [--reason "<reason>"]
python3 skills/specforge/scripts/board.py changelog        --target . [--since "<YYYY-MM-DD>"] [--write CHANGELOG.md]
python3 skills/specforge/scripts/board.py recover          --target . [--job "<job-id>"]

# 3. Deterministic checks, secret scanner, protected paths, blast-radius analysis & merge dry-run
python3 skills/specforge/scripts/run_checks.py --target . --job "<job-id>" [--auto] [--cmd name=command]

# 3b. Standalone blast-radius risk scorer & auto-role router (JSON or Markdown)
python3 skills/specforge/scripts/blast_radius.py --target . [--base-branch "<branch>"] [--branch HEAD] [--markdown]

# 4. Standalone review barrier & decision validator (exit 0 = valid, 2 = incomplete/invalid)
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --round <N> [--check-freshness] [--worktree-path "<path>"] [--branch "<branch>"] [--roles "security,code"]
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --validate-decision [--check-freshness]

# 5. Live visual dashboard server
python3 skills/specforge/scripts/serve_dashboard.py --target . [--port 8000] [--no-open]

# 6. Repository integrity verifier
python3 skills/specforge/scripts/check_integrity.py --root .
```

_(On Windows, substitute `python` for `python3`.)_

</details>

<details>
<summary><strong>Job State Machine &amp; Worktree Isolation Diagrams</strong></summary>

```mermaid
stateDiagram-v2
    [*] --> specifying: create-job

    specifying --> clarifying: feature track
    clarifying --> planning
    planning --> tasks
    tasks --> analyzing
    analyzing --> implementing

    specifying --> planning: bugfix / refactor
    specifying --> implementing: bugfix / quick
    planning --> implementing: refactor

    implementing --> review: start-round
    review --> approving: All PASS + fresh
    review --> rework: CHANGES, rounds left
    review --> needs_human: CHANGES, max rounds hit
    rework --> review: start-round (N+1)

    approving --> merging: APPROVE + checks PASS (local)
    approving --> pr_open: APPROVE + checks PASS (pr)
    approving --> needs_human: ESCALATE

    merging --> merged: no-ff merge
    pr_open --> merged: PR merged
    pr_open --> rework: PR feedback

    needs_human --> rework: /specforge rework
    needs_human --> merging: /specforge approve
    needs_human --> cancelled: /specforge cancel

    merged --> [*]
    cancelled --> [*]
```

```mermaid
flowchart LR
    subgraph MAIN["Primary Checkout (DEFAULT_BRANCH)"]
        USER["Your Uncommitted Work (Never Touched)"]
        STATE["factory/board.json · backlog.md · lessons.md"]
        SRV["serve_dashboard.py (localhost:8000)"]
    end

    subgraph WT["Isolated Worktree (../wt-job-id on factory/job-id)"]
        WCODE["Feature Code + Tests"]
        WSPEC["specs/job-id/*"]
        WJOBS["factory/jobs/job-id/* (build, checks, reviews, decision)"]
    end

    BROWSER["Browser: /factory/dashboard.html"] -->|"Polls board.json + /api/diff/job-id"| SRV
    SRV -->|"Reads state"| STATE
    SRV -.->|"Transparently resolves active worktree files"| WSPEC
    SRV -.->|"Reads reports and live diff"| WJOBS
    WT -->|"Approved: no-ff merge OR push + PR"| MAIN

    style MAIN fill:#0F172A,stroke:#334155,color:#F8FAFC
    style WT fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style BROWSER fill:#059669,stroke:#047857,color:#FFFFFF
```

See [`skills/specforge/references/board-schema.md`](skills/specforge/references/board-schema.md) for the complete schema, transition guards, and recovery rules.

</details>

<details>
<summary><strong>Repository Layout</strong></summary>

```text
specforge/
├── AGENTS.md                        # Universal cross-agent repository instructions
├── CLAUDE.md                        # Claude Code entry pointer & local setup guide
├── extension.yml                    # GitHub Spec Kit extension manifest (v3.0.0)
├── commands/                        # Spec Kit extension commands (speckit.specforge.run, speckit.specforge.init)
├── assets/
│   ├── brand/                       # Master SVGs, light/dark lockups, favicons & BRAND.md
│   └── screenshots/                 # Adaptive light/dark dashboard previews
├── skills/
│   └── specforge/                   # Canonical Open Agent Skill (/specforge)
│       ├── SKILL.md                 # Cross-agent full-SDLC orchestrator + Agent Runtime Adapter
│       ├── references/              # board-schema.md + 12 portable role playbooks
│       ├── scripts/                 # 8 zero-dependency Python 3 stdlib scripts
│       └── assets/                  # Portable templates: dashboard.html, board.json, backlog.md, lessons.md, constitution.md, README.md
├── tests/                           # Zero-dep Python unittest suite
├── .github/workflows/ci.yml         # Cross-OS GitHub Actions CI (Ubuntu + Windows)
├── .claude/                         # Thin Claude Code wrapper & subagents
├── .specify/                        # Local GitHub Spec Kit installation & constitution
└── factory/                         # Working local factory board, backlog, lessons, dashboard & guide
```

</details>

---

## Development & Verification

SpecForge ships with a zero-dependency `unittest` suite and automated integrity checks verified on **Ubuntu and Windows** via [GitHub Actions CI](.github/workflows/ci.yml):

```bash
# Run all unit & integration tests
python -m unittest discover -s tests -v

# Verify template sync, script syntax, board JSON hygiene, 12 role contracts & dashboard JS
python skills/specforge/scripts/check_integrity.py --root .

# Check prerequisites & Agent Readiness doctor
python skills/specforge/scripts/init_factory.py --target . --prereqs
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```

> **Template Sync Rule**: Keep these four pairs byte-identical (enforced by `check_integrity.py` in CI):
> `skills/specforge/assets/dashboard.html` == `factory/dashboard.html` · `skills/specforge/assets/README.md` == `factory/README.md` · `skills/specforge/assets/lessons.md` == `factory/lessons.md` · `skills/specforge/assets/constitution.md` == `.specify/memory/constitution.md`

### Further Reading

- [`factory/README.md`](factory/README.md) — Concise operational guide embedded in every bootstrapped repo
- [`skills/specforge/SKILL.md`](skills/specforge/SKILL.md) — Full orchestrator workflow, invariants, and Agent Runtime Adapter
- [`skills/specforge/references/board-schema.md`](skills/specforge/references/board-schema.md) — Complete `board.json` and `config.json` specification
- [`.specify/memory/constitution.md`](.specify/memory/constitution.md) — Project-wide engineering & quality governance principles
- [`assets/brand/BRAND.md`](assets/brand/BRAND.md) — Logo lockups, colour palette, and brand guidelines

---

## License

[MIT](LICENSE) &copy; 2026 [Mohamed Reda Ali (`m07amed25`)](https://github.com/m07amed25)
