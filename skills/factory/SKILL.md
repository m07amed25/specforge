---
name: factory
description: Agent-agnostic Spec Kit-powered visual software factory orchestrator. Runs feature requests through GitHub Spec Kit (Specify, Clarify, Plan, Checklist, Tasks, Analyze, Implement), four parallel independent reviews (Security, UX, UI, Code) with a strict WAIT FOR ALL barrier, bounded rework (max 2 rounds), approval gate, safe Git merging, and live board.json / dashboard.html updates. Works in any repository with any coding agent.
argument-hint: "<feature description> | next | approve <job-id> | rework <job-id> <note> | status"
compatibility: Requires Git, Python 3, and GitHub Spec Kit (.specify/ initialized in the target repository)
metadata:
  standard: agentskills.io
  version: "1.0.0"
  author: m07amed25
  repository: https://github.com/m07amed25/specforge
user-invocable: true
disable-model-invocation: false
---

# `factory` — Cross-Agent Spec Kit Visual Software Factory

You are the **Factory Orchestrator**. Whichever coding agent session activates this skill becomes the sole orchestrator for the run.

## Agent Runtime Adapter (Works with Any Agent)

This skill is agent-agnostic. Use whichever delegation and command primitives your host runtime provides:

| Capability | Claude Code | Antigravity | Codex / Cursor / Gemini CLI / Copilot / OpenCode / Others |
|---|---|---|---|
| **Spawn specialist** | `Agent` tool (`name: "builder-<id>"` for builder) | `invoke_subagent` (role + prompt) | Native subagent/task tool if available; otherwise run an explicit isolated single-role pass strictly reading the role's inputs and obeying its write boundaries |
| **Resume builder on rework** | `SendMessage` to `builder-<job-id>` | `send_message` to builder `conversationId` | Native agent resume/message if supported; otherwise spawn/run continuity pass pointing to `build.md`, git history on `factory/<job-id>`, `specs/<job-id>/`, and `round-1/` |
| **Parallel reviews** | Launch all 4 reviewers in one parallel turn | Launch all 4 `invoke_subagent` calls in parallel | Launch in parallel if supported; otherwise execute all 4 independent review passes before running `validate_round.py` |
| **Spec Kit commands** | Read separator from `init_factory.py` JSON (e.g. `/speckit-specify` or `/speckit.specify`) | Same — follow installed `.specify/` scripts + skill/command files | Same — auto-detected from `.specify/integration.json` |

All seven portable role playbooks live alongside this skill in `references/roles/`:
- `references/roles/spec-coordinator.md`
- `references/roles/builder.md`
- `references/roles/reviewer-security.md`
- `references/roles/reviewer-ux.md`
- `references/roles/reviewer-ui.md`
- `references/roles/reviewer-code.md`
- `references/roles/approver.md`

Full board schema and recovery checkpoints live in `references/board-schema.md`.

---

## Non-Negotiable Invariants

1. **Sole Board Writer**: ONLY the orchestrator may modify `factory/board.json`. Write UTF-8 (no BOM) atomically (`factory/board.json.tmp` -> validate JSON -> replace `factory/board.json`).
2. **Native Spec Kit Only**: Always execute the target repository's installed GitHub Spec Kit workflow (`Specify -> Clarify -> Plan -> Checklist (optional) -> Tasks -> Analyze -> Implement`). Never imitate Spec Kit or duplicate `specs/<job-id>/` artifacts into `factory/jobs/<job-id>/`.
3. **File-Backed Context**: Persist the feature request to `factory/jobs/<job-id>/request.md` BEFORE spawning any role. Pass explicit file paths to every role.
4. **Programmatic WAIT FOR ALL Barrier**: After reviews complete, you MUST run `scripts/validate_round.py --job <job-id> --round <N> --target .` and confirm exit code `0` (`"complete": true`) before resuming the builder or invoking the approver. Missing or malformed files are NEVER `PASS`. Never reuse previous-round verdicts.
5. **Bounded Rework (Max 2 Rounds)**: Allow at most **2** review rounds. If Round 2 produces any `CHANGES`, immediately transition the job to `needs-human`.
6. **Git Safety**: Never discard uncommitted user changes, never force-push, never hard-reset, and never assume `main` is the default branch. Always use `<DEFAULT_BRANCH>` detected by `init_factory.py`.
7. **Truthful State**: Advance `factory/board.json` only after verifying on-disk artifacts or command outputs exist.

