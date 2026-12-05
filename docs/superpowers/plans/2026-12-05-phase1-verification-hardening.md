# Phase 1: Anti-Reward-Hacking Verification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add three zero-dependency verification hardening capabilities to SpecForge — external Holdout Scenarios, diff-scoped Mutation Testing, and an Acceptance-Criteria (AC) Satisfaction Rubric — so AI-written code and tests cannot pass by circular self-agreement.

**Architecture:** Extend `init_factory.py` config loading with optional `holdouts` and `mutation` blocks (100% backward-compatible defaults), introduce a standalone zero-dependency `mutate.py` diff-scoped mutation engine plus holdout execution in `verify_rules.py`, wire both into `run_checks.py` (`checks.json` / `checks.md`), and enforce AC Satisfaction validation in `validate_round.py --validate-decision` and `approver.md` / `builder.md`.

**Tech Stack:** Python 3.9+ standard library (`ast`, `subprocess`, `json`, `re`, `pathlib`, `tempfile`, `unittest`), Git CLI.

**Spec:** `factory_improvement_plan.md` (Phase 1: Anti-Reward-Hacking Verification)

## Global Constraints

- Zero external runtime dependencies: Python 3.9+ standard library + Git only.
- Cross-OS compatible: Linux, macOS, and Windows (use `Path`, UTF-8 without BOM, `os.replace`, forward-slash normalization for git paths).
- 100% backward compatible: every new `factory/config.json` block (`holdouts`, `mutation`, `verification.requireAcSatisfaction`) is optional and disabled by default when unconfigured.
- Keep `check_integrity.py --root .` and `python -m unittest discover -s tests -v` green after every task.
- Never leak raw holdout scenario file contents in failure output returned to the Builder; emit only sanitized pass/fail summaries and exit codes.

## Review Focus

- **Holdout path traversal or missing holdout path:** If `holdouts.path` points to a non-existent directory/file, `failOnMissing: false` must report `skipped` without crashing, while `failOnMissing: true` must fail cleanly with a clear error message.
- **Dirty working tree safety during mutation testing:** `mutate.py` must NEVER leave a mutated file on disk if a test command times out, raises an exception, or receives an error — original file bytes must always be restored in a `finally` block (or run in a temporary copy).
- **Syntax-invalid or non-Python diffs in `mutate.py`:** If a changed file is non-Python, binary, deleted, or contains a syntax error, `mutate.py` must skip it gracefully without crashing `run_checks.py`.
- **Zero-mutant diffs (docs-only or test-only PRs):** When a diff touches only tests, Markdown, or non-mutable lines, `mutate.py` must report `totalMutants: 0`, `score: null`, `passed: true` instead of dividing by zero or failing `minDiffMutationScore`.
- **AC Satisfaction backward compatibility:** Existing `decision.md` files without `## Acceptance Criteria Satisfaction` must still pass `validate_round.py --validate-decision` unless `verification.requireAcSatisfaction` is explicitly `true` (or `--require-ac-satisfaction` is passed); when enabled, any `UNMET` row or missing table must fail `APPROVE` (while still permitting `ESCALATE`).

---

### Task 1: Add `holdouts`, `mutation`, and `requireAcSatisfaction` Config Schema to `init_factory.py`

**Files:**
- Modify: `skills/specforge/scripts/init_factory.py`
- Test: `tests/test_config_phase1.py`

