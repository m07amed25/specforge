# Architecture & Under the Hood

This guide explains how SpecForge's pipeline, safety gates, role boundaries, Python CLI scripts, and dashboard fit together.

---

## Multi-Track Pipeline & Safety Gates

```mermaid
flowchart TD
    REQ(["User Prompt or /specforge next"]) --> TRACK{"Select Track"}

    TRACK -- "feature" --> REF["Prompt Refiner: Audit Codebase & Cover Edge Cases (refined-request.md)"]
    REF --> UCONF{"User Confirmation Gate<br/>(STATUS: READY + approve-gate refine)"}
    UCONF -- "Answers / edits" --> REF
    UCONF -- "Confirmed" --> SDD["Spec Coordinator: Specify → Clarify → Plan → Tasks → Analyze"]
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
    style REF fill:#1E293B,stroke:#F59E0B,color:#F8FAFC
    style UCONF fill:#1E293B,stroke:#F59E0B,color:#F8FAFC
    style BUILD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style CHECKS fill:#0F172A,stroke:#38BDF8,color:#F8FAFC
    style BARRIER fill:#1E293B,stroke:#F97316,color:#F8FAFC
    style APPROVER fill:#1E293B,stroke:#38BDF8,color:#F8FAFC
    style MERGE fill:#059669,stroke:#047857,color:#FFFFFF
    style PR fill:#2563EB,stroke:#1D4ED8,color:#FFFFFF
    style HUMAN fill:#DC2626,stroke:#B91C1C,color:#FFFFFF
    style MEM fill:#0F172A,stroke:#10B981,color:#F8FAFC
```

---

## Least-Privilege Roles & Write Boundaries

No specialist role can edit `factory/board.json`, merge branches, or approve its own code.

```mermaid
flowchart LR
    ORCH["Orchestrator (/specforge)"] -->|"sole writer via board.py"| BOARD["factory/board.json · backlog.md · lessons.md · Git Merge/PR"]
    PR["Prompt Refiner"] -->|"write only"| REF_F["factory/jobs/job-id/refined-request.md"]
    SC["Spec Coordinator"] -->|"write only"| SPECS["specs/job-id/*"]
    BI["Bug Investigator"] -->|"write only"| RCA_F["factory/jobs/job-id/rca.md"]
    BLD["Builder (builder-job-id)"] -->|"write on feature branch"| CODE["App Code · Tests · tasks.md checkmarks · build.md"]
    REV["Parallel Reviewers (Read-Only)"] -->|"write own file only"| RFILE["round-N/review-role.md"]
    APP["Approver (Read-Only)"] -->|"write only"| DEC["factory/jobs/job-id/decision.md"]

    style ORCH fill:#111827,stroke:#F97316,color:#F8FAFC
    style PR fill:#1E293B,stroke:#F59E0B,color:#F8FAFC
    style BLD fill:#EA580C,stroke:#C2410C,color:#FFFFFF
    style REV fill:#1E293B,stroke:#38BDF8,color:#F8FAFC
    style APP fill:#059669,stroke:#047857,color:#FFFFFF
```

### All 13 Role Playbooks (`skills/specforge/references/roles/`)

| Role | Playbook | Exclusive Write Boundary | Responsibility |
|---|---|---|---|
| **Prompt Refiner** | [`prompt-refiner.md`](../skills/specforge/references/roles/prompt-refiner.md) | `factory/jobs/<job-id>/refined-request.md` | Reviews raw feature requests against the codebase, covers all edge/error/security/compatibility cases, and confirms alignment with the user before Spec Kit starts. |
| **Spec Coordinator** | [`spec-coordinator.md`](../skills/specforge/references/roles/spec-coordinator.md) | `specs/<job-id>/` | Runs native Spec Kit `Specify → Clarify → Plan → Checklist → Tasks → Analyze` from the user-confirmed `refined-request.md`. |
| **Bug Investigator** | [`bug-investigator.md`](../skills/specforge/references/roles/bug-investigator.md) | `factory/jobs/<job-id>/rca.md` | Reproduces bugs, isolates root cause with evidence, and defines the failing-test-first plan. |
| **Builder** | [`builder.md`](../skills/specforge/references/roles/builder.md) | App code, tests, `tasks.md` checkmarks, `build.md` | Implements changes on `factory/<job-id>`, runs checks, commits cleanly, and resumes on rework. |
| **Security Reviewer** | [`reviewer-security.md`](../skills/specforge/references/roles/reviewer-security.md) | `round-<N>/review-security.md` | Audits injection vectors, auth/privilege boundaries, secrets, SSRF/CSRF/CORS, and dependencies. |
| **UX Reviewer** | [`reviewer-ux.md`](../skills/specforge/references/roles/reviewer-ux.md) | `round-<N>/review-ux.md` | Audits user journeys, error/empty/loading states, accessibility, and CLI/API ergonomics. |
| **UI Design Reviewer** | [`reviewer-ui.md`](../skills/specforge/references/roles/reviewer-ui.md) | `round-<N>/review-ui.md` | Audits layout hierarchy, responsiveness, and design tokens (`PASS (N/A)` when no UI changed). |
| **Code Reviewer** | [`reviewer-code.md`](../skills/specforge/references/roles/reviewer-code.md) | `round-<N>/review-code.md` | Audits correctness, edge cases, architecture vs. `plan.md`, maintainability, and test coverage. |
| **QA Reviewer** *(plug-in)* | [`reviewer-qa.md`](../skills/specforge/references/roles/reviewer-qa.md) | `round-<N>/review-qa.md` | Adversarial QA: boundary values, negative paths, flakiness, and independent E2E checks. |
| **Perf / SRE** *(plug-in)* | [`reviewer-perf.md`](../skills/specforge/references/roles/reviewer-perf.md) | `round-<N>/review-perf.md` | Audits N+1 queries, leaks, timeouts/retries/idempotency, concurrency, and observability. |
| **Data & Contract** *(plug-in)* | [`reviewer-data.md`](../skills/specforge/references/roles/reviewer-data.md) | `round-<N>/review-data.md` | Audits schema evolution, expand-contract migrations, rollback safety, and API contracts. |
| **DevOps** *(plug-in)* | [`reviewer-devops.md`](../skills/specforge/references/roles/reviewer-devops.md) | `round-<N>/review-devops.md` | Audits dependency supply chain, `.env.example`, containers/IaC, cross-OS portability, and CI. |
| **Approver** | [`approver.md`](../skills/specforge/references/roles/approver.md) | `factory/jobs/<job-id>/decision.md` | Independent skeptical verifier; re-verifies checks before issuing `APPROVE` or `ESCALATE`. |

