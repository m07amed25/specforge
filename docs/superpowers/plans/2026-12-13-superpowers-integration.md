# Superpowers Full-Stack Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `obra/superpowers` universally detectable, installable, configurable, and injectable across every SpecForge planning stage, role playbook, runtime context pack, board command, and agent harness while preserving SpecForge's non-negotiable pipeline invariants.

**Architecture:** Extend `init_factory.py` with `DEFAULT_SUPERPOWERS`, canonical `DEFAULT_SUPERPOWERS_ROLE_SKILLS`, multi-harness detection, `--install-superpowers`, `--prereqs`, and `--doctor` integration. Extend `context_pack.py` to support all 13 roles plus `orchestrator` and inject a budget-capped `## Superpowers Thinking Protocol` section (SpecForge Boundary Adapter + live `SKILL.md` excerpts or built-in fallback directives). Surface resolved `roleSkills` in `board.py`, wire Superpowers across `SKILL.md`, all 13 portable role playbooks, `.claude/agents/`, `commands/`, `check_integrity.py`, and docs, and install `obra/superpowers` locally in this repository.

**Tech Stack:** Python 3.9+ (standard library only), Git, `unittest`, Node.js (`npx skills add obra/superpowers`, `node --check`), Markdown role playbooks.

**Spec:** `docs/superpowers/specs/2026-12-13-superpowers-integration-design.md`

## Global Constraints

- Zero external Python dependencies (Python 3.9+ stdlib only; Windows/macOS/Linux).
- Keep the existing 12 scripts under `skills/specforge/scripts/` (do not add a 13th script; `tests/test_integrity.py` pins `len(scripts) == 12`).
- Keep the four sync pairs byte-identical (`factory/dashboard.html`, `factory/README.md`, `factory/lessons.md`, `.specify/memory/constitution.md` vs `skills/specforge/assets/*`).
- Never perform network calls in `init_factory.py` unless `--install-superpowers` or `--install-impeccable` is explicitly passed.
- Do not change existing 100-point `--doctor` score weights or break existing `factory/config.json` / `factory/board.json` schemas.
- Never vendor full upstream `obra/superpowers` `SKILL.md` files into `skills/specforge/`.

## Review Focus

- **Tight `context.budgetChars` with large `SKILL.md` files**: Must cap `## Superpowers Thinking Protocol` at `min(maxSkillChars, budgetChars // 2)` and place it after `## Symbol Repo-Map` / `## Relevant Institutional Lessons` so changed files and symbol signatures are never crowded out (tested in Task 2).
- **Unsafe or malformed `superpowers` config values**: Path-traversal slugs like `../../etc/passwd`, invalid `injectMode`, out-of-range `maxSkillChars`, or non-list `roleSkills` entries must be safely ignored/sanitized without crashing or reading outside candidate roots (tested in Task 1).
- **Pre-diff roles on fresh branches**: Running `context_pack.py --roles prompt-refiner` or `--all-roles` before any product files change must still generate packs containing `request.md`/`refined-request.md` and `## Superpowers Thinking Protocol` (tested in Task 2).
- **Offline / uninstalled environments**: With zero Superpowers skills on disk, `auto`/`inline` mode must fall back cleanly to built-in compact directives and `init_factory.py` must make zero network calls unless `--install-superpowers` is passed (tested in Tasks 1 & 2).
- **Explicit disable / per-role opt-out**: `superpowers.enabled: false`, `injectMode: "off"`, and `roleSkills: {"builder": []}` must suppress injection cleanly across `init_factory.py`, `context_pack.py`, and `board.py` (tested in Tasks 1, 2, & 3).

---

## File Structure

