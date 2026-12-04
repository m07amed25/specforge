#!/usr/bin/env python3
"""Bootstrap and inspect a Spec Kit-Powered Visual Software Factory in any repository.

Zero external dependencies (Python 3 standard library only).
Never overwrites existing repository files unless --force is explicitly passed.
Outputs a machine-readable JSON summary to stdout for any coding agent.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_ROLES = ["security", "ux", "ui", "code"]
DEFAULT_MAX_ROUNDS = 2
DEFAULT_WORKTREE_MODE = "auto"
DEFAULT_DELIVERY_MODE = "local"
DEFAULT_CONFLICT_PRECEDENCE = ["constitution", "security", "spec", "code", "ux", "ui"]

DEFAULT_PROFILES: dict[str, dict] = {
    "feature": {"roles": None, "maxRounds": None},
    "bugfix": {"roles": ["security", "code"], "maxRounds": 2},
    "refactor": {"roles": ["code", "security"], "maxRounds": 2},
    "quick": {"roles": ["code", "security"], "maxRounds": 1},
}

FACTORY_STATE_PREFIXES = (
    "factory/",
    ".specify/feature.json",
)


def run_git(target: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(target),
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode, proc.stdout.strip()
    except FileNotFoundError:
        return 127, ""


def _parse_porcelain_path(line: str) -> str:
    """Extract normalized forward-slash path from a `git status --porcelain` line."""
    raw = line[3:].strip()
    if " -> " in raw:
        raw = raw.split(" -> ", 1)[1].strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    return raw.replace("\\", "/")


def is_factory_state_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    for prefix in FACTORY_STATE_PREFIXES:
        if prefix.endswith("/"):
            if norm.startswith(prefix):
                return True
        elif norm == prefix:
            return True
    return False


def resolve_job_profile(config: dict, job_type: str | None = "feature") -> dict:
    """Resolve effective reviewer roles and maxRounds for a job profile."""
    jtype = (job_type or "feature").strip().lower()
    profiles = config.get("profiles") or {}
    prof = profiles.get(jtype) if isinstance(profiles, dict) else None

    roles = list(config.get("roles") or DEFAULT_ROLES)
    max_rounds = int(config.get("maxRounds") or DEFAULT_MAX_ROUNDS)

    if isinstance(prof, dict):
        if isinstance(prof.get("roles"), list) and prof["roles"]:
            roles = [str(r).strip().lower() for r in prof["roles"] if str(r).strip()]
        if isinstance(prof.get("maxRounds"), int) and prof["maxRounds"] >= 1:
            max_rounds = prof["maxRounds"]

    return {"jobType": jtype, "roles": roles, "maxRounds": max_rounds}


def load_factory_config(target: Path) -> dict:
    """Load optional factory/config.json with safe defaults and explicit error reporting."""
    config_path = target / "factory" / "config.json"
    roles = list(DEFAULT_ROLES)
    max_rounds = DEFAULT_MAX_ROUNDS
    worktree_mode = DEFAULT_WORKTREE_MODE
    delivery_mode = DEFAULT_DELIVERY_MODE
    precedence = list(DEFAULT_CONFLICT_PRECEDENCE)
    checks: dict[str, str] = {}
    protected_paths: list[str] = []
    profiles: dict[str, dict] = {
        k: {"roles": list(v["roles"]) if v["roles"] is not None else None, "maxRounds": v["maxRounds"]}
        for k, v in DEFAULT_PROFILES.items()
    }
    source = "defaults"
    warning: str | None = None

    if config_path.is_file():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                warning = f"Invalid config in {config_path}: expected a JSON object; using defaults."
            else:
                source = str(config_path)
                raw_roles = raw.get("roles")
                if isinstance(raw_roles, list) and raw_roles and all(
                    isinstance(r, str) and r.strip() for r in raw_roles
                ):
                    roles = [r.strip().lower() for r in raw_roles]
                raw_max = raw.get("maxRounds")
                if isinstance(raw_max, int) and not isinstance(raw_max, bool) and raw_max >= 1:
                    max_rounds = raw_max
                raw_wt = raw.get("worktreeMode")
                if raw_wt in ("auto", "always", "never"):
                    worktree_mode = raw_wt
                raw_dm = raw.get("deliveryMode")
                if raw_dm in ("local", "pr"):
                    delivery_mode = raw_dm
                raw_prec = raw.get("conflictPrecedence")
                if isinstance(raw_prec, list) and raw_prec and all(isinstance(p, str) for p in raw_prec):
                    precedence = [p.strip().lower() for p in raw_prec]
                raw_checks = raw.get("checks")
                if isinstance(raw_checks, dict):
                    for k, v in raw_checks.items():
                        if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip():
                            checks[k.strip().lower()] = v.strip()
                raw_prot = raw.get("protectedPaths")
                if isinstance(raw_prot, list):
                    protected_paths = [
                        p.strip().replace("\\", "/")
                        for p in raw_prot
                        if isinstance(p, str) and p.strip()
                    ]
                raw_profiles = raw.get("profiles")
                if isinstance(raw_profiles, dict):
                    for p_name, p_val in raw_profiles.items():
                        if not isinstance(p_name, str) or not isinstance(p_val, dict):
                            continue
                        key = p_name.strip().lower()
                        entry = dict(profiles.get(key, {"roles": None, "maxRounds": None}))
                        if isinstance(p_val.get("roles"), list) and p_val["roles"] and all(
                            isinstance(r, str) and r.strip() for r in p_val["roles"]
                        ):
                            entry["roles"] = [r.strip().lower() for r in p_val["roles"]]
                        if (
                            isinstance(p_val.get("maxRounds"), int)
                            and not isinstance(p_val.get("maxRounds"), bool)
                            and p_val["maxRounds"] >= 1
                        ):
                            entry["maxRounds"] = p_val["maxRounds"]
                        profiles[key] = entry
        except json.JSONDecodeError as exc:
            warning = f"Invalid JSON in {config_path}: {exc}; falling back to defaults."
        except OSError as exc:
            warning = f"Could not read {config_path}: {exc}; falling back to defaults."

    return {
        "source": source,
        "warning": warning,
        "roles": roles,
        "maxRounds": max_rounds,
        "worktreeMode": worktree_mode,
        "deliveryMode": delivery_mode,
        "conflictPrecedence": precedence,
        "checks": checks,
        "protectedPaths": protected_paths,
        "profiles": profiles,
    }


def detect_git_info(target: Path) -> dict:
    rc, inside = run_git(target, "rev-parse", "--is-inside-work-tree")
    if rc != 0 or inside.lower() != "true":
        return {
            "isRepo": False,
            "hasCommits": False,
            "defaultBranch": None,
            "defaultBranchWarning": "Target directory is not a Git repository.",
            "currentBranch": None,
            "dirty": False,
            "dirtyUserFiles": [],
            "dirtyFactoryFiles": [],
            "hasFactoryChanges": False,
        }

    has_commits = run_git(target, "rev-parse", "--verify", "HEAD")[0] == 0
    _, current_branch = run_git(target, "branch", "--show-current")

    proc = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=str(target),
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_user_files: list[str] = []
    dirty_factory_files: list[str] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        rel = _parse_porcelain_path(line)
        if is_factory_state_path(rel):
            dirty_factory_files.append(rel)
        else:
            dirty_user_files.append(rel)

    default_branch = None
    rc_origin, origin_head = run_git(
        target, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"
    )
    if rc_origin == 0 and origin_head:
        default_branch = origin_head.split("/", 1)[-1]
    elif run_git(target, "show-ref", "--verify", "--quiet", "refs/heads/main")[0] == 0:
        default_branch = "main"
    elif run_git(target, "show-ref", "--verify", "--quiet", "refs/heads/master")[0] == 0:
        default_branch = "master"
    elif current_branch and not current_branch.startswith("factory/"):
        default_branch = current_branch

    warning = None
    if default_branch is None:
        warning = (
            "Could not determine default branch (detached HEAD or no main/master/origin HEAD). "
            "Checkout or create a base branch before starting a factory job."
        )

    return {
        "isRepo": True,
        "hasCommits": has_commits,
        "defaultBranch": default_branch,
        "defaultBranchWarning": warning,
        "currentBranch": current_branch or None,
        "dirty": bool(dirty_user_files),
        "dirtyUserFiles": dirty_user_files,
        "dirtyFactoryFiles": dirty_factory_files,
        "hasFactoryChanges": bool(dirty_factory_files),
    }


def detect_speckit_info(target: Path) -> dict:
    specify_dir = target / ".specify"
    if not specify_dir.is_dir():
        return {
            "installed": False,
            "version": None,
            "integration": None,
            "invokeSeparator": "-",
            "scriptType": None,
            "constitutionExists": False,
            "setupHint": "specify init --here --integration <agent>",
        }

    version = None
    integration = None
    invoke_sep = "-"
    script_type = None

    integ_path = specify_dir / "integration.json"
    if integ_path.is_file():
        try:
            data = json.loads(integ_path.read_text(encoding="utf-8-sig"))
            version = data.get("version")
            integration = data.get("default_integration") or data.get("integration")
            settings = (data.get("integration_settings") or {}).get(integration or "", {})
            invoke_sep = settings.get("invoke_separator", "-")
            script_type = settings.get("script")
        except (OSError, json.JSONDecodeError):
            pass

    if not script_type:
        scripts_dir = specify_dir / "scripts"
        if (scripts_dir / "powershell").is_dir():
            script_type = "ps"
        elif (scripts_dir / "bash").is_dir():
            script_type = "sh"
        elif (scripts_dir / "python").is_dir():
            script_type = "py"

    prefix = f"/speckit{invoke_sep}"
    return {
        "installed": True,
        "version": version,
        "integration": integration,
        "invokeSeparator": invoke_sep,
        "scriptType": script_type,
        "commands": {
            "specify": f"{prefix}specify",
            "clarify": f"{prefix}clarify",
            "plan": f"{prefix}plan",
            "checklist": f"{prefix}checklist",
            "tasks": f"{prefix}tasks",
            "analyze": f"{prefix}analyze",
            "implement": f"{prefix}implement",
        },
        "constitutionExists": (specify_dir / "memory" / "constitution.md").is_file(),
    }


def detect_project_checks(target: Path) -> dict:
    """Auto-discover repository technology stack and runnable lint/typecheck/test/build commands."""
    stacks: list[str] = []
    checks: dict[str, str] = {}

    pkg_path = target / "package.json"
    if pkg_path.is_file():
        stacks.append("node")
        if (target / "tsconfig.json").is_file():
            stacks.append("typescript")
        runner = "npm run"
        if (target / "pnpm-lock.yaml").is_file():
            runner = "pnpm"
        elif (target / "yarn.lock").is_file():
            runner = "yarn"
        elif (target / "bun.lockb").is_file() or (target / "bun.lock").is_file():
            runner = "bun run"
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8-sig"))
            scripts = pkg.get("scripts") if isinstance(pkg, dict) else None
            if isinstance(scripts, dict):
                if "lint" in scripts:
                    checks.setdefault("lint", f"{runner} lint")
                for tc_key in ("typecheck", "type-check", "check-types"):
                    if tc_key in scripts:
                        checks.setdefault("typecheck", f"{runner} {tc_key}")
                        break
                if "test" in scripts and "no test specified" not in str(scripts["test"]).lower():
                    checks.setdefault("test", f"{runner} test")
                if "build" in scripts:
                    checks.setdefault("build", f"{runner} build")
        except (OSError, json.JSONDecodeError):
            pass

    pyproject = target / "pyproject.toml"
    has_python = (
        pyproject.is_file()
        or (target / "requirements.txt").is_file()
        or (target / "setup.py").is_file()
        or any((target / "tests").glob("test_*.py")) if (target / "tests").is_dir() else False
    )
    if has_python:
        stacks.append("python")
        py_text = ""
        if pyproject.is_file():
            try:
                py_text = pyproject.read_text(encoding="utf-8-sig")
            except OSError:
                py_text = ""
        if "pytest" in py_text.lower() or (target / "pytest.ini").is_file() or (target / "conftest.py").is_file():
            checks.setdefault("test", "pytest")
        elif (target / "tests").is_dir():
            checks.setdefault("test", "python -m unittest discover -s tests -v")
        if "ruff" in py_text.lower() or (target / "ruff.toml").is_file():
            checks.setdefault("lint", "ruff check .")
        if "mypy" in py_text.lower() or (target / "mypy.ini").is_file():
            checks.setdefault("typecheck", "mypy .")

    if (target / "go.mod").is_file():
        stacks.append("go")
        checks.setdefault("test", "go test ./...")
        checks.setdefault("lint", "go vet ./...")
        checks.setdefault("build", "go build ./...")

    if (target / "Cargo.toml").is_file():
        stacks.append("rust")
        checks.setdefault("test", "cargo test")
        checks.setdefault("lint", "cargo clippy --all-targets")
        checks.setdefault("build", "cargo build")

    return {"detectedStacks": stacks, "detectedChecks": checks}


def run_doctor(target: Path, git_info: dict, speckit_info: dict, config_info: dict) -> dict:
    """Assess repository agent-readiness and return actionable recommendations."""
    proj = detect_project_checks(target)
    detected_checks = proj["detectedChecks"]
    effective_checks = {**detected_checks, **config_info.get("checks", {})}

    workflows_dir = target / ".github" / "workflows"
    has_ci = (
        (workflows_dir.is_dir() and (any(workflows_dir.glob("*.yml")) or any(workflows_dir.glob("*.yaml"))))
        or (target / ".gitlab-ci.yml").is_file()
    )
    has_agents_doc = any(
        (target / rel).is_file()
        for rel in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md")
    )
    lessons_exists = (target / "factory" / "lessons.md").is_file()
    pr_cli = "gh" if shutil.which("gh") else ("glab" if shutil.which("glab") else None)

    checks_status = {
        "gitReady": bool(git_info["isRepo"] and git_info["hasCommits"] and git_info["defaultBranch"]),
        "speckitInstalled": bool(speckit_info["installed"]),
        "constitutionExists": bool(speckit_info["constitutionExists"]),
        "agentsDocExists": has_agents_doc,
        "lessonsExists": lessons_exists,
        "hasTests": "test" in effective_checks,
        "hasLintOrTypecheck": ("lint" in effective_checks) or ("typecheck" in effective_checks),
        "hasCI": has_ci,
        "configValid": config_info["warning"] is None,
    }

    weights = {
        "gitReady": 15,
        "speckitInstalled": 15,
        "constitutionExists": 10,
        "agentsDocExists": 10,
        "lessonsExists": 5,
        "hasTests": 20,
        "hasLintOrTypecheck": 10,
        "hasCI": 10,
        "configValid": 5,
    }
    score = sum(w for key, w in weights.items() if checks_status[key])

    recommendations: list[str] = []
    if not checks_status["gitReady"]:
        recommendations.append("Initialize Git with an initial commit and default branch.")
    if not checks_status["speckitInstalled"]:
        recommendations.append("Initialize GitHub Spec Kit: `specify init --here --integration <agent>`.")
    if not checks_status["constitutionExists"]:
        recommendations.append("Create `.specify/memory/constitution.md` (or pass `--init-constitution`).")
    if not checks_status["agentsDocExists"]:
        recommendations.append("Add `AGENTS.md` (or `CLAUDE.md`) documenting repo conventions and verification commands.")
    if not checks_status["hasTests"]:
        recommendations.append("Add an automated test suite or declare `checks.test` in `factory/config.json`.")
    if not checks_status["hasLintOrTypecheck"]:
        recommendations.append("Configure linting or type-checking (`checks.lint` / `checks.typecheck`) for faster feedback loops.")
    if not checks_status["hasCI"]:
        recommendations.append("Add CI workflows (`.github/workflows/ci.yml`) to verify branches and pull requests.")
    if not checks_status["configValid"]:
        recommendations.append(f"Fix `factory/config.json`: {config_info['warning']}")
    if config_info.get("deliveryMode") == "pr" and not pr_cli:
        recommendations.append("Install GitHub CLI (`gh`) or GitLab CLI (`glab`) to automate PR creation in `deliveryMode: pr`.")

    return {
        "score": score,
        "maxScore": 100,
        "detectedStacks": proj["detectedStacks"],
        "detectedChecks": detected_checks,
        "configuredChecks": config_info.get("checks", {}),
        "hasCI": has_ci,
        "hasAgentsDoc": has_agents_doc,
        "lessonsExists": lessons_exists,
        "prCliAvailable": pr_cli,
        "readiness": checks_status,
        "recommendations": recommendations,
    }


def copy_if_missing(src: Path, dst: Path, force: bool, created: list[str], skipped: list[str]) -> None:
    if dst.exists() and not force:
        skipped.append(str(dst))
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    created.append(str(dst))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold factory/ assets and inspect Git + Spec Kit readiness."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target repository root directory (default: current directory).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing factory/ files (never overwrites board.json unless --force-board).",
    )
    parser.add_argument(
        "--force-board",
        action="store_true",
        help="Allow overwriting an existing factory/board.json (use with caution).",
    )
    parser.add_argument(
        "--init-constitution",
        action="store_true",
        help="Copy portable constitution.md template into .specify/memory/constitution.md if missing.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Inspect environment without creating any files.",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Include stack/check auto-discovery and agent-readiness doctor report.",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    skill_dir = Path(__file__).resolve().parent.parent
    assets_dir = skill_dir / "assets"
    factory_dir = target / "factory"

    created: list[str] = []
    skipped: list[str] = []

    if not args.check_only:
        factory_dir.mkdir(parents=True, exist_ok=True)
        copy_if_missing(assets_dir / "board.json", factory_dir / "board.json", args.force_board, created, skipped)
        copy_if_missing(assets_dir / "dashboard.html", factory_dir / "dashboard.html", args.force, created, skipped)
        copy_if_missing(assets_dir / "backlog.md", factory_dir / "backlog.md", args.force, created, skipped)
        copy_if_missing(assets_dir / "README.md", factory_dir / "README.md", args.force, created, skipped)
        if (assets_dir / "lessons.md").is_file():
            copy_if_missing(assets_dir / "lessons.md", factory_dir / "lessons.md", args.force, created, skipped)
        if args.init_constitution:
            copy_if_missing(
                assets_dir / "constitution.md",
                target / ".specify" / "memory" / "constitution.md",
                args.force,
                created,
                skipped,
            )

    git_info = detect_git_info(target)
    speckit_info = detect_speckit_info(target)
    config_info = load_factory_config(target)

    # Validate board.json if present (support UTF-8 with or without BOM consistently with board.py)
    board_path = factory_dir / "board.json"
    board_valid = False
    board_jobs = 0
    if board_path.is_file():
        try:
            board = json.loads(board_path.read_text(encoding="utf-8-sig"))
            if isinstance(board, dict) and isinstance(board.get("jobs"), list):
                board_valid = True
                board_jobs = len(board["jobs"])
        except (OSError, json.JSONDecodeError):
            board_valid = False

    result = {
        "ok": True,
        "target": str(target),
        "skillDir": str(skill_dir),
        "python": sys.executable,
        "created": created,
        "skipped": skipped,
        "config": config_info,
        "board": {
            "path": str(board_path),
            "valid": board_valid,
            "jobCount": board_jobs,
        },
        "git": git_info,
        "speckit": speckit_info,
    }
    if args.doctor:
        result["doctor"] = run_doctor(target, git_info, speckit_info, config_info)

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