---

## Agent Runtime Compatibility

SpecForge's orchestrator ([`skills/specforge/SKILL.md`](../skills/specforge/SKILL.md)) adapts automatically to your coding agent and auto-detects `.specify/integration.json`:

| Capability | Claude Code | Antigravity | Codex / Cursor / Gemini CLI / Copilot / OpenCode / Others |
|---|---|---|---|
| **Spawn specialist** | `Agent` tool (`name: "builder-<id>"`) | `invoke_subagent` | Native subagent tool when available, or isolated single-role passes |
| **Resume builder** | `SendMessage` to `builder-<job-id>` | `send_message` to builder | Native resume/message, or file-backed handoff via `build.md` & Git log |
| **Parallel reviews** | Launched in one parallel turn | Parallel `invoke_subagent` calls | Parallel subagents when supported, always gated by `validate_round.py` |

---

## Zero-Dependency Python Scripts (`skills/specforge/scripts/`)

All state transitions, prerequisite checks, blast-radius analysis, verification runs, diff-scoped mutation testing, context packing, supply-chain/migration/contract gates, post-push PR/CI triage, review barriers, dashboard serving, and integrity checks are enforced by 12 standard-library Python 3 scripts:

| Script | Responsibility |
|---|---|
| [`init_factory.py`](../skills/specforge/scripts/init_factory.py) | Non-destructive `factory/` bootstrapper, `--prereqs` checklist, Git/Spec Kit/stack detector, `config.json` validator, and `--doctor` Agent Readiness scorer. |
| [`board.py`](../skills/specforge/scripts/board.py) | Sole-writer CLI for `factory/board.json` (atomic UTF-8 no-BOM writes, `refining` stage & `refine` confirmation gate, state-machine guards, auto-routed role enforcement, `CRITICAL` risk gate, `generate-pr-body`, worktree resolution, backlog, PR tracking, cancellation, changelog, crash recovery). |
| [`validate_round.py`](../skills/specforge/scripts/validate_round.py) | Programmatic `WAIT FOR ALL` anti-rubber-stamp barrier, `--validate-refined-request` (`refined-request.md` readiness/section gate), and `--validate-decision` (with optional AC Satisfaction rubric and branch/worktree-aware `--check-freshness`). |
| [`blast_radius.py`](../skills/specforge/scripts/blast_radius.py) | Deterministic diff blast-radius risk scorer (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), reverse-import fan-in hotspot analyzer, public API signature change detector, specialist auto-role router, and Spec-to-Code Traceability Matrix builder. |
| [`verify_rules.py`](../skills/specforge/scripts/verify_rules.py) | Deterministic diff-aware coverage checker (LCOV/Cobertura), bugfix Red-to-Green TDD verifier, architectural boundary & dependency rules checker, isolated holdout scenario runner, and live UI/API runtime smoke-check runner. |
| [`mutate.py`](../skills/specforge/scripts/mutate.py) | Zero-dependency diff-scoped AST mutation engine targeting changed non-test Python lines with guaranteed file restoration and score gating. |
| [`context_pack.py`](../skills/specforge/scripts/context_pack.py) | Zero-dependency role-scoped Context Packer generating budget-capped AST/symbol repo-maps, 1-hop callers, path-matched lessons, holdout isolation, and blind-review slices. |
| [`run_checks.py`](../skills/specforge/scripts/run_checks.py) | Deterministic check runner (`checks.json` + `checks.md`), hardcoded secret & `.env` diff scanner, `protectedPaths` guardrail, blast-radius & traceability report, architecture/coverage/TDD/runtime/holdout/mutation verifier, and `git merge-tree` conflict dry-run. |
| [`serve_dashboard.py`](../skills/specforge/scripts/serve_dashboard.py) | Localhost-only HTTP server with transparent worktree artifact resolution and read-only `/api/diff/<job-id>`. |
| [`check_integrity.py`](../skills/specforge/scripts/check_integrity.py) | Verifies template sync, Python script compilation, `board.json` schema/BOM hygiene, all 13 role contracts, and `node --check` on dashboard JS. |

