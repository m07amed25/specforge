# SpecForge Impeccable UI/UX & Full `init` Command Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire Paul Bakaus's Impeccable (`pbakaus/impeccable`) into SpecForge's bootstrapper, prerequisites, doctor, UI/UX role playbooks, and a new `/specforge init` command that detects and installs everything end-to-end.

**Architecture:** `init_factory.py` remains zero-dependency, offline-safe, and deterministic by default: it detects Impeccable skills and `.impeccable.md`, scaffolds `.impeccable.md` from `skills/specforge/assets/impeccable.md`, surfaces Impeccable in `--prereqs`/`--doctor`, and adds an opt-in `--install-impeccable` flag. `SKILL.md`, `commands/speckit.specforge.init.md`, and UI/UX role playbooks (`builder.md`, `reviewer-ui.md`, `reviewer-ux.md`) wire `/specforge init` to detect and install missing dependencies (Git, Spec Kit, Impeccable, constitution, `factory/config.json`) and enforce Impeccable context/playbooks on every UI/UX job.

**Tech Stack:** Python 3 (stdlib only, `unittest`), Markdown skill/command/role specs, YAML (`extension.yml`).

**Spec:** `docs/superpowers/specs/2026-12-05-impeccable-init-wiring-design.md`

## Global Constraints

- Zero external Python dependencies in `skills/specforge/scripts/init_factory.py`.
- Backward-compatible `factory/config.json` schema and `init_factory.py` JSON output.
- `.impeccable.md` MUST be included in `FACTORY_STATE_PREFIXES` so scaffolding it on init never marks `git.dirty` / `git.dirtyUserFiles`.
- Default `init_factory.py` invocation MUST remain offline-safe (no network calls unless `--install-impeccable` is explicitly passed).
- All verification commands from `AGENTS.md` MUST pass:
  - `python -m unittest discover -s tests -v`
  - `python skills/specforge/scripts/check_integrity.py --root .`
  - `python skills/specforge/scripts/init_factory.py --target . --check-only --doctor`

## Review Focus

- **Custom `impeccable.contextFile` path**: If `factory/config.json` sets `impeccable.contextFile` to e.g. `PRODUCT.md`, scaffolding and `is_factory_state_path` / detection must respect that configured file and not overwrite an existing `PRODUCT.md` unless `--force`.
- **Disabled Impeccable (`impeccable.enabled: false`)**: When a repo explicitly disables Impeccable in `factory/config.json`, `init_factory.py` must NOT scaffold `.impeccable.md` and `--prereqs` must report `info` (not `warn`/`fail`).
- **Strict UI mode (`impeccable.requireForUi: true`)**: When enabled and Impeccable skill is missing, `--prereqs` must mark `impeccable` as `required: true`, `status: "fail"`, and set `prerequisites.ok = False`.
- **`--install-impeccable` without `npx` on PATH**: Must return a clean structured error in JSON/stderr without crashing with `FileNotFoundError`.
- **Existing `--check-only` / `--prereqs` purity**: Neither `--check-only` nor `--prereqs` may create `.impeccable.md` or any file on disk.

---

### Task 1: Starter `.impeccable.md` Asset & `init_factory.py` Detection, Scaffolding, Prereqs, Doctor, and `--install-impeccable`

**Files:**
- Create: `skills/specforge/assets/impeccable.md`
- Modify: `skills/specforge/scripts/init_factory.py`
- Modify: `skills/specforge/scripts/check_integrity.py`
- Test: `tests/test_init_factory.py`

**Interfaces:**
- Consumes: `skills/specforge/assets/impeccable.md`
- Produces:
  - `DEFAULT_IMPECCABLE: dict` in `init_factory.py`: `{"enabled": True, "autoScaffold": True, "contextFile": ".impeccable.md", "requireForUi": False}`
  - `detect_impeccable_info(target: Path, config_info: dict, home_dir: Path | None = None) -> dict` returning `{"enabled": bool, "installed": bool, "skillLocations": list[str], "contextFile": str, "contextExists": bool, "detectedContextFiles": list[str], "installCommand": str, "initCommand": str}`
  - `install_impeccable(target: Path) -> dict` returning `{"attempted": bool, "ok": bool, "command": str, "stdout": str, "stderr": str, "error": str | None}`
  - `init_factory.py` JSON output key `"impeccable"` (and `"impeccableInstall"` when `--install-impeccable` is passed)
  - `prerequisites.checks` entry with `id: "impeccable"`
  - `doctor.readiness["impeccableConfigured"]` + recommendation when missing