**Interfaces:**
- Consumes: existing `load_factory_config(target: Path) -> dict` in `skills/specforge/scripts/init_factory.py`.
- Produces:
  - `DEFAULT_HOLDOUTS: dict` (`{"enabled": False, "path": "factory/holdouts", "command": None, "failOnMissing": False, "timeout": 120}`)
  - `DEFAULT_MUTATION: dict` (`{"enabled": False, "command": None, "minDiffMutationScore": None, "maxMutants": 20, "timeoutPerMutant": 30}`)
  - `DEFAULT_VERIFICATION["requireAcSatisfaction"] = False`
  - `load_factory_config(target: Path) -> dict` returning `"holdouts"` and `"mutation"` keys alongside `"verification"`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_config_phase1.py` with `unittest.TestCase` methods:
- `test_defaults_when_config_missing`: asserts `cfg["holdouts"]["enabled"] is False`, `cfg["holdouts"]["path"] == "factory/holdouts"`, `cfg["mutation"]["enabled"] is False`, `cfg["mutation"]["maxMutants"] == 20`, and `cfg["verification"]["requireAcSatisfaction"] is False`.
- `test_parses_valid_holdouts_mutation_and_ac_config`: writes `factory/config.json` with `holdouts`, `mutation`, and `verification.requireAcSatisfaction: true` and asserts parsed values match exactly.
- `test_ignores_invalid_types_safely`: writes invalid types (e.g. `maxMutants: -5`, `minDiffMutationScore: 150`, `enabled: "yes"`) and asserts defaults are preserved without raising.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests/test_config_phase1.py -v`
Expected: FAIL (`KeyError: 'holdouts'`).

- [ ] **Step 3: Implement `DEFAULT_HOLDOUTS`, `DEFAULT_MUTATION`, and parsing in `skills/specforge/scripts/init_factory.py`**

Add `DEFAULT_HOLDOUTS` and `DEFAULT_MUTATION` constants near `DEFAULT_VERIFICATION`, add `"requireAcSatisfaction": False` to `DEFAULT_VERIFICATION`, validate and merge `raw.get("holdouts")`, `raw.get("mutation")`, and `raw_ver.get("requireAcSatisfaction")` inside `load_factory_config`, and include `"holdouts"` and `"mutation"` in the returned dict.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests/test_config_phase1.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add skills/specforge/scripts/init_factory.py tests/test_config_phase1.py
git commit -m "feat(config): add optional holdouts, mutation, and AC satisfaction schema"
```

---

### Task 2: Build Zero-Dependency Diff-Scoped Mutation Engine (`mutate.py`)

**Files:**
- Create: `skills/specforge/scripts/mutate.py`
- Modify: `skills/specforge/scripts/check_integrity.py` (add `"mutate.py"` to `REQUIRED_SCRIPTS`)
- Test: `tests/test_mutate.py`

**Interfaces:**
- Consumes:
  - `_extract_added_line_numbers(repo_dir: Path, base_branch: str, branch_ref: str) -> dict[str, set[int]]` from `verify_rules.py`
  - `_is_ignored_path`, `_is_test_path` from `blast_radius.py`
- Produces:
  - `generate_python_mutants(source: str, target_lines: set[int], max_mutants: int = 20) -> list[dict]` returning items with `{"id", "line", "operator", "original", "mutated", "source"}`
  - `run_diff_mutation(repo_dir: Path, base_branch: str, branch_ref: str, test_cmd: str | None, mutation_cfg: dict | None = None) -> dict` returning `{"enabled", "checked", "passed", "command", "totalMutants", "killed", "survived", "timedOut", "score", "minScore", "survivors": list[dict], "reason"}`
  - `render_mutation_markdown(report: dict) -> list[str]`
  - CLI entrypoint `python skills/specforge/scripts/mutate.py --target . --base-branch main --branch HEAD --cmd "<test-cmd>" [--max-mutants 20]`

- [ ] **Step 1: Write the failing test**

Create `tests/test_mutate.py` testing:
- `test_generate_python_mutants_targets_only_changed_lines`: given a 2-function Python source where only line 3 (`if x > 0:`) is in `target_lines`, generates comparison/boolean mutants only on line 3 (not untouched lines) and respects `max_mutants`.
- `test_generate_python_mutants_handles_syntax_error_gracefully`: returns `[]` without raising on broken Python syntax.
- `test_run_diff_mutation_kills_and_reports_survivors`: in a temporary git repo with a changed Python module + unit test file, verifies a tested branch mutant is `killed` and an untested branch mutant is `survived`, computing `score = round(100.0 * killed / total, 1)` and restoring original file bytes after completion.
- `test_run_diff_mutation_restores_file_on_timeout`: uses a sleeping test command with `timeoutPerMutant: 1`, verifies mutant is counted as `timedOut` (treated as killed/non-surviving or explicitly tracked) and original file content on disk is byte-identical afterward.
- `test_run_diff_mutation_zero_mutants_on_docs_only_diff`: docs-only commit yields `totalMutants: 0`, `score: None`, `passed: True` even when `minDiffMutationScore: 80`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests/test_mutate.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'mutate'`).

