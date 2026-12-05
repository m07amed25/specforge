# SpecForge Impeccable UI/UX Init Wiring — Short Design

## Intent & Why
Wire Paul Bakaus's **Impeccable** (`pbakaus/impeccable`) into SpecForge's initialization and UI/UX lifecycle so every repository initialized by SpecForge automatically gets Impeccable design context scaffolding, prerequisite/doctor visibility, optional one-flag installation, and consistent UI/UX role guidance—eliminating generic "AI slop" interfaces.

## Goals, Non-Goals & Anti-Goals
- **Goals**:
  - Detect Impeccable skill installation (repo-local and user-global skill directories) and project design context (`.impeccable.md`, `PRODUCT.md`, `DESIGN.md`) during `init_factory.py`.
  - Automatically scaffold a starter `.impeccable.md` template on init when missing (controlled by `factory/config.json` `impeccable.enabled`, default `true`).
  - Surface Impeccable status and exact install/init fix hints (`npx skills add pbakaus/impeccable` / `npx impeccable install` + `/impeccable init`) in `--prereqs`, `--doctor`, and JSON output.
  - Provide an explicit `--install-impeccable` flag on `init_factory.py` for one-step installation when desired.
  - Add a first-class `/specforge init` command (and update `commands/speckit.specforge.init.md`, `commands/speckit.specforge.run.md`, and `extension.yml`) that detects everything (Git, Spec Kit, Impeccable, stack/checks, constitution, `factory/config.json`) and installs/configures every missing component end-to-end.
  - Wire `SKILL.md`, `builder.md`, `reviewer-ui.md`, and `reviewer-ux.md` so UI/UX work always reads `.impeccable.md` and applies Impeccable playbooks (`design`/`polish`, `critique`, `audit`).
- **Non-Goals**:
  - Bundling or vendoring Impeccable's upstream prompt files inside SpecForge.
  - Hard-failing backend-only or CLI-only repos that don't have Impeccable installed (unless `config.impeccable.requireForUi` is explicitly enabled).
- **Anti-Goals**:
  - Breaking `init_factory.py`'s offline-safe, deterministic, zero-dependency default behavior with surprise network calls during CI/tests.
  - Marking a freshly bootstrapped repo as `git.dirty = true` due to scaffolding `.impeccable.md`.

## Constraints
- Zero external Python dependencies in `init_factory.py`.
- Backward-compatible `factory/config.json` and `init_factory.py` JSON output.
- `.impeccable.md` included in `FACTORY_STATE_PREFIXES` so first-time init does not pollute `git.dirtyUserFiles`.
- All existing `unittest`, `check_integrity.py`, and `--doctor` checks must continue passing.

## Approaches Considered
1. **Detection + `.impeccable.md` Scaffolding + Optional `--install-impeccable` Flag + Role Wiring *(Chosen)***: Offline-safe by default, full visibility in `--prereqs`/`--doctor`, automatic `.impeccable.md` template on init, one-flag install, and full UI/UX role integration.
2. **Auto-run `npx skills add pbakaus/impeccable` on every init**: Rejected because it introduces network/Node latency and failure modes in offline/CI environments.
3. **Prompt/playbook wiring only**: Rejected because `init_factory.py` wouldn't scaffold `.impeccable.md` or surface Impeccable in `--prereqs`/`--doctor`.

## Design Summary
- **Asset Template**: Add `skills/specforge/assets/impeccable.md` (starter Design Context template with Users, Brand Personality, Aesthetic Direction, Design Principles, and Impeccable command pointers).
- **Config Schema (`init_factory.py` + `references/board-schema.md`)**: Add `impeccable` config block with defaults `{"enabled": true, "autoScaffold": true, "contextFile": ".impeccable.md", "requireForUi": false}`.
- **Init & Detection (`init_factory.py`)**:
  - Add `detect_impeccable_info(target, config_info)` checking repo-local and home skill directories (`.claude/skills`, `.agents/skills`, `.cursor/skills`, `.gemini/skills`, `skills`) for `impeccable` and checking context files (`.impeccable.md`, `PRODUCT.md`, `DESIGN.md`).
  - Scaffold `<contextFile>` from `assets/impeccable.md` on init when `impeccable.enabled` and `impeccable.autoScaffold` are true and no context file exists yet (never overwriting unless `--force`).
  - Add `impeccable` to `detect_prerequisites()` (`pass` when skill installed, `warn` with `npx skills add pbakaus/impeccable` fix hint when missing; `required` only if `requireForUi` is true) and `run_doctor()` recommendations.
  - Add `--install-impeccable` CLI flag to invoke `npx skills add pbakaus/impeccable` (falling back with clear error if `npx` is unavailable).
  - Include `impeccable` object in `init_factory.py` JSON output.
- **Orchestrator & Playbooks**:
  - `SKILL.md`: Note `.impeccable.md` bootstrap in Pre-Flight, surface Impeccable install/init in `onboard`/`doctor`, and pass `.impeccable.md` to Builder, `reviewer-ui`, and `reviewer-ux`.
  - `builder.md`: Read `.impeccable.md` and use Impeccable design guidelines/playbooks for UI/UX tasks.
  - `reviewer-ui.md` & `reviewer-ux.md`: Read `.impeccable.md` and apply Impeccable `critique` / `audit` anti-slop & accessibility heuristics.
- **Integrity & Tests**:
  - Add unit tests in `tests/test_init_factory.py` covering scaffolding, detection, `--prereqs`, `--doctor`, config overrides, and clean `dirtyUserFiles`.
  - Verify `skills/specforge/assets/impeccable.md` exists in `check_integrity.py`.

## Left to the Builder
- Exact wording of the starter `.impeccable.md` template sections and exact wording of the role playbook bullets, keeping them concise and matching existing SpecForge style.