- [ ] **Step 1: Write failing tests in `tests/test_init_factory.py`**

Add tests to `TestInitFactory`:
- `test_scaffolds_impeccable_context_and_keeps_git_clean`: runs `init_factory.py --target <root>`, asserts `(root / ".impeccable.md").is_file()`, `data["git"]["dirty"] is False`, `data["git"]["dirtyUserFiles"] == []`, `data["impeccable"]["contextExists"] is True`, `data["impeccable"]["installCommand"] == "npx skills add pbakaus/impeccable"`.
- `test_detects_installed_impeccable_skill_and_passes_prereqs`: creates `(root / ".claude" / "skills" / "impeccable" / "SKILL.md")`, runs `--check-only`, asserts `data["impeccable"]["installed"] is True`, finds check `id == "impeccable"` with `status == "pass"`, and confirms `--check-only` did NOT create `.impeccable.md`.
- `test_impeccable_config_disabled_and_require_for_ui_and_custom_context`:
  - With `{"impeccable": {"enabled": false}}`: does NOT scaffold `.impeccable.md`, `impeccable` prereq check has `status == "info"`.
  - With `{"impeccable": {"requireForUi": true}}` and no installed skill: `impeccable` prereq check has `required is True`, `status == "fail"`, `prerequisites["ok"] is False`.
  - With `{"impeccable": {"contextFile": "PRODUCT.md"}}`: scaffolds `PRODUCT.md` without overwriting if already present.
- `test_install_impeccable_handles_missing_npx_cleanly`: calls `install_impeccable(root)` with `shutil.which` mocked to return `None`, asserts `result["ok"] is False` and `"npx"` in `result["error"]`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m unittest tests.test_init_factory -v`
Expected: FAIL (missing `impeccable` keys / `install_impeccable` not defined).

- [ ] **Step 3: Create `skills/specforge/assets/impeccable.md`**

Create a concise, portable starter `.impeccable.md` template covering:
- `# Design Context`
- `## Users`
- `## Brand Personality`
- `## Aesthetic Direction`
- `## Design Principles`
- `## Impeccable Workflow Notes` (referencing `/impeccable init` to customize, `design`/`polish`/`bolder` for building, `critique`/`audit` for UI/UX review).

- [ ] **Step 4: Implement Impeccable config, detection, scaffolding, prereqs, doctor, and `--install-impeccable` in `skills/specforge/scripts/init_factory.py`**

Exact changes:
- Add `DEFAULT_IMPECCABLE = {"enabled": True, "autoScaffold": True, "contextFile": ".impeccable.md", "requireForUi": False}`.
- Add `".impeccable.md"` to `FACTORY_STATE_PREFIXES`.
- Parse `raw.get("impeccable")` in `load_factory_config(target)` and include `"impeccable": impeccable` in returned dict.
- Implement `detect_impeccable_info(target: Path, config_info: dict, home_dir: Path | None = None) -> dict`:
  - Check repo skill dirs: `.claude/skills/impeccable`, `.agents/skills/impeccable`, `.cursor/skills/impeccable`, `.gemini/skills/impeccable`, `skills/impeccable`, and home dirs (`~/.claude/skills/impeccable`, `~/.agents/skills/impeccable`, `~/.cursor/skills/impeccable`, `~/.gemini/skills/impeccable`) for an existing dir or `SKILL.md`.
  - Check context files: configured `contextFile` plus `.impeccable.md`, `PRODUCT.md`, `DESIGN.md`.
  - Return structured dict with `installCommand: "npx skills add pbakaus/impeccable"` and `initCommand: "/impeccable init"`.
- Implement `install_impeccable(target: Path) -> dict`:
  - Check `shutil.which("npx")`; if missing, return `ok: False` with clear `error` telling user to install Node.js/npm.
  - Otherwise run `["npx", "--yes", "skills", "add", "pbakaus/impeccable"]` in `cwd=str(target)` with `capture_output=True, text=True, check=False`.
