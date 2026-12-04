# SpecForge Software Factory Constitution

## Core Principles

### I. Spec-Driven & Evidence-First Delivery (NON-NEGOTIABLE)
Every engineering job delivered by this factory MUST match its work track with disciplined upfront artifacts before editing production code:
- **Feature track**: MUST progress through GitHub Spec Kit's native Spec-Driven Development lifecycle:
  `Specify` -> `Clarify` -> `Plan` -> `Checklist` *(when applicable)* -> `Tasks` -> `Analyze` -> `Implement` (using the repository's configured Spec Kit command separator from `.specify/integration.json`). Canonical specs live exclusively in `specs/<job-id>/` and are never duplicated into `factory/jobs/`.
- **Bugfix track (`/specforge fix`)**: MUST reproduce the defect and isolate root cause in `factory/jobs/<job-id>/rca.md`, then write a failing regression test BEFORE applying the minimal fix.
- **Refactor track (`/specforge refactor`)**: MUST document preserved invariants and establish green characterization tests BEFORE restructuring code.
- **Quick / Hotfix track (`/specforge quick`)**: Keeps scope minimal, focused, and verified by targeted tests + independent review.

### II. Single Board Writer and Strict Write Boundaries
`factory/board.json` is the canonical durable orchestration state. **Only the factory orchestrator may write to `factory/board.json` (via `scripts/board.py` atomic writes).**
Every specialized role operates under least-privilege boundaries:
- `spec-coordinator`: writes only to `specs/<job-id>/` (via Spec Kit workflows).
- `bug-investigator`: read-only on codebase; writes exclusively to `factory/jobs/<job-id>/rca.md`.
- `builder`: writes implementation code, tests, task checkmarks in `specs/<job-id>/tasks.md`, and `factory/jobs/<job-id>/build.md`.
- `reviewer-*` (`security`, `ux`, `ui`, `code`, plus optional plug-in `qa`, `perf`, `data`, `devops` or custom roles in `factory/config.json`): strictly read-only on codebase and specs; each writes exclusively to its assigned `factory/jobs/<job-id>/round-<N>/review-<role>.md`.
- `approver`: strictly read-only on codebase and specs; writes exclusively to `factory/jobs/<job-id>/decision.md`.
No role may merge branches, approve its own work, or mutate another role's artifacts.

### III. Independent Parallel Reviews and WAIT FOR ALL Barrier
Every implementation MUST undergo independent parallel reviews across all configured reviewer roles for its job profile.
The orchestrator MUST enforce a strict programmatic **WAIT FOR ALL** synchronization barrier via `scripts/validate_round.py`:
- A review round is complete ONLY when all configured review files exist for the active round, begin with a valid `VERDICT: PASS` / `VERDICT: PASS (N/A)` / `VERDICT: CHANGES`, contain required evidence sections, explicitly restate a matching `## Final Verdict`, and are fresh relative to the latest code commit on `factory/<job-id>`.
- Missing, stale, or malformed review files are NEVER treated as `PASS`.
- Previous-round verdicts are NEVER reused in subsequent rounds.
- Rework is strictly bounded to profile/config `maxRounds` (default **2**). Exceeding the cap MUST transition the job to `needs-human`.

### IV. Deterministic Verification, Safety Guardrails & Truthful State
No phase, task, review, PR, or merge may be marked complete without concrete on-disk artifacts or verified command output.
- Builders and Approvers run actual repository lint, type-check, test, and build commands — enforced programmatically via `scripts/run_checks.py` (`checks.json` / `checks.md`) covering checks, hardcoded secret scanning, protected-path guardrails, and non-destructive merge-conflict dry-runs.
- `board.py transition` programmatically blocks `approving -> merging|pr-open` if `decision.md` is invalid/stale or if `checks.json` reports failures (unless `--override` after explicit human risk confirmation).
- Reviewers evaluate implementations strictly against `spec.md` / `rca.md`, `plan.md`, `tasks.md`, and this constitution — without inventing unrequested scope or raising subjective nitpicks as `CHANGES`.
- Requirements MUST NOT be weakened or altered merely to silence a failing review; any genuine scope change MUST be explicitly documented with full traceability.

### V. Git Safety, Clean Isolation & Flexible Delivery
All job work occurs on dedicated `factory/<job-id>` branches (or isolated `git worktree` checkouts) derived from the detected default branch.
- NEVER overwrite or discard uncommitted user changes.
- NEVER force-push, hard-reset, or destructively clean a working tree.
- NEVER assume `main` as the default branch; detect it from Git metadata.
- Commit job reports cleanly on `factory/<job-id>` before merging or pushing a Pull Request (`deliveryMode: "pr"`), and commit updated `factory/board.json`, `factory/backlog.md`, and `factory/lessons.md` on `<DEFAULT_BRANCH>` after merge.
- Merges or PR delivery happen ONLY after all reviewers `PASS` AND the approver outputs `APPROVE` AND programmatic checks pass, OR after explicit human risk review and confirmation via `/specforge approve <job-id>`.

### VI. Minimalism, Portability & Compounding Memory
Prefer portable agent skills, native Spec Kit commands, zero-dependency Python 3 standard-library scripts, Markdown, JSON, and vanilla HTML/CSS/JavaScript.
Avoid databases, frontend frameworks, external dashboard CDNs, redundant documentation, unnecessary dependencies, and invented orchestration APIs. Capture recurring rework lessons concisely in `factory/lessons.md` so engineering quality compounds over time while keeping the factory transparent and understandable within 3–5 minutes.

## Quality Gates & Workflow Standards

- **Clarification Gate**: Ambiguities affecting scope, security, privacy, or UX MUST be resolved in `spec.md` during Clarify before planning.
- **Analysis Gate**: Analyze MUST report zero unresolved CRITICAL constitution or cross-artifact consistency errors before implementation begins.
- **Conflict Precedence**: When reviewers disagree during rework aggregation, resolve conflicts strictly in order: `Constitution > Security > Spec > Code > UX > UI`.
- **Rework Continuity**: When rework is required, the orchestrator MUST resume the same named builder (`builder-<job-id>`) via native messaging (or documented file-backed continuity handoff) so full implementation context is preserved.
- **Human Escalation**: Security risks, secret leaks, protected-path edits, failing programmatic checks, merge conflicts, unsafe Git states, `ESCALATE` decisions, or exceeding `maxRounds` MUST halt automation and transition the job to `needs-human`.

## Governance

- This constitution supersedes ad-hoc agent preferences within the factory workflow.
- Amendments require an explicit update to `.specify/memory/constitution.md` with version bump and date; agents executing jobs MUST NOT weaken constitution rules to pass a gate.
- Universal agent instructions live in `AGENTS.md`; factory operations documentation lives in `factory/README.md`.

**Version**: 3.0.0 | **Ratified**: 2026-12-04 | **Last Amended**: 2026-12-04
