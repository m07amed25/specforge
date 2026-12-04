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
    <a href="#why-specforge">Why SpecForge</a> &middot;
    <a href="#install-in-10-seconds">Install</a> &middot;
    <a href="#quick-start">Quick Start</a> &middot;
    <a href="#live-visual-dashboard">Live Dashboard</a> &middot;
    <a href="#how-it-works">How It Works</a> &middot;
    <a href="#cross-agent-support">Agent Support</a> &middot;
    <a href="#configuration">Configuration</a> &middot;
    <a href="#programmatic-guardrails-and-cli-scripts">CLI Scripts</a> &middot;
    <a href="#architecture">Architecture</a> &middot;
    <a href="assets/brand/BRAND.md">Brand Kit</a>
  </p>
</div>

---

**SpecForge** turns any coding agent into a **full-SDLC, parallel-reviewed, visually observable software factory** — covering **Spec Kit features**, **root-cause bugfixes (`fix`)**, **behavior-preserving refactors (`refactor`)**, **quick hotfixes (`quick`)**, **brownfield onboarding & Agent Readiness audits (`doctor`)**, **release changelogs (`release`)**, **12 specialist role playbooks**, a programmatic **`WAIT FOR ALL`** anti-rubber-stamp barrier, **deterministic check/secret/protected-path/merge-conflict guardrails (`run_checks.py`)**, **local merge or Pull Request delivery**, **compounding institutional memory (`lessons.md`)**, and a **single-file live HTML dashboard with Analytics & Live Git Diff**.

Packaged simultaneously as a universal **`agentskills.io` skill** (`npx skills`) and a **GitHub Spec Kit extension** (`specify extension add`), it works across **Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Windsurf, Cline**, and more — with **zero runtime dependencies**.

<div align="center">
  <br />
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/dashboard-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/dashboard-light.png" />
    <img alt="SpecForge Live Visual Dashboard showing active review rounds, human escalation card, merged pipeline, KPI metrics, and backlog queue" src="assets/screenshots/dashboard-dark.png" width="100%" />
  </picture>
  <sub><em><code>factory/dashboard.html</code> — zero-build, single-file live board tracking the 9-stage Spec Kit pipeline, parallel review rounds, worktree isolation, backlog queue, and one-click escalation commands in adaptive dark &amp; light mode.</em></sub>
</div>

---

## Why SpecForge?

Most autonomous coding setups rely on wishful system prompts: one agent invents requirements on the fly, edits code directly on `main`, reviews its own diff, and declares "tests pass" without proof. **SpecForge replaces prompt-only promises with programmatic state transitions, least-privilege roles, and file-backed verification.**

| Failure Mode in Ad-Hoc Agent Runs | How SpecForge Eliminates It |
|---|---|
| **Spec drift & skipped design** | Runs **GitHub Spec Kit's native SDD lifecycle** (`Specify → Clarify → Plan → Checklist → Tasks → Analyze → Implement`) inside `specs/<job-id>/` before a single line of app code is written. |
| **Self-review & rubber-stamping** | Dispatches **4 independent read-only reviewers** (`security`, `ux`, `ui`, `code`) in parallel and blocks progression via `scripts/validate_round.py` unless every review has a valid line-1 verdict, non-empty evidence sections, matching `## Final Verdict`, and fresh timestamps after the latest commit. |
| **Endless rework loops & conflicting feedback** | Caps automated rework at `config.maxRounds` (default **2**), resumes the **same builder** (`builder-<job-id>`) with full context, resolves reviewer contradictions strictly by **`Constitution > Security > Spec > Code > UX > UI`**, and halts cleanly to `needs-human` if unresolved. |
| **Unverified "all tests passed" claims** | Runs an independent read-only **`approver`** that re-executes repository lint/type-check/test/build commands on `factory/<job-id>` and writes `decision.md` (validated via `--validate-decision`) before any merge is permitted. |
| **Dirty Git trees & corrupted JSON state** | Enforces a **sole-writer atomic CLI** (`scripts/board.py`) with transition guards, separates `dirtyUserFiles` from `dirtyFactoryFiles`, isolates concurrent jobs via **`git worktree`**, never force-pushes or assumes `main`, and aborts safely on merge conflicts. |
| **Single-tool lock-in** | One canonical `skills/specforge/SKILL.md` with a built-in **Agent Runtime Adapter** and zero-dependency Python 3 stdlib scripts — portable across 40+ coding agents on Linux, macOS, and Windows. |