- In `main()`:
  - Add `--install-impeccable` CLI argument.
  - Load `config_info = load_factory_config(target)` BEFORE scaffolding so `impeccable.enabled`, `impeccable.autoScaffold`, and `impeccable.contextFile` control whether `assets_dir / "impeccable.md"` is copied to `target / context_file` (only when `not args.check_only and not args.prereqs` and `impeccable["enabled"]` and `impeccable["autoScaffold"]`, and not already present unless `args.force`).
  - If `args.install_impeccable` (and not `args.check_only` and not `args.prereqs`), call `install_impeccable(target)` and include `"impeccableInstall"` in output JSON before re-running `detect_impeccable_info`.
  - Add `impeccable` check to `detect_prerequisites(target, git_info, speckit_info, config_info, impeccable_info)` (status `pass` if installed, `info` if disabled, `fail` if `requireForUi` and missing, `warn` otherwise with fix `"npx skills add pbakaus/impeccable"`).
  - Add `impeccable` recommendation to `run_doctor()` when enabled and not installed (without breaking existing 100-point weight total — keep existing weights summing to 100 and report `impeccable` status + recommendation clearly).
  - Include `"impeccable": impeccable_info` in JSON output.

- [ ] **Step 5: Update `skills/specforge/scripts/check_integrity.py`**

Add a check verifying `skills/specforge/assets/impeccable.md` exists and is non-empty.

- [ ] **Step 6: Run tests and integrity check to verify PASS**

Run:
```bash
python -m unittest discover -s tests -v
python skills/specforge/scripts/check_integrity.py --root .
```
Expected: All tests PASS and `check_integrity.py` exits 0.

- [ ] **Step 7: Commit Task 1**

```bash
git add skills/specforge/assets/impeccable.md skills/specforge/scripts/init_factory.py skills/specforge/scripts/check_integrity.py tests/test_init_factory.py
git commit -m "feat: wire Impeccable detection, scaffolding, and installer into init_factory"
```

---

### Task 2: Add `/specforge init` Full Setup Command & Wire Impeccable into `SKILL.md`, Extension Commands, Schema, and UI/UX Role Playbooks

**Files:**
- Modify: `skills/specforge/SKILL.md`
- Modify: `skills/specforge/references/board-schema.md`
- Modify: `skills/specforge/references/roles/builder.md`
- Modify: `skills/specforge/references/roles/reviewer-ui.md`
- Modify: `skills/specforge/references/roles/reviewer-ux.md`
- Modify: `commands/speckit.specforge.init.md`
- Modify: `commands/speckit.specforge.run.md`
- Modify: `extension.yml`
- Test: `tests/test_integrity.py`

**Interfaces:**
- Consumes: `init_factory.py` flags (`--doctor`, `--prereqs`, `--init-constitution`, `--install-impeccable`) and JSON fields (`impeccable`, `prerequisites`, `doctor`, `speckit`).
- Produces:
  - `/specforge init` command in `SKILL.md` (argument-hint, Command Dispatch, and Workflow K: Full Interactive Init)
  - Updated `commands/speckit.specforge.init.md`, `commands/speckit.specforge.run.md`, `extension.yml`
  - Documented `impeccable` config block in `references/board-schema.md`
  - Impeccable UI/UX directives in `builder.md`, `reviewer-ui.md`, and `reviewer-ux.md`

- [ ] **Step 1: Update `skills/specforge/SKILL.md`**

- Add `init` to frontmatter `argument-hint` (first in the list so users see it as the starting command).
- In `Pre-Flight & Auto-Bootstrap`, note `.impeccable.md` scaffolding and `impeccable` status in `init_factory.py` output.
- In `Command Dispatch`, add `init` row pointing to **Workflow K: Full Init — Detect & Install Everything (`init`)**.
- Add **Workflow K: Full Init — Detect & Install Everything (`init`)**:
  1. Run `init_factory.py --target . --doctor --init-constitution` to scaffold `factory/` + `.impeccable.md` + `.specify/memory/constitution.md` and inspect Git, Spec Kit, Impeccable, PR CLI, and repo stack/checks.
  2. For each missing or uninitialized component detected in `prerequisites` / `impeccable`:
     - **Git**: if not initialized or no commits, run `git init` / initial commit (confirming with user if directory has uncommitted files).
     - **GitHub Spec Kit (`.specify/`)**: if missing, install `specify-cli` if needed (`uv tool install specify-cli --from git+https://github.com/github/spec-kit.git`) and run `specify init --here --integration <detected-agent>`.
     - **Impeccable UI/UX (`pbakaus/impeccable`)**: if `impeccable.installed` is `false`, install it via `init_factory.py --target . --install-impeccable` (or `npx skills add pbakaus/impeccable`), and offer/run `/impeccable init` to populate `.impeccable.md` with project-specific design context.
     - **Project Config (`factory/config.json`)**: generate/update `factory/config.json` with auto-discovered `checks` (`lint`, `typecheck`, `test`, `build`), `impeccable` settings, and stack-appropriate specialist roles.
  3. Re-run `init_factory.py --target . --prereqs --doctor` and print the final readiness checklist, Agent Readiness Score, and dashboard launch command.
