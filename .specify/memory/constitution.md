# SpecForge Software Factory Constitution

## Core Principles

### I. Spec-Driven Development First (NON-NEGOTIABLE)
Every feature delivered by this factory MUST progress through GitHub Spec Kit's native Spec-Driven Development lifecycle before implementation begins:
`Specify` -> `Clarify` -> `Plan` -> `Checklist` *(when applicable)* -> `Tasks` -> `Analyze` -> `Implement` (using the repository's configured Spec Kit command separator from `.specify/integration.json`).
Canonical specifications, plans, research, data models, contracts, checklists, and task breakdowns live exclusively in `specs/<job-id>/`. Agents MUST NOT bypass Spec Kit or duplicate canonical Spec Kit artifacts into `factory/jobs/`.

### II. Single Board Writer and Strict Write Boundaries
`factory/board.json` is the canonical durable orchestration state. **Only the factory orchestrator may write to `factory/board.json` (via `scripts/board.py` atomic writes).**
Every specialized role operates under least-privilege boundaries:
- `spec-coordinator`: writes only to `specs/<job-id>/` (via Spec Kit workflows).
- `builder`: writes implementation code, tests, task checkmarks in `specs/<job-id>/tasks.md`, and `factory/jobs/<job-id>/build.md`.
- `reviewer-*` (`security`, `ux`, `ui`, `code`, or custom roles in `factory/config.json`): strictly read-only on codebase and specs; each writes exclusively to its assigned `factory/jobs/<job-id>/round-<N>/review-<role>.md`.
- `approver`: strictly read-only on codebase and specs; writes exclusively to `factory/jobs/<job-id>/decision.md`.
No role may merge branches, approve its own work, or mutate another role's artifacts.

### III. Independent Parallel Reviews and WAIT FOR ALL Barrier
Every implementation MUST undergo independent parallel reviews across all configured reviewer roles (default: Security, UX, UI Design, Code Quality).
The orchestrator MUST enforce a strict programmatic **WAIT FOR ALL** synchronization barrier via `scripts/validate_round.py`:
- A review round is complete ONLY when all configured review files exist for the active round, begin with a valid `VERDICT: PASS` / `VERDICT: PASS (N/A)` / `VERDICT: CHANGES`, contain required evidence sections, and match `## Final Verdict`.
- Missing, stale, or malformed review files are NEVER treated as `PASS`.
- Previous-round verdicts are NEVER reused in subsequent rounds.
- Rework is strictly bounded to `maxRounds` (default: **2** review rounds). Exceeding the cap MUST transition the job to `needs-human`.

### IV. Evidence-Based Verification and Truthful State
No phase, task, review, or merge may be marked complete without concrete on-disk artifacts or verified command output.
- Builders MUST run the repository's actual lint, type-check, test, and build commands (as discovered from the repo) and record verbatim evidence in `build.md`.
- Approvers independently verify green repository checks on the checked-out feature branch before issuing `APPROVE`.
- Reviewers evaluate implementations strictly against `spec.md`, `plan.md`, `tasks.md`, and this constitution — without inventing unrequested scope or raising subjective nitpicks as `CHANGES`.
- Requirements MUST NOT be weakened or altered merely to silence a failing review; any genuine scope change MUST be explicitly documented with full traceability.

### V. Git Safety and Clean Feature Isolation
All feature work occurs on dedicated `factory/<job-id>` branches (or isolated `git worktree` checkouts) derived from the detected default branch.
- NEVER overwrite or discard uncommitted user changes.
- NEVER force-push, hard-reset, or destructively clean a working tree.
- NEVER assume `main` as the default branch; detect it from Git metadata.
- Commit job reports cleanly on `factory/<job-id>` before merge and commit updated `factory/board.json` + `factory/backlog.md` on `<DEFAULT_BRANCH>` after merge.
- Merges happen ONLY after all reviewers `PASS` AND the approver outputs `APPROVE`, OR after explicit human risk review and confirmation via `/factory approve <job-id>`.

### VI. Minimalism and Maintainability
Prefer portable agent skills, native Spec Kit commands, zero-dependency Python 3 standard-library scripts, Markdown, JSON, and vanilla HTML/CSS/JavaScript.
Avoid databases, frontend frameworks, external dashboard CDNs, redundant documentation, unnecessary dependencies, and invented orchestration APIs. Every piece of the factory MUST remain small, transparent, and understandable within 3–5 minutes.

## Quality Gates & Workflow Standards

- **Clarification Gate**: Ambiguities affecting scope, security, privacy, or UX MUST be resolved in `spec.md` during Clarify before planning.
- **Analysis Gate**: Analyze MUST report zero unresolved CRITICAL constitution or cross-artifact consistency errors before implementation begins.
- **Conflict Precedence**: When reviewers disagree during rework aggregation, resolve conflicts strictly in order: `Constitution > Security > Spec > Code > UX > UI`.
- **Rework Continuity**: When rework is required, the orchestrator MUST resume the same named builder (`builder-<job-id>`) via native messaging (or documented file-backed continuity handoff) so full implementation context is preserved.
- **Human Escalation**: Security risks, correctness gaps, merge conflicts requiring judgment, unsafe Git states, `ESCALATE` decisions, or exceeding `maxRounds` MUST halt automation and transition the job to `needs-human`.

## Governance

- This constitution supersedes ad-hoc agent preferences within the factory workflow.
- Amendments require an explicit update to `.specify/memory/constitution.md` with version bump and date; agents executing feature jobs MUST NOT weaken constitution rules to pass a gate.
- Universal agent instructions live in `AGENTS.md`; factory operations documentation lives in `factory/README.md`.

**Version**: 2.0.0 | **Ratified**: 2026-12-04 | **Last Amended**: 2026-12-04