- Modify: `skills/specforge/scripts/init_factory.py` — `DEFAULT_SUPERPOWERS`, `DEFAULT_SUPERPOWERS_ROLE_SKILLS`, `SUPERPOWERS_CORE_SKILLS`, `SUPERPOWERS_INSTALL_CMD`, `resolve_superpowers_for_role()`, `resolve_superpowers_skill_files()`, `detect_superpowers_info()`, `install_superpowers()`, config parsing, `--install-superpowers`, `--prereqs`, `--doctor`.
- Modify: `skills/specforge/scripts/context_pack.py` — `SUPERPOWERS_FALLBACK_DIRECTIVES`, `_render_superpowers_section()`, `--all-roles` and non-reviewer role support, `request.md`/`refined-request.md` excerpts for pre-diff roles, `superpowers` manifest metadata.
- Modify: `skills/specforge/scripts/board.py` — include `roleSkills` in `cmd_create_job` and `cmd_start_round` JSON output.
- Modify: `skills/specforge/scripts/check_integrity.py` — verify `## Superpowers Thinking Skills` in all 13 `REQUIRED_ROLES`.
- Modify: `skills/specforge/SKILL.md` — add `## Superpowers Thinking Discipline & Boundary Adapter`, wire Superpowers & `context_pack.py` into all tracks (`A`, `C`, `E`, `F`, `G`, `K`).
- Modify: All 13 playbooks in `skills/specforge/references/roles/*.md` — add standardized `## Superpowers Thinking Skills` section.
- Modify: All 8 Claude Code agent files in `.claude/agents/*.md` — add Superpowers skill pointers (and `Skill` tool where appropriate while keeping read-only boundaries).
- Modify: `commands/speckit.specforge.init.md`, `commands/speckit.specforge.run.md` — wire Superpowers detection/install into `/specforge init` and summary into `/specforge run`.
- Modify: `skills/specforge/references/board-schema.md`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `skills/specforge/assets/README.md`, `factory/README.md` — document `superpowers` config, injection modes, `roleSkills`, and `--install-superpowers`.
- Modify: `tests/test_init_factory.py`, `tests/test_context_pack.py`, `tests/test_board.py`, `tests/test_integrity.py` — unit & integration coverage.

---

### Task 1: Superpowers Config, Role Resolver, Multi-Harness Detection, Install, Prereqs & Doctor in `init_factory.py`

**Files:**
- Modify: `skills/specforge/scripts/init_factory.py`
- Test: `tests/test_init_factory.py`

**Interfaces:**
- Consumes: Existing `load_factory_config`, `detect_prerequisites`, `run_doctor`, `install_impeccable` pattern in `init_factory.py`.
- Produces (imported by Tasks 2 & 3):
  - `DEFAULT_SUPERPOWERS: dict`
  - `DEFAULT_SUPERPOWERS_ROLE_SKILLS: dict[str, list[str]]`
  - `SUPERPOWERS_CORE_SKILLS: tuple[str, ...]`
  - `SUPERPOWERS_INSTALL_CMD: str` (`"npx skills add obra/superpowers"`)
  - `resolve_superpowers_for_role(config: dict, role: str) -> list[str]`
  - `resolve_superpowers_skill_files(target: Path, config_info: dict, home_dir: Path | None = None) -> dict[str, Path]`
  - `detect_superpowers_info(target: Path, config_info: dict, home_dir: Path | None = None) -> dict`
  - `install_superpowers(target: Path) -> dict`

- [ ] **Step 1: Write failing unit tests in `tests/test_init_factory.py`**

Add tests covering:
- `test_superpowers_config_parsing_sanitization_and_role_resolution`: verifies default `superpowers` config, custom `roleSkills` overrides (including `"builder": []` opt-out, short reviewer `"security"` vs `"reviewer-security"`, `"reviewer"` fallback), invalid `injectMode` fallback to `"auto"`, out-of-range `maxSkillChars`, and rejection of path-traversal slugs like `"../../etc/passwd"`.
- `test_detect_superpowers_across_repo_and_global_plugin_paths`: verifies repo-local `.agents/skills/brainstorming/SKILL.md` overrides global `~/.gemini/config/plugins/superpowers/skills/brainstorming/SKILL.md`, detects `.claude/plugins/cache/org/superpowers/1.0/skills/writing-plans/SKILL.md`, and reports `installed`, `installedCount`, `installedSkills`, `missingCoreSkills`, `skillPaths`, `skillLocations`, and `resolve_superpowers_skill_files()`.
- `test_superpowers_prereqs_doctor_and_disabled_mode`: verifies `--prereqs` emits `[WARN]` when uninstalled with `requireInstalled: false`, `[FAIL]` (exit 1) when `requireInstalled: true`, `[INFO]` when `enabled: false`, `[PASS]` when installed; verifies `--doctor` includes `readiness["superpowersConfigured"]` and `doctor["superpowers"]` without changing existing 100-point max score.
- `test_install_superpowers_flag_mocked_and_disabled_skip`: verifies `install_superpowers()` skips when `enabled: false`, reports actionable error when `npx` is missing, and runs `["npx", "--yes", "skills", "add", "obra/superpowers", "-y"]` when invoked.

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `python -m unittest tests.test_init_factory -v`
Expected: FAIL (`ImportError` / missing `superpowers` key in JSON output).