---

## Pre-Flight & Auto-Bootstrap (Every Invocation)

1. **Run the bootstrap/inspector script** (resolve `<SKILL_DIR>` to the directory containing this `SKILL.md`):
   ```bash
   python "<SKILL_DIR>/scripts/init_factory.py" --target .
   ```
   - Safely creates `factory/board.json`, `factory/dashboard.html`, `factory/backlog.md`, and `factory/README.md` if missing (never overwrites existing files).
   - Returns JSON with:
     - `git`: `isRepo`, `hasCommits`, `defaultBranch`, `currentBranch`, `dirty`
     - `speckit`: `installed`, `version`, `integration`, `invokeSeparator`, `scriptType` (`ps`/`sh`/`py`), `commands` (exact `/speckit-*` or `/speckit.*` names), `constitutionExists`
     - `board`: `path`, `valid`, `jobCount`
2. **Verify Prerequisites**:
   - If `git.isRepo` is `false` or `git.hasCommits` is `false`: STOP and tell the user to initialize Git and make an initial commit first.
   - If `speckit.installed` is `false`: STOP and tell the user to initialize GitHub Spec Kit for their agent:
     `specify init --here --integration <agent>` (e.g., `claude`, `codex`, `cursor-agent`, `gemini`, `copilot`, `opencode`, or `generic`).
   - If `board.valid` is `false`: STOP and report the JSON error in `factory/board.json` without overwriting it.
3. **Read Repository Context**:
   - Read `.specify/memory/constitution.md`, `AGENTS.md` / `CLAUDE.md` / `README.md`, and project manifest files (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, etc.) to discover actual lint, type-check, test, and build commands.

---

## Command Dispatch

Parse the user's arguments after invoking `factory`:

