# Superpowers Full-Stack Integration for SpecForge

**Date:** 2026-12-13
**Status:** Approved

## Intent & Why

SpecForge orchestrates multiple roles (`prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, 8 independent reviewers, and `approver`) across any coding agent and model tier. Today, its thinking discipline lives only as static prose in role playbooks, while external companion skills are only integrated for frontend UI/UX (`pbakaus/impeccable`).

Adding **`obra/superpowers`** as a first-class, universally injectable companion skill layer gives **every planning stage, every role, and every model/harness** — whether it natively supports slash-skills (Claude Code, Antigravity, Cursor) or only consumes plain prompt/context files (Codex, Gemini CLI, OpenCode, lightweight subagent models) — structured Superpowers thinking discipline (`brainstorming`, `writing-plans`, `systematic-debugging`, `test-driven-development`, `executing-plans`, `subagent-driven-development`, `dispatching-parallel-agents`, `requesting-code-review`, `receiving-code-review`, `verification-before-completion`, `using-git-worktrees`, `finishing-a-development-branch`, `using-superpowers`) without conflicting with SpecForge's non-negotiable pipeline invariants.

## Goals

1. **Universal Detection & One-Command Installation**: Detect `obra/superpowers` across all major project-local and user-global agent skill/plugin directories in `init_factory.py`, install via `--install-superpowers` (`npx skills add obra/superpowers -y`), wire into `/specforge init` for **every** repository (unlike frontend-gated `impeccable`), and surface status in `--prereqs` and `--doctor`.
2. **Injectable Everywhere (All Roles, Tracks, and Models)**:
   - Inject Superpowers references and boundary-adapted usage instructions into `skills/specforge/SKILL.md`, all **13 portable role playbooks** (`skills/specforge/references/roles/*.md`), all **8 Claude Code agent definitions** (`.claude/agents/*.md`), and Spec Kit extension commands (`commands/speckit.specforge.*.md`).
   - Programmatically inject a budget-capped `## Superpowers Thinking Protocol` section into every role context pack (`factory/jobs/<job-id>/context/<role>.md`) via `context_pack.py` — expanding `context_pack.py` to support **all 13 roles + orchestrator** (including pre-diff planning/refinement/RCA roles), pulling trimmed live `SKILL.md` content when installed and falling back to compact built-in thinking directives when offline or uninstalled.
   - Surface resolved `roleSkills` alongside `roleModels` in `board.py` (`create-job` and `start-round`).
3. **Configurable Per-Repo & Per-Role Injection (`factory/config.json`)**: Support `superpowers.enabled`, `superpowers.injectMode` (`auto` | `inline` | `reference` | `off`), `superpowers.maxSkillChars`, `superpowers.requireInstalled`, and `superpowers.roleSkills` overrides.
4. **Strict SpecForge Boundary Adapter**: Ensure Superpowers reinforces thinking, scoping, TDD, debugging, review, and verification discipline strictly *within* SpecForge's artifacts and state machine — never bypassing `prompt-refiner`, native Spec Kit (`specs/<job-id>/`), `WAIT FOR ALL` parallel reviews, `approver`, or `board.py` merges/PRs, and never writing competing `docs/superpowers/` artifacts inside a SpecForge job.
5. **Integrity & Verification**: Enforce Superpowers role-contract presence in `check_integrity.py` and cover all new behavior with zero-dependency `unittest` tests.

## Non-Goals & Anti-Goals

- **Non-Goal**: Do NOT vendor or fork upstream `obra/superpowers` `SKILL.md` files into `skills/specforge/`. Upstream remains the source of truth installed via `npx skills add obra/superpowers` or native plugins; SpecForge ships only concise 2–3 line fallback iron-law directives for offline/uninstalled resilience.
- **Non-Goal**: Do NOT replace SpecForge's Spec Kit lifecycle (`specs/<job-id>/`), `board.py` state machine, or `approver` gate with Superpowers' standalone `docs/superpowers/` workflow or direct branch-finishing merges.
- **Anti-Goal**: Never perform network calls during default `init_factory.py` runs (offline-safe unless `--install-superpowers` is explicitly passed).
- **Anti-Goal**: Never blow up reviewer or builder context budgets (`context.budgetChars` remains a hard cap; `superpowers.maxSkillChars` is capped inside it).
- **Anti-Goal**: Never break existing `factory/config.json`, `factory/board.json`, `--doctor` 100-point score weights, or existing `context_pack.py` CLI invocations.

## Constraints

- Zero external Python dependencies (Python 3.9+ stdlib only; Windows/macOS/Linux).
- Existing integrity sync pairs must stay byte-identical (`skills/specforge/assets/README.md == factory/README.md`, etc.).
- All scripts under `skills/specforge/scripts/` must stay mapped in `tests/test_coverage_matrix.py` and `check_integrity.py`.
- Full verification suite (`unittest`, `check_integrity.py`, `init_factory.py --check-only --doctor`) must pass cleanly.

## Approaches Considered

1. **Approach 1 — Playbook & Init Wiring Only**: Detect/install `obra/superpowers` and add skill-name instructions to `SKILL.md` and the 13 role playbooks. *Trade-off*: Smallest diff, zero context overhead, but non-plugin harnesses and subagent models that do not natively load skills only see skill names rather than the actual thinking discipline.
2. **Approach 2 — Full-Stack Injection: Playbooks + Runtime Context-Pack Injection + Config Overrides (Selected)**: Combines (a) multi-harness detection & `--install-superpowers` in `init_factory.py` + `/specforge init`, (b) static wiring in `SKILL.md`, all 13 role playbooks, `.claude/agents/`, and `commands/`, (c) programmatic `## Superpowers Thinking Protocol` injection into `context/<role>.md` for all roles (live `SKILL.md` excerpts with compact built-in fallback directives + SpecForge Boundary Adapter), and (d) `factory/config.json` `superpowers` controls + `board.py` `roleSkills` output. *Why selected*: Makes Superpowers truly injectable everywhere across every model, role, and agent harness without duplicating upstream files.
3. **Approach 3 — Vendor Full Upstream Copy**: Bundle all 14 `obra/superpowers` `SKILL.md` files inside `skills/specforge/`. *Trade-off*: Offline out-of-the-box, but drifts out of sync with upstream, bloats the SpecForge package, and creates upstream maintenance/attribution overhead.

## Design Decisions

### 1. Canonical Role-to-Superpowers Mapping (`DEFAULT_SUPERPOWERS_ROLE_SKILLS`)

Defined in `skills/specforge/scripts/init_factory.py` as the single programmatic source of truth:

| Role | Default Superpowers Skills |
|---|---|
| `orchestrator` | `using-superpowers`, `dispatching-parallel-agents`, `using-git-worktrees`, `finishing-a-development-branch` |
| `prompt-refiner` | `brainstorming` |
| `spec-coordinator` | `writing-plans` |
| `bug-investigator` | `systematic-debugging` |
| `builder` | `test-driven-development`, `executing-plans`, `subagent-driven-development`, `receiving-code-review`, `verification-before-completion` |
| `reviewer` *(default for all 8 reviewer roles & custom reviewers)* | `requesting-code-review`, `verification-before-completion` |
| `approver` | `verification-before-completion` |

Resolution helper `resolve_superpowers_for_role(config: dict, role: str) -> list[str]` in `init_factory.py`:
- Returns `[]` if `config["superpowers"]["enabled"]` is `False`.
- Normalizes `role` (`strip().lower()`).
- Lookup precedence in `config["superpowers"]["roleSkills"]`:
  1. Exact role key (e.g., `"reviewer-security"` or `"builder"`).
  2. If `role` starts with `"reviewer-"`, strip prefix and check short key (e.g., `"security"`). If `role` is a short reviewer name (not in core roles), also check `"reviewer-<role>"`.
  3. If the role is a reviewer (starts with `"reviewer-"` or is not one of the 5 non-reviewer core roles `orchestrator`, `prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, `approver`), check `"reviewer"` override.
  4. Fall back to `DEFAULT_SUPERPOWERS_ROLE_SKILLS` using the same exact -> `"reviewer"` lookup.
- Explicit empty list `[]` in `config.superpowers.roleSkills[role]` disables injection for that specific role.

### 2. Configuration Schema (`factory/config.json`)

New optional top-level key `superpowers` parsed and validated in `load_factory_config()` with default `DEFAULT_SUPERPOWERS`:

```json
"superpowers": {
  "enabled": true,
  "injectMode": "auto",
  "maxSkillChars": 4000,
  "requireInstalled": false,
  "roleSkills": {}
}
```

- `enabled`: bool (default `true`).
- `injectMode`: `"auto"` | `"inline"` | `"reference"` | `"off"` (default `"auto"`). Invalid values fall back to `"auto"`.
  - `"auto"`: Injects SpecForge Boundary Adapter + trimmed live `SKILL.md` excerpts for installed skills (within `maxSkillChars`), and injects concise built-in fallback directives for any mapped skill not found on disk.
  - `"inline"`: Same content injection as `"auto"`, explicitly signaling models to follow the inline protocol directly without relying on host skill loading.
  - `"reference"`: Injects SpecForge Boundary Adapter + mapped skill names and resolved file paths only (minimal tokens; for skill-native harnesses).
  - `"off"`: Disables context-pack injection while keeping detection and playbooks active.
- `maxSkillChars`: int in `[500, 20000]` (default `4000`). Hard cap on the rendered `## Superpowers Thinking Protocol` section inside each context pack (still bounded by `context.budgetChars`).
- `requireInstalled`: bool (default `false`). When `true`, `--prereqs` treats missing `obra/superpowers` as `status: "fail"` (`required: true`).
- `roleSkills`: `dict[str, list[str]]` (default `{}`). Keys validated against safe role identifier pattern; values validated as lists of safe skill slugs (`^[a-z0-9][a-z0-9-]{0,63}$`).

### 3. Multi-Harness Detection, Installation, `--prereqs`, and `--doctor` (`init_factory.py`)

- `SUPERPOWERS_INSTALL_CMD = "npx skills add obra/superpowers"`
- `SUPERPOWERS_CORE_SKILLS`: tuple of canonical Superpowers skill slugs (`using-superpowers`, `brainstorming`, `writing-plans`, `executing-plans`, `subagent-driven-development`, `dispatching-parallel-agents`, `systematic-debugging`, `test-driven-development`, `requesting-code-review`, `receiving-code-review`, `verification-before-completion`, `using-git-worktrees`, `finishing-a-development-branch`, `writing-skills`, `diagnosing-superpowers`).
- `detect_superpowers_info(target: Path, config_info: dict, home_dir: Path | None = None) -> dict`:
  - Searches candidate skill parent directories in priority order (project-local overrides user-global):
    - Project-local: `.agents/skills`, `.claude/skills`, `.cursor/skills`, `.gemini/skills`, `skills`
    - User-global (`home_dir` or `Path.home()`):
      - `.agents/skills`, `.claude/skills`, `.cursor/skills`, `.gemini/skills`
      - `.gemini/config/plugins/superpowers/skills`
      - `.claude/plugins/cache/*/*/*/skills` (matched only where parent dir or path component contains `superpowers`, bounded to avoid deep traversal)
      - `.claude/plugins/marketplaces/*/skills` (where marketplace/plugin dir contains `superpowers`)
  - For each slug in `SUPERPOWERS_CORE_SKILLS` (plus any custom slugs referenced in `config.superpowers.roleSkills`): checks `<root>/<slug>/SKILL.md` is a regular file. First match wins.
  - Returns:
    ```json
    {
      "enabled": true,
      "injectMode": "auto",
      "installed": true,
      "installedCount": 14,
      "installedSkills": ["brainstorming", "..."],
      "missingCoreSkills": [],
      "skillPaths": {"brainstorming": "~/.gemini/config/plugins/superpowers/skills/brainstorming/SKILL.md"},
      "skillLocations": ["~/.gemini/config/plugins/superpowers/skills"],
      "installCommand": "npx skills add obra/superpowers",
      "roleSkills": {"orchestrator": ["..."], "prompt-refiner": ["..."], "...": ["..."]}
    }
    ```
  - Note: For programmatic reading inside `context_pack.py`, `detect_superpowers_info` (or a sibling helper returning actual `Path` objects) must preserve real filesystem paths cleanly (while JSON output may display `~/...` for readability, or include `resolvedSkillPaths` / resolve `~/` via `home_dir`). Cleanest design: keep `skillPaths` display-friendly (`rel` for repo-local, `~/...` for home-global) and provide a helper `resolve_superpowers_skill_files(target, config_info, home_dir=None) -> dict[str, Path]` for reading actual `SKILL.md` files on disk without ambiguity!
- `install_superpowers(target: Path) -> dict`:
  - Invoked ONLY when `--install-superpowers` CLI flag is passed (and `not args.check_only and not args.prereqs`).
  - If `config.superpowers.enabled` is `False`, returns `{"attempted": False, "skipped": True, "ok": True, ...}`.
  - Otherwise runs `[npx_bin, "--yes", "skills", "add", "obra/superpowers", "-y"]` with `stdin=subprocess.DEVNULL`, `timeout=120`, matching `install_impeccable()`'s exact result shape (`attempted`, `ok`, `command`, `stdout`, `stderr`, `error`).
  - Exposes `superpowers` in `init_factory.py` JSON output (and `superpowersInstall` when `--install-superpowers` was passed).
- `detect_prerequisites()`: adds check #7 (`id: "superpowers"`, `label: "Superpowers Skills (obra/superpowers)"`):
  - `enabled == False` → `status: "info"`, `ok: True`
  - `installed == True` → `status: "pass"`, `ok: True`, detail reports count, locations, and notes any missing mapped skills if partial
  - `installed == False` and `requireInstalled == True` → `status: "fail"`, `ok: False`, `required: True`, `fix: "npx skills add obra/superpowers"`
  - `installed == False` and `requireInstalled == False` → `status: "warn"`, `ok: False`, `required: False`, `fix: "npx skills add obra/superpowers"`
- `run_doctor()`: adds `"superpowersConfigured": bool(superpowers_info.get("installed"))` to `readiness`, exposes `"superpowers": superpowers_info` in doctor JSON, leaves existing 100-point `weights` untouched, and appends an install recommendation when `enabled` is `True` and `installed` is `False`.

### 4. Programmatic Runtime Injection (`context_pack.py` & `board.py`)

- **Expanded Role Coverage in `context_pack.py`**:
  - Core non-reviewer roles recognized: `orchestrator`, `prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, `approver`.
  - Default behavior (`roles=None`, `--all-roles` unset): keeps existing `["builder"] + config_reviewer_roles` for 100% backward compatibility.
  - Explicit `--roles <csv>`: builds packs for ONLY the requested roles (rather than always forcing `builder` if a user specifically asks for `--roles prompt-refiner` — wait: check existing `test_context_pack.py` to ensure we don't break any existing test that passes `--roles security,code` expecting `builder` too! Solution: keep `roles` param behavior unchanged for reviewer lists unless a non-reviewer role is explicitly passed OR add `--include-roles` / `--all-roles` flag; specifically: if `include_builder` is kept when `roles` contains only reviewer names, and if `--roles` explicitly includes non-reviewer roles like `prompt-refiner` or `approver` or `--all-roles` is passed, generate those exact roles too!).
  - New CLI flag `--all-roles`: generates context packs for `["orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder"] + reviewer_roles + ["approver"]`.
  - Pre-diff safety: when run early in a job (e.g. `prompt-refiner`, `spec-coordinator`, `bug-investigator`) before any commits exist on `factory/<job-id>`, `_collect_diff_stats` gracefully yields empty diff while still injecting `request.md` / `refined-request.md` / `lessons.md` and `## Superpowers Thinking Protocol`.
- **`## Superpowers Thinking Protocol` Section Injection**:
  - Injected into each generated `factory/jobs/<job-id>/context/<role>.md` whenever `config.superpowers.enabled` is `True`, `injectMode != "off"`, and `resolve_superpowers_for_role(config, role)` is non-empty.
  - Always opens with the **SpecForge Boundary Adapter** (3 concise rules):
    1. Apply the mapped Superpowers thinking, scoping, planning, debugging, TDD, review, and verification discipline inside this role's assigned work.
    2. SpecForge artifacts and state machine take precedence: keep specs/plans in `specs/<job-id>/` (never create competing `docs/superpowers/` plans during a job), write only to this role's assigned `factory/jobs/<job-id>/` output file, and never mutate `factory/board.json`.
    3. Never bypass SpecForge's `WAIT FOR ALL` review barrier, `approver` verification, or `board.py` merge/PR gates.
  - For each mapped skill slug:
    - In `"reference"` mode: lists `- <slug>: <installed path or "(built-in fallback — install via npx skills add obra/superpowers)">`.
    - In `"auto"` or `"inline"` mode:
      - If installed `SKILL.md` exists on disk (and size <= 256 KB): strips YAML frontmatter, collapses excessive blank lines, and includes a clean per-skill excerpt fairly sharing the `maxSkillChars` budget across all mapped skills for that role (preserving headings and iron-law/checklist sections at the top of each `SKILL.md`).
      - If not installed on disk: includes the skill's concise built-in fallback directive from `SUPERPOWERS_FALLBACK_DIRECTIVES[slug]`.
  - Entire `## Superpowers Thinking Protocol` section is strictly capped at `min(maxSkillChars, budget_chars // 2)` so changed files, callers, symbol repo-map, lessons, and spec excerpts are never crowded out of `context.budgetChars`.
  - `context-pack.json` manifest gains `"superpowers": {"enabled": ..., "injectMode": ..., "roleSkills": {...}, "sources": {"<slug>": "installed" | "fallback" | "reference"}}`.
- **`board.py` Surfacing**:
  - `cmd_create_job` includes `"roleSkills"` (for the job's key roles: `orchestrator`, `prompt-refiner`, `spec-coordinator`, `bug-investigator`, `builder`, `approver`, plus profile reviewer roles) in its JSON output.
  - `cmd_start_round` includes `"roleSkills"` (for each role in `effectiveRoles`) alongside `"roleModels"` in its JSON output.

### 5. Playbooks, Orchestrator, Commands, Integrity, and Docs

- **`skills/specforge/SKILL.md`**:
  - Add `## Superpowers Thinking Discipline & Boundary Adapter` explaining the role-to-skill matrix, multi-harness injection (`context_pack.py`), and boundary precedence.
  - Wire `context_pack.py --roles <role>` / `--all-roles` + Superpowers invocation cues into:
    - Pre-flight (inspect `superpowers` from `init_factory.py`)
    - Workflow A (Feature: `prompt-refiner` with `brainstorming`, `spec-coordinator` with `writing-plans`, `builder` with `test-driven-development` + `executing-plans` + `verification-before-completion`, reviews with `requesting-code-review`, rework with `receiving-code-review`, `approver` with `verification-before-completion`, delivery with `finishing-a-development-branch` mapped to `board.py`)
    - Workflow C (Rework: `receiving-code-review` + `systematic-debugging` + `test-driven-development`)
    - Workflow E (Bugfix: `bug-investigator` with `systematic-debugging`, `builder` with `test-driven-development` + `verification-before-completion`)
    - Workflow F (Refactor: `writing-plans` + `test-driven-development` + `verification-before-completion`)
    - Workflow G (Quick: `test-driven-development` + `verification-before-completion`)
    - Workflow K (`init`): Install `obra/superpowers` via `init_factory.py --target . --install-superpowers` for **all** repos when missing (unless `config.superpowers.enabled == false`), persist `superpowers` block in generated `factory/config.json`, and report Superpowers status in the final handoff.
- **All 13 Role Playbooks (`skills/specforge/references/roles/*.md`)**:
  - Add a standardized `## Superpowers Thinking Skills` section right after the role's Standard section naming the role's mapped Superpowers skill(s), how to apply them to this role's work, and reminding the agent to honor the role's Write Boundaries and SpecForge artifacts.
- **Claude Code Subagents (`.claude/agents/*.md`)**:
  - Add a concise Superpowers skill note to all 8 `.claude/agents/*.md` files (ensuring `Skill` tool is listed on roles that invoke skills directly in Claude Code, while preserving read-only tool boundaries on reviewers/approver/prompt-refiner).
- **Commands (`commands/speckit.specforge.init.md`, `commands/speckit.specforge.run.md`)**:
  - Update `init` command to install/configure `obra/superpowers` unconditionally (separate from frontend-gated Impeccable).
  - Update `run` command invariant summary to mention Superpowers context-pack & role injection.
- **Integrity (`skills/specforge/scripts/check_integrity.py`)**:
  - Enforce that every file in `REQUIRED_ROLES` includes `## Superpowers Thinking Skills`.
- **Schema & Docs**:
  - Update `skills/specforge/references/board-schema.md` (`superpowers` config section + `roleSkills` output).
  - Update `README.md`, `AGENTS.md`, `CLAUDE.md`, `skills/specforge/assets/README.md`, and `factory/README.md` (keeping assets/README.md == factory/README.md byte-identical).

## Left to the Builder

- Exact wording of each 2–3 line entry in `SUPERPOWERS_FALLBACK_DIRECTIVES` (must accurately reflect each upstream `obra/superpowers` skill's core iron law without copying full upstream prose).
- Exact unit test fixture structure across `tests/test_init_factory.py`, `tests/test_context_pack.py`, `tests/test_board.py`, and `tests/test_integrity.py`.
- Exact markdown formatting of the `## Superpowers Thinking Skills` block in each of the 13 role files (as long as the heading name and mapped skill slugs match the table above).
