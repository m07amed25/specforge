#!/usr/bin/env python3
"""Sole-writer CLI for deterministic factory/board.json state transitions and recovery.

Zero external dependencies (Python 3 standard library only).
Enforces:
  - Atomic UTF-8 (no BOM) writes via factory/board.json.tmp -> JSON validation -> os.replace
  - State machine transition guards
  - Programmatic WAIT FOR ALL review barrier & decision gate enforcement
  - Collision-free job ID allocation
  - On-disk checkpoint recovery & task/git metrics updates
  - Safe backlog checkbox completion only after stage == 'merged'
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import load_factory_config, run_git  # noqa: E402
from validate_round import inspect_decision, inspect_round  # noqa: E402

VALID_STAGES = {
    "specifying",
    "clarifying",
    "planning",
    "tasks",
    "analyzing",
    "implementing",
    "review",
    "rework",
    "approving",
    "merging",
    "merged",
    "needs-human",
}

VALID_SDD_PHASES = {
    "specify",
    "clarify",
    "plan",
    "checklist",
    "tasks",
    "analyze",
    "implement",
}

VALID_DECISIONS = {"pending", "APPROVE", "ESCALATE"}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "specifying": {"clarifying", "needs-human"},
    "clarifying": {"planning", "needs-human"},
    "planning": {"tasks", "needs-human"},
    "tasks": {"analyzing", "needs-human"},
    "analyzing": {"implementing", "needs-human"},
    "implementing": {"review", "needs-human"},
    "review": {"approving", "rework", "needs-human"},
    "rework": {"review", "needs-human"},
    "approving": {"merging", "needs-human"},
    "merging": {"merged", "needs-human"},
    "merged": set(),
    "needs-human": {"merging", "rework", "specifying", "clarifying", "planning", "tasks", "analyzing", "implementing", "review"},
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_board(target: Path) -> tuple[Path, dict]:
    board_path = target / "factory" / "board.json"
    if not board_path.is_file():
        raise FileNotFoundError(f"Board file not found: {board_path}")
    data = json.loads(board_path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Invalid board.json: expected object with 'jobs' array")
    return board_path, data


def save_board_atomic(board_path: Path, data: dict) -> None:
    payload = json.dumps(data, indent=2) + "\n"
    # Validate round-trip JSON before replacing canonical file
    parsed = json.loads(payload)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("jobs"), list):
        raise ValueError("Refusing to write malformed board payload")

    tmp_path = board_path.with_name(board_path.name + ".tmp")
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, board_path)


def find_job(board: dict, job_id: str) -> dict:
    for job in board["jobs"]:
        if job.get("id") == job_id:
            return job
    raise KeyError(f"Job '{job_id}' not found in board.json")


def slugify(title: str, max_words: int = 4) -> str:
    words = re.findall(r"[a-z0-9]+", title.lower())
    chosen = words[:max_words] if words else ["feature"]
    return "-".join(chosen)


def _extract_leading_number(name: str) -> int:
    m = re.match(r"^(\d{3,})-", name)
    return int(m.group(1)) if m else 0


def cmd_allocate_id(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    max_num = 0

    for subdir in (target / "specs", target / "factory" / "jobs"):
        if subdir.is_dir():
            for entry in subdir.iterdir():
                if entry.is_dir():
                    max_num = max(max_num, _extract_leading_number(entry.name))

    board_path = target / "factory" / "board.json"
    if board_path.is_file():
        try:
            _, board = load_board(target)
            for job in board["jobs"]:
                max_num = max(max_num, _extract_leading_number(str(job.get("id", ""))))
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    rc, branches_out = run_git(target, "branch", "--list", "factory/*", "--format=%(refname:short)")
    if rc == 0 and branches_out:
        for b in branches_out.splitlines():
            short = b.strip().removeprefix("factory/")
            max_num = max(max_num, _extract_leading_number(short))

    slug = args.slug.strip().lower() if args.slug else slugify(args.title)
    number = f"{max_num + 1:03d}"
    job_id = f"{number}-{slug}"
    out = {
        "number": number,
        "slug": slug,
        "id": job_id,
        "branch": f"factory/{job_id}",
        "specDir": f"specs/{job_id}",
        "builderName": f"builder-{job_id}",
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_create_job(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    if any(j.get("id") == args.id for j in board["jobs"]):
        print(json.dumps({"ok": False, "error": f"Job '{args.id}' already exists"}), file=sys.stderr)
        return 1

    config = load_factory_config(target)
    now = utc_now()
    pending_reviews = {role: "pending" for role in config["roles"]}
    job = {
        "id": args.id,
        "title": args.title,
        "branch": f"factory/{args.id}",
        "specDir": f"specs/{args.id}",
        "builderName": f"builder-{args.id}",
        "backlogItem": args.backlog_item or None,
        "worktreePath": args.worktree_path or None,
        "stage": "specifying",
        "sddPhase": "specify",
        "round": 0,
        "reviews": pending_reviews,
        "roundHistory": [],
        "decision": "pending",
        "escalationReason": None,
        "stageHistory": [{"stage": "specifying", "enteredAt": now, "exitedAt": None}],
        "metrics": {
            "reworkCount": 0,
            "commits": 0,
            "filesChanged": 0,
            "tasksTotal": 0,
            "tasksDone": 0,
        },
        "createdAt": now,
        "updatedAt": now,
    }
    board["jobs"].append(job)
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "job": job}, indent=2))
    return 0


def _append_stage_history(job: dict, new_stage: str, now: str) -> None:
    history = job.setdefault("stageHistory", [])
    if history and history[-1].get("exitedAt") is None:
        if history[-1].get("stage") == new_stage:
            return
        history[-1]["exitedAt"] = now
    history.append({"stage": new_stage, "enteredAt": now, "exitedAt": None})


def cmd_transition(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    if args.stage not in VALID_STAGES:
        print(json.dumps({"ok": False, "error": f"Invalid stage: {args.stage}"}), file=sys.stderr)
        return 1
    if args.sdd_phase and args.sdd_phase not in VALID_SDD_PHASES:
        print(json.dumps({"ok": False, "error": f"Invalid sddPhase: {args.sdd_phase}"}), file=sys.stderr)
        return 1
    if args.decision and args.decision not in VALID_DECISIONS:
        print(json.dumps({"ok": False, "error": f"Invalid decision: {args.decision}"}), file=sys.stderr)
        return 1

    board_path, board = load_board(target)
    job = find_job(board, args.job)
    current = job["stage"]
    target_stage = args.stage
    config = load_factory_config(target)

    if current != target_stage and target_stage not in ALLOWED_TRANSITIONS.get(current, set()):
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"Illegal transition: {current} -> {target_stage}",
                    "allowed": sorted(ALLOWED_TRANSITIONS.get(current, set())),
                }
            ),
            file=sys.stderr,
        )
        return 2

    # Enforce programmatic gates unless --override is explicitly provided
    if not args.override:
        if current == "review" and target_stage == "approving":
            round_num = int(job.get("round") or 0)
            if round_num < 1:
                print(json.dumps({"ok": False, "error": "Cannot enter approving before a review round completes"}), file=sys.stderr)
                return 2
            report = inspect_round(target, args.job, round_num)
            if not report["allPass"]:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "WAIT FOR ALL gate failed: not all reviewers returned valid PASS",
                            "validation": report,
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "review" and target_stage == "rework":
            round_num = int(job.get("round") or 0)
            if round_num >= config["maxRounds"]:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": f"Bounded rework limit ({config['maxRounds']} rounds) reached; escalate to needs-human or pass --override",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "approving" and target_stage == "merging":
            dec = inspect_decision(target, args.job)
            if not dec["valid"] or dec["decision"] != "APPROVE":
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "Approval gate failed: decision.md must be valid and start with APPROVE",
                            "decisionValidation": dec,
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

    now = utc_now()
    job["stage"] = target_stage
    if args.sdd_phase:
        job["sddPhase"] = args.sdd_phase
    if args.decision:
        job["decision"] = args.decision
    if args.escalation_reason is not None:
        job["escalationReason"] = args.escalation_reason or None
    elif target_stage == "merged":
        job["escalationReason"] = None
    if args.worktree_path is not None:
        job["worktreePath"] = args.worktree_path or None

    if target_stage == "rework":
        metrics = job.setdefault("metrics", {})
        metrics["reworkCount"] = int(metrics.get("reworkCount", 0)) + 1

    _append_stage_history(job, target_stage, now)
    job["updatedAt"] = now
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "job": job}, indent=2))
    return 0


def cmd_start_round(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)
    config = load_factory_config(target)

    next_round = args.round if args.round else int(job.get("round") or 0) + 1
    pending = {role: "pending" for role in config["roles"]}
    now = utc_now()

    job["stage"] = "review"
    job["round"] = next_round
    job["reviews"] = dict(pending)
    history = job.setdefault("roundHistory", [])
    existing = next((r for r in history if r.get("round") == next_round), None)
    if existing:
        existing["reviews"] = dict(pending)
        existing["completedAt"] = None
    else:
        history.append({"round": next_round, "reviews": dict(pending), "completedAt": None})

    round_dir = target / "factory" / "jobs" / args.job / f"round-{next_round}"
    round_dir.mkdir(parents=True, exist_ok=True)

    _append_stage_history(job, "review", now)
    job["updatedAt"] = now
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "round": next_round, "roundDir": str(round_dir), "job": job}, indent=2))
    return 0


def cmd_record_round(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    report = inspect_round(target, args.job, args.round, check_freshness=args.check_freshness)
    if not report["complete"]:
        print(json.dumps({"ok": False, "error": "Review round incomplete or invalid", "validation": report}), file=sys.stderr)
        return 2

    board_path, board = load_board(target)
    job = find_job(board, args.job)
    now = utc_now()
    job["round"] = args.round
    job["reviews"] = dict(report["verdicts"])

    history = job.setdefault("roundHistory", [])
    entry = next((r for r in history if r.get("round") == args.round), None)
    if entry:
        entry["reviews"] = dict(report["verdicts"])
        entry["completedAt"] = now
    else:
        history.append({"round": args.round, "reviews": dict(report["verdicts"]), "completedAt": now})

    job["updatedAt"] = now
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "nextAction": report["nextAction"], "validation": report, "job": job}, indent=2))
    return 0


def cmd_update_metrics(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)

    branch = job.get("branch", f"factory/{args.job}")
    base = args.base_branch or "main"

    commits = 0
    rc, count_out = run_git(target, "rev-list", "--count", f"{base}..{branch}")
    if rc == 0 and count_out.isdigit():
        commits = int(count_out)

    files_changed = 0
    rc2, diff_out = run_git(target, "diff", "--name-only", f"{base}...{branch}")
    if rc2 == 0 and diff_out:
        files_changed = len([ln for ln in diff_out.splitlines() if ln.strip()])

    tasks_total = 0
    tasks_done = 0
    tasks_file = target / job.get("specDir", f"specs/{args.job}") / "tasks.md"
    if tasks_file.is_file():
        for line in tasks_file.read_text(encoding="utf-8-sig").splitlines():
            m = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+", line)
            if m:
                tasks_total += 1
                if m.group(1).lower() == "x":
                    tasks_done += 1

    metrics = job.setdefault("metrics", {})
    metrics["commits"] = commits
    metrics["filesChanged"] = files_changed
    metrics["tasksTotal"] = tasks_total
    metrics["tasksDone"] = tasks_done
    job["updatedAt"] = utc_now()
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "metrics": metrics}, indent=2))
    return 0


def cmd_complete_backlog(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    _, board = load_board(target)
    job = find_job(board, args.job)
    if job.get("stage") != "merged":
        print(
            json.dumps({"ok": False, "error": f"Refusing to complete backlog item: stage is '{job.get('stage')}', not 'merged'"}),
            file=sys.stderr,
        )
        return 2

    item = job.get("backlogItem")
    if not item:
        print(json.dumps({"ok": True, "updated": False, "reason": "Job has no backlogItem"}))
        return 0

    backlog_path = target / "factory" / "backlog.md"
    if not backlog_path.is_file():
        print(json.dumps({"ok": False, "error": f"Backlog file not found: {backlog_path}"}), file=sys.stderr)
        return 1

    lines = backlog_path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    updated = False
    target_prefix = f"- [ ] {item}"
    for i, line in enumerate(lines):
        if line.rstrip("\r\n") == target_prefix:
            eol = line[len(line.rstrip("\r\n")) :]
            lines[i] = f"- [x] {item}{eol}"
            updated = True
            break

    if updated:
        tmp = backlog_path.with_name(backlog_path.name + ".tmp")
        tmp.write_text("".join(lines), encoding="utf-8")
        os.replace(tmp, backlog_path)

    print(json.dumps({"ok": True, "updated": updated, "backlogItem": item}, indent=2))
    return 0


def _detect_job_checkpoint(target: Path, job: dict, default_branch: str | None) -> dict:
    job_id = job["id"]
    spec_dir = target / job.get("specDir", f"specs/{job_id}")
    job_dir = target / "factory" / "jobs" / job_id
    branch = job.get("branch", f"factory/{job_id}")

    if default_branch:
        rc, _ = run_git(target, "merge-base", "--is-ancestor", branch, default_branch)
        rc_ahead, ahead = run_git(target, "rev-list", "--count", f"{default_branch}..{branch}")
        if rc == 0 and rc_ahead == 0 and ahead == "0" and (job_dir / "decision.md").is_file():
            return {"detectedCheckpoint": "merged", "recommendedNextStage": "merged"}

    dec = inspect_decision(target, job_id)
    if dec["valid"]:
        next_stage = "merging" if dec["decision"] == "APPROVE" else "needs-human"
        return {"detectedCheckpoint": f"approving_complete_{dec['decision'].lower()}", "recommendedNextStage": next_stage}

    current_round = max(int(job.get("round") or 0), 1)
    if (job_dir / f"round-{current_round}").is_dir():
        rep = inspect_round(target, job_id, current_round)
        if rep["complete"]:
            mapping = {
                "invoke_approver": "approving",
                "initiate_rework": "rework",
                "escalate_needs_human": "needs-human",
            }
            return {
                "detectedCheckpoint": f"review_round_{current_round}_complete",
                "recommendedNextStage": mapping.get(rep["nextAction"], "review"),
                "validation": rep,
            }
        return {
            "detectedCheckpoint": f"review_round_{current_round}_in_progress",
            "recommendedNextStage": "review",
            "validation": rep,
        }

    build_file = job_dir / "build.md"
    if build_file.is_file() and build_file.read_text(encoding="utf-8-sig").strip():
        return {"detectedCheckpoint": "implementing_complete", "recommendedNextStage": "review"}

    tasks_file = spec_dir / "tasks.md"
    if tasks_file.is_file() and tasks_file.read_text(encoding="utf-8-sig").strip():
        return {"detectedCheckpoint": "tasks_complete", "recommendedNextStage": "analyzing"}

    plan_file = spec_dir / "plan.md"
    if plan_file.is_file() and plan_file.read_text(encoding="utf-8-sig").strip():
        return {"detectedCheckpoint": "planning_complete", "recommendedNextStage": "tasks"}

    spec_file = spec_dir / "spec.md"
    if spec_file.is_file():
        spec_text = spec_file.read_text(encoding="utf-8-sig")
        if spec_text.strip():
            if "[NEEDS CLARIFICATION]" in spec_text:
                return {"detectedCheckpoint": "specifying_complete", "recommendedNextStage": "clarifying"}
            return {"detectedCheckpoint": "clarifying_complete", "recommendedNextStage": "planning"}

    return {"detectedCheckpoint": "initialized", "recommendedNextStage": "specifying"}


def cmd_recover(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    _, board = load_board(target)
    from init_factory import detect_git_info

    default_branch = detect_git_info(target).get("defaultBranch")
    jobs = board["jobs"]
    if args.job:
        jobs = [find_job(board, args.job)]
    else:
        jobs = [j for j in jobs if j.get("stage") not in ("merged", "needs-human")]

    reports = []
    for job in jobs:
        cp = _detect_job_checkpoint(target, job, default_branch)
        reports.append(
            {
                "id": job["id"],
                "boardStage": job.get("stage"),
                "branch": job.get("branch"),
                **cp,
            }
        )
    print(json.dumps({"ok": True, "defaultBranch": default_branch, "jobs": reports}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sole-writer CLI for factory/board.json orchestration state.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_alloc = sub.add_parser("allocate-id", help="Allocate next collision-free <NNN>-<slug> job ID.")
    p_alloc.add_argument("--target", default=".")
    p_alloc.add_argument("--title", required=True)
    p_alloc.add_argument("--slug")
    p_alloc.set_defaults(func=cmd_allocate_id)

    p_create = sub.add_parser("create-job", help="Atomically add a new job to factory/board.json.")
    p_create.add_argument("--target", default=".")
    p_create.add_argument("--id", required=True)
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--backlog-item")
    p_create.add_argument("--worktree-path")
    p_create.set_defaults(func=cmd_create_job)

    p_trans = sub.add_parser("transition", help="Validate and apply a stage transition atomically.")
    p_trans.add_argument("--target", default=".")
    p_trans.add_argument("--job", required=True)
    p_trans.add_argument("--stage", required=True)
    p_trans.add_argument("--sdd-phase")
    p_trans.add_argument("--decision")
    p_trans.add_argument("--escalation-reason")
    p_trans.add_argument("--worktree-path")
    p_trans.add_argument("--override", action="store_true", help="Allow human-confirmed gate override.")
    p_trans.set_defaults(func=cmd_transition)

    p_start = sub.add_parser("start-round", help="Begin a parallel review round with pending verdicts.")
    p_start.add_argument("--target", default=".")
    p_start.add_argument("--job", required=True)
    p_start.add_argument("--round", type=int)
    p_start.set_defaults(func=cmd_start_round)

    p_rec = sub.add_parser("record-round", help="Validate WAIT FOR ALL barrier and record verdicts.")
    p_rec.add_argument("--target", default=".")
    p_rec.add_argument("--job", required=True)
    p_rec.add_argument("--round", type=int, required=True)
    p_rec.add_argument("--check-freshness", action="store_true")
    p_rec.set_defaults(func=cmd_record_round)

    p_met = sub.add_parser("update-metrics", help="Refresh commit, diff, and tasks.md progress metrics.")
    p_met.add_argument("--target", default=".")
    p_met.add_argument("--job", required=True)
    p_met.add_argument("--base-branch")
    p_met.set_defaults(func=cmd_update_metrics)

    p_bl = sub.add_parser("complete-backlog", help="Mark matching backlog item [x] after merge.")
    p_bl.add_argument("--target", default=".")
    p_bl.add_argument("--job", required=True)
    p_bl.set_defaults(func=cmd_complete_backlog)

    p_rcv = sub.add_parser("recover", help="Detect true on-disk checkpoints for non-terminal jobs.")
    p_rcv.add_argument("--target", default=".")
    p_rcv.add_argument("--job")
    p_rcv.set_defaults(func=cmd_recover)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