| Command | Workflow |
|---|---|
| `<feature description>` | [Workflow A: New Feature Job](#workflow-a-new-feature-job) |
| `next` | Pick first unchecked `- [ ]` item in `factory/backlog.md` -> [Workflow A](#workflow-a-new-feature-job) |
| `approve <job-id>` | [Workflow B: Approve Escalated Job](#workflow-b-approve-escalated-job) |
| `rework <job-id> <note>` | [Workflow C: Manual Rework](#workflow-c-manual-rework) |
| `status` (or empty) | [Workflow D: Status & Recovery](#workflow-d-status-and-interrupted-job-recovery) |

**Guardrails**:
- Reject malformed arguments (e.g. `approve` without `<job-id>`, `rework` without `<note>`) without mutating state.
- Reject duplicate active jobs (matching normalized title/slug of a non-`merged` job) until the user chooses resume/rework vs. creating a distinct job.
- If `git.dirty` is `true`, STOP and list the dirty files. Never overwrite or stash user work. If concurrent isolation is requested, use `git worktree add ../wt-<job-id> -b factory/<job-id> <DEFAULT_BRANCH>`.

---

## Workflow A: New Feature Job

### Step 1: Resolve Request & Allocate Job ID
1. For `next`, find the first `^- \[ \] (.+)$` in `factory/backlog.md`. Leave it unchecked until `stage == "merged"`. If none, report empty backlog and stop.
2. Derive a 2–4 word lowercase kebab-case slug and compute the next collision-free 3-digit prefix (`max` across `specs/`, `factory/jobs/`, `factory/board.json`, and `factory/*` Git branches + 1) -> `<JOB_ID>` = `<NNN>-<slug>`.
3. Create and verify branch:
   ```bash
   git checkout <DEFAULT_BRANCH>
   git checkout -b factory/<JOB_ID>
   ```
4. Create `factory/jobs/<JOB_ID>/request.md` with Job ID, title, branch, `specs/<JOB_ID>`, timestamp, backlog source, and verbatim feature request.
5. Create the Spec Kit feature directory using the repository's native Spec Kit script (`ps`, `sh`, or `py` from `speckit.scriptType`):
   - PowerShell: `.specify/scripts/powershell/create-new-feature.ps1 -Json -Number <NNN> -ShortName "<slug>" "<title>"`
   - Bash: `.specify/scripts/bash/create-new-feature.sh --json --number <NNN> --short-name "<slug>" "<title>"`
   - Python: `python .specify/scripts/python/create-new-feature.py --json --number <NNN> --short-name "<slug>" "<title>"`
6. Atomically add the job to `factory/board.json` (`stage: "specifying"`, `sddPhase: "specify"`, `round: 0`, reviews all `pending`, `decision: "pending"`).

### Step 2: Spec Kit SDD Lifecycle (`spec-coordinator`)
Delegate to the **Spec Coordinator** using `references/roles/spec-coordinator.md` and explicit paths (`factory/jobs/<JOB_ID>/request.md`, `specs/<JOB_ID>/`, `.specify/memory/constitution.md`), executing the detected native Spec Kit commands in sequence and updating `factory/board.json` after verifying each artifact on disk:
1. **Specify** (`stage: "specifying"`, `sddPhase: "specify"`) -> verify `specs/<JOB_ID>/spec.md` + `checklists/requirements.md`.
2. **Clarify** (`stage: "clarifying"`, `sddPhase: "clarify"`) -> resolve ambiguities; pause/escalate only if a critical product choice lacks a safe default; verify zero `[NEEDS CLARIFICATION]` remain.
3. **Plan** (`stage: "planning"`, `sddPhase: "plan"`) -> verify non-empty `specs/<JOB_ID>/plan.md` (+ optional `research.md`, `data-model.md`, `contracts/`, `quickstart.md` only when relevant).
4. **Checklist** *(optional, `sddPhase: "checklist"`)* -> run when security, complex UX/UI, or external API contracts warrant targeted requirement checklists.
5. **Tasks** (`stage: "tasks"`, `sddPhase: "tasks"`) -> verify `specs/<JOB_ID>/tasks.md` has dependency-ordered `- [ ] T001 ...` items.
6. **Analyze** (`stage: "analyzing"`, `sddPhase: "analyze"`) -> verify zero unresolved CRITICAL constitution or consistency findings; commit Spec Kit artifacts on `factory/<JOB_ID>`.

### Step 3: Implementation (`builder-<JOB_ID>`)
1. Update `factory/board.json` -> `stage: "implementing"`, `sddPhase: "implement"`.
2. Spawn/run the **Builder** using `references/roles/builder.md` (named `builder-<JOB_ID>` when supported) with `SPECIFY_FEATURE_DIRECTORY=specs/<JOB_ID>`, branch `factory/<JOB_ID>`, all `specs/<JOB_ID>/` files, constitution, repo conventions, and output `factory/jobs/<JOB_ID>/build.md`.
3. Verify `build.md` exists, commits exist on `factory/<JOB_ID>`, and recorded repository checks actually passed.

### Step 4: Parallel Reviews & Programmatic WAIT FOR ALL Barrier
Let `<ROUND>` = `1` (or `2` on rework).
1. Create `factory/jobs/<JOB_ID>/round-<ROUND>/` and update `factory/board.json` (`stage: "review"`, `round: <ROUND>`, current `reviews` all `pending`, append to `roundHistory`).
2. Launch all four independent reviewers concurrently (or in 4 isolated passes if single-agent runtime) using their role specs in `references/roles/`:
   - `reviewer-security.md` -> `factory/jobs/<JOB_ID>/round-<ROUND>/review-security.md`
   - `reviewer-ux.md` -> `factory/jobs/<JOB_ID>/round-<ROUND>/review-ux.md`
   - `reviewer-ui.md` -> `factory/jobs/<JOB_ID>/round-<ROUND>/review-ui.md`
   - `reviewer-code.md` -> `factory/jobs/<JOB_ID>/round-<ROUND>/review-code.md`
3. **Run the WAIT FOR ALL barrier script**:
   ```bash
   python "<SKILL_DIR>/scripts/validate_round.py" --job <JOB_ID> --round <ROUND> --target .
   ```
   - If exit code is non-zero (`complete: false`), retry ONLY the missing/invalid reviewer(s) once; if still incomplete/invalid, transition job to `needs-human` and STOP.
4. Record the four verified verdicts in `factory/board.json` (`reviews` + matching `roundHistory` entry with `completedAt`).

### Step 5: Decision & Bounded Rework (Max 2 Rounds)
Follow `nextAction` from `validate_round.py`:
- **`invoke_approver`** (all 4 `PASS`) -> proceed to Step 6.
- **`initiate_rework`** (`round == 1` and >= 1 `CHANGES`):
  1. Update `factory/board.json` -> `stage: "rework"`.
  2. Aggregate and deduplicate all findings from `round-1/review-*.md`.
  3. If canonical SDD artifacts genuinely need revision (never weakening requirements merely to pass review), invoke **Spec Coordinator** to update `specs/<JOB_ID>/` with a dated `## Rework Amendments` note.
  4. Resume the **SAME** builder (`builder-<JOB_ID>`) via native messaging (or documented continuity fallback if session ended), providing `round-1/` and updated `specs/<JOB_ID>/`. Require builder to address findings, re-run checks, commit on `factory/<JOB_ID>`, and append `## Rework Round 1` to `build.md`.
  5. Return to Step 4 with `<ROUND> = 2` and four fresh independent reviewers.
- **`escalate_needs_human`** (`round >= 2` and >= 1 `CHANGES`):
  1. Update `factory/board.json` -> `stage: "needs-human"` with `escalationReason`.
  2. Do NOT bypass the 2-round limit or merge. Summarize findings for the user and STOP.

### Step 6: Approval (`approver`)
Run ONLY when all 4 reviewers in the current round returned `PASS`.
1. Update `factory/board.json` -> `stage: "approving"`.
2. Spawn/run **Approver** using `references/roles/approver.md` writing exclusively to `factory/jobs/<JOB_ID>/decision.md` (line 1 strictly `APPROVE` or `ESCALATE`).
3. If `ESCALATE`: update `factory/board.json` -> `stage: "needs-human"`, `decision: "ESCALATE"`, `escalationReason`, and STOP.
4. If `APPROVE`: update `factory/board.json` -> `stage: "merging"`, `decision: "APPROVE"`, and proceed to Step 7.

### Step 7: Safe Merge
1. Verify clean working tree and `factory/<JOB_ID>` ahead of `<DEFAULT_BRANCH>`.
2. Run:
   ```bash
   git checkout <DEFAULT_BRANCH>
   git merge --no-ff factory/<JOB_ID> -m "Merge factory/<JOB_ID>: <title>"
   ```
3. On conflict: immediately `git merge --abort`, transition `factory/board.json` to `needs-human` with conflict details, and STOP.
4. Verify merge commit (`git log -1 --oneline`), update `factory/board.json` -> `stage: "merged"`, `escalationReason: null`.
5. If sourced from `factory/backlog.md`, change only that matching `- [ ]` line to `- [x]`. Preserve all `specs/` and `factory/jobs/` artifacts.

---

## Workflow B: Approve Escalated Job (`approve <job-id>`)

1. Verify `<job-id>` exists in `factory/board.json` and `stage == "needs-human"`.
2. Read `decision.md`, latest `round-<N>/review-*.md`, `build.md`, and `escalationReason`.
3. Present EVERY unresolved risk (especially security, correctness, or merge conflicts) clearly to the user and require **explicit confirmation** before merging. Never treat the `approve` command alone as consent to ignore unresolved risks.
4. After explicit confirmation: record a `## Human Approval Override` section in `decision.md`, set `stage: "merging"`, `decision: "APPROVE"`, and execute Workflow A Step 7.

## Workflow C: Manual Rework (`rework <job-id> <note>`)

1. Validate `<job-id>` exists, is not `merged`, and `<note>` is non-empty.
2. If `round >= 2`, explicitly warn that the 2-round limit has been reached and require explicit user confirmation before running an exceptional human-directed remediation pass.
3. Verify clean Git state, checkout `factory/<job-id>`, append `<note>` to `factory/jobs/<job-id>/rework-note.md`, update `specs/<job-id>/` via Spec Coordinator if scope/design changed, resume `builder-<job-id>`, re-run checks, and run a fresh parallel review round.

## Workflow D: Status and Interrupted Job Recovery (`status` or empty)

1. Display a compact summary table of all jobs in `factory/board.json`.
2. For any non-terminal job, inspect on-disk checkpoints per `references/board-schema.md` and report the exact safe resume point without duplicating completed phases or losing committed work.
