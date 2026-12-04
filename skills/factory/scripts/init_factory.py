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


def detect_git_info(target: Path) -> dict:
    rc, inside = run_git(target, "rev-parse", "--is-inside-work-tree")
    if rc != 0 or inside.lower() != "true":
        return {
            "isRepo": False,
            "hasCommits": False,
            "defaultBranch": None,
            "currentBranch": None,
            "dirty": False,
        }

    has_commits = run_git(target, "rev-parse", "--verify", "HEAD")[0] == 0
    _, current_branch = run_git(target, "branch", "--show-current")
    _, status_out = run_git(target, "status", "--porcelain")
    dirty = bool(status_out)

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

    return {
        "isRepo": True,
        "hasCommits": has_commits,
        "defaultBranch": default_branch,
        "currentBranch": current_branch or None,
        "dirty": dirty,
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
        "--check-only",
        action="store_true",
        help="Inspect environment without creating any files.",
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

    git_info = detect_git_info(target)
    speckit_info = detect_speckit_info(target)

    # Validate board.json if present
    board_path = factory_dir / "board.json"
    board_valid = False
    board_jobs = 0
    if board_path.is_file():
        try:
            board = json.loads(board_path.read_text(encoding="utf-8"))
            if isinstance(board, dict) and isinstance(board.get("jobs"), list):
                board_valid = True
                board_jobs = len(board["jobs"])
        except (OSError, json.JSONDecodeError):
            board_valid = False

    result = {
        "ok": True,
        "target": str(target),
        "skillDir": str(skill_dir),
        "created": created,
        "skipped": skipped,
        "board": {
            "path": str(board_path),
            "valid": board_valid,
            "jobCount": board_jobs,
        },
        "git": git_info,
        "speckit": speckit_info,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