- [ ] **Step 3: Implement `skills/specforge/scripts/mutate.py` and register in `check_integrity.py`**

Implement AST-based single-line Python mutators (`ast.Compare` operator swaps `<`/`<=`/`>`/`>=`/`==`/`!=`, `ast.BoolOp` `And`/`Or` swap, `ast.Constant` `True`/`False` flip, `ast.BinOp` `Add`/`Sub` swap) using exact line/col spans (`lineno`, `col_offset`, `end_lineno`, `end_col_offset`) so each mutant modifies only the target expression cleanly. Always wrap file write + `subprocess.run` in `try ... finally` restoring the exact original raw bytes. Add `"mutate.py"` to `REQUIRED_SCRIPTS` in `skills/specforge/scripts/check_integrity.py`.

- [ ] **Step 4: Run tests and integrity check**

Run: `python -m unittest tests/test_mutate.py -v && python skills/specforge/scripts/check_integrity.py --root .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/specforge/scripts/mutate.py skills/specforge/scripts/check_integrity.py tests/test_mutate.py
git commit -m "feat(verify): add zero-dependency diff-scoped mutation engine (mutate.py)"
```

---

### Task 3: Add Holdout Scenario Runner to `verify_rules.py` and Wire Holdouts + Mutation into `run_checks.py`

**Files:**
- Modify: `skills/specforge/scripts/verify_rules.py`
- Modify: `skills/specforge/scripts/run_checks.py`
- Test: `tests/test_holdouts.py`

**Interfaces:**
- Consumes:
  - `run_diff_mutation`, `render_mutation_markdown` from `mutate.py`
  - `config["holdouts"]`, `config["mutation"]` from `init_factory.py`
- Produces:
  - `run_holdout_scenarios(job_root: Path, primary_root: Path, holdouts_cfg: dict | None, timeout: int = 120) -> dict` in `verify_rules.py` returning `{"enabled", "checked", "passed", "path", "command", "exitCode", "durationMs", "summary", "reason"}`
  - Updated `run_checks.py` report keys: `"holdouts"` and `"mutation"`, both contributing to top-level `ok` when enabled, rendered in `checks.md`, and controllable via CLI flags `--skip-holdouts` and `--skip-mutation`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_holdouts.py` testing:
- `test_holdouts_disabled_by_default`: returns `enabled: False, checked: False, passed: True`.
- `test_holdouts_missing_path_respects_fail_on_missing`: verifies `failOnMissing: False` returns `passed: True` (`skipped`), while `failOnMissing: True` returns `passed: False`.
- `test_holdouts_runs_external_directory_and_sanitizes_output`: creates a holdout test directory *outside* the repo root, configures `holdouts.path` to that external path and `holdouts.command` to run it; verifies passing run returns `passed: True, exitCode: 0`, and failing run returns `passed: False` with summarized output (no raw holdout source code echoed).
- `test_run_checks_cli_includes_holdouts_and_mutation_in_checks_json`: runs `run_checks.py` against a temp git repo with both `holdouts` and `mutation` enabled, verifying `checks.json` contains `"holdouts"` and `"mutation"` and exits `0` on pass / `2` on holdout failure or mutation score below threshold.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests/test_holdouts.py -v`
Expected: FAIL (`ImportError: cannot import name 'run_holdout_scenarios'`).

- [ ] **Step 3: Implement `run_holdout_scenarios` in `verify_rules.py` and wire both into `run_checks.py`**

In `verify_rules.py`: implement `run_holdout_scenarios`, resolving relative `holdouts.path` against `primary_root` (so holdouts can live outside worktrees or outside the repo altogether), setting `SPECFORGE_HOLDOUT_DIR` and `SPECFORGE_JOB_ROOT` env vars when invoking `holdouts.command`, and truncating/sanitizing stdout/stderr into `summary` (keeping only test summary lines / exit code). Update `render_verification_extensions_markdown` to render Holdout Scenarios and Mutation Testing sections.
In `run_checks.py`: invoke `run_holdout_scenarios` and `run_diff_mutation` (picking `mutation.command` or falling back to `commands.get("test")`), include both in `ok` and `report`, and add `--skip-holdouts` / `--skip-mutation` flags.