- [ ] **Step 3: Implement Superpowers config, resolver, detection, install, prereqs, and doctor in `skills/specforge/scripts/init_factory.py`**

- Add constants `DEFAULT_SUPERPOWERS`, `DEFAULT_SUPERPOWERS_ROLE_SKILLS`, `SUPERPOWERS_CORE_SKILLS`, `ALLOWED_SUPERPOWERS_INJECT_MODES = {"auto", "inline", "reference", "off"}`, `SUPERPOWERS_INSTALL_CMD = "npx skills add obra/superpowers"`, `_SAFE_SKILL_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")`, and `_NON_REVIEWER_ROLES = {"orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder", "approver"}`.
- Parse & sanitize `raw.get("superpowers")` in `load_factory_config()` and return `"superpowers": superpowers_cfg`.
- Implement `resolve_superpowers_for_role(config: dict, role: str) -> list[str]` following the exact precedence in the spec (returns `[]` when `enabled` is `False` or when explicitly overridden to `[]`).
- Implement `_iter_superpowers_skill_roots(target: Path, home_dir: Path | None = None) -> list[tuple[Path, str]]` scanning repo-local (`.agents/skills`, `.claude/skills`, `.cursor/skills`, `.gemini/skills`, `skills`) then user-global (`.agents/skills`, `.claude/skills`, `.cursor/skills`, `.gemini/skills`, `.gemini/config/plugins/superpowers/skills`, bounded `.claude/plugins/cache/*/*/skills` & `.claude/plugins/cache/*/*/*/skills` and `.claude/plugins/marketplaces/*/skills` where a path component contains `superpowers`).
- Implement `resolve_superpowers_skill_files(target: Path, config_info: dict, home_dir: Path | None = None) -> dict[str, Path]` ensuring resolved file stays inside its candidate root and exists as a regular file.
- Implement `detect_superpowers_info(target: Path, config_info: dict, home_dir: Path | None = None) -> dict` returning the exact JSON shape from the spec.
- Implement `install_superpowers(target: Path) -> dict` mirroring `install_impeccable()`.
- Wire `superpowers_info` into `detect_prerequisites()`, `run_doctor()`, CLI `--install-superpowers`, and `main()` JSON output (`"superpowers"` and optional `"superpowersInstall"`).

- [ ] **Step 4: Run `test_init_factory.py` to verify all tests pass**

Run: `python -m unittest tests.test_init_factory -v`
Expected: PASS (all existing + new tests green).

- [ ] **Step 5: Commit Task 1**

```bash
git add skills/specforge/scripts/init_factory.py tests/test_init_factory.py
git commit -m "feat(init): add obra/superpowers detection, config, install, and prereqs"
```

---

### Task 2: Programmatic Runtime Injection in `context_pack.py`

**Files:**
- Modify: `skills/specforge/scripts/context_pack.py`
- Test: `tests/test_context_pack.py`

**Interfaces:**
- Consumes from Task 1: `DEFAULT_SUPERPOWERS`, `detect_superpowers_info`, `resolve_superpowers_for_role`, `resolve_superpowers_skill_files` from `init_factory.py`.
- Produces:
  - `SUPERPOWERS_FALLBACK_DIRECTIVES: dict[str, str]`
  - `render_superpowers_protocol(target: Path, config: dict, role: str, max_chars: int, home_dir: Path | None = None) -> tuple[str, dict[str, str]]`
  - Extended `build_context_pack(..., all_roles: bool = False, home_dir: Path | None = None) -> dict`
  - CLI flag `--all-roles` on `context_pack.py`.

- [ ] **Step 1: Write failing unit tests in `tests/test_context_pack.py`**

Add tests covering:
- `test_superpowers_injection_live_fallback_reference_and_off_modes`:
  - With a repo-local `.agents/skills/brainstorming/SKILL.md` (with YAML frontmatter + marker text) and an empty fake `home_dir`:
    - `injectMode: "auto"` injects `## Superpowers Thinking Protocol`, the SpecForge Boundary Adapter, trimmed live content (without YAML frontmatter) for `prompt-refiner` (`brainstorming`), and built-in fallback directive for `builder` (`test-driven-development`), and records `manifest["superpowers"]["sources"]` (`"installed"` vs `"fallback"`).
    - `injectMode: "reference"` injects skill names + paths + Boundary Adapter without inlining full skill body.
    - `injectMode: "off"` and `enabled: false` omit `## Superpowers Thinking Protocol`.
    - `roleSkills: {"builder": []}` omits the section for `builder` while keeping it for `security`.
