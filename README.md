<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/specforge-banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/specforge-banner-light.svg" />
    <img alt="SpecForge — Turn any coding agent into a Spec Kit-powered visual software factory" src="assets/brand/specforge-banner-dark.svg" width="100%" />
  </picture>

  <br /><br />

  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-111827?style=flat-square" alt="MIT License" /></a>
    <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Standard-agentskills.io-EA580C?style=flat-square" alt="Agent Skills Standard" /></a>
    <a href="https://github.com/github/spec-kit"><img src="https://img.shields.io/badge/GitHub%20Spec%20Kit-v1.4%2B-059669?style=flat-square" alt="GitHub Spec Kit v1.4+" /></a>
    <img src="https://img.shields.io/badge/Dependencies-Zero-334155?style=flat-square" alt="Zero Dependencies" />
  </p>

  <p>
    <a href="#install-in-10-seconds">Install</a> &middot;
    <a href="#quick-start">Quick Start</a> &middot;
    <a href="#how-it-works">How It Works</a> &middot;
    <a href="#live-visual-dashboard">Dashboard</a> &middot;
    <a href="#architecture">Architecture</a> &middot;
    <a href="assets/brand/BRAND.md">Brand Kit</a>
  </p>
</div>

---

**SpecForge** runs feature requests end-to-end through **GitHub Spec Kit's native Spec-Driven Development lifecycle**, isolated Git feature branches, **4 parallel independent reviewers** (Security, UX, UI, Code) guarded by a programmatic **`WAIT FOR ALL`** barrier, bounded rework (max 2 rounds), an independent approval gate, safe merging, and a **single-file live HTML dashboard**.

Works with **any coding agent** — Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Windsurf, Cline, and more.

---

## Install in 10 Seconds

### Option 1 — Universal Agent Skill (`npx skills`) · Recommended

Installs the `factory` skill across **40+ `agentskills.io`-compatible coding agents** with one command:

```bash
# Install globally across all your projects and agents
npx skills add m07amed25/specforge -g

# Or install into a single repository
npx skills add m07amed25/specforge
```

### Option 2 — GitHub Spec Kit Extension (`specify extension add`)

Automatically registers `/speckit-factory-run` and `/speckit-factory-init` for **whichever of the 30+ Spec Kit integrations** your repository uses:

```bash
specify extension add --from https://github.com/m07amed25/specforge
```

### Option 3 — Manual Global Install

<details>
<summary>macOS / Linux (Bash)</summary>

```bash
git clone https://github.com/m07amed25/specforge.git /tmp/specforge
mkdir -p ~/.agents/skills
cp -r /tmp/specforge/skills/factory ~/.agents/skills/factory
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
git clone https://github.com/m07amed25/specforge.git "$env:TEMP\specforge"
New-Item -ItemType Directory -Force -Path "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\specforge\skills\factory" "$HOME\.agents\skills\factory"
```

</details>

---

## How It Works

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

| Principle | How SpecForge Enforces It |
|---|---|
| **Zero Agent Lock-In** | Auto-adapts to Claude Code (`Agent` + `SendMessage`), Antigravity (`invoke_subagent` + `send_message`), native subagents, or strict isolated single-role passes — and auto-detects `.specify/integration.json` separators (`-` vs `.`) and script types (`ps`/`sh`/`py`). |
| **Native Spec Kit Only** | Never duplicates or fakes Spec Kit artifacts. Canonical `spec.md`, `plan.md`, `tasks.md`, `research.md`, `data-model.md`, `contracts/`, and `checklists/` stay strictly in `specs/<job-id>/`. |
| **Programmatic State & `WAIT FOR ALL`** | `scripts/board.py` enforces sole-writer atomic JSON writes, transition guards, metrics, and recovery; `scripts/validate_round.py` enforces anti-rubber-stamp evidence sections, freshness checks, `PASS (N/A)` support, and `--validate-decision`. |
| **Configurable & Bounded Rework** | Respects `config.maxRounds` (default **2**), custom reviewer roles via optional `factory/config.json`, conflict precedence (`Constitution > Security > Spec > Code > UX > UI`), and resumes the same named `builder-<job-id>` on rework. |
| **Independent Approval & Git Safety** | Approver independently re-runs repository checks before `APPROVE`; orchestrator isolates parallel jobs with `git worktree`, separates dirty user vs. factory files, commits reports on `factory/<job-id>`, and commits updated `board.json` + `backlog.md` on `<DEFAULT_BRANCH>` after merge. |

