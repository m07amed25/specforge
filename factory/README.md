# SpecForge — Visual Software Factory

A lightweight, agent-agnostic autonomous software factory powered by **GitHub Spec Kit**, **portable role playbooks**, **Git feature branches & worktrees**, a **programmatically guarded JSON state board**, and a **self-contained HTML dashboard**.

```mermaid
flowchart LR
    Req([Feature Request]) --> SDD[Specify → Clarify → Plan → Tasks → Analyze]
    SDD --> Impl[Implement on factory/job-id]
    Impl --> Rev[Parallel Independent Reviews]
    Rev --> Gate{WAIT FOR ALL\nvalidate_round.py}
    Gate -->|All PASS| App[Approver\nIndependent Checks]
    Gate -->|CHANGES & round < max| Rework[Rework & Resume Builder]
    Rework --> Rev
    Gate -->|CHANGES & round >= max| Human([needs-human])
    App -->|APPROVE| Merge([Safe Merge & Commit Board])
    App -->|ESCALATE| Human
```

---

## Quick Start (3 Minutes)

### 1. Run a Feature

Open your coding agent (Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, Copilot, OpenCode, etc.) in this repository and invoke `/factory` (or `/speckit-factory-run` / `/speckit.factory.run`):

- **New feature**: `/factory Add API rate limiting for public endpoints`
- **Pull from backlog**: `/factory next` (pulls the first `- [ ]` item in `factory/backlog.md`; checks it off via `board.py complete-backlog` only when `merged`)
- **Approve an escalated job**: `/factory approve 001-rate-limiting` (surfaces all unresolved risks and requires explicit confirmation before merging)
- **Request targeted rework**: `/factory rework 001-rate-limiting Handle burst traffic with sliding window`
- **Check status / recover interrupted jobs**: `/factory status` (runs `board.py recover` against on-disk checkpoints)

### 2. Launch the Live Dashboard

Serve from the **repository root** (recommended — allows the dashboard to load `factory/board.json`, `factory/backlog.md`, `factory/jobs/*`, and `specs/*` Markdown files inline):

```bash
python3 -m http.server
# On Windows, use: python -m http.server
# Open http://localhost:8000/factory/dashboard.html
```

Or serve from `factory/` (`cd factory && python3 -m http.server` -> `http://localhost:8000/dashboard.html`).

The dashboard diffs `board.json` every 5 seconds (zero-flicker updates), supports light & dark themes, displays queued items from `backlog.md`, tracks task completion & elapsed duration, offers one-click copyable escalation commands, and renders Markdown safely without executing embedded HTML or scripts.

---

## How GitHub Spec Kit Integrates

SpecForge auto-detects your repository's `.specify/integration.json` separator (`-` vs `.`) and script type (`ps`, `sh`, or `py`) via `scripts/init_factory.py`:

- **Canonical SDD artifacts** live exclusively in `specs/<job-id>/` (`spec.md`, `plan.md`, `tasks.md`, plus conditional `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `checklists/`). They are **never** duplicated into `factory/jobs/`.
- **Project constitution** lives in `.specify/memory/constitution.md` and applies across all jobs.
- **Branch & worktree decoupling**: Spec Kit tracks the active feature via `SPECIFY_FEATURE_DIRECTORY=specs/<job-id>` (or `.specify/feature.json`), allowing Git branches (`factory/<job-id>`) and parallel `git worktree` checkouts cleanly.

If Spec Kit is missing in a repository, initialize it for your agent:

```bash
specify init --here --integration <agent>
```

---

## Where Files Live

| Path | Ownership & Purpose |
|---|---|
| `factory/board.json` | Canonical durable job state (mutated ONLY by the orchestrator via `scripts/board.py`) |
| `factory/backlog.md` | Markdown checkbox queue for `/factory next` |
| `factory/config.json` | *(Optional)* Customize `roles`, `maxRounds`, `worktreeMode`, and `conflictPrecedence` |
| `factory/dashboard.html` | Self-contained HTML/CSS/JS live visual dashboard |
| `factory/jobs/<job-id>/` | Job-specific reports: `request.md`, `build.md`, `rework-note.md`, `decision.md`, `round-<N>/review-*.md` |
| `specs/<job-id>/` | Canonical GitHub Spec Kit artifacts (`spec.md`, `plan.md`, `tasks.md`, etc.) |
| `.specify/memory/constitution.md` | Project-wide engineering & quality constitution |

---

## Orchestration Guarantees & Scripts

All state mutations and review gates are enforced programmatically by zero-dependency Python 3 scripts bundled with the `factory` skill:

1. **`scripts/init_factory.py`**: Scaffolds `factory/` without overwriting existing files, separates `dirtyUserFiles` from `dirtyFactoryFiles`, detects default branch & Spec Kit settings, and reads optional `factory/config.json`.
2. **`scripts/board.py`**: Sole-writer CLI enforcing atomic UTF-8 (no-BOM) writes, state-machine transition guards, collision-free job ID allocation, stage timing history, commit/task metrics, backlog completion, and deterministic on-disk recovery.
3. **`scripts/validate_round.py`**: Enforces the `WAIT FOR ALL` parallel review barrier (anti-rubber-stamp required sections, line-1 vs. `## Final Verdict` consistency, `PASS (N/A)` support, `--check-freshness` stale-review detection) and validates `decision.md` (`--validate-decision`).

### Git Commit Policy
- Feature code, tests, `specs/<job-id>/`, and job reports (`request.md`, `build.md`, `round-*`, `decision.md`) are committed cleanly on `factory/<job-id>` before merging.
- After merging into `<DEFAULT_BRANCH>`, the orchestrator commits the updated `factory/board.json` and `factory/backlog.md` on `<DEFAULT_BRANCH>` so the working tree stays clean for the next job.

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

- `init_factory.py`, `board.py`, `validate_round.py`, and `dashboard.html` all read `factory/config.json` automatically when present.
- When reviewers disagree during rework aggregation, the orchestrator resolves conflicts strictly in `conflictPrecedence` order (`Constitution > Security > Spec > Code > UX > UI` by default).

---

## Human Escalation (`needs-human`) & Recovery

A job halts and transitions to `needs-human` when:
- Final review round (`maxRounds`) still contains `VERDICT: CHANGES`
- The `approver` outputs `ESCALATE` (including failed independent test/lint verification)
- Unresolved security, correctness, or merge-conflict risks exist
- Uncommitted user files (`dirtyUserFiles`) block safe branch switching

Resolve escalated jobs by inspecting artifacts in the dashboard (using the copyable action commands) and running `/factory rework <job-id> <note>` or `/factory approve <job-id>`. To recover an interrupted session, run `/factory status` (`board.py recover`).