- `test_superpowers_all_roles_and_pre_diff_planning_pack`:
  - On a branch with zero product diffs but `factory/jobs/005-plan/request.md` present, `build_context_pack(..., roles=["prompt-refiner", "spec-coordinator", "bug-investigator", "approver"])` and `--all-roles` generate packs for all requested roles containing `request.md` excerpt and `## Superpowers Thinking Protocol`.
- `test_superpowers_budget_never_crowds_out_repo_map`:
  - With `context.budgetChars: 2500`, `superpowers.maxSkillChars: 4000`, and a 20 KB installed `SKILL.md`, `builder.md` remains `<= 2500` chars AND still contains `## Symbol Repo-Map` symbols (`def compute`) AND `## Superpowers Thinking Protocol`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m unittest tests.test_context_pack -v`
Expected: FAIL.

- [ ] **Step 3: Implement Superpowers injection & all-role support in `skills/specforge/scripts/context_pack.py`**

- Define `NON_REVIEWER_CORE_ROLES = ("orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder", "approver")`.
- Define concise 2–3 line `SUPERPOWERS_FALLBACK_DIRECTIVES` for all core Superpowers skills (`using-superpowers`, `brainstorming`, `writing-plans`, `executing-plans`, `subagent-driven-development`, `dispatching-parallel-agents`, `systematic-debugging`, `test-driven-development`, `requesting-code-review`, `receiving-code-review`, `verification-before-completion`, `using-git-worktrees`, `finishing-a-development-branch`).
- Implement `_strip_yaml_frontmatter(text: str) -> str` and `render_superpowers_protocol(target: Path, config: dict, role: str, max_chars: int, home_dir: Path | None = None) -> tuple[str, dict[str, str]]`:
  - Resolves skills via `resolve_superpowers_for_role(config, role)`. Returns `("", {})` if disabled, `injectMode == "off"`, or empty list.
  - Prepends `## Superpowers Thinking Protocol` and the 3-bullet **SpecForge Boundary Adapter** (keep specs in `specs/<job-id>/`, write only to assigned `factory/jobs/<job-id>/` output, never mutate `factory/board.json` or bypass `WAIT FOR ALL`/`approver`/`board.py`).
  - Fairly splits remaining character budget across mapped skills; reads live `SKILL.md` (<= 256 KB) in `auto`/`inline` mode, falls back to `SUPERPOWERS_FALLBACK_DIRECTIVES` when missing, or emits concise path list in `reference` mode.
- Update `build_context_pack()` target-role selection:
  - When `all_roles=True`: `["orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder"] + valid_reviewers + ["approver"]`.
  - When `roles` is passed: keep backward-compatible inclusion of `"builder"` if all passed roles are reviewer names; if any non-reviewer core role is explicitly requested (e.g. `roles=["prompt-refiner"]`), include the explicitly requested valid roles without forcing unrelated roles.
  - For pre-diff roles (`prompt-refiner`, `spec-coordinator`, `bug-investigator`, `orchestrator`), include `request.md` and `refined-request.md` excerpts when present.
  - Place `## Superpowers Thinking Protocol` after `## Relevant Institutional Lessons` (before `## Spec Excerpt` / `## Programmatic Checks`), capped at `min(max_skill_chars, budget_chars // 2)`.
  - Add `"superpowers": {"enabled": ..., "injectMode": ..., "roleSkills": ..., "sources": ...}` to `context-pack.json` manifest.
- Add `--all-roles` CLI flag in `main()`.

- [ ] **Step 4: Run `test_context_pack.py` to verify all tests pass**

Run: `python -m unittest tests.test_context_pack -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add skills/specforge/scripts/context_pack.py tests/test_context_pack.py
git commit -m "feat(context-pack): inject Superpowers thinking protocol for all roles"
```

---

### Task 3: Surface Resolved `roleSkills` in `board.py`

**Files:**
- Modify: `skills/specforge/scripts/board.py`
- Test: `tests/test_board.py`

**Interfaces:**
- Consumes from Task 1: `resolve_superpowers_for_role` from `init_factory.py`.
- Produces: `"roleSkills"` dict in JSON stdout of `board.py create-job` and `board.py start-round`.

