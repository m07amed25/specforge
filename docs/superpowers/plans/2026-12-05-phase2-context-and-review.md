# Phase 2: Context Engineering & Anti-Sycophancy Reviews Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a zero-dependency role-scoped Context Packer (`context_pack.py`), blind & falsification-first review enforcement (`validate_round.py`), and per-role cross-model routing (`modelPolicy` + `councilOnCritical`) so agents get high-signal scoped context and independent, non-sycophantic reviews.

**Architecture:** Extend `init_factory.py` with optional `context`, `reviewPolicy`, and `modelPolicy` config blocks (100% backward-compatible defaults), build `skills/specforge/scripts/context_pack.py` reusing `blast_radius.py`'s diff and reverse-import graph to generate budget-capped AST/symbol repo-maps and per-role Markdown slices, enforce `## Falsification Checks` in `validate_round.py` for high-risk or configured jobs, and expose `modelPolicy` / `reviewPolicy` guidance in `board.py start-round`, role playbooks, and docs.

**Tech Stack:** Python 3.9+ standard library (`ast`, `json`, `re`, `subprocess`, `pathlib`, `unittest`), Git CLI.

**Spec:** `factory_improvement_plan.md` (Phase 2: Context Engineering & Anti-Sycophancy Reviews)

## Global Constraints

- Zero external runtime dependencies: Python 3.9+ standard library + Git only.
- Cross-OS compatible: Linux, macOS, and Windows (UTF-8 without BOM, `os.replace`, forward-slash normalization).
- 100% backward compatible: every new `factory/config.json` block (`context`, `reviewPolicy`, `modelPolicy`) is optional with safe defaults; existing review files without `## Falsification Checks` continue to pass unless enabled or triggered by `HIGH`/`CRITICAL` blast radius.
- Holdout isolation: `context_pack.py` must NEVER include files under `holdouts.path` in any `builder` context pack.
- Keep `check_integrity.py --root .` and `python -m unittest discover -s tests -v` green after every task.

## Review Focus

- **Holdout leak prevention in `context_pack.py`:** Even if `holdouts.path` sits inside the repo (e.g., `factory/holdouts`), `context_pack.py` must exclude any file under `holdouts.path` from the symbol repo-map and `builder` context slice.
- **Blind review enforcement:** When `reviewPolicy.blindToBuildNarrative` is `true`, reviewer context slices (`context/<role>.md`) must omit `build.md` content completely and clearly label the slice as blind-review mode.
- **Falsification check anti-gaming:** `validate_round.py` must count only non-empty bullet/numbered lines with meaningful text (not blank bullets `- ` or `TBD`/`N/A`) under `## Falsification Checks`, while still exempting `VERDICT: PASS (N/A)` reviews (e.g., UI reviewer on backend-only jobs).
- **Budget cap & non-ASCII/binary safety in `context_pack.py`:** Symbol extraction must handle syntax-invalid Python, non-UTF-8/binary files, and deleted files gracefully, and strictly cap each role's rendered Markdown slice to `context.budgetChars`.
- **Cross-model `modelPolicy` validation:** Invalid types or empty strings in `modelPolicy` must be ignored safely without breaking `load_factory_config`, and `board.py start-round` must remain backward-compatible when `modelPolicy` is empty.

---

### Task 1: Add `context`, `reviewPolicy`, and `modelPolicy` Config Schema to `init_factory.py`

**Files:**
- Modify: `skills/specforge/scripts/init_factory.py`
- Test: `tests/test_config_phase2.py`

**Interfaces:**
- Consumes: existing `load_factory_config(target: Path) -> dict` in `skills/specforge/scripts/init_factory.py`.
- Produces:
  - `DEFAULT_CONTEXT: dict` (`{"enabled": True, "budgetChars": 24000, "maxCallersPerFile": 5, "includeLessons": True}`)
  - `DEFAULT_REVIEW_POLICY: dict` (`{"blindToBuildNarrative": False, "requireFalsificationHypotheses": False, "requireFalsificationOnHighRisk": True, "minFalsificationHypotheses": 2, "councilOnCritical": False}`)
  - `DEFAULT_MODEL_POLICY: dict` (`{}`)
  - `resolve_model_for_role(config: dict, role: str) -> str | None`
  - `load_factory_config(target: Path) -> dict` returning `"context"`, `"reviewPolicy"`, and `"modelPolicy"`.

- [ ] **Step 1: Write the failing test** (`tests/test_config_phase2.py`: defaults, valid parsing, invalid-type resilience, `resolve_model_for_role` lookup with role normalization like `"security"` / `"reviewer-security"`).
- [ ] **Step 2: Run test to verify it fails** (`python -m unittest tests/test_config_phase2.py -v`).
- [ ] **Step 3: Implement `DEFAULT_CONTEXT`, `DEFAULT_REVIEW_POLICY`, `DEFAULT_MODEL_POLICY`, `resolve_model_for_role`, and config parsing in `skills/specforge/scripts/init_factory.py`**.
- [ ] **Step 4: Run test to verify it passes** (`python -m unittest tests/test_config_phase2.py -v`).
- [ ] **Step 5: Commit** (`feat(config): add context, reviewPolicy, and modelPolicy schema`).

---

### Task 2: Build Zero-Dependency Role-Scoped Context Packer (`context_pack.py`)