---

## Quick Start

1. **Initialize Git & GitHub Spec Kit** in any target repository:
   ```bash
   specify init --here --integration claude   # or codex, cursor-agent, gemini, copilot, opencode, generic
   ```

2. **Invoke the `factory` skill** inside your coding agent:

   | Command | Action |
   |---|---|
   | `/factory Add API rate limiting` | Runs full SDD -> build -> 4 parallel reviews -> approval -> safe merge |
   | `/factory next` | Picks the first unchecked item in `factory/backlog.md` and checks it off only after merge |
   | `/factory status` | Prints board status and recovers interrupted jobs from on-disk checkpoints |
   | `/factory rework <job-id> <note>` | Updates specs if needed, resumes `builder-<job-id>`, and runs a fresh review round |
   | `/factory approve <job-id>` | Surfaces unresolved risks from a `needs-human` job and merges safely after explicit confirmation |

   > On first run, `scripts/init_factory.py` automatically scaffolds `factory/board.json`, `factory/dashboard.html`, `factory/backlog.md`, and `factory/README.md` without overwriting existing files.

---

## Live Visual Dashboard

`factory/dashboard.html` is a **single self-contained HTML/CSS/JS file** with zero build steps, zero frameworks, and zero CDNs. It diffs `board.json` every 5 seconds for zero-flicker updates, supports automatic/toggleable dark mode, displays the live `backlog.md` queue, renders task progress & elapsed duration, provides one-click copyable escalation commands, loads custom roles from optional `factory/config.json`, and includes an XSS-safe Markdown viewer for all `specs/` and `factory/jobs/` artifacts (including `rework-note.md`).

```bash
# Recommended: serve from repository root (loads both specs/ and factory/jobs/ inline)
python3 -m http.server
# Open http://localhost:8000/factory/dashboard.html
```

*(Or `cd factory && python3 -m http.server` -> `http://localhost:8000/dashboard.html`. On Windows use `python`.)*

---

## Architecture

```text
specforge/
├── AGENTS.md                        # Universal agent instructions
├── CLAUDE.md                        # Claude Code entry pointer
├── extension.yml                    # GitHub Spec Kit extension manifest
├── commands/                        # Spec Kit extension commands (speckit.factory.run, speckit.factory.init)
├── assets/
│   └── brand/                       # Master SVGs, light/dark lockups, favicons, social preview & BRAND.md
├── skills/
│   └── factory/                     # Canonical Open Agent Skill (agentskills.io / npx skills)
│       ├── SKILL.md                 # Cross-agent orchestrator + Runtime Adapter
│       ├── references/
│       │   ├── board-schema.md      # Canonical board.json state machine & recovery rules
│       │   └── roles/               # 7 portable role playbooks (spec-coordinator, builder, 4 reviewers, approver)
│       ├── scripts/
│       │   ├── init_factory.py      # Zero-dep Python 3 repo bootstrapper & Spec Kit/config detector
│       │   ├── board.py             # Zero-dep Python 3 sole-writer state-machine CLI & recovery
│       │   ├── validate_round.py    # Zero-dep Python 3 WAIT FOR ALL & decision gate validator
│       │   └── check_integrity.py   # Repo sync, role contract, and dashboard JS verifier
│       └── assets/                  # dashboard.html, board.json, backlog.md, constitution.md, README.md
├── tests/                           # Zero-dep Python unittest suite (scripts & integrity checks)
├── .github/workflows/ci.yml         # Cross-OS GitHub Actions CI (Linux + Windows)
├── .claude/                         # Thin Claude Code wrapper & 7 specialized subagents
├── .specify/                        # Local GitHub Spec Kit v1.4.3 installation & constitution
└── factory/                         # Ready-to-run local factory board, backlog, dashboard & docs
```

See [`factory/README.md`](factory/README.md) for the complete 3–5 minute operational guide, and [`assets/brand/BRAND.md`](assets/brand/BRAND.md) for the logo kit, colour palette, and usage guidelines.

---

## License

[MIT](LICENSE) &copy; 2026 [Mohamed Reda Ali (`m07amed25`)](https://github.com/m07amed25)
