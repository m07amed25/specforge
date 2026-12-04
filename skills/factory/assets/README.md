# SpecForge — Visual Software Factory

A lightweight, agent-agnostic autonomous software factory powered by **GitHub Spec Kit**, **7 least-privilege role playbooks**, **Git feature branches & worktrees**, a **programmatically guarded JSON state board**, and a **single-file live HTML dashboard**.

```mermaid
flowchart LR
    Req([Feature Request]) --> SDD[Specify → Clarify → Plan → Tasks → Analyze]
    SDD --> Impl[Implement on factory/job-id]
    Impl --> Rev[4 Parallel Reviews]
    Rev --> Gate{WAIT FOR ALL<br/>validate_round.py}
    Gate -->|All PASS| App[Approver<br/>Re-runs Repo Checks]
    Gate -->|CHANGES &amp; round &lt; max| Rework[Conflict Precedence &amp;<br/>Resume Same Builder]
    Rework --> Rev
    Gate -->|CHANGES &amp; round &gt;= max| Human([needs-human])
    App -->|APPROVE| Merge([Safe --no-ff Merge &amp;<br/>Commit Board])
    App -->|ESCALATE| Human

    style Req fill:#111827,stroke:#334155,color:#F8FAFC
    style Impl fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style Gate fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style Merge fill:#059669,stroke:#047857,color:#FFFFFF
    style Human fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
```

---

## Quick Start (3 Minutes)

### 1. Run a Feature

Open any compatible coding agent (Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, Copilot, OpenCode, Windsurf, Cline, etc.) in this repository and invoke `/factory` (or `/speckit-factory-run` / `/speckit.factory.run`):

| Command | Action |
|---|---|
| `/factory Add API rate limiting` | Runs full Spec Kit SDD → build → parallel reviews → bounded rework → independent approval → safe merge |
| `/factory next` | Pulls the first unchecked `- [ ]` item from `factory/backlog.md`; marks it `[x]` via `board.py complete-backlog` only after `merged` |
| `/factory status` | Prints board summary and runs deterministic on-disk crash recovery (`board.py recover`) for interrupted jobs |
| `/factory rework <job-id> <note>` | Logs timestamped rework notes, updates specs if needed, resumes `builder-<job-id>`, and runs a fresh review round |
| `/factory approve <job-id>` | Surfaces every unresolved risk from a `needs-human` job and merges safely only after explicit human confirmation |

### 2. Launch the Live Dashboard

Serve from the **repository root** (recommended — allows the dashboard to load `factory/board.json`, `factory/backlog.md`, `factory/jobs/*`, and `specs/*` Markdown files inline):

```bash
python3 -m http.server
# On Windows, use: python -m http.server
# Open http://localhost:8000/factory/dashboard.html
```

*(Or serve directly from `factory/`: `cd factory && python3 -m http.server` → `http://localhost:8000/dashboard.html`.)*

The dashboard diffs `board.json` every 5 seconds for zero-flicker updates, adapts to light & dark themes, displays the live `backlog.md` queue, tracks `tasks.md` progress and elapsed duration, surfaces one-click copyable escalation commands, reads custom roles from optional `factory/config.json`, and renders Markdown through a built-in XSS-safe viewer.

---

## How GitHub Spec Kit Integrates

SpecForge auto-detects `.specify/integration.json` (`invoke_separator`: `-` vs `.`, and script runner: `ps`, `sh`, or `py`) via `scripts/init_factory.py`:

- **Canonical SDD artifacts** live exclusively in `specs/<job-id>/` (`spec.md`, `plan.md`, `tasks.md`, plus conditional `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `checklists/`). They are **never** duplicated into `factory/jobs/`.
- **Project constitution** lives in `.specify/memory/constitution.md` and governs all jobs.
- **Branch & worktree decoupling**: Spec Kit tracks the active feature via `SPECIFY_FEATURE_DIRECTORY=specs/<job-id>` (or `.specify/feature.json`), enabling clean `factory/<job-id>` branches and concurrent `git worktree` checkouts.

If Spec Kit is not yet initialized in this repository, run:

```bash
specify init --here --integration <agent>
```

---

## Roles & Write Boundaries

Only the **orchestrator** may mutate `factory/board.json` (via `scripts/board.py`) or perform Git merges. Every specialist operates under least-privilege boundaries:

| Role | Exclusive Write Boundary | Core Responsibility |
|---|---|---|
| `spec-coordinator` | `specs/<job-id>/` | Runs native Spec Kit `Specify → Clarify → Plan → Checklist → Tasks → Analyze` |
| `builder` | Feature code, tests, `tasks.md` `[X]`, `build.md` | Implements tasks on `factory/<job-id>`, runs repo checks, commits, resumes on rework |
| `reviewer-security` | `round-<N>/review-security.md` | Read-only security audit (injection, auth, secrets, validation, trust boundaries) |
| `reviewer-ux` | `round-<N>/review-ux.md` | Read-only UX & accessibility audit (flows, states, keyboard/ARIA, CLI ergonomics) |
| `reviewer-ui` | `round-<N>/review-ui.md` | Read-only visual & responsive audit (`VERDICT: PASS (N/A)` when no UI surface changed) |
| `reviewer-code` | `round-<N>/review-code.md` | Read-only correctness, maintainability, architecture & test coverage audit |
| `approver` | `factory/jobs/<job-id>/decision.md` | Independently re-runs repository checks on `factory/<job-id>` before `APPROVE` or `ESCALATE` |

---

## Where Files Live

| Path | Ownership & Purpose |
|---|---|
| `factory/board.json` | Canonical durable job state (mutated ONLY by the orchestrator via `scripts/board.py`) |
| `factory/backlog.md` | Markdown checkbox queue for `/factory next` |
| `factory/config.json` | *(Optional)* Customize `roles`, `maxRounds`, `worktreeMode`, and `conflictPrecedence` |
| `factory/dashboard.html` | Self-contained HTML/CSS/JS live visual dashboard (zero build steps, zero CDNs) |
| `factory/jobs/<job-id>/` | Job reports: `request.md`, `build.md`, `rework-note.md`, `decision.md`, `round-<N>/review-*.md` |
| `specs/<job-id>/` | Canonical GitHub Spec Kit artifacts (`spec.md`, `plan.md`, `tasks.md`, etc.) |
| `.specify/memory/constitution.md` | Project-wide engineering & quality constitution |

---

## Orchestration Guarantees & Git Policy

All state mutations and quality gates are enforced programmatically by zero-dependency Python 3 scripts bundled with the `factory` skill:

1. **`scripts/init_factory.py`**: Scaffolds `factory/` without overwriting existing files, separates `dirtyUserFiles` from `dirtyFactoryFiles`, detects default branch & Spec Kit settings, and loads optional `factory/config.json`.
2. **`scripts/board.py`**: Sole-writer CLI enforcing atomic UTF-8 (no-BOM) writes, state-machine transition guards, collision-free job ID allocation, stage timing history, commit/task metrics, backlog check-off, and deterministic on-disk recovery.
3. **`scripts/validate_round.py`**: Enforces the `WAIT FOR ALL` parallel review barrier (anti-rubber-stamp required sections, line-1 vs. `## Final Verdict` agreement, `PASS (N/A)` support, `--check-freshness` stale-review detection) and validates `decision.md` (`--validate-decision`).

### Git Commit Hygiene
- Feature code, tests, `specs/<job-id>/`, and job reports (`request.md`, `build.md`, `round-*`, `decision.md`) are committed cleanly on `factory/<job-id>` before merging via `git merge --no-ff`.
- After merging into `<DEFAULT_BRANCH>`, the orchestrator commits the updated `factory/board.json` and `factory/backlog.md` on `<DEFAULT_BRANCH>` so the working tree stays clean for the next job.
- Uncommitted user files (`dirtyUserFiles`) are never discarded or overwritten; merge conflicts immediately `git merge --abort` and transition the job to `needs-human`.

---

## Customizing the Factory (`factory/config.json`)

Create an optional `factory/config.json` to tune reviewer roles, round limits, worktree isolation, or reviewer conflict precedence:

```json
{
  "roles": ["security", "ux", "ui", "code"],
  "maxRounds": 2,
  "worktreeMode": "auto",
  "conflictPrecedence": ["constitution", "security", "spec", "code", "ux", "ui"]
}
```

| Field | Default | Notes |
|---|---|---|
| `roles` | `["security", "ux", "ui", "code"]` | Reviewer role keys (`review-<role>.md`); read automatically by `board.py`, `validate_round.py`, and `dashboard.html` |
| `maxRounds` | `2` | Maximum automated review rounds before unresolved `CHANGES` escalates to `needs-human` |
| `worktreeMode` | `"auto"` | `"auto"` (worktree on parallel jobs), `"always"` (always isolate in `../wt-<job-id>`), or `"never"` |
| `conflictPrecedence` | `["constitution", "security", "spec", "code", "ux", "ui"]` | Strict resolution order when two reviewers give conflicting feedback during rework |

---

## Human Escalation (`needs-human`), Recovery & Troubleshooting

A job halts and transitions to `needs-human` when:
- Final review round (`maxRounds`) still contains `VERDICT: CHANGES`
- The `approver` outputs `ESCALATE` (including any failed independent test/lint/build check)
- Unresolved security, correctness, or merge-conflict risks exist
- Uncommitted user files (`dirtyUserFiles`) block safe branch switching (outside `worktreeMode: "always"`)

### Resolving & Recovering
- **Resolve an escalated job**: Inspect artifacts in the dashboard, click a copyable action button, and run `/factory rework <job-id> <note>` or `/factory approve <job-id>`.
- **Recover an interrupted session**: Run `/factory status` (`board.py recover`) to detect the exact on-disk checkpoint without duplicating completed phases.
- **Dashboard cannot load `specs/*` files**: Make sure you launched `python3 -m http.server` from the **repository root** and opened `http://localhost:8000/factory/dashboard.html` (serving from inside `factory/` prevents browsers from traversing up to `../specs/`).