**Files:**
- Create: `skills/specforge/scripts/context_pack.py`
- Modify: `skills/specforge/scripts/check_integrity.py` (add `"context_pack.py"` to `REQUIRED_SCRIPTS`)
- Test: `tests/test_context_pack.py`

**Interfaces:**
- Consumes:
  - `load_factory_config`, `detect_git_info`, `run_git` from `init_factory.py`
  - `_collect_diff_files`, `_compute_fan_in`, `_is_ignored_path` from `blast_radius.py`
- Produces:
  - `extract_file_symbols(file_path: Path) -> list[str]` (Python `ast` class/function signatures; regex extractors for JS/TS/Go/Rust; returns `[]` on binary/syntax error)
  - `match_lessons(lessons_md: str, changed_files: list[str], role: str) -> list[str]`
  - `build_context_pack(target: Path, job_id: str, base_branch: str, branch_ref: str, roles: list[str] | None = None, worktree_path: str | None = None) -> dict` writing `factory/jobs/<job-id>/context/context-pack.json` and `factory/jobs/<job-id>/context/<role>.md` for `builder` and each reviewer role.
  - CLI entrypoint: `python skills/specforge/scripts/context_pack.py --target . --job <job-id> [--roles security,code] [--base-branch main] [--branch HEAD]`

- [ ] **Step 1: Write the failing test** (`tests/test_context_pack.py`: Python + JS/TS symbol extraction & syntax/binary resilience; holdout exclusion for `builder`; blind review omitting `build.md` when `blindToBuildNarrative=true`; budget truncation honoring `budgetChars`; CLI writing `context-pack.json` and `<role>.md`).
- [ ] **Step 2: Run test to verify it fails** (`python -m unittest tests/test_context_pack.py -v`).
- [ ] **Step 3: Implement `skills/specforge/scripts/context_pack.py` and register in `check_integrity.py`**.
- [ ] **Step 4: Run tests and integrity check** (`python -m unittest tests/test_context_pack.py -v` + `check_integrity.py --root .`).
- [ ] **Step 5: Commit** (`feat(context): add zero-dependency role-scoped context packer (context_pack.py)`).

---

### Task 3: Enforce Falsification-First Review Barrier (`validate_round.py`) & `modelPolicy` in `board.py`

**Files:**
- Modify: `skills/specforge/scripts/validate_round.py`
- Modify: `skills/specforge/scripts/board.py`
- Test: `tests/test_falsification_review.py`

**Interfaces:**
- Consumes: `config["reviewPolicy"]`, `config["modelPolicy"]`, `resolve_model_for_role` from `init_factory.py`, and optional `factory/jobs/<job-id>/checks.json` (`blastRadius.riskTier`).
- Produces:
  - `count_falsification_hypotheses(section_body: str) -> int` in `validate_round.py`
  - Updated `inspect_round(..., require_falsification: bool | None = None)` enforcing `## Falsification Checks` with `>= minFalsificationHypotheses` non-placeholder bullets on `PASS` reviews (exempting `PASS (N/A)` and `CHANGES`) when `require_falsification` is true or auto-triggered on `HIGH`/`CRITICAL` risk tier.
  - CLI flag `--require-falsification` on `validate_round.py`.
  - Updated `board.py start-round` JSON output including `"reviewPolicy"` and `"roleModels"` (`{role: model_hint}`) + `"councilRoles"` when `councilOnCritical` is true on `CRITICAL` blast radius.

- [ ] **Step 1: Write the failing test** (`tests/test_falsification_review.py`: counts real bullets & ignores empty/TBD placeholders; `PASS` fails when `requireFalsificationHypotheses=true` and missing/too few hypotheses; `PASS (N/A)` is exempt; auto-triggers on `HIGH`/`CRITICAL` `checks.json` when `requireFalsificationOnHighRisk=true`; `board.py start-round` emits `roleModels` and `reviewPolicy`).
- [ ] **Step 2: Run test to verify it fails** (`python -m unittest tests/test_falsification_review.py -v`).
- [ ] **Step 3: Implement falsification enforcement in `validate_round.py` and `roleModels` / `reviewPolicy` in `board.py`**.
- [ ] **Step 4: Run tests** (`python -m unittest tests/test_falsification_review.py tests/test_validate_round.py tests/test_board.py -v`).
- [ ] **Step 5: Commit** (`feat(review): enforce falsification-first barrier and expose modelPolicy in start-round`).

---

### Task 4: Update Role Playbooks, `SKILL.md`, and Documentation

**Files:**
- Modify: `skills/specforge/SKILL.md`
- Modify: `skills/specforge/references/roles/reviewer-security.md`
- Modify: `skills/specforge/references/roles/reviewer-code.md`
- Modify: `docs/configuration.md`
- Modify: `docs/architecture.md`

**Interfaces:**
- Consumes: `context_pack.py`, `reviewPolicy`, `modelPolicy`, `--require-falsification`.
- Produces: Up-to-date orchestrator instructions, reviewer falsification section template, and configuration/architecture reference docs.

- [ ] **Step 1: Update `skills/specforge/SKILL.md`, `reviewer-security.md`, `reviewer-code.md`, `docs/configuration.md`, and `docs/architecture.md`**.
- [ ] **Step 2: Run full verification suite** (`python -m unittest discover -s tests -v`, `check_integrity.py --root .`, `init_factory.py --target . --check-only --doctor`).
- [ ] **Step 3: Commit** (`docs(phase2): document context_pack, blind/falsification reviews, and modelPolicy`).