- [ ] **Step 4: Run full test suite**

Run: `python -m unittest discover -s tests -v`
Expected: All existing + new tests PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/specforge/scripts/verify_rules.py skills/specforge/scripts/run_checks.py tests/test_holdouts.py
git commit -m "feat(verify): wire holdout scenario runner and diff mutation gate into run_checks"
```

---

### Task 4: Enforce AC Satisfaction Rubric in `validate_round.py`, Role Playbooks, and Docs

**Files:**
- Modify: `skills/specforge/scripts/validate_round.py`
- Modify: `skills/specforge/references/roles/approver.md`
- Modify: `skills/specforge/references/roles/builder.md`
- Modify: `docs/configuration.md`
- Modify: `docs/architecture.md`
- Test: `tests/test_ac_satisfaction.py`

**Interfaces:**
- Consumes: `config["verification"]["requireAcSatisfaction"]` from `init_factory.py`.
- Produces:
  - `parse_ac_satisfaction_table(section_body: str) -> dict` in `validate_round.py` returning `{"rows": list[dict], "satisfied": int, "partial": int, "unmet": int, "scorePct": float | None}`
  - Updated `inspect_decision(..., require_ac_satisfaction: bool | None = None) -> dict` returning `"acSatisfaction"` summary and rejecting `APPROVE` if `require_ac_satisfaction` is true and either the table is missing/empty or `unmet > 0`.
  - CLI flag `--require-ac-satisfaction` on `validate_round.py --validate-decision`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_ac_satisfaction.py` testing:
- `test_decision_without_ac_table_passes_when_not_required`: backward compatibility check.
- `test_decision_approve_fails_when_ac_required_and_table_missing`: returns `valid: False` with reason mentioning `acceptance criteria satisfaction`.
- `test_decision_approve_fails_when_any_ac_unmet`: `decision.md` with `| AC-1 | ... | SATISFIED |` and `| AC-2 | ... | UNMET |` fails `APPROVE` with `valid: False`.
- `test_decision_approve_passes_when_all_ac_satisfied`: returns `valid: True`, `acSatisfaction.scorePct == 100.0`.
- `test_decision_escalate_allowed_even_with_unmet_ac`: `ESCALATE` with `UNMET` rows still returns `valid: True` so the Approver can escalate cleanly.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests/test_ac_satisfaction.py -v`
Expected: FAIL (`ImportError` or `AssertionError`).

- [ ] **Step 3: Implement AC Satisfaction validation in `validate_round.py` and update playbooks & docs**

In `validate_round.py`: add `parse_ac_satisfaction_table`, call it in `inspect_decision` whenever `## Acceptance Criteria Satisfaction` is present or required by config/CLI flag, block `APPROVE` if required and missing/empty or if `unmet > 0`, and expose `acSatisfaction` in the JSON output.
In `skills/specforge/references/roles/builder.md`: add an explicit rule under Write Boundaries forbidding reading or modifying configured `holdouts.path`.
In `skills/specforge/references/roles/approver.md`: document the `## Acceptance Criteria Satisfaction` markdown table (`| AC | Requirement | Evidence | Status |` with `SATISFIED` / `PARTIAL` / `UNMET`) and holdout/mutation verification checks.
In `docs/configuration.md` and `docs/architecture.md`: document `holdouts`, `mutation`, `verification.requireAcSatisfaction`, and `mutate.py`.

- [ ] **Step 4: Run complete verification suite**

Run:
```bash
python -m unittest discover -s tests -v
python skills/specforge/scripts/check_integrity.py --root .
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```
Expected: All tests pass, integrity check exits 0, doctor passes cleanly.

- [ ] **Step 5: Commit**

```bash
git add skills/specforge/scripts/validate_round.py skills/specforge/references/roles/approver.md skills/specforge/references/roles/builder.md docs/configuration.md docs/architecture.md tests/test_ac_satisfaction.py
git commit -m "feat(approver): add AC satisfaction rubric validation and Phase 1 docs"
```
