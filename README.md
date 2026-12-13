<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/specforge-banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/specforge-banner-light.svg" />
    <img alt="SpecForge — Turn any coding agent into a Spec Kit-powered visual software factory" src="assets/brand/specforge-banner-dark.svg" width="100%" />
  </picture>

  <h3>Turn any AI coding agent into a disciplined software team — with specs, parallel reviews, and a live visual dashboard.</h3>

  <p>
    <a href="https://github.com/m07amed25/specforge/actions/workflows/ci.yml"><img src="https://github.com/m07amed25/specforge/actions/workflows/ci.yml/badge.svg" alt="SpecForge CI" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-111827?style=flat-square" alt="MIT License" /></a>
    <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Standard-agentskills.io-EA580C?style=flat-square" alt="Agent Skills Standard" /></a>
    <a href="https://github.com/github/spec-kit"><img src="https://img.shields.io/badge/GitHub%20Spec%20Kit-v1.4%2B-059669?style=flat-square" alt="GitHub Spec Kit v1.4+" /></a>
    <img src="https://img.shields.io/badge/Dependencies-Zero%20(Python%203)-334155?style=flat-square" alt="Zero Dependencies" />
    <img src="https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0F172A?style=flat-square" alt="Cross-OS" />
  </p>

  <p>
    <a href="#quick-start">Quick Start</a> &middot;
    <a href="#everyday-commands">Commands</a> &middot;
    <a href="#how-a-task-flows">How It Works</a> &middot;
    <a href="#how-this-repo-is-organized">Repo Map</a> &middot;
    <a href="docs/commands.md">Full Docs</a>
  </p>
</div>

---

**SpecForge** stops AI coding agents from winging it on `main`. For every task you give it, SpecForge:

1. **Refines & plans first** — reviews feature prompts against the codebase, covers edge/error/security cases, confirms alignment with you via the **Prompt Refiner**, and then runs Spec Kit (or writes a root-cause note + failing test for bugs, or safety tests for refactors).
2. **Works on a clean branch** — builds on an isolated Git branch (or worktree) without touching your uncommitted files.
3. **Verifies & reviews in parallel** — runs your tests, secret scans, and independent read-only reviewers (security, code, UX, UI, plus optional specialists).
4. **Approves & ships** — merges cleanly or opens a PR only after an independent Approver signs off, with everything visible in a **zero-build live HTML dashboard**.

Works with **Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Windsurf, Cline**, and any `agentskills.io`-compatible agent. **Zero runtime dependencies** (Git + Python 3.9+ stdlib only).

<div align="center">
  <br />
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/dashboard-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/screenshots/dashboard-light.png" />
    <img alt="SpecForge Live Visual Dashboard showing active review rounds, escalation card, merged pipeline, metrics, and backlog" src="assets/screenshots/dashboard-dark.png" width="100%" />
  </picture>
  <sub><em><code>factory/dashboard.html</code> — single-file live board for tracking progress, reviews, live Git diffs, and one-click approvals.</em></sub>
</div>

---

## Quick Start

### 1. Install

```bash
# Recommended: install as a universal Agent Skill (works across 40+ agents)
npx skills add m07amed25/specforge -g

# Or install as a GitHub Spec Kit extension
specify extension add --from https://github.com/m07amed25/specforge
```