- In Step 3 (Builder) and Step 4 (Parallel Reviews), note passing `.impeccable.md` (when present) to Builder, `reviewer-ui`, and `reviewer-ux`.

- [ ] **Step 2: Update `commands/speckit.specforge.init.md`, `commands/speckit.specforge.run.md`, and `extension.yml`**

- Update `commands/speckit.specforge.init.md` so it runs the full detect-and-install init flow (`--doctor --init-constitution`, installs missing Spec Kit / Impeccable via `--install-impeccable` + `/impeccable init`, offers `factory/config.json` generation, and re-verifies `--prereqs --doctor`).
- Add `init` to the command list in `commands/speckit.specforge.run.md` and `extension.yml` descriptions.

- [ ] **Step 3: Update `skills/specforge/references/board-schema.md`**

Add the `impeccable` block to the `factory/config.json` example and field documentation (`enabled`, `autoScaffold`, `contextFile`, `requireForUi`).

- [ ] **Step 4: Wire Impeccable into `builder.md`, `reviewer-ui.md`, and `reviewer-ux.md`**

- `skills/specforge/references/roles/builder.md`:
  - Add `.impeccable.md` (or configured `impeccable.contextFile` / `PRODUCT.md` / `DESIGN.md`) to **Read All Context Before Writing Code** and **Input Files**.
  - Add a UI/UX rule under **Execute Track-Appropriate Implementation**: whenever building or modifying UI/UX surfaces, follow `.impeccable.md` and apply Impeccable design principles/playbooks (`/impeccable` `design`, `polish`, `bolder` — avoiding generic AI clichés, uncalibrated spacing, and low-contrast palettes).
- `skills/specforge/references/roles/reviewer-ui.md`:
  - Add `.impeccable.md` (if present) to **Input Files**.
  - Add Impeccable visual craft & anti-slop evaluation under **Review Scope** (apply Impeccable `critique` / `audit` heuristics: intentional typography, color/surface restraint, alignment, responsive layout fidelity, and adherence to `.impeccable.md` aesthetic direction).
- `skills/specforge/references/roles/reviewer-ux.md`:
  - Add `.impeccable.md` (if present) to **Input Files**.
  - Add Impeccable usability & accessibility evaluation under **Review Scope** (apply Impeccable `critique` / `audit` heuristics: user-persona alignment from `.impeccable.md`, WCAG contrast/keyboard/ARIA compliance, clear empty/loading/error states, and frictionless flows).

- [ ] **Step 5: Run full verification suite**

Run:
```bash
python -m unittest discover -s tests -v
python skills/specforge/scripts/check_integrity.py --root .
python skills/specforge/scripts/init_factory.py --target . --check-only --doctor
```
Expected: All unit tests PASS, `check_integrity.py` exits 0, and `--doctor` exits 0 with `impeccable` object present in JSON.

- [ ] **Step 6: Commit Task 2**

```bash
git add skills/specforge/SKILL.md skills/specforge/references/board-schema.md skills/specforge/references/roles/builder.md skills/specforge/references/roles/reviewer-ui.md skills/specforge/references/roles/reviewer-ux.md commands/speckit.specforge.init.md commands/speckit.specforge.run.md extension.yml docs/superpowers/specs/2026-12-05-impeccable-init-wiring-design.md docs/superpowers/plans/2026-12-05-impeccable-init-wiring.md
git commit -m "feat: add /specforge init command and wire Impeccable into UI/UX roles"
```