- [ ] **Step 1: Write failing unit test in `tests/test_board.py`**

Add `test_create_job_and_start_round_emit_role_skills_with_overrides`:
- Creates a job with custom `factory/config.json` setting `superpowers.roleSkills` (`{"prompt-refiner": ["brainstorming", "writing-plans"], "security": ["requesting-code-review"]}`).
- Verifies `create-job` JSON includes `roleSkills` with `"orchestrator"`, `"prompt-refiner"`, `"spec-coordinator"`, `"bug-investigator"`, `"builder"`, `"approver"`, and profile reviewer roles matching defaults + overrides.
- Transitions to `implementing`, runs `start-round --round 1`, and verifies `start-round` JSON includes `"roleSkills"` keyed by each role in `effectiveRoles`, respecting overrides (and returning `{r: []}` when `superpowers.enabled: false`).

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_board -v`
Expected: FAIL (`KeyError: 'roleSkills'`).

- [ ] **Step 3: Add `roleSkills` output to `cmd_create_job` and `cmd_start_round` in `skills/specforge/scripts/board.py`**

- Import `resolve_superpowers_for_role` from `init_factory`.
- In `cmd_create_job`: compute `role_skills` for `("orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder", "approver", *profile["roles"])` and include `"roleSkills": role_skills` in the printed JSON object.
- In `cmd_start_round`: compute `role_skills = {role: resolve_superpowers_for_role(config, role) for role in roles}` and include `"roleSkills": role_skills` alongside `"roleModels"` in the printed JSON object.

- [ ] **Step 4: Run `test_board.py` to verify all tests pass**

Run: `python -m unittest tests.test_board -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 3**

```bash
git add skills/specforge/scripts/board.py tests/test_board.py
git commit -m "feat(board): expose resolved Superpowers roleSkills in create-job and start-round"
```

---

### Task 4: Wire Superpowers Into `SKILL.md`, All 13 Role Playbooks, `.claude/agents/`, `commands/`, and `check_integrity.py`

**Files:**
- Modify: `skills/specforge/SKILL.md`
- Modify: All 13 files in `skills/specforge/references/roles/*.md`
- Modify: All 8 files in `.claude/agents/*.md`
- Modify: `commands/speckit.specforge.init.md`
- Modify: `commands/speckit.specforge.run.md`
- Modify: `skills/specforge/scripts/check_integrity.py`
- Test: `tests/test_integrity.py`

**Interfaces:**
- Consumes: Role-to-skill matrix from `docs/superpowers/specs/2026-12-13-superpowers-integration-design.md` and `--install-superpowers` / `--all-roles` CLI flags from Tasks 1 & 2.
- Produces: Enforced `## Superpowers Thinking Skills` contract in `check_integrity.py` across all 13 `REQUIRED_ROLES`.

- [ ] **Step 1: Add role-contract assertion to `skills/specforge/scripts/check_integrity.py` and verify it fails before role updates**

- In `check_roles_and_portable_assets()`, verify every file in `REQUIRED_ROLES` contains `## Superpowers Thinking Skills`.
- Run: `python skills/specforge/scripts/check_integrity.py --root .`
- Expected: Exit code 1 reporting missing `## Superpowers Thinking Skills` across all 13 roles.

- [ ] **Step 2: Update all 13 portable role playbooks in `skills/specforge/references/roles/*.md`**

Add a concise, role-tailored `## Superpowers Thinking Skills` section right after the role's Standard section in each file using the exact canonical mapping:
- `prompt-refiner.md`: `brainstorming`
- `spec-coordinator.md`: `writing-plans`
- `bug-investigator.md`: `systematic-debugging`
- `builder.md`: `test-driven-development`, `executing-plans`, `subagent-driven-development`, `receiving-code-review` (on rework), `verification-before-completion`
- `reviewer-security.md`, `reviewer-ux.md`, `reviewer-ui.md`, `reviewer-code.md`, `reviewer-qa.md`, `reviewer-perf.md`, `reviewer-data.md`, `reviewer-devops.md`: `requesting-code-review`, `verification-before-completion`
- `approver.md`: `verification-before-completion`

Each section states: (1) invoke the mapped Superpowers skill(s) or follow the `## Superpowers Thinking Protocol` block in `factory/jobs/<job-id>/context/<role>.md`, and (2) honor the SpecForge Boundary Adapter (never violate this role's Write Boundaries or bypass SpecForge's artifacts/state machine).