_(Prerequisites: Git, Python 3.9+, and [GitHub Spec Kit](https://github.com/github/spec-kit) via `specify init --here` if you want full feature specs. Bugfixes, refactors, and quick tasks work without Spec Kit.)_

### 2. Initialize & Run a Command in Your Coding Agent

```text
/specforge init
/specforge Add rate limiting to /api/v1/* endpoints
/specforge fix Checkout crashes when cart is empty
/specforge refactor Extract JWT checks into auth middleware
/specforge quick Bump webhook timeout from 5s to 15s
```

Run `/specforge init` once in any repo to scaffold `factory/` and `.specify/memory/constitution.md`, confirm your project type, detect your stack/checks, and install missing prerequisites (Git, GitHub Spec Kit, **[Superpowers](https://github.com/obra/superpowers)** thinking skills for every repo/role, plus **[Impeccable](https://github.com/pbakaus/impeccable)** + `.impeccable.md` + `/impeccable init` for frontend/UI projects). Subsequent runs also auto-bootstrap `factory/` without overwriting existing files.

### 3. Live Dashboard _(auto-opens automatically)_

SpecForge automatically starts the localhost dashboard server, opens it in your browser, and prints the clickable link (e.g. `http://127.0.0.1:8000/factory/dashboard.html`) on `/specforge init`, active job runs, and `/specforge status` (pass `--no-dashboard` or set `"dashboard": { "autoOpen": false }` in `factory/config.json` to disable).

You can also manage it manually anytime:

```bash
python3 ~/.agents/skills/specforge/scripts/serve_dashboard.py --target . --ensure
# Windows: python "$HOME\.agents\skills\specforge\scripts\serve_dashboard.py" --target . --ensure
# Stop background server: ... serve_dashboard.py --target . --stop
```

---

## Everyday Commands

| What you're doing    | Command                                                 | What SpecForge runs                                                        |
| -------------------- | ------------------------------------------------------- | -------------------------------------------------------------------------- |
| **Initialize repo**  | `/specforge init`                                       | Confirm project type, scaffold `factory/`, detect & install Spec Kit + Superpowers (+ Impeccable for frontend/UI repos), generate `config.json` |
| **New feature**      | `/specforge <feature>`                                  | Prompt Refiner (review cases + confirm with user) → Spec Kit plan → build → checks → parallel reviews → approve → merge/PR |
| **Bug fix**          | `/specforge fix <bug>`                                  | Reproduce → root-cause note (`rca.md`) → failing test first → fix → review |
| **Refactor**         | `/specforge refactor <scope>`                           | Characterization tests first → behavior-preserving refactor → review       |
| **Small tweak**      | `/specforge quick <task>`                               | Short brief → targeted tests → fast 1-round review → deliver               |
| **PR & CI loop**     | `/specforge pr-sync <id>`                               | Poll PR/CI status, triage failed CI logs (`ci-triage.md`), safely merge-sync base branch (no force-push), or auto-complete merged PRs |
| **Backlog & status** | `/specforge add`, `next`, `status`, `doctor`, `release` | Queue tasks, check progress, audit setup, or generate release notes        |

See [`docs/commands.md`](docs/commands.md) for all commands, backlog tags, recovery (`resume`, `rework`, `approve`, `cancel`), and examples.

---

## How a Task Flows

```mermaid
flowchart LR
    REQ(["You run /specforge"]) --> REFINE["Refine & Confirm<br/>Prompt Refiner (Features)"]
    REFINE -->|"User confirms"| PLAN["Spec Kit / RCA / Plan"]
    PLAN --> BUILD["Build on factory/job-id"]
    BUILD --> CHECK["Automated Checks<br/>Tests · Secrets · Risk"]
    CHECK --> REV["Parallel Reviews<br/>Security · Code · UX · UI"]
    REV -->|"Changes needed"| BUILD
    REV -->|"All pass"| APP["Independent Approver"]
    APP -->|"Approved"| SHIP(["Merge or Open PR"])
    APP -->|"Risky / Max rounds"| HUMAN(["Pause for Human"])

    style REQ fill:#111827,stroke:#334155,color:#F8FAFC
    style REFINE fill:#1E293B,stroke:#F59E0B,color:#F8FAFC
    style BUILD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style CHECK fill:#0F172A,stroke:#38BDF8,color:#F8FAFC
    style SHIP fill:#059669,stroke:#047857,color:#FFFFFF
    style HUMAN fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

- **Pre-Spec-Kit prompt review & user confirmation:** Before Spec Kit starts on a feature, the **Prompt Refiner** (`prompt-refiner`) audits your request against the codebase, adds missing edge/error/security/compatibility cases to `refined-request.md`, and pauses for your confirmation (`approve-gate --gate refine`) before Spec Kit runs.

- **No self-review:** Reviewers are read-only, receive role-scoped context packs (with optional blind-to-build-narrative & falsification-first policies), and cannot edit code or approve their own work.
- **Universal Superpowers thinking injection (`obra/superpowers`):** Every planning stage, role playbook, and runtime context pack (`context_pack.py --all-roles` / `--roles <role>`) injects role-mapped [`obra/superpowers`](https://github.com/obra/superpowers) thinking protocols (`brainstorming`, `writing-plans`, `systematic-debugging`, `test-driven-development`, `executing-plans`, `receiving-code-review`, `requesting-code-review`, `verification-before-completion`) with automatic offline fallback directives and a SpecForge Boundary Adapter — configurable via `factory/config.json` `superpowers`.
- **Impeccable UI/UX for frontend projects:** `/specforge init` auto-detects web/mobile/desktop UI signals, confirms your project type, and — only for frontend/UI projects — installs [`pbakaus/impeccable`](https://github.com/pbakaus/impeccable), scaffolds `.impeccable.md`, runs `/impeccable init`, and wires `design`/`polish`, `critique`, and `audit` into `builder`, `reviewer-ui`, and `reviewer-ux` (skipped cleanly on backend/CLI/library repos).
- **Bounded rework & PR/CI loop:** Rework loops are capped (default 2 rounds) and escalate cleanly to `needs-human`. For PR delivery, `/specforge pr-sync <id>` triages failing CI logs (fenced as untrusted data), safely merge-syncs behind branches without force-pushing, and auto-completes merged PRs.
- **No silent "tests pass" claims:** Python scripts enforce test runs, secret scanning, protected paths, blast-radius risk scoring, diff-scoped mutation testing, supply-chain lockfile/CVE checks, database migration DDL safety, API/schema contract compatibility (OpenAPI/GraphQL/Protobuf), and review freshness before merge.

---

## How This Repo Is Organized

This repository contains both the **installable SpecForge package** and a **working local instance** used to test SpecForge on itself:

| Folder / File                                                            | What It Is                                                                                                                                                         |
| ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [`skills/specforge/`](skills/specforge/)                                 | **Core product.** The `/specforge` skill (`SKILL.md`), 13 role playbooks (`references/roles/`), 12 zero-dep Python scripts (`scripts/`), and templates (`assets/`). |
| [`extension.yml`](extension.yml) & [`commands/`](commands/)              | **Spec Kit extension wrapper** so SpecForge also installs via `specify extension add`.                                                                             |
| [`docs/`](docs/)                                                         | **Detailed documentation** for commands, configuration, and architecture.                                                                                          |
| [`tests/`](tests/)                                                       | **Unit & integration tests** (`python -m unittest discover -s tests -v`).                                                                                          |
| [`factory/`](factory/), [`.specify/`](.specify/), [`.claude/`](.claude/) | **Local dogfooding instance** — live board, dashboard, Spec Kit config, and thin Claude Code wrapper for running SpecForge inside this repo.                       |
| [`assets/`](assets/)                                                     | Brand logos and README dashboard screenshots.                                                                                                                      |

---

## Docs & Guides

- **[Commands & Workflow Guide](docs/commands.md)** — full command list, backlog queueing, crash recovery, and on-disk job layout
- **[Configuration (`factory/config.json`)](docs/configuration.md)** — customizing `promptRefiner`, reviewers, checks, PR/CI loop, supply-chain/migration/contract gates, blast-radius rules, HITL gates, and cost budgets
- **[Architecture & Under the Hood](docs/architecture.md)** — 13 roles & write boundaries, 12 Python CLI scripts, state machine, worktree isolation, and contributing/testing
- **[Agent Instructions](AGENTS.md)** — universal rules and sync checks for contributors and coding agents

---

## License

[MIT](LICENSE) &copy; 2026 [Mohamed Reda Ali (`m07amed25`)](https://github.com/m07amed25)