### Full CLI Reference

```bash
# 1. Check prerequisites, bootstrap, or score Agent Readiness (--doctor)
python3 skills/specforge/scripts/init_factory.py --target . --prereqs
python3 skills/specforge/scripts/init_factory.py --target . [--check-only] [--doctor] [--init-constitution] [--force]

# 2. Sole-writer board.json state machine, backlog, PR, cancel, changelog & recovery
python3 skills/specforge/scripts/board.py allocate-id      --target . --title "<title>" [--slug "<slug>"]
python3 skills/specforge/scripts/board.py create-job       --target . --id "<job-id>" --title "<title>" [--type feature|bugfix|refactor|quick] [--issue "<ref>"] [--delivery-mode local|pr] [--backlog-item "<item>"] [--worktree-path "<path>"] [--pause-after refine|plan|tasks|merge] [--skip-refine]
python3 skills/specforge/scripts/board.py transition       --target . --job "<job-id>" --stage "<stage>" [--sdd-phase "<phase>"] [--decision "<APPROVE|ESCALATE>"] [--escalation-reason "<reason>"] [--override]
python3 skills/specforge/scripts/board.py start-round      --target . --job "<job-id>" [--round <N>]
python3 skills/specforge/scripts/board.py record-round     --target . --job "<job-id>" --round <N> [--check-freshness]
python3 skills/specforge/scripts/board.py update-metrics   --target . --job "<job-id>" [--base-branch "<branch>"]
python3 skills/specforge/scripts/board.py record-pr        --target . --job "<job-id>" --url "<pr-url>" [--status open|ci-running|ci-passed|ci-failed|merged]
python3 skills/specforge/scripts/board.py generate-pr-body --target . --job "<job-id>" [--base-branch "<branch>"] [--output "<path>"]
python3 skills/specforge/scripts/board.py approve-gate     --target . --job "<job-id>" --gate refine|plan|tasks|merge [--note "<note>"]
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

# 4. Standalone prompt-refiner, review barrier & decision validator (exit 0 = valid, 2 = incomplete/invalid)
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --validate-refined-request [--worktree-path "<path>"]
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --round <N> [--check-freshness] [--worktree-path "<path>"] [--branch "<branch>"] [--roles "security,code"]
python3 skills/specforge/scripts/validate_round.py --target . --job "<job-id>" --validate-decision [--check-freshness]

# 5. Live visual dashboard server (auto-launched by /specforge; or run manually)
python3 skills/specforge/scripts/serve_dashboard.py --target . --ensure --json
python3 skills/specforge/scripts/serve_dashboard.py --target . [--port 8000] [--no-open] [--status | --stop]

# 6. Repository integrity verifier
python3 skills/specforge/scripts/check_integrity.py --root .
```

*(On Windows, substitute `python` for `python3`.)*

---

## Job State Machine & Worktree Isolation

```mermaid
stateDiagram-v2
    [*] --> refining: create-job (feature)
    [*] --> specifying: create-job (bugfix / refactor / quick / --skip-refine)

    refining --> specifying: refined-request READY + refine gate
    refining --> needs_human: user pause / escalation
    refining --> cancelled: /specforge cancel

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

    needs_human --> refining: resume refine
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
        WJOBS["factory/jobs/job-id/* (request, refined-request, build, checks, reviews, decision)"]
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

See [`skills/specforge/references/board-schema.md`](../skills/specforge/references/board-schema.md) for the complete schema, transition guards, and recovery rules.

---

## Development & Verification

SpecForge ships with a zero-dependency `unittest` suite and automated integrity checks verified on **Ubuntu and Windows** via [GitHub Actions CI](../.github/workflows/ci.yml):

```bash
# Run all unit & integration tests
python -m unittest discover -s tests -v

# Verify template sync, script syntax, board JSON hygiene, 13 role contracts & dashboard JS
python skills/specforge/scripts/check_integrity.py --root .

# Check prerequisites & Agent Readiness doctor
python skills/specforge/scripts/init_factory.py --target . --prereqs
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```

> **Template Sync Rule**: Keep these four pairs byte-identical (enforced by `check_integrity.py` in CI):
> - `skills/specforge/assets/dashboard.html` == `factory/dashboard.html`
> - `skills/specforge/assets/README.md` == `factory/README.md`
> - `skills/specforge/assets/lessons.md` == `factory/lessons.md`
> - `skills/specforge/assets/constitution.md` == `.specify/memory/constitution.md`
