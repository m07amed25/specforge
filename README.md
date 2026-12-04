# SpecForge

**Turn any coding agent into a Spec Kit–powered, visually observable autonomous software factory.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills Standard](https://img.shields.io/badge/Standard-agentskills.io-111827.svg)](https://agentskills.io)
[![GitHub Spec Kit](https://img.shields.io/badge/Spec%20Kit-v1.4%2B-059669.svg)](https://github.com/github/spec-kit)
[![Zero Dependencies](https://img.shields.io/badge/Runtime-Zero%20Deps-6366f1.svg)](#architecture)

**SpecForge** runs feature requests end-to-end through **GitHub Spec Kit's native Spec-Driven Development lifecycle**, isolated Git feature branches, **4 parallel independent reviewers** (Security, UX, UI, Code) guarded by a programmatic **`WAIT FOR ALL`** barrier, bounded rework (max 2 rounds), an independent approval gate, safe merging, and a **zero-dependency live HTML dashboard**.

Works with **any coding agent**: Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Windsurf, Cline, and more.

```text
Feature Request ─► Specify ─► Clarify ─► Plan ─► [Checklist] ─► Tasks ─► Analyze ─► Implement
                                                                                        │
                                     Merge ◄─ Approver ◄─ WAIT FOR ALL ◄─ 4 Parallel Reviews
                                                 │              │          (Security · UX · UI · Code)
                                             ESCALATE        CHANGES (max 2 rounds ─► resume builder)
                                                 └──────┬───────┘
                                                        ▼
                                                   needs-human
```

---

## Install in 10 Seconds

### 1. Universal Agent Skill (`npx skills`) — Recommended (40+ Agents)

Installs the `factory` skill directly into **Claude Code, Antigravity, Codex CLI, Cursor, Gemini CLI, Copilot, OpenCode, Windsurf, Cline**, and any `agentskills.io`-compatible agent:

```bash
# Install globally across all your projects and agents
npx skills add m07amed25/specforge -g

# Or install into a single repository
npx skills add m07amed25/specforge
```

### 2. GitHub Spec Kit Extension (`specify extension add`)

Automatically registers `/speckit-factory-run` and `/speckit-factory-init` for **whichever of the 30+ Spec Kit agent integrations** your repo uses:

```bash
# Inside any Spec Kit-initialized repository
specify extension add --from https://github.com/m07amed25/specforge
```

### 3. Manual Global Install (No `npx` Required)

```bash
git clone https://github.com/m07amed25/specforge.git /tmp/specforge
mkdir -p ~/.agents/skills
cp -r /tmp/specforge/skills/factory ~/.agents/skills/factory
```

<details>
<summary>PowerShell (Windows)</summary>

```powershell
git clone https://github.com/m07amed25/specforge.git "$env:TEMP\specforge"
New-Item -ItemType Directory -Force -Path "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\specforge\skills\factory" "$HOME\.agents\skills\factory"
```

</details>

---

## Quick Start in Any Repository

1. **Ensure Git has an initial commit and GitHub Spec Kit is initialized** for your preferred agent:
   ```bash
   specify init --here --integration claude   # or codex, cursor-agent, gemini, copilot, opencode, generic
   ```

2. **Invoke the `factory` skill in your coding agent**:
   | Command | What it does |
   |---|---|
   | `/factory Add API rate limiting` | Runs full SDD -> build -> 4 parallel reviews -> approval -> safe merge |
   | `/factory next` | Picks the first unchecked item in `factory/backlog.md` and checks it off only after merge |
   | `/factory status` | Displays board status and recovers interrupted jobs from on-disk checkpoints |
   | `/factory rework <job-id> <note>` | Updates specs if needed, resumes `builder-<job-id>`, and runs a fresh review round |
   | `/factory approve <job-id>` | Surfaces unresolved risks from a `needs-human` job and safely merges after explicit confirmation |

   > On first run, `scripts/init_factory.py` automatically scaffolds `factory/board.json`, `factory/dashboard.html`, `factory/backlog.md`, and `factory/README.md` without overwriting existing files.

3. **Launch the Live Visual Dashboard** (zero build step, zero frameworks, zero CDNs):
   ```bash
   # From repository root (recommended — loads both specs/ and factory/jobs/ inline)
   python3 -m http.server
   # Open http://localhost:8000/factory/dashboard.html
   ```
   *(Or `cd factory && python3 -m http.server` -> `http://localhost:8000/dashboard.html`. On Windows use `python`.)*

---

## Why SpecForge?

- **Zero Agent Lock-In**: Auto-adapts to your agent's delegation model (`Agent` + `SendMessage` in Claude Code, `invoke_subagent` + `send_message` in Antigravity, native subagents or strict isolated role passes in other agents) and auto-detects `.specify/integration.json` command separators (`-` vs `.`) and script types (`ps` / `sh` / `py`).
- **Native GitHub Spec Kit Only**: Never fakes or duplicates Spec Kit artifacts. Canonical `spec.md`, `plan.md`, `tasks.md`, `research.md`, `data-model.md`, `contracts/`, and `checklists/` stay strictly in `specs/<job-id>/`.
- **Programmatic `WAIT FOR ALL` Barrier**: `scripts/validate_round.py` verifies all four review files exist and begin with `VERDICT: PASS` or `VERDICT: CHANGES` before any state transition — missing or malformed reviews are never treated as `PASS`.
- **Sole Board Writer & Strict Write Boundaries**: Only the orchestrator writes `factory/board.json` (atomic UTF-8 without BOM). Reviewers and the approver are strictly read-only on codebase and specs.
- **Git Safety First**: Never overwrites uncommitted user changes, never force-pushes, dynamically detects your default branch, and aborts cleanly on merge conflicts.
- **Self-Contained Visual Dashboard**: Single-file `factory/dashboard.html` with 5s live polling, 9-stage pipeline visualization, independent per-round reviewer chips, and an XSS-safe Markdown artifact viewer.

---

## Architecture

```text
specforge/
├── AGENTS.md                        # Universal agent instructions
├── CLAUDE.md                        # Claude Code entry pointer
├── extension.yml                    # GitHub Spec Kit extension manifest
├── commands/                        # Spec Kit extension commands (speckit.factory.run, speckit.factory.init)
├── skills/
│   └── factory/                     # Canonical Open Agent Skill (agentskills.io / npx skills)
│       ├── SKILL.md                 # Cross-agent orchestrator + Runtime Adapter
│       ├── references/
│       │   ├── board-schema.md      # Canonical board.json state machine & recovery rules
│       │   └── roles/               # 7 portable role playbooks (spec-coordinator, builder, 4 reviewers, approver)
│       ├── scripts/
│       │   ├── init_factory.py      # Zero-dep Python 3 repo bootstrapper & Spec Kit detector
│       │   └── validate_round.py    # Zero-dep Python 3 WAIT FOR ALL barrier validator
│       └── assets/                  # dashboard.html, board.json, backlog.md, constitution.md, README.md
├── .claude/                         # Local Claude Code skills & 7 specialized subagents
├── .specify/                        # Local GitHub Spec Kit v1.4.3 installation & constitution
└── factory/                         # Ready-to-run local factory board, backlog, dashboard & docs
```

See [`factory/README.md`](factory/README.md) for the complete 3–5 minute operational guide.

## License

[MIT](LICENSE) © 2026 [Mohamed Reda Ali (`m07amed25`)](https://github.com/m07amed25)