- [ ] **Step 3: Update `skills/specforge/SKILL.md`, `.claude/agents/*.md`, and `commands/speckit.specforge.{init,run}.md`**

- `skills/specforge/SKILL.md`:
  - Add `## Superpowers Thinking Discipline & Boundary Adapter` with the role-to-skill table and boundary precedence rules.
  - Pre-flight: inspect `superpowers` from `init_factory.py`.
  - Workflow A, C, E, F, G: invoke `context_pack.py --roles <role>` (or `--all-roles`) before spawning planning/refinement/investigation/build/review/approval roles so every model receives `## Superpowers Thinking Protocol`, and explicitly note the matching Superpowers skill(s) for each phase.
  - Workflow K (`init`): install `obra/superpowers` via `init_factory.py --target . --install-superpowers` for **all** repositories when missing (unless `config.superpowers.enabled == false`), include `"superpowers"` in generated `factory/config.json`, and report Superpowers status in the final handoff.
- `.claude/agents/*.md` (all 8 files): add a concise `## Superpowers Thinking Skills` note matching each role's mapped skill(s) and add `Skill` to `tools:` where missing (preserving read-only boundaries on `prompt-refiner`, reviewers, and `approver`).
- `commands/speckit.specforge.init.md`: add unconditional `obra/superpowers` detection/install (`--install-superpowers`) step separate from frontend-gated Impeccable.
- `commands/speckit.specforge.run.md`: note Superpowers thinking injection via `context_pack.py` and role playbooks.

- [ ] **Step 4: Run integrity checker and `test_integrity.py`**

Run: `python skills/specforge/scripts/check_integrity.py --root .` and `python -m unittest tests.test_integrity -v`
Expected: PASS (exit code 0, zero failures).

- [ ] **Step 5: Commit Task 4**

```bash
git add skills/specforge/SKILL.md skills/specforge/references/roles/ .claude/agents/ commands/ skills/specforge/scripts/check_integrity.py
git commit -m "feat(roles): wire Superpowers thinking skills across orchestrator, roles, and init"
```

---

### Task 5: Docs Sync, Local `obra/superpowers` Installation, and Full Verification

**Files:**
- Modify: `skills/specforge/references/board-schema.md`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `CLAUDE.md`
- Modify: `skills/specforge/assets/README.md`
- Modify: `factory/README.md` (must remain byte-identical to `skills/specforge/assets/README.md`)
- Modify: `skills-lock.json` (updated by `npx skills add obra/superpowers -y` if modified)

**Interfaces:**
- Consumes: All features completed in Tasks 1–4.

- [ ] **Step 1: Update documentation and keep sync pairs byte-identical**

- `skills/specforge/references/board-schema.md`: document the `superpowers` config object (`enabled`, `injectMode`, `maxSkillChars`, `requireInstalled`, `roleSkills`) and `roleSkills` output.
- `README.md`, `AGENTS.md`, `CLAUDE.md`, `skills/specforge/assets/README.md`, and `factory/README.md`: document Superpowers full-stack integration (`--install-superpowers`, `context_pack.py --all-roles`, `superpowers` config, and universal agent/model injection). Copy `skills/specforge/assets/README.md` identically to `factory/README.md`.

- [ ] **Step 2: Install `obra/superpowers` locally in this repository**

Run: `python skills/specforge/scripts/init_factory.py --target . --install-superpowers` (or `npx --yes skills add obra/superpowers -y`) and inspect `git status` to verify `.agents/` stays gitignored and `skills-lock.json` (if updated) is clean.

- [ ] **Step 3: Run the complete verification suite**

Run:
```bash
python -m unittest discover -s tests -v
python skills/specforge/scripts/check_integrity.py --root .
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
python skills/specforge/scripts/init_factory.py --target . --prereqs
```
Expected: All unit tests pass, `check_integrity.py` reports `"ok": true` with 0 failures, `--doctor` shows `superpowersConfigured: true`, and `--prereqs` shows `[PASS] Superpowers Skills (obra/superpowers)`.

- [ ] **Step 4: Commit Task 5 (plus design doc and plan if not yet committed)**

```bash
git add docs/superpowers/ skills/specforge/references/board-schema.md README.md AGENTS.md CLAUDE.md skills/specforge/assets/README.md factory/README.md skills-lock.json
git commit -m "docs: document Superpowers integration and lock local installation"
```
