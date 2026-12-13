#!/usr/bin/env python3
"""Sole-writer CLI for deterministic factory/board.json state transitions and recovery.

Zero external dependencies (Python 3 standard library only).
Enforces:
  - Atomic UTF-8 (no BOM) writes via factory/board.json.tmp -> JSON validation -> os.replace
  - State machine transition guards (including worktree-aware gates and check gates)
  - Programmatic WAIT FOR ALL review barrier, decision gate, and checks.json verification
  - Multi-track job profiles (feature, bugfix, refactor, quick), PR tracking, cancellation & changelog
  - Collision-free job ID allocation
  - On-disk checkpoint recovery & task/git metrics updates
  - Safe backlog management and checkbox completion only after stage == 'merged'
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blast_radius import (  # noqa: E402
    analyze_blast_radius,
    build_traceability_matrix,
    render_blast_radius_markdown,
    render_traceability_markdown,
)
from init_factory import (  # noqa: E402
    detect_git_info,
    load_factory_config,
    resolve_job_profile,
    resolve_model_for_role,
    resolve_superpowers_for_role,
    run_git,
)
from validate_round import inspect_decision, inspect_refined_request, inspect_round  # noqa: E402

VALID_STAGES = {
    "refining",
    "specifying",
    "clarifying",
    "planning",
    "tasks",
    "analyzing",
    "implementing",
    "review",
    "rework",
    "approving",
    "pr-open",
    "merging",
    "merged",
    "needs-human",
    "cancelled",
}

VALID_SDD_PHASES = {
    "refine",
    "specify",
    "clarify",
    "plan",
    "checklist",
    "tasks",
    "analyze",
    "implement",
    "reproduce",
    "rca",
    "characterize",
}

VALID_DECISIONS = {"pending", "APPROVE", "ESCALATE"}
VALID_JOB_TYPES = {"feature", "bugfix", "refactor", "quick"}
VALID_DELIVERY_MODES = {"local", "pr"}
VALID_PR_STATUSES = {"open", "ci-running", "ci-passed", "ci-failed", "merged", "closed"}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "refining": {"specifying", "needs-human", "cancelled"},
    "specifying": {"clarifying", "needs-human", "cancelled"},
    "clarifying": {"planning", "needs-human", "cancelled"},
    "planning": {"tasks", "needs-human", "cancelled"},
    "tasks": {"analyzing", "needs-human", "cancelled"},
    "analyzing": {"implementing", "needs-human", "cancelled"},
    "implementing": {"review", "needs-human", "cancelled"},
    "review": {"approving", "rework", "needs-human", "cancelled"},
    "rework": {"review", "needs-human", "cancelled"},
    "approving": {"merging", "pr-open", "needs-human", "cancelled"},
    "pr-open": {"merged", "rework", "needs-human", "cancelled"},
    "merging": {"merged", "needs-human", "cancelled"},
    "merged": set(),
    "cancelled": set(),
    "needs-human": {
        "merging",
        "pr-open",
        "rework",
        "refining",
        "specifying",
        "clarifying",
        "planning",
        "tasks",
        "analyzing",
        "implementing",
        "review",
        "cancelled",
    },
}

# Lightweight tracks (bugfix, refactor, quick) may advance directly to planning or implementing
LIGHTWEIGHT_EXTRA_TRANSITIONS: dict[str, set[str]] = {
    "refining": {"planning", "implementing"},
    "specifying": {"planning", "implementing"},
    "planning": {"implementing"},
    "tasks": {"implementing"},
}

START_ROUND_ALLOWED_STAGES = {"implementing", "rework", "review", "needs-human"}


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


def resolve_job_root(target: Path, job: dict) -> Path:
    """Resolve active worktree directory for a job if present on disk, else primary repo root."""
    wt_raw = job.get("worktreePath")
    if wt_raw:
        wt = Path(wt_raw)
        if not wt.is_absolute():
            wt = (target / wt).resolve()
        if wt.is_dir():
            return wt
    return target


def _resolve_job_profile_settings(job: dict, config: dict) -> tuple[list[str], int]:
    profile = resolve_job_profile(config, job.get("jobType", "feature"))
    roles = profile["roles"]
    max_rounds = profile["maxRounds"]
    return roles, max_rounds


def _sync_risk_from_checks(job: dict, checks_data: dict | None) -> dict | None:
    if not isinstance(checks_data, dict):
        return None
    br = checks_data.get("blastRadius")
    if not isinstance(br, dict) or not br.get("enabled", True):
        return None
    summary = br.get("summary") if isinstance(br.get("summary"), dict) else {}
    risk = {
        "tier": str(br.get("tier") or "LOW"),
        "score": int(br.get("score") or 0),
        "requiresHumanApproval": bool(br.get("requiresHumanApproval", False)),
        "impactedDependents": int(summary.get("impactedDependents") or 0),
        "autoRoutedRoles": [str(r) for r in br.get("autoRoutedRoles", []) if str(r).strip()],
    }
    job["risk"] = risk
    return risk


def _merge_auto_routed_roles(base_roles: list[str], checks_data: dict | None, config: dict) -> tuple[list[str], list[str]]:
    br_cfg = config.get("blastRadius") if isinstance(config.get("blastRadius"), dict) else {}
    if not br_cfg.get("enabled", True) or not br_cfg.get("autoRouteRoles", True):
        return list(base_roles), []
    if not isinstance(checks_data, dict):
        return list(base_roles), []
    br = checks_data.get("blastRadius")
    if not isinstance(br, dict) or not br.get("enabled", True) or not br.get("autoRouteRolesEnabled", True):
        return list(base_roles), []

    effective = list(base_roles)
    added: list[str] = []
    for r in br.get("autoRoutedRoles", []):
        role = str(r).strip().lower()
        if role and role not in effective:
            effective.append(role)
            added.append(role)
    return effective, added


def _allowed_next_stages(job: dict, current: str) -> set[str]:
    allowed = set(ALLOWED_TRANSITIONS.get(current, set()))
    if job.get("jobType", "feature") in ("bugfix", "refactor", "quick"):
        allowed |= LIGHTWEIGHT_EXTRA_TRANSITIONS.get(current, set())
    return allowed


def _load_checks_report(target: Path, job: dict) -> dict | None:
    job_id = job["id"]
    job_root = resolve_job_root(target, job)
    for base in (job_root, target):
        p = base / "factory" / "jobs" / job_id / "checks.json"
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    return {"path": str(p), "data": data}
            except (OSError, json.JSONDecodeError) as exc:
                return {"path": str(p), "data": {"ok": False, "error": f"Malformed checks.json: {exc}"}}
    return None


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
    job_type = (args.type or "feature").strip().lower()
    if job_type not in VALID_JOB_TYPES:
        print(json.dumps({"ok": False, "error": f"Invalid job type: {job_type}"}), file=sys.stderr)
        return 1

    board_path, board = load_board(target)
    if any(j.get("id") == args.id for j in board["jobs"]):
        print(json.dumps({"ok": False, "error": f"Job '{args.id}' already exists"}), file=sys.stderr)
        return 1

    config = load_factory_config(target)
    delivery_mode = (args.delivery_mode or config.get("deliveryMode") or "local").strip().lower()
    if delivery_mode not in VALID_DELIVERY_MODES:
        print(json.dumps({"ok": False, "error": f"Invalid delivery mode: {delivery_mode}"}), file=sys.stderr)
        return 1

    profile = resolve_job_profile(config, job_type)
    now = utc_now()
    pending_reviews = {role: "pending" for role in profile["roles"]}

    pr_cfg = config.get("promptRefiner") if isinstance(config.get("promptRefiner"), dict) else {}
    pr_tracks = [str(t).strip().lower() for t in (pr_cfg.get("tracks") or ["feature"]) if str(t).strip()]
    skip_refine = bool(getattr(args, "skip_refine", False))
    refine_enabled = (not skip_refine) and bool(pr_cfg.get("enabled", True)) and (job_type in pr_tracks)

    cfg_gates = config.get("gates") if isinstance(config.get("gates"), dict) else {}
    job_gates = {
        "afterRefine": bool(refine_enabled and pr_cfg.get("requireUserConfirmation", True)),
        "afterPlan": bool(cfg_gates.get("afterPlan", False)),
        "afterTasks": bool(cfg_gates.get("afterTasks", False)),
        "beforeMerge": bool(cfg_gates.get("beforeMerge", False)),
    }
    for raw_g in getattr(args, "pause_after", None) or []:
        for tok in str(raw_g).split(","):
            g = tok.strip().lower()
            if g == "refine":
                refine_enabled = True
                job_gates["afterRefine"] = True
            elif g == "plan":
                job_gates["afterPlan"] = True
            elif g == "tasks":
                job_gates["afterTasks"] = True
            elif g == "merge":
                job_gates["beforeMerge"] = True

    initial_stage = "refining" if refine_enabled else "specifying"
    initial_sdd_phase = (
        "refine"
        if refine_enabled
        else ("reproduce" if job_type == "bugfix" else ("characterize" if job_type == "refactor" else "specify"))
    )

    job = {
        "id": args.id,
        "title": args.title,
        "jobType": job_type,
        "branch": f"factory/{args.id}",
        "specDir": f"specs/{args.id}",
        "builderName": f"builder-{args.id}",
        "backlogItem": args.backlog_item or None,
        "issueRef": args.issue or None,
        "worktreePath": args.worktree_path or None,
        "deliveryMode": delivery_mode,
        "prUrl": None,
        "prStatus": None,
        "checksStatus": "pending",
        "stage": initial_stage,
        "sddPhase": initial_sdd_phase,
        "round": 0,
        "maxRounds": profile["maxRounds"],
        "reviews": pending_reviews,
        "roundHistory": [],
        "decision": "pending",
        "escalationReason": None,
        "gates": job_gates,
        "approvedGates": [],
        "stageHistory": [{"stage": initial_stage, "enteredAt": now, "exitedAt": None}],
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
    role_skills: dict[str, list[str]] = {}
    for role_key in (
        "orchestrator",
        "prompt-refiner",
        "spec-coordinator",
        "bug-investigator",
        "builder",
        "approver",
        *profile["roles"],
    ):
        role_skills[role_key] = resolve_superpowers_for_role(config, role_key)
    print(json.dumps({"ok": True, "roleSkills": role_skills, "job": job}, indent=2))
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
    base_roles, max_rounds = _resolve_job_profile_settings(job, config)
    roles = list(job.get("effectiveRoles") or base_roles)
    wt_path = job.get("worktreePath")
    branch = job.get("branch", f"factory/{args.job}")

    allowed_next = _allowed_next_stages(job, current)
    if current != target_stage and target_stage not in allowed_next:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"Illegal transition: {current} -> {target_stage}",
                    "allowed": sorted(allowed_next),
                }
            ),
            file=sys.stderr,
        )
        return 2

    # Enforce programmatic gates unless --override is explicitly provided
    if not args.override:
        # Budget cap guardrail: halt forward progression if budget exceeded
        budgets_cfg = config.get("budgets") if isinstance(config.get("budgets"), dict) else {}
        telemetry = job.get("telemetry") if isinstance(job.get("telemetry"), dict) else {}
        if (
            budgets_cfg.get("haltOnExceed", True)
            and telemetry.get("budgetExceeded") is True
            and target_stage not in ("needs-human", "cancelled")
        ):
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": (
                            f"Budget cap exceeded for job '{args.job}' "
                            f"({telemetry.get('totalTokens', 0)} tokens, ${telemetry.get('costUsd', 0.0):.4f}). "
                            f"Escalate to needs-human or pass --override after human confirmation."
                        ),
                        "telemetry": telemetry,
                    }
                ),
                file=sys.stderr,
            )
            return 2

        # Human checkpoint gates (config.gates / config.promptRefiner / --pause-after)
        cfg_gates = config.get("gates") if isinstance(config.get("gates"), dict) else {}
        job_gates = job.get("gates") if isinstance(job.get("gates"), dict) else {}
        approved_gates = set(job.get("approvedGates") or [])
        effective_after_refine = bool(job_gates.get("afterRefine"))
        effective_after_plan = bool(job_gates.get("afterPlan") or cfg_gates.get("afterPlan"))
        effective_after_tasks = bool(job_gates.get("afterTasks") or cfg_gates.get("afterTasks"))
        effective_before_merge = bool(job_gates.get("beforeMerge") or cfg_gates.get("beforeMerge"))

        if current == "refining" and target_stage not in ("refining", "needs-human", "cancelled"):
            refined = inspect_refined_request(
                target,
                args.job,
                worktree_path=wt_path,
                require_ready=True,
            )
            if not refined["valid"]:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": f"Prompt refinement gate failed: {refined['reason']}",
                            "refinedRequestValidation": refined,
                        }
                    ),
                    file=sys.stderr,
                )
                return 2
            if effective_after_refine and "refine" not in approved_gates:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": (
                                f"Human confirmation gate 'refine' is enabled. Review "
                                f"factory/jobs/{args.job}/refined-request.md with the user and run "
                                f"'board.py approve-gate --job {args.job} --gate refine' before starting Spec Kit."
                            ),
                            "pendingGate": "refine",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if target_stage == "implementing" and current != "implementing":
            if effective_after_plan and "plan" not in approved_gates:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": (
                                f"Human checkpoint gate 'plan' is enabled. Review the plan and run "
                                f"'board.py approve-gate --job {args.job} --gate plan' (or /specforge approve {args.job}) before implementing."
                            ),
                            "pendingGate": "plan",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2
            if effective_after_tasks and "tasks" not in approved_gates:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": (
                                f"Human checkpoint gate 'tasks' is enabled. Review tasks.md and run "
                                f"'board.py approve-gate --job {args.job} --gate tasks' before implementing."
                            ),
                            "pendingGate": "tasks",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "approving" and target_stage in ("merging", "pr-open"):
            if effective_before_merge and "merge" not in approved_gates:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": (
                                f"Human checkpoint gate 'merge' is enabled. Confirm via "
                                f"'board.py approve-gate --job {args.job} --gate merge' or /specforge approve {args.job}."
                            ),
                            "pendingGate": "merge",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "review" and target_stage == "approving":
            round_num = int(job.get("round") or 0)
            if round_num < 1:
                print(
                    json.dumps({"ok": False, "error": "Cannot enter approving before a review round completes"}),
                    file=sys.stderr,
                )
                return 2
            report = inspect_round(
                target,
                args.job,
                round_num,
                check_freshness=True,
                worktree_path=wt_path,
                branch=branch,
                roles_override=roles,
                max_rounds_override=max_rounds,
            )
            if not report["allPass"]:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "WAIT FOR ALL gate failed: not all reviewers returned valid, fresh PASS",
                            "validation": report,
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "review" and target_stage == "rework":
            round_num = int(job.get("round") or 0)
            if round_num >= max_rounds:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": f"Bounded rework limit ({max_rounds} rounds) reached; escalate to needs-human or pass --override",
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

        if current == "approving" and target_stage in ("merging", "pr-open"):
            dec = inspect_decision(
                target,
                args.job,
                check_freshness=True,
                worktree_path=wt_path,
                branch=branch,
            )
            if not dec["valid"] or dec["decision"] != "APPROVE":
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "Approval gate failed: decision.md must be valid, fresh, and start with APPROVE",
                            "decisionValidation": dec,
                        }
                    ),
                    file=sys.stderr,
                )
                return 2

            checks_info = _load_checks_report(target, job)
            if checks_info is not None:
                if checks_info["data"].get("ok") is not True:
                    print(
                        json.dumps(
                            {
                                "ok": False,
                                "error": "Programmatic checks gate failed: checks.json reports failing checks or guardrail violations",
                                "checks": checks_info["data"],
                            }
                        ),
                        file=sys.stderr,
                    )
                    return 2
                br = checks_info["data"].get("blastRadius")
                if isinstance(br, dict) and br.get("requiresHumanApproval") is True:
                    print(
                        json.dumps(
                            {
                                "ok": False,
                                "error": (
                                    f"Blast-radius risk gate failed: {br.get('tier', 'CRITICAL')} risk "
                                    f"({br.get('score', 0)}/100) requires explicit human approval "
                                    f"(/specforge approve {args.job} or --override)"
                                ),
                                "blastRadius": br,
                            }
                        ),
                        file=sys.stderr,
                    )
                    return 2
                job["checksStatus"] = "PASS"
                _sync_risk_from_checks(job, checks_info["data"])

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

    current_stage = job.get("stage", "")
    if not args.override and current_stage not in START_ROUND_ALLOWED_STAGES:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"Cannot start review round from stage '{current_stage}' (must be in {sorted(START_ROUND_ALLOWED_STAGES)})",
                }
            ),
            file=sys.stderr,
        )
        return 2

    config = load_factory_config(target)
    base_roles, _ = _resolve_job_profile_settings(job, config)
    checks_info = _load_checks_report(target, job)
    checks_data = checks_info["data"] if checks_info else None
    roles, auto_routed = _merge_auto_routed_roles(base_roles, checks_data, config)
    _sync_risk_from_checks(job, checks_data)

    next_round = args.round if args.round else int(job.get("round") or 0) + 1
    pending = {role: "pending" for role in roles}
    now = utc_now()

    job["stage"] = "review"
    job["round"] = next_round
    job["effectiveRoles"] = roles
    job["autoRoutedRoles"] = auto_routed
    job["reviews"] = dict(pending)
    history = job.setdefault("roundHistory", [])
    existing = next((r for r in history if r.get("round") == next_round), None)
    if existing:
        existing["reviews"] = dict(pending)
        existing["completedAt"] = None
    else:
        history.append({"round": next_round, "reviews": dict(pending), "completedAt": None})

    job_root = resolve_job_root(target, job)
    round_dir = job_root / "factory" / "jobs" / args.job / f"round-{next_round}"
    round_dir.mkdir(parents=True, exist_ok=True)

    _append_stage_history(job, "review", now)
    job["updatedAt"] = now
    save_board_atomic(board_path, board)

    review_policy = config.get("reviewPolicy", {})
    role_models: dict[str, str] = {}
    role_skills: dict[str, list[str]] = {}
    for role in roles:
        m = resolve_model_for_role(config, role)
        if m:
            role_models[role] = m
        role_skills[role] = resolve_superpowers_for_role(config, role)

    risk_tier = None
    if isinstance(checks_data, dict):
        br = checks_data.get("blastRadius")
        if isinstance(br, dict):
            raw_tier = br.get("tier") or br.get("riskTier")
            if isinstance(raw_tier, str) and raw_tier.strip():
                risk_tier = raw_tier.strip().upper()
    council_roles: list[str] = []
    if review_policy.get("councilOnCritical") and risk_tier == "CRITICAL":
        council_roles = [r for r in ("security", "code") if r in roles]

    print(
        json.dumps(
            {
                "ok": True,
                "round": next_round,
                "roundDir": str(round_dir),
                "effectiveRoles": roles,
                "autoRoutedRoles": auto_routed,
                "roleModels": role_models,
                "roleSkills": role_skills,
                "reviewPolicy": review_policy,
                "councilRoles": council_roles,
                "job": job,
            },
            indent=2,
        )
    )
    return 0


def cmd_record_round(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)
    config = load_factory_config(target)
    base_roles, max_rounds = _resolve_job_profile_settings(job, config)
    roles = list(job.get("effectiveRoles") or base_roles)

    report = inspect_round(
        target,
        args.job,
        args.round,
        check_freshness=args.check_freshness,
        worktree_path=job.get("worktreePath"),
        branch=job.get("branch", f"factory/{args.job}"),
        roles_override=roles,
        max_rounds_override=max_rounds,
    )
    if not report["complete"]:
        print(json.dumps({"ok": False, "error": "Review round incomplete or invalid", "validation": report}), file=sys.stderr)
        return 2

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
    base = args.base_branch or detect_git_info(target).get("defaultBranch") or "main"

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
    job_root = resolve_job_root(target, job)
    spec_rel = job.get("specDir", f"specs/{args.job}")
    tasks_file = job_root / spec_rel / "tasks.md"
    if not tasks_file.is_file() and job_root != target:
        tasks_file = target / spec_rel / "tasks.md"

    if tasks_file.is_file():
        for line in tasks_file.read_text(encoding="utf-8-sig").splitlines():
            m = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+", line)
            if m:
                tasks_total += 1
                if m.group(1).lower() == "x":
                    tasks_done += 1

    checks_info = _load_checks_report(target, job)
    if checks_info is not None:
        job["checksStatus"] = "PASS" if checks_info["data"].get("ok") is True else "FAIL"
        _sync_risk_from_checks(job, checks_info["data"])

    metrics = job.setdefault("metrics", {})
    metrics["commits"] = commits
    metrics["filesChanged"] = files_changed
    metrics["tasksTotal"] = tasks_total
    metrics["tasksDone"] = tasks_done
    job["updatedAt"] = utc_now()
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "baseBranch": base, "metrics": metrics}, indent=2))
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


def cmd_add_backlog(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    backlog_path = target / "factory" / "backlog.md"
    backlog_path.parent.mkdir(parents=True, exist_ok=True)

    prefixes: list[str] = []
    if args.type and args.type.strip().lower() != "feature":
        t = args.type.strip().lower()
        if t not in VALID_JOB_TYPES:
            print(json.dumps({"ok": False, "error": f"Invalid job type: {t}"}), file=sys.stderr)
            return 1
        prefixes.append(f"[{t}]")
    if args.depends and args.depends.strip():
        prefixes.append(f"[depends: {args.depends.strip()}]")

    text = " ".join(prefixes + [args.item.strip()])
    entry_line = f"- [ ] {text}\n"

    existing = backlog_path.read_text(encoding="utf-8-sig") if backlog_path.is_file() else "# Factory Backlog\n\n"
    if existing and not existing.endswith("\n"):
        existing += "\n"
    new_content = existing + entry_line

    tmp = backlog_path.with_name(backlog_path.name + ".tmp")
    tmp.write_text(new_content, encoding="utf-8")
    os.replace(tmp, backlog_path)
    print(json.dumps({"ok": True, "item": text, "backlog": str(backlog_path)}, indent=2))
    return 0


def cmd_cancel_job(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)

    if job.get("stage") == "merged":
        print(
            json.dumps({"ok": False, "error": f"Cannot cancel job '{args.job}': already merged"}),
            file=sys.stderr,
        )
        return 2

    now = utc_now()
    job["stage"] = "cancelled"
    job["escalationReason"] = args.reason.strip() if args.reason else "Cancelled by user."
    _append_stage_history(job, "cancelled", now)
    job["updatedAt"] = now
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "job": job}, indent=2))
    return 0


def cmd_record_pr(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    if args.status and args.status not in VALID_PR_STATUSES:
        print(json.dumps({"ok": False, "error": f"Invalid PR status: {args.status}"}), file=sys.stderr)
        return 1

    board_path, board = load_board(target)
    job = find_job(board, args.job)
    job["deliveryMode"] = "pr"
    job["prUrl"] = args.url.strip()
    job["prStatus"] = args.status or "open"
    job["updatedAt"] = utc_now()
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "job": job}, indent=2))
    return 0


def cmd_changelog(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    _, board = load_board(target)
    since = args.since.strip() if args.since else None

    merged_jobs = [j for j in board["jobs"] if j.get("stage") == "merged"]
    if since:
        merged_jobs = [j for j in merged_jobs if str(j.get("updatedAt") or "") >= since]

    groups = {
        "feature": ("Features", []),
        "bugfix": ("Bug Fixes", []),
        "refactor": ("Refactors", []),
        "quick": ("Quick Changes", []),
    }
    for j in merged_jobs:
        jt = j.get("jobType", "feature")
        if jt not in groups:
            jt = "feature"
        groups[jt][1].append(j)

    lines = [f"## Release Notes ({datetime.now(timezone.utc).strftime('%Y-%m-%d')})", ""]
    if not merged_jobs:
        lines.append("_No merged factory jobs found for this range._")
    else:
        for key in ("feature", "bugfix", "refactor", "quick"):
            heading, items = groups[key]
            if not items:
                continue
            lines.append(f"### {heading}")
            for j in items:
                suffix_parts = [f"`{j['id']}`"]
                if j.get("issueRef"):
                    suffix_parts.append(str(j["issueRef"]))
                if j.get("prUrl"):
                    suffix_parts.append(f"[PR]({j['prUrl']})")
                lines.append(f"- **{j['title']}** ({' · '.join(suffix_parts)})")
            lines.append("")

    markdown = "\n".join(lines).rstrip() + "\n"
    written_to = None
    if args.write:
        out_path = Path(args.write)
        if not out_path.is_absolute():
            out_path = (target / out_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        existing = out_path.read_text(encoding="utf-8-sig") if out_path.is_file() else "# Changelog\n\n"
        tmp = out_path.with_name(out_path.name + ".tmp")
        tmp.write_text(existing.rstrip() + "\n\n" + markdown, encoding="utf-8")
        os.replace(tmp, out_path)
        written_to = str(out_path)

    print(
        json.dumps(
            {"ok": True, "count": len(merged_jobs), "writtenTo": written_to, "markdown": markdown},
            indent=2,
        )
    )
    return 0


def _detect_job_checkpoint(target: Path, job: dict, default_branch: str | None, config: dict) -> dict:
    job_id = job["id"]
    job_root = resolve_job_root(target, job)
    spec_rel = job.get("specDir", f"specs/{job_id}")
    spec_dir = job_root / spec_rel
    if not spec_dir.is_dir() and job_root != target:
        spec_dir = target / spec_rel

    job_dir = job_root / "factory" / "jobs" / job_id
    if not job_dir.is_dir() and job_root != target:
        job_dir = target / "factory" / "jobs" / job_id

    branch = job.get("branch", f"factory/{job_id}")
    wt_path = job.get("worktreePath")
    roles, max_rounds = _resolve_job_profile_settings(job, config)

    if default_branch:
        rc, _ = run_git(target, "merge-base", "--is-ancestor", branch, default_branch)
        rc_ahead, ahead = run_git(target, "rev-list", "--count", f"{default_branch}..{branch}")
        if rc == 0 and rc_ahead == 0 and ahead == "0" and (job_dir / "decision.md").is_file():
            return {"detectedCheckpoint": "merged", "recommendedNextStage": "merged"}

    dec = inspect_decision(target, job_id, worktree_path=wt_path, branch=branch)
    if dec["valid"]:
        delivery = job.get("deliveryMode", "local")
        next_stage = ("pr-open" if delivery == "pr" else "merging") if dec["decision"] == "APPROVE" else "needs-human"
        return {"detectedCheckpoint": f"approving_complete_{dec['decision'].lower()}", "recommendedNextStage": next_stage}

    current_round = max(int(job.get("round") or 0), 1)
    if (job_dir / f"round-{current_round}").is_dir():
        rep = inspect_round(
            target,
            job_id,
            current_round,
            worktree_path=wt_path,
            branch=branch,
            roles_override=roles,
            max_rounds_override=max_rounds,
        )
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

    rca_file = job_dir / "rca.md"
    if job.get("jobType") == "bugfix" and rca_file.is_file() and rca_file.read_text(encoding="utf-8-sig").strip():
        return {"detectedCheckpoint": "rca_complete", "recommendedNextStage": "implementing"}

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

    refined_file = job_dir / "refined-request.md"
    if refined_file.is_file():
        refined_rep = inspect_refined_request(target, job_id, worktree_path=wt_path, require_ready=True)
        if refined_rep["valid"]:
            job_gates = job.get("gates") if isinstance(job.get("gates"), dict) else {}
            approved = set(job.get("approvedGates") or [])
            if job_gates.get("afterRefine") and "refine" not in approved:
                return {
                    "detectedCheckpoint": "refining_awaiting_confirmation",
                    "recommendedNextStage": "refining",
                    "pendingGate": "refine",
                }
            return {"detectedCheckpoint": "refining_complete", "recommendedNextStage": "specifying"}
        if job.get("stage") == "refining":
            return {
                "detectedCheckpoint": "refining_in_progress",
                "recommendedNextStage": "refining",
                "refinedRequestValidation": refined_rep,
            }

    if job.get("stage") == "refining":
        return {"detectedCheckpoint": "initialized", "recommendedNextStage": "refining"}

    return {"detectedCheckpoint": "initialized", "recommendedNextStage": "specifying"}


def cmd_generate_pr_body(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    _, board = load_board(target)
    job = find_job(board, args.job)
    config = load_factory_config(target)
    job_root = resolve_job_root(target, job)
    base_branch = args.base_branch or detect_git_info(target).get("defaultBranch") or "main"
    branch = job.get("branch", f"factory/{args.job}")
    spec_dir = job.get("specDir", f"specs/{args.job}")

    checks_info = _load_checks_report(target, job)
    checks_data = checks_info["data"] if checks_info else {}
    blast = checks_data.get("blastRadius") if isinstance(checks_data, dict) else None
    if not isinstance(blast, dict):
        blast = analyze_blast_radius(job_root, base_branch, branch, config=config)

    trace = checks_data.get("traceability") if isinstance(checks_data, dict) else None
    if not isinstance(trace, dict):
        trace = build_traceability_matrix(job_root, args.job, base_branch, branch, spec_dir_rel=spec_dir)

    lines = [
        f"# {job.get('title', args.job)}",
        "",
        f"- **Job ID**: `{job['id']}`",
        f"- **Track**: `{job.get('jobType', 'feature')}`",
        f"- **Branch**: `{branch}` -> `{base_branch}`",
    ]
    if job.get("issueRef"):
        lines.append(f"- **Issue**: Closes {job['issueRef']}")

    # Include concise refined-request / request context if available
    summary_line: str | None = None
    ref_file = job_root / "factory" / "jobs" / args.job / "refined-request.md"
    if not ref_file.is_file() and job_root != target:
        ref_file = target / "factory" / "jobs" / args.job / "refined-request.md"
    if ref_file.is_file():
        in_prompt = False
        for ln in ref_file.read_text(encoding="utf-8-sig").splitlines():
            st = ln.strip()
            if st.lower().startswith("## enhanced feature prompt"):
                in_prompt = True
                continue
            if in_prompt:
                if st.startswith("## "):
                    break
                if st:
                    summary_line = st[:300]
                    break
    if not summary_line:
        req_file = job_root / "factory" / "jobs" / args.job / "request.md"
        if not req_file.is_file() and job_root != target:
            req_file = target / "factory" / "jobs" / args.job / "request.md"
        if req_file.is_file():
            req_lines = [ln.strip() for ln in req_file.read_text(encoding="utf-8-sig").splitlines() if ln.strip() and not ln.startswith("#")]
            if req_lines:
                summary_line = req_lines[0][:300]
    if summary_line:
        lines.extend(["", "## Summary", "", summary_line])

    # Blast-Radius Impact & Auto-Role Routing
    lines.extend(render_blast_radius_markdown(blast))

    # Spec-to-Code Traceability Matrix
    lines.extend(render_traceability_markdown(trace))

    # Programmatic Checks & Guardrails
    lines.extend(["", "## Verification & Guardrails", ""])
    if isinstance(checks_data, dict) and checks_data:
        verdict = "PASS" if checks_data.get("ok") else "FAIL"
        lines.append(f"- **Overall Checks**: **`{verdict}`**")
        for c in checks_data.get("checks", []):
            st = "PASS" if c.get("passed") else "FAIL"
            lines.append(f"  - `{c.get('name')}`: **{st}** (`{c.get('durationMs', 0)}ms`) — `{c.get('command')}`")
        sec_n = len(checks_data.get("secretFindings", []))
        prot_n = len(checks_data.get("protectedPathHits", []))
        mc = checks_data.get("mergeCheck", {})
        lines.append(f"- **Secrets Scan**: {'PASS (0 findings)' if sec_n == 0 else f'FAIL ({sec_n} finding(s))'}")
        lines.append(f"- **Protected Paths**: {'PASS' if prot_n == 0 else f'ESCALATE ({prot_n} path(s))'}")
        lines.append(f"- **Merge Dry-Run**: {'CONFLICT' if mc.get('hasConflict') else 'PASS'}")
    else:
        lines.append("_No `checks.json` recorded yet._")

    # Parallel Review Verdicts
    reviews = job.get("reviews") or {}
    auto_set = set(job.get("autoRoutedRoles") or [])
    if reviews:
        lines.extend(["", f"## Parallel Review Verdicts (Round {job.get('round', 0)})", ""])
        lines.append("| Role | Source | Verdict |")
        lines.append("|---|---|---|")
        for role, verdict in reviews.items():
            src = "auto-routed" if role in auto_set else "profile"
            lines.append(f"| `{role}` | {src} | **{verdict}** |")

    # Rollback Notes
    lines.extend(["", "## Rollback Plan", ""])
    lines.append(f"- Revert merge commit cleanly: `git revert -m 1 <merge-commit-sha>`")
    if "data" in (blast.get("autoRoutedRoles") or []):
        lines.append("- **Data / Schema Warning**: This PR modifies database/migration files — verify down-migration or expand-contract rollback steps before reverting.")

    content = "\n".join(lines).strip() + "\n"
    out_path = Path(args.output) if args.output else (job_root / "factory" / "jobs" / args.job / "pr-body.md")
    if not out_path.is_absolute():
        out_path = (target / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, out_path)

    print(
        json.dumps(
            {
                "ok": True,
                "path": str(out_path),
                "riskTier": blast.get("tier", "LOW"),
                "riskScore": blast.get("score", 0),
                "traceabilityCoveragePct": trace.get("summary", {}).get("coveragePct", 0),
            },
            indent=2,
        )
    )
    return 0


def cmd_approve_gate(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)
    gate = args.gate.strip().lower()
    if gate not in ("refine", "plan", "tasks", "merge"):
        print(json.dumps({"ok": False, "error": f"Invalid gate '{gate}'; expected refine|plan|tasks|merge"}), file=sys.stderr)
        return 1

    now = utc_now()
    approved = job.setdefault("approvedGates", [])
    if gate not in approved:
        approved.append(gate)
    job.setdefault("gateHistory", []).append(
        {"gate": gate, "approvedAt": now, "note": args.note or None}
    )
    if job.get("stage") == "needs-human" and job.get("escalationReason") and gate in job["escalationReason"].lower():
        job["escalationReason"] = None
    job["updatedAt"] = now
    save_board_atomic(board_path, board)
    print(json.dumps({"ok": True, "jobId": job["id"], "gate": gate, "approvedGates": approved}, indent=2))
    return 0


def cmd_record_usage(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    board_path, board = load_board(target)
    job = find_job(board, args.job)
    config = load_factory_config(target)
    budgets = config.get("budgets") if isinstance(config.get("budgets"), dict) else {}

    t_in = max(0, int(args.tokens_in or 0))
    t_out = max(0, int(args.tokens_out or 0))
    cost = max(0.0, float(args.cost_usd or 0.0))
    stage_key = (args.stage or job.get("stage") or "unknown").strip().lower()

    tel = job.setdefault(
        "telemetry",
        {
            "tokensIn": 0,
            "tokensOut": 0,
            "totalTokens": 0,
            "costUsd": 0.0,
            "byStage": {},
            "budgetPct": None,
            "budgetWarning": False,
            "budgetExceeded": False,
        },
    )
    tel["tokensIn"] = int(tel.get("tokensIn", 0)) + t_in
    tel["tokensOut"] = int(tel.get("tokensOut", 0)) + t_out
    tel["totalTokens"] = tel["tokensIn"] + tel["tokensOut"]
    tel["costUsd"] = round(float(tel.get("costUsd", 0.0)) + cost, 4)

    by_stage = tel.setdefault("byStage", {})
    st_entry = by_stage.setdefault(stage_key, {"tokens": 0, "costUsd": 0.0})
    st_entry["tokens"] = int(st_entry.get("tokens", 0)) + t_in + t_out
    st_entry["costUsd"] = round(float(st_entry.get("costUsd", 0.0)) + cost, 4)

    max_tok = budgets.get("maxTokensPerJob")
    max_cost = budgets.get("maxCostUsdPerJob")
    warn_pct = int(budgets.get("warnAtPct") or 80)

    pcts: list[float] = []
    exceeded = False
    if isinstance(max_tok, int) and max_tok > 0:
        pcts.append((tel["totalTokens"] / max_tok) * 100.0)
        if tel["totalTokens"] > max_tok:
            exceeded = True
    if isinstance(max_cost, (int, float)) and max_cost > 0:
        pcts.append((tel["costUsd"] / float(max_cost)) * 100.0)
        if tel["costUsd"] > float(max_cost):
            exceeded = True

    budget_pct = round(max(pcts), 1) if pcts else None
    tel["budgetPct"] = budget_pct
    tel["budgetExceeded"] = exceeded
    tel["budgetWarning"] = bool(budget_pct is not None and budget_pct >= warn_pct)

    job["updatedAt"] = utc_now()
    save_board_atomic(board_path, board)
    print(
        json.dumps(
            {
                "ok": True,
                "jobId": job["id"],
                "telemetry": tel,
                "budgetWarning": tel["budgetWarning"],
                "budgetExceeded": tel["budgetExceeded"],
            },
            indent=2,
        )
    )
    return 0


def cmd_recover(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    _, board = load_board(target)
    config = load_factory_config(target)
    default_branch = detect_git_info(target).get("defaultBranch")

    jobs = board["jobs"]
    if args.job:
        jobs = [find_job(board, args.job)]
    else:
        jobs = [j for j in jobs if j.get("stage") not in ("merged", "needs-human", "cancelled")]

    reports = []
    for job in jobs:
        cp = _detect_job_checkpoint(target, job, default_branch, config)
        reports.append(
            {
                "id": job["id"],
                "jobType": job.get("jobType", "feature"),
                "boardStage": job.get("stage"),
                "branch": job.get("branch"),
                "worktreePath": job.get("worktreePath"),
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
    p_create.add_argument("--type", default="feature", choices=sorted(VALID_JOB_TYPES))
    p_create.add_argument("--backlog-item")
    p_create.add_argument("--issue")
    p_create.add_argument("--worktree-path")
    p_create.add_argument("--delivery-mode", choices=sorted(VALID_DELIVERY_MODES))
    p_create.add_argument(
        "--pause-after",
        action="append",
        default=[],
        help="Enable human checkpoint gate(s): refine, plan, tasks, merge (repeatable or comma-separated).",
    )
    p_create.add_argument(
        "--skip-refine",
        action="store_true",
        help="Bypass the pre-Spec-Kit prompt-refiner stage and start directly in specifying.",
    )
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
    p_start.add_argument("--override", action="store_true", help="Allow starting review outside standard stages.")
    p_start.set_defaults(func=cmd_start_round)

    p_rec = sub.add_parser("record-round", help="Validate WAIT FOR ALL barrier and record verdicts.")
    p_rec.add_argument("--target", default=".")
    p_rec.add_argument("--job", required=True)
    p_rec.add_argument("--round", type=int, required=True)
    p_rec.add_argument("--check-freshness", action="store_true")
    p_rec.set_defaults(func=cmd_record_round)

    p_met = sub.add_parser("update-metrics", help="Refresh commit, diff, checks, and tasks.md progress metrics.")
    p_met.add_argument("--target", default=".")
    p_met.add_argument("--job", required=True)
    p_met.add_argument("--base-branch")
    p_met.set_defaults(func=cmd_update_metrics)

    p_bl = sub.add_parser("complete-backlog", help="Mark matching backlog item [x] after merge.")
    p_bl.add_argument("--target", default=".")
    p_bl.add_argument("--job", required=True)
    p_bl.set_defaults(func=cmd_complete_backlog)

    p_add_bl = sub.add_parser("add-backlog", help="Atomically append a new item to factory/backlog.md.")
    p_add_bl.add_argument("--target", default=".")
    p_add_bl.add_argument("--item", required=True)
    p_add_bl.add_argument("--type", default="feature", choices=sorted(VALID_JOB_TYPES))
    p_add_bl.add_argument("--depends")
    p_add_bl.set_defaults(func=cmd_add_backlog)

    p_cancel = sub.add_parser("cancel-job", help="Cancel a non-merged job cleanly.")
    p_cancel.add_argument("--target", default=".")
    p_cancel.add_argument("--job", required=True)
    p_cancel.add_argument("--reason", default="Cancelled by user.")
    p_cancel.set_defaults(func=cmd_cancel_job)

    p_pr = sub.add_parser("record-pr", help="Record pull request URL and CI status for a job.")
    p_pr.add_argument("--target", default=".")
    p_pr.add_argument("--job", required=True)
    p_pr.add_argument("--url", required=True)
    p_pr.add_argument("--status", default="open", choices=sorted(VALID_PR_STATUSES))
    p_pr.set_defaults(func=cmd_record_pr)

    p_pr_body = sub.add_parser("generate-pr-body", help="Generate pr-body.md with Blast-Radius Impact & Spec-to-Code Traceability Matrix.")
    p_pr_body.add_argument("--target", default=".")
    p_pr_body.add_argument("--job", required=True)
    p_pr_body.add_argument("--base-branch")
    p_pr_body.add_argument("--output", help="Optional custom output path (default: factory/jobs/<job-id>/pr-body.md).")
    p_pr_body.set_defaults(func=cmd_generate_pr_body)

    p_gate = sub.add_parser("approve-gate", help="Approve a configured human checkpoint gate (refine|plan|tasks|merge).")
    p_gate.add_argument("--target", default=".")
    p_gate.add_argument("--job", required=True)
    p_gate.add_argument("--gate", required=True, choices=["refine", "plan", "tasks", "merge"])
    p_gate.add_argument("--note", help="Optional human approval note.")
    p_gate.set_defaults(func=cmd_approve_gate)

    p_usage = sub.add_parser("record-usage", help="Accumulate token & USD cost telemetry and evaluate budget caps.")
    p_usage.add_argument("--target", default=".")
    p_usage.add_argument("--job", required=True)
    p_usage.add_argument("--tokens-in", type=int, default=0)
    p_usage.add_argument("--tokens-out", type=int, default=0)
    p_usage.add_argument("--cost-usd", type=float, default=0.0)
    p_usage.add_argument("--stage", help="Stage name to attribute usage to (defaults to current job stage).")
    p_usage.add_argument("--role", help="Optional role name for auditability.")
    p_usage.set_defaults(func=cmd_record_usage)

    p_cl = sub.add_parser("changelog", help="Generate Markdown release notes from merged jobs.")
    p_cl.add_argument("--target", default=".")
    p_cl.add_argument("--since")
    p_cl.add_argument("--write")
    p_cl.set_defaults(func=cmd_changelog)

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