---

## Install in 10 Seconds

> **Prerequisites**: `git`, `python3` (or `python` on Windows), and a target repository initialized with [GitHub Spec Kit](https://github.com/github/spec-kit) (`specify init --here --integration <agent>`).

### Option 1 — Universal Agent Skill (`npx skills`) · Recommended

Installs the `specforge` skill (`/specforge`) across **40+ `agentskills.io`-compatible coding agents** with one command:

```bash
# Install globally across all your projects and agents
npx skills add m07amed25/specforge -g

# Or install into a single repository
npx skills add m07amed25/specforge
```

### Option 2 — GitHub Spec Kit Extension (`specify extension add`)

Automatically registers `/speckit-specforge-run` and `/speckit-specforge-init` (or dotted equivalents per `.specify/integration.json`) for **whichever of the 30+ Spec Kit integrations** your repository uses:

```bash
specify extension add --from https://github.com/m07amed25/specforge
```

### Option 3 — Manual Global Install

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

---

## Quick Start

### 1. Initialize Git & GitHub Spec Kit in Your Repo

```bash
specify init --here --integration claude   # or codex, cursor-agent, gemini, copilot, opencode, generic
```

### 2. Invoke the Factory in Your Coding Agent

Use `/specforge` (via Open Agent Skill) or `/speckit-specforge-run` / `/speckit.specforge.run` (via Spec Kit Extension):

| Command | What It Does |
|---|---|
| `/specforge Add API rate limiting` | **Feature track**: full Spec Kit SDD → build → `run_checks.py` → parallel reviews → approval → local merge or PR |
| `/specforge fix Login timeout on retry` | **Bugfix track**: reproduce → `rca.md` root cause → failing regression test first → minimal patch → review → deliver |
| `/specforge refactor Extract auth middleware` | **Refactor track**: characterization tests first → behavior-preserving refactor → review → deliver |
| `/specforge quick Bump timeout to 30s` | **Fast track**: lightweight hotfix/chore with targeted tests & streamlined review profile |
| `/specforge next` | Picks the first eligible unchecked `- [ ]` item in `factory/backlog.md` (honoring `[depends: <id>]` and `[bugfix]`/`[refactor]`/`[quick]` tags) |
| `/specforge doctor` / `/specforge onboard` | Auto-discovers stack + lint/typecheck/test/build commands and scores Agent Readiness (0–100) |
| `/specforge status` / `/specforge resume <job-id>` | Displays the live job summary and runs worktree-aware crash recovery (`board.py recover`) |
| `/specforge rework <job-id> <note>` | Logs timestamped rework notes, updates specs if scope changed, resumes `builder-<job-id>`, and runs a fresh review round |
| `/specforge approve <job-id>` | Surfaces every unresolved risk from a `needs-human` job and delivers only after explicit human confirmation |
| `/specforge cancel <job-id> [reason]` | Cancels a non-merged job cleanly while preserving its audit trail |
| `/specforge release [since]` | Generates grouped Markdown release notes / `CHANGELOG.md` from merged jobs |
| `/speckit-specforge-init` | *(Extension command)* Scaffolds `factory/` (`board.json`, `dashboard.html`, `backlog.md`, `lessons.md`, `README.md`) and runs `--doctor` |

> **Auto-bootstrap on first run**: `scripts/init_factory.py` automatically scaffolds `factory/board.json`, `factory/dashboard.html`, `factory/backlog.md`, `factory/lessons.md`, and `factory/README.md` without ever overwriting existing files. Pass `--init-constitution` to also seed `.specify/memory/constitution.md`.

### 3. Watch the Pipeline Live

```bash
# Recommended: SpecForge zero-dep server (auto-resolves active worktrees & enables Live Git Diff)
python3 skills/specforge/scripts/serve_dashboard.py --target .
# Open http://127.0.0.1:8000/factory/dashboard.html

# Or plain static server from repository root:
python3 -m http.server
# Open http://localhost:8000/factory/dashboard.html
```

*(On Windows use `python` instead of `python3`.)*

<details>
<summary><strong>Example: What SpecForge produces on disk &amp; in Git for a single job</strong></summary>

Running `/specforge Add sliding-window API rate limiting` allocates `001-sliding-window-api-rate` and keeps canonical SDD specs cleanly separated from orchestration reports:

```text
specs/001-sliding-window-api-rate/             # Canonical GitHub Spec Kit artifacts (never duplicated)
├── spec.md                                    # Clarified requirements & acceptance scenarios
├── plan.md                                    # Architecture, design & verification strategy
├── tasks.md                                   # Dependency-ordered tasks (- [X] T001 ...)
├── checklists/requirements.md                 # Requirements & optional domain checklists
└── contracts/                                 # Conditional API/schema contracts when applicable

factory/jobs/001-sliding-window-api-rate/      # Orchestration, review & audit trail
├── request.md                                 # Verbatim persisted user request + metadata
├── build.md                                   # Implementation summary, commits, check outputs & rework log
├── round-1/
│   ├── review-security.md                     # VERDICT: PASS | PASS (N/A) | CHANGES + evidence
│   ├── review-ux.md
│   ├── review-ui.md
│   └── review-code.md
└── decision.md                                # APPROVE | ESCALATE + independent check outputs
```

**Git commit hygiene**:
1. Feature code, tests, `specs/<job-id>/`, and `factory/jobs/<job-id>/` are committed cleanly on `factory/001-sliding-window-api-rate`.
2. After `approver` outputs `APPROVE` (and passes `validate_round.py --validate-decision`), the orchestrator merges into `<DEFAULT_BRANCH>` using `git merge --no-ff`.
3. Updated `factory/board.json` and checked-off `factory/backlog.md` are committed cleanly on `<DEFAULT_BRANCH>` so the next job starts with a pristine working tree.

</details>

---

## Live Visual Dashboard

`factory/dashboard.html` is a **single self-contained HTML/CSS/JS file** — **0 build steps, 0 frameworks, 0 external CDNs**. Open it from any local HTTP server to monitor jobs in real time and inspect every Spec Kit document and review verdict inline.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/dashboard-drawer-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/dashboard-drawer-light.png" />
    <img alt="SpecForge Dashboard slide-over artifact inspector displaying a rendered Security Review with VERDICT: PASS badge and file evidence" src="assets/screenshots/dashboard-drawer-dark.png" width="100%" />
  </picture>
  <sub><em>Slide-over Artifact Inspector — click any job card to browse canonical <code>specs/</code> files, build reports, round-by-round reviewer verdicts, rework notes, and final approval decisions rendered through a built-in XSS-safe Markdown engine.</em></sub>
</div>

<br />

| Dashboard Capability | Details |
|---|---|
| **Zero-Flicker Live Sync** | Polls `board.json` and `backlog.md` every 5 seconds with signature diffing, pause/resume controls, and manual refresh. |
| **9-Stage Pipeline & Metrics** | Visualizes every stage (`Specify → Clarify → Plan → Tasks → Analyze → Implement → Review → Approve → Merge`), `tasks.md` completion bars, active `git worktree` paths, and elapsed job duration. |
| **Slide-Over Artifact Viewer** | Inline XSS-safe Markdown renderer (sanitized hrefs, zero raw HTML execution) with highlighted `VERDICT: PASS` / `CHANGES` / `APPROVE` / `ESCALATE` pills for all `specs/` and `factory/jobs/` files. |
| **Backlog Queue & Search** | Filter by `All`, `Active`, `Needs Human`, `Merged`, or live `Backlog` tab (`factory/backlog.md`) plus instant search by job ID, title, or branch. |
| **One-Click Escalation Actions** | `needs-human` cards surface the exact `escalationReason` alongside one-click copy buttons for `/specforge approve <id>` and `/specforge rework <id> <describe fix>`. |
| **Adaptive Theme & Custom Roles** | Respects OS `prefers-color-scheme` with a persistent Light/Dark toggle and dynamically adapts review badges to custom roles and `maxRounds` defined in `factory/config.json`. |

---

## How It Works

```mermaid
flowchart TD
    REQ(["Feature Request or /specforge next"]) --> SPEC["1. Specify"]
    SPEC --> CLAR["2. Clarify"]
    CLAR --> PLAN["3. Plan & Checklist"]
    PLAN --> TASKS["4. Tasks"]
    TASKS --> ANALYZE["5. Analyze"]
    ANALYZE --> BUILD["6. Implement (builder-job-id)"]

    BUILD --> REV_SEC["Security Review"]
    BUILD --> REV_UX["UX Review"]
    BUILD --> REV_UI["UI Design Review"]
    BUILD --> REV_CODE["Code Quality Review"]

    REV_SEC --> BARRIER{"WAIT FOR ALL Barrier<br/>(validate_round.py)"}
    REV_UX --> BARRIER
    REV_UI --> BARRIER
    REV_CODE --> BARRIER

    BARRIER -- "All PASS" --> APPROVER{"Independent Approver<br/>(Re-runs Repo Checks)"}
    BARRIER -- "Any CHANGES (round &lt; maxRounds)" --> REWORK["Conflict Precedence &amp;<br/>Resume Same Builder"]
    REWORK --> BUILD
    BARRIER -- "Any CHANGES (round &gt;= maxRounds)" --> HUMAN(["needs-human"])

    APPROVER -- "APPROVE (--validate-decision)" --> MERGE(["Safe --no-ff Merge &amp; Commit Board"])
    APPROVER -- "ESCALATE" --> HUMAN

    style REQ fill:#111827,stroke:#334155,color:#F8FAFC
    style BUILD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style BARRIER fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style APPROVER fill:#1E293B,stroke:#38BDF8,color:#F8FAFC
    style MERGE fill:#059669,stroke:#047857,color:#FFFFFF
    style HUMAN fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

### The 12 Specialized Roles & Least-Privilege Boundaries

Every role is defined as a portable, agent-agnostic Markdown playbook under [`skills/specforge/references/roles/`](skills/specforge/references/roles/) with explicit input contracts, output schemas, and strict write boundaries. **No role may modify `factory/board.json`, merge branches, or approve its own work.**

| Role | Playbook | Tier | Exclusive Write Boundary | Responsibility |
|---|---|---|---|---|
| **Spec Coordinator** | [`spec-coordinator.md`](skills/specforge/references/roles/spec-coordinator.md) | High-Reasoning | `specs/<job-id>/` | Executes native Spec Kit `Specify → Clarify → Plan → Checklist → Tasks → Analyze`; resolves `[NEEDS CLARIFICATION]` and consistency errors. |
| **Bug Investigator** | [`bug-investigator.md`](skills/specforge/references/roles/bug-investigator.md) | High-Reasoning | `factory/jobs/<job-id>/rca.md` | Reproduces defects, isolates true root cause with evidence, and defines the failing-test-first regression plan for `/specforge fix`. |
| **Builder** | [`builder.md`](skills/specforge/references/roles/builder.md) | High-Reasoning | Feature code, tests, `tasks.md` `[X]`, `build.md` | Implements features, root-cause fixes, refactors, or hotfixes on `factory/<job-id>`, runs checks, commits cleanly, and resumes on rework. |
| **Security Reviewer** | [`reviewer-security.md`](skills/specforge/references/roles/reviewer-security.md) | High-Reasoning | `round-<N>/review-security.md` | Read-only audit of injection vectors, input/output sanitization, auth/privilege boundaries, secrets, SSRF/CSRF/CORS, and dependency risk. |
| **UX Reviewer** | [`reviewer-ux.md`](skills/specforge/references/roles/reviewer-ux.md) | Balanced | `round-<N>/review-ux.md` | Read-only audit of user journeys, error/empty/loading states, accessibility (keyboard, ARIA, contrast), and CLI/API ergonomics. |
| **UI Design Reviewer** | [`reviewer-ui.md`](skills/specforge/references/roles/reviewer-ui.md) | Balanced | `round-<N>/review-ui.md` | Read-only audit of layout hierarchy, responsiveness, status clarity, and token consistency (`VERDICT: PASS (N/A)` when no UI changed). |
| **Code Quality Reviewer** | [`reviewer-code.md`](skills/specforge/references/roles/reviewer-code.md) | Balanced | `round-<N>/review-code.md` | Read-only audit of correctness, edge cases, architecture vs. `plan.md`, maintainability, test coverage, and truthful task completion. |
| **QA Reviewer** *(plug-in)* | [`reviewer-qa.md`](skills/specforge/references/roles/reviewer-qa.md) | Balanced | `round-<N>/review-qa.md` | Adversarial QA breaking the self-test trap: boundary values, negative paths, flakiness, and independent runtime/E2E verification. |
| **Perf / SRE Reviewer** *(plug-in)* | [`reviewer-perf.md`](skills/specforge/references/roles/reviewer-perf.md) | Balanced | `round-<N>/review-perf.md` | Read-only audit of N+1 queries, memory/resource leaks, timeouts/retries/idempotency, concurrency safety, and observability. |
| **Data & Contract Reviewer** *(plug-in)* | [`reviewer-data.md`](skills/specforge/references/roles/reviewer-data.md) | High-Reasoning | `round-<N>/review-data.md` | Read-only audit of backward-compatible schema evolution, expand-contract migrations, rollback safety, and API wire contracts. |
| **DevOps Reviewer** *(plug-in)* | [`reviewer-devops.md`](skills/specforge/references/roles/reviewer-devops.md) | Balanced | `round-<N>/review-devops.md` | Read-only audit of dependency/lockfile supply chain, `.env.example`, containers/IaC, cross-OS portability, and CI/CD safety. |
| **Approver** | [`approver.md`](skills/specforge/references/roles/approver.md) | High-Reasoning | `factory/jobs/<job-id>/decision.md` | Independent skeptical verifier across 8 dimensions; **independently verifies `run_checks.py` and repo checks** before `APPROVE` or `ESCALATE`. |

---

## Cross-Agent Support

SpecForge's orchestrator ([`skills/specforge/SKILL.md`](skills/specforge/SKILL.md)) includes an **Agent Runtime Adapter** and auto-detects `.specify/integration.json` (`invoke_separator`: `-` vs `.`, and script runner: `ps`, `sh`, or `py`), so it runs identically regardless of which coding agent or OS you use:

| Capability | Claude Code | Antigravity | Codex CLI / Cursor / Gemini CLI / Copilot / OpenCode / Others |
|---|---|---|---|
| **Spawn specialist** | `Agent` tool (`name: "builder-<id>"`) | `invoke_subagent` (role + prompt) | Native subagent/task tool when available, or isolated single-role passes obeying role write boundaries |
| **Resume builder on rework** | `SendMessage` to `builder-<job-id>` | `send_message` to builder `conversationId` | Native agent resume/messaging, or file-backed continuity handoff via `build.md`, git log, `specs/`, and `round-<N>/` |
| **Parallel reviews** | All reviewers launched in one parallel turn | All `invoke_subagent` calls launched in parallel | Parallel subagents when supported, or sequential isolated passes — always synchronized by `validate_round.py` |
| **Spec Kit syntax & scripts** | Auto-detected from `.specify/integration.json` | Auto-detected from `.specify/integration.json` | Auto-detected from `.specify/integration.json` (`-` vs `.`, `ps`/`sh`/`py`) |

---

## Configuration

Every repository works out of the box with sensible defaults. To customize reviewer roles, per-track profiles, deterministic verification checks, protected paths, delivery mode (`local` vs. `pr`), rework limits, worktree isolation, or conflict precedence, add an optional `factory/config.json`:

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
  }
}
```

| Option | Default | Description |
|---|---|---|
| `roles` | `["security", "ux", "ui", "code"]` | Reviewer role keys (`review-<role>.md`). Plug-in playbooks ship for `qa`, `perf`, `data`, and `devops`. |
| `maxRounds` | `2` | Maximum review rounds before unresolved `VERDICT: CHANGES` halts the job in `needs-human`. |
| `worktreeMode` | `"auto"` | `"auto"` (create `../wt-<job-id>` on concurrent jobs), `"always"` (always isolate), or `"never"`. |
| `deliveryMode` | `"local"` | `"local"` (`git merge --no-ff`) or `"pr"` (push branch, generate `pr-body.md`, and open a Pull Request). |
| `conflictPrecedence` | `["constitution", "security", "spec", "code", "ux", "ui"]` | Strict resolution hierarchy when two reviewers give contradictory recommendations during rework aggregation. |
| `checks` | `{}` | Named verification commands (`lint`, `typecheck`, `test`, `build`) executed by `run_checks.py` and enforced before merge/PR. |
| `protectedPaths` | `[]` | Directory prefixes or globs that trigger a guardrail escalation when touched. |
| `profiles` | Built-in track defaults | Per-track overrides (`feature`, `bugfix`, `refactor`, `quick`) for `roles` and `maxRounds`. |

---

## Programmatic Guardrails and CLI Scripts

All state mutations, verification checks, safety scanners, review synchronization, decision validation, dashboard serving, and integrity checks are enforced by **six zero-dependency Python 3 standard-library scripts** inside [`skills/specforge/scripts/`](skills/specforge/scripts/):

| Script | Responsibility |
|---|---|
| [`init_factory.py`](skills/specforge/scripts/init_factory.py) | Non-destructive repo bootstrapper (`factory/` scaffolding including `lessons.md` + optional `--init-constitution`), Git/branch inspection, `dirtyUserFiles` vs. `dirtyFactoryFiles`, Spec Kit & stack/check auto-detection, `config.json` validation, and `--doctor` Agent Readiness scorer. |
| [`board.py`](skills/specforge/scripts/board.py) | Sole-writer CLI for `factory/board.json` enforcing atomic UTF-8 (no-BOM) writes, worktree resolution, state-machine & `start-round` guards, job profiles, checks/review/decision gates, PR tracking (`record-pr`), cancellation (`cancel-job`), backlog management (`add-backlog`, `complete-backlog`), `changelog`, and crash recovery. |
| [`validate_round.py`](skills/specforge/scripts/validate_round.py) | Programmatic `WAIT FOR ALL` anti-rubber-stamp barrier (line-1 verdict, non-empty required sections, explicit matching `## Final Verdict`, `PASS (N/A)`, branch/worktree-aware `--check-freshness`) plus `--validate-decision` (with freshness) for `decision.md`. |
| [`run_checks.py`](skills/specforge/scripts/run_checks.py) | Deterministic check runner (`checks.json` + `checks.md`), hardcoded secret & `.env` diff scanner, `protectedPaths` guardrail, and non-destructive `git merge-tree` conflict dry-run. |
| [`serve_dashboard.py`](skills/specforge/scripts/serve_dashboard.py) | Localhost-only zero-dep HTTP server serving from repo root with transparent active-worktree artifact resolution and read-only `/api/diff/<job-id>` for live Git diffs. |
| [`check_integrity.py`](skills/specforge/scripts/check_integrity.py) | Repository self-check verifying template sync (`dashboard.html`, `README.md`, `lessons.md`, `constitution.md`), script compilation, `board.json` schema/BOM hygiene, all 12 role contracts, Claude wrapper delegation, and `node --check` on inline dashboard JS. |

<details>
<summary><strong>Full CLI Command Reference</strong></summary>

```bash
# 1. Bootstrap, inspect, or score Agent Readiness (--doctor)
python3 skills/specforge/scripts/init_factory.py --target . [--check-only] [--doctor] [--init-constitution] [--force]

# 2. Sole-writer board.json state machine, backlog, PR, cancel, changelog & recovery
python3 skills/specforge/scripts/board.py allocate-id      --target . --title "<title>" [--slug "<slug>"]
python3 skills/specforge/scripts/board.py create-job       --target . --id "<job-id>" --title "<title>" [--type feature|bugfix|refactor|quick] [--issue "<ref>"] [--delivery-mode local|pr] [--backlog-item "<item>"] [--worktree-path "<path>"]
python3 skills/specforge/scripts/board.py transition       --target . --job "<job-id>" --stage "<stage>" [--sdd-phase "<phase>"] [--decision "<APPROVE|ESCALATE>"] [--escalation-reason "<reason>"] [--override]
python3 skills/specforge/scripts/board.py start-round      --target . --job "<job-id>" [--round <N>]
python3 skills/specforge/scripts/board.py record-round     --target . --job "<job-id>" --round <N> [--check-freshness]
python3 skills/specforge/scripts/board.py update-metrics   --target . --job "<job-id>" [--base-branch "<branch>"]
python3 skills/specforge/scripts/board.py record-pr        --target . --job "<job-id>" --url "<pr-url>" [--status open|ci-running|ci-passed|ci-failed|merged]
python3 skills/specforge/scripts/board.py add-backlog      --target . --item "<text>" [--type feature|bugfix|refactor|quick] [--depends "<job-id>"]
python3 skills/specforge/scripts/board.py complete-backlog --target . --job "<job-id>"
python3 skills/specforge/scripts/board.py cancel-job       --target . --job "<job-id>" [--reason "<reason>"]
python3 skills/specforge/scripts/board.py changelog        --target . [--since "<YYYY-MM-DD>"] [--write CHANGELOG.md]
python3 skills/specforge/scripts/board.py recover          --target . [--job "<job-id>"]

# 3. Deterministic verification checks, secret scanner, protected paths & merge dry-run
python3 skills/specforge/scripts/run_checks.py --target . --job "<job-id>" [--auto] [--cmd name=command]

# 4. Standalone review barrier & decision validator (exit 0 = valid, 2 = incomplete/invalid)
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --round <N> [--check-freshness] [--worktree-path "<path>"] [--branch "<branch>"] [--roles "security,code"]
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --validate-decision [--check-freshness]

# 5. Live visual dashboard server (worktree-aware + live Git diff)
python3 skills/specforge/scripts/serve_dashboard.py --target . [--port 8000] [--no-open]

# 6. Repository integrity verifier
python3 skills/specforge/scripts/check_integrity.py --root .
```

*(On Windows, substitute `python` for `python3`.)*

</details>

<details>
<summary><strong>State Machine Transitions, Escalation Triggers &amp; Recovery Checkpoints</strong></summary>

**Enforced stage progression (`board.py`)**:
- Feature track: `specifying` → `clarifying` → `planning` → `tasks` → `analyzing` → `implementing` → `review` *(lightweight `bugfix`/`refactor`/`quick` tracks may advance straight from `specifying`/`planning` to `implementing`)*
- `review` → `approving` *(blocked programmatically unless `validate_round.py --check-freshness` confirms all profile roles `PASS`)*
- `review` → `rework` *(when ≥ 1 role returns `CHANGES` and `round < maxRounds`)* → `review` *(via `board.py start-round`)*
- `review` → `needs-human` *(when ≥ 1 role returns `CHANGES` and `round >= maxRounds`)*
- `approving` → `merging` or `pr-open` *(blocked programmatically unless `decision.md` passes `--validate-decision --check-freshness` with `APPROVE` AND `checks.json`, when present, passes)*
- `approving` → `needs-human` *(when `decision.md` begins with `ESCALATE`)*
- `merging` / `pr-open` → `merged`
- Any non-terminal stage → `cancelled` *(via `board.py cancel-job`)* or `needs-human`

**Automatic `needs-human` halt conditions**:
- Final review round (`maxRounds`) still contains `VERDICT: CHANGES`
- Failing checks, leaked secrets, unapproved `protectedPaths`, or merge conflict detected by `run_checks.py`
- `approver` outputs `ESCALATE`
- Merge conflict on `<DEFAULT_BRANCH>` (orchestrator immediately runs `git merge --abort`)
- Uncommitted user files (`dirtyUserFiles`) blocking safe branch checkout (when not in `worktreeMode: "always"`)

See [`skills/specforge/references/board-schema.md`](skills/specforge/references/board-schema.md) for the complete v1/v2/v3 backward-compatible schema and worktree-aware recovery specification.

</details>

---

## Architecture

```text
specforge/
├── AGENTS.md                        # Universal cross-agent repository instructions
├── CLAUDE.md                        # Claude Code entry pointer & local setup guide
├── extension.yml                    # GitHub Spec Kit extension manifest (v3.0.0)
├── commands/                        # Spec Kit extension commands (speckit.specforge.run, speckit.specforge.init)
├── assets/
│   ├── brand/                       # Master SVGs, light/dark lockups, favicons, social preview & BRAND.md
│   └── screenshots/                 # Adaptive light/dark dashboard & artifact inspector previews
├── skills/
│   └── specforge/                   # Canonical Open Agent Skill (/specforge via agentskills.io / npx skills)
│       ├── SKILL.md                 # Cross-agent full-SDLC orchestrator + Agent Runtime Adapter
│       ├── references/
│       │   ├── board-schema.md      # Canonical board.json state machine, config.json & recovery spec
│       │   └── roles/               # 12 portable role playbooks (4 core, 4 default reviewers, 4 plug-in specialists)
│       ├── scripts/
│       │   ├── init_factory.py      # Zero-dep Python 3 bootstrapper, config loader & --doctor scorer
│       │   ├── board.py             # Zero-dep Python 3 sole-writer state-machine CLI & recovery
│       │   ├── validate_round.py    # Zero-dep Python 3 WAIT FOR ALL barrier & decision validator
│       │   ├── run_checks.py        # Zero-dep Python 3 check runner, secret/path guardrails & merge dry-run
│       │   ├── serve_dashboard.py   # Zero-dep Python 3 localhost dashboard server with worktree & diff API
│       │   └── check_integrity.py   # Template sync, script compilation, role contracts & dashboard JS verifier
│       └── assets/                  # Portable templates: dashboard.html, board.json, backlog.md, lessons.md, constitution.md, README.md
├── tests/                           # Zero-dep Python unittest suite covering all scripts & integrity
├── .github/workflows/ci.yml         # Cross-OS GitHub Actions CI (ubuntu-latest + windows-latest)
├── .claude/                         # Thin Claude Code wrapper & specialized subagents
├── .specify/                        # Local GitHub Spec Kit v1.4.3 installation & constitution
└── factory/                         # Ready-to-run local factory board, backlog, lessons, dashboard & operational guide
```

### Further Reading

- **[`factory/README.md`](factory/README.md)** — Concise 3–5 minute operational guide embedded into every bootstrapped repository.
- **[`skills/specforge/SKILL.md`](skills/specforge/SKILL.md)** — Complete orchestrator workflow, invariants, and Agent Runtime Adapter.
- **[`skills/specforge/references/board-schema.md`](skills/specforge/references/board-schema.md)** — Full `board.json` schema, `config.json` options, and state-machine specification.
- **[`.specify/memory/constitution.md`](.specify/memory/constitution.md)** — Project-wide engineering & quality governance principles.
- **[`assets/brand/BRAND.md`](assets/brand/BRAND.md)** — Logo lockups, colour palette, clear space, and brand usage guidelines.

---

## Development & Verification

SpecForge ships with a zero-dependency `unittest` suite and automated integrity checks verified on **Ubuntu and Windows** via [GitHub Actions CI](.github/workflows/ci.yml):

```bash
# Run all Python unit & integration tests
python -m unittest discover -s tests -v

# Verify template sync, script syntax, board JSON hygiene, 12 role contracts & dashboard JS syntax
python skills/specforge/scripts/check_integrity.py --root .

# Dry-run factory environment detection & Agent Readiness doctor
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```

> **Template Sync Rule**: When updating the dashboard, operational README, lessons template, or starter constitution, keep these four pairs identical (enforced by `check_integrity.py` in CI):
> - `skills/specforge/assets/dashboard.html` == `factory/dashboard.html`
> - `skills/specforge/assets/README.md` == `factory/README.md`
> - `skills/specforge/assets/lessons.md` == `factory/lessons.md`
> - `skills/specforge/assets/constitution.md` == `.specify/memory/constitution.md`

---

## License

[MIT](LICENSE) &copy; 2026 [Mohamed Reda Ali (`m07amed25`)](https://github.com/m07amed25)
