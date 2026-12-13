#!/usr/bin/env python3
"""Enforce the WAIT FOR ALL parallel review barrier and decision gate validation.

Checks all configured review files in factory/jobs/<job-id>/round-<round>/:
  Default roles: security, ux, ui, code (overridable via factory/config.json or --roles)

Verifies each file:
  - Exists and is non-empty
  - First non-blank line is strictly:
      VERDICT: PASS   |   VERDICT: PASS (N/A)   |   VERDICT: CHANGES
  - Contains required anti-rubber-stamp sections:
      ## Summary, ## Evidence & File References, ## Final Verdict
  - Final Verdict section explicitly states VERDICT: PASS|CHANGES and agrees with line 1
  - (Optional --check-freshness) File mtime is not strictly older than the latest code commit
    on the job branch (or HEAD if no feature branch ref exists)

Also supports --validate-decision (with optional --check-freshness) to verify decision.md.

Exit codes:
  0 -> Barrier / decision gate satisfied
  2 -> Incomplete, stale, or invalid artifact(s)
  1 -> Usage or filesystem error
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import load_factory_config  # noqa: E402

VERDICT_RE = re.compile(r"^VERDICT:\s*(PASS|CHANGES)(\s*\(N/A\))?\s*$")
DECISION_RE = re.compile(r"^(APPROVE|ESCALATE)\s*$")
REFINED_STATUS_RE = re.compile(r"^STATUS:\s*(READY|NEEDS_CONFIRMATION)\s*$")
FINAL_VERDICT_RE = re.compile(r"VERDICT:\s*(PASS|CHANGES)")

FALSIFICATION_PLACEHOLDER_PREFIX_RE = re.compile(
    r"^(?:tbd|n/?a|none|todo|nothing|pass|ok)\b", re.IGNORECASE
)
TOP_LEVEL_BULLET_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+(.+)$")
WORD_RE = re.compile(r"[A-Za-z0-9]{2,}")


def count_falsification_hypotheses(section_body: str) -> int:
    """Count distinct, meaningful, top-level hypotheses under ## Falsification Checks."""
    if not section_body:
        return 0
    seen: set[str] = set()
    for line in section_body.splitlines():
        m = TOP_LEVEL_BULLET_RE.match(line)
        if not m:
            continue
        text = m.group(1).strip().strip("`*_ .:-")
        if not text or len(text) < 10:
            continue
        if FALSIFICATION_PLACEHOLDER_PREFIX_RE.match(text):
            continue
        words = WORD_RE.findall(text)
        if len(words) < 2:
            continue
        norm_key = " ".join(w.lower() for w in words)
        seen.add(norm_key)
    return len(seen)


def _load_job_risk_tier(artifact_root: Path, target: Path, job_id: str) -> str | None:
    for root in (artifact_root, target):
        checks_path = root / "factory" / "jobs" / job_id / "checks.json"
        if checks_path.is_file():
            try:
                data = json.loads(checks_path.read_text(encoding="utf-8-sig"))
                br = data.get("blastRadius")
                if isinstance(br, dict):
                    tier = br.get("tier") or br.get("riskTier")
                    if isinstance(tier, str) and tier.strip():
                        return tier.strip().upper()
            except (OSError, json.JSONDecodeError):
                pass
    return None

REQUIRED_REVIEW_SECTIONS = (
    "summary",
    "evidence & file references",
    "final verdict",
)

REQUIRED_DECISION_SECTIONS = (
    "rationale",
    "verification evidence",
    "recommended next action",
)

REQUIRED_REFINED_REQUEST_SECTIONS = (
    "enhanced feature prompt",
    "cases & edge-case coverage",
    "acceptance criteria",
    "non-goals & constraints",
    "user confirmation",
)

REFINED_PLACEHOLDER_RE = re.compile(r"^(?:tbd|todo|n/?a|none|pending|\.\.\.|-)\s*$", re.IGNORECASE)


def _extract_sections(lines: list[str]) -> dict[str, str]:
    """Parse level-2 Markdown sections into {lowercase_heading: body_text}."""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1).strip().lower()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def _first_non_blank_line(lines: list[str]) -> str:
    for line in lines:
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _resolve_artifact_root(target: Path, worktree_path: str | None) -> Path:
    if worktree_path:
        wt = Path(worktree_path)
        if not wt.is_absolute():
            wt = (target / wt).resolve()
        if wt.is_dir():
            return wt
    return target


def _git_ref_exists(repo_dir: Path, ref: str) -> bool:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", ref],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except FileNotFoundError:
        return False


def _latest_code_commit_epoch(
    target: Path,
    branch: str | None = None,
    worktree_path: str | None = None,
) -> int | None:
    """Return Unix timestamp of latest commit touching files outside factory/jobs/."""
    git_cwd = _resolve_artifact_root(target, worktree_path)
    cmd = ["git", "log", "-1", "--format=%ct"]
    if branch and _git_ref_exists(git_cwd, branch):
        cmd.append(branch)
    cmd.extend(["--", ".", ":(exclude)factory/jobs"])
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(git_cwd),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            return int(proc.stdout.strip())
    except FileNotFoundError:
        pass
    return None


def inspect_round(
    target: Path,
    job_id: str,
    round_num: int,
    check_freshness: bool = False,
    worktree_path: str | None = None,
    branch: str | None = None,
    roles_override: list[str] | None = None,
    max_rounds_override: int | None = None,
    require_falsification: bool | None = None,
) -> dict:
    config = load_factory_config(target)
    roles: list[str] = list(roles_override) if roles_override else list(config["roles"])
    max_rounds: int = int(max_rounds_override) if max_rounds_override else int(config["maxRounds"])
    review_policy = config.get("reviewPolicy", {})
    min_hypotheses = int(review_policy.get("minFalsificationHypotheses") or 2)

    artifact_root = _resolve_artifact_root(target, worktree_path)
    risk_tier = _load_job_risk_tier(artifact_root, target, job_id)
    if require_falsification is not None:
        falsification_required = bool(require_falsification)
    else:
        falsification_required = bool(review_policy.get("requireFalsificationHypotheses", False)) or (
            bool(review_policy.get("requireFalsificationOnHighRisk", True))
            and risk_tier in ("HIGH", "CRITICAL")
        )
    round_dir = artifact_root / "factory" / "jobs" / job_id / f"round-{round_num}"
    if not round_dir.is_dir() and artifact_root != target:
        fallback_dir = target / "factory" / "jobs" / job_id / f"round-{round_num}"
        if fallback_dir.is_dir():
            round_dir = fallback_dir

    verdicts: dict[str, str] = {}
    missing: list[str] = []
    invalid: list[dict] = []
    stale: list[str] = []

    effective_branch = branch or f"factory/{job_id}"
    latest_commit_ts = (
        _latest_code_commit_epoch(target, branch=effective_branch, worktree_path=worktree_path)
        if check_freshness
        else None
    )

    for role in roles:
        review_file = round_dir / f"review-{role}.md"
        if not review_file.is_file():
            missing.append(role)
            verdicts[role] = "pending"
            continue

        content = review_file.read_text(encoding="utf-8-sig")
        lines = content.splitlines()
        first_line = _first_non_blank_line(lines)
        match = VERDICT_RE.match(first_line)
        if not match:
            invalid.append(
                {
                    "role": role,
                    "file": str(review_file),
                    "firstLine": first_line,
                    "reason": "First non-blank line must be 'VERDICT: PASS', 'VERDICT: PASS (N/A)', or 'VERDICT: CHANGES'",
                }
            )
            verdicts[role] = "invalid"
            continue

        verdict = match.group(1)
        is_na = bool(match.group(2))
        sections = _extract_sections(lines)
        missing_sections = [
            sec for sec in REQUIRED_REVIEW_SECTIONS if not sections.get(sec)
        ]
        if missing_sections:
            invalid.append(
                {
                    "role": role,
                    "file": str(review_file),
                    "firstLine": first_line,
                    "reason": (
                        "Incomplete review body (anti-rubber-stamp check failed); "
                        f"missing non-empty sections: {', '.join(missing_sections)}"
                    ),
                }
            )
            verdicts[role] = "invalid"
            continue

        final_body = sections.get("final verdict", "")
        final_match = FINAL_VERDICT_RE.search(final_body)
        if not final_match:
            invalid.append(
                {
                    "role": role,
                    "file": str(review_file),
                    "firstLine": first_line,
                    "reason": "## Final Verdict must explicitly state 'VERDICT: PASS' or 'VERDICT: CHANGES'",
                }
            )
            verdicts[role] = "invalid"
            continue

        if final_match.group(1) != verdict:
            invalid.append(
                {
                    "role": role,
                    "file": str(review_file),
                    "firstLine": first_line,
                    "reason": (
                        f"Verdict mismatch: line 1 is '{verdict}' but ## Final Verdict states '{final_match.group(1)}'"
                    ),
                }
            )
            verdicts[role] = "invalid"
            continue

        if falsification_required and verdict == "PASS" and not is_na:
            fals_body = sections.get("falsification checks", "")
            hyp_count = count_falsification_hypotheses(fals_body)
            if hyp_count < min_hypotheses:
                invalid.append(
                    {
                        "role": role,
                        "file": str(review_file),
                        "firstLine": first_line,
                        "reason": (
                            f"Falsification-first review barrier failed: '## Falsification Checks' must list "
                            f"at least {min_hypotheses} concrete failure hypotheses tested (found {hyp_count})"
                        ),
                    }
                )
                verdicts[role] = "invalid"
                continue

        if latest_commit_ts is not None:
            file_mtime = review_file.stat().st_mtime
            if file_mtime < latest_commit_ts - 2:
                stale.append(role)

        verdicts[role] = verdict

    complete = len(missing) == 0 and len(invalid) == 0 and len(stale) == 0
    all_pass = complete and all(v == "PASS" for v in verdicts.values())
    failing_roles = [r for r, v in verdicts.items() if v == "CHANGES"]

    next_action = "wait"
    if complete:
        if all_pass:
            next_action = "invoke_approver"
        elif round_num < max_rounds:
            next_action = "initiate_rework"
        else:
            next_action = "escalate_needs_human"

    return {
        "jobId": job_id,
        "round": round_num,
        "maxRounds": max_rounds,
        "roles": roles,
        "roundDir": str(round_dir),
        "complete": complete,
        "allPass": all_pass,
        "verdicts": verdicts,
        "failingRoles": failing_roles,
        "missing": missing,
        "invalid": invalid,
        "stale": stale,
        "falsificationRequired": falsification_required,
        "riskTier": risk_tier,
        "nextAction": next_action,
    }


AC_STATUS_RE = re.compile(r"^(SATISFIED|PARTIAL|UNMET)$", re.IGNORECASE)
_MD_DECORATION_RE = re.compile(r"^[\s*_`]+|[\s*_`]+$")


def _clean_cell(val: str) -> str:
    return _MD_DECORATION_RE.sub("", val.strip())


def parse_ac_satisfaction_table(section_body: str) -> dict:
    """Parse Markdown table rows from ## Acceptance Criteria Satisfaction."""
    raw_table_rows: list[tuple[bool, list[str]]] = []
    for raw_line in section_body.splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        cells = [_clean_cell(c) for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        is_sep = all(re.fullmatch(r"[:\-\s]+", c) for c in cells if c)
        raw_table_rows.append((is_sep, cells))

    # Identify header rows (any row immediately preceding a |---| separator row)
    header_indices: set[int] = set()
    for idx, (is_sep, _cells) in enumerate(raw_table_rows):
        if is_sep and idx > 0:
            header_indices.add(idx - 1)

    rows: list[dict] = []
    invalid_rows = 0
    for idx, (is_sep, cells) in enumerate(raw_table_rows):
        if is_sep or idx in header_indices:
            continue
        first_norm = cells[0].lower()
        if first_norm in ("ac", "id", "ac id", "ac-id", "criterion", "criteria"):
            continue
        status_cell = cells[-1]
        status_match = AC_STATUS_RE.fullmatch(status_cell)
        if not status_match:
            invalid_rows += 1
            continue
        status = status_match.group(1).upper()
        rows.append(
            {
                "id": cells[0],
                "requirement": cells[1] if len(cells) > 2 else "",
                "evidence": cells[2] if len(cells) > 3 else "",
                "status": status,
            }
        )

    satisfied = sum(1 for r in rows if r["status"] == "SATISFIED")
    partial = sum(1 for r in rows if r["status"] == "PARTIAL")
    unmet = sum(1 for r in rows if r["status"] == "UNMET")
    total = len(rows)
    score_pct = round(100.0 * (satisfied + 0.5 * partial) / total, 1) if total > 0 else None
    return {
        "rows": rows,
        "satisfied": satisfied,
        "partial": partial,
        "unmet": unmet,
        "invalidRows": invalid_rows,
        "scorePct": score_pct,
    }


def inspect_decision(
    target: Path,
    job_id: str,
    check_freshness: bool = False,
    worktree_path: str | None = None,
    branch: str | None = None,
    require_ac_satisfaction: bool | None = None,
) -> dict:
    artifact_root = _resolve_artifact_root(target, worktree_path)
    decision_file = artifact_root / "factory" / "jobs" / job_id / "decision.md"
    if not decision_file.is_file() and artifact_root != target:
        fallback = target / "factory" / "jobs" / job_id / "decision.md"
        if fallback.is_file():
            decision_file = fallback

    if not decision_file.is_file():
        return {
            "jobId": job_id,
            "file": str(decision_file),
            "valid": False,
            "stale": False,
            "decision": None,
            "reason": "decision.md does not exist",
        }

    content = decision_file.read_text(encoding="utf-8-sig")
    lines = content.splitlines()
    first_line = _first_non_blank_line(lines)
    match = DECISION_RE.match(first_line)
    if not match:
        return {
            "jobId": job_id,
            "file": str(decision_file),
            "valid": False,
            "stale": False,
            "decision": None,
            "firstLine": first_line,
            "reason": "First non-blank line must be strictly 'APPROVE' or 'ESCALATE'",
        }

    decision = match.group(1)
    sections = _extract_sections(lines)
    missing_sections = [
        sec for sec in REQUIRED_DECISION_SECTIONS if not sections.get(sec)
    ]
    if missing_sections:
        return {
            "jobId": job_id,
            "file": str(decision_file),
            "valid": False,
            "stale": False,
            "decision": decision,
            "reason": f"decision.md missing required non-empty sections: {', '.join(missing_sections)}",
        }

    cfg = load_factory_config(target)
    enforce_ac = (
        bool(require_ac_satisfaction)
        if require_ac_satisfaction is not None
        else bool(cfg.get("verification", {}).get("requireAcSatisfaction", False))
    )
    ac_body = sections.get("acceptance criteria satisfaction", "")
    ac_report = parse_ac_satisfaction_table(ac_body) if ac_body else None

    if decision == "APPROVE":
        if enforce_ac and (ac_report is None or len(ac_report["rows"]) == 0):
            return {
                "jobId": job_id,
                "file": str(decision_file),
                "valid": False,
                "stale": False,
                "decision": decision,
                "acSatisfaction": ac_report,
                "reason": (
                    "decision.md APPROVE requires a non-empty '## Acceptance Criteria Satisfaction' table "
                    "(verification.requireAcSatisfaction=true)"
                ),
            }
        if ac_report is not None and ac_report.get("invalidRows", 0) > 0:
            return {
                "jobId": job_id,
                "file": str(decision_file),
                "valid": False,
                "stale": False,
                "decision": decision,
                "acSatisfaction": ac_report,
                "reason": (
                    f"decision.md contains {ac_report['invalidRows']} invalid AC Satisfaction status row(s); "
                    "each row must be strictly SATISFIED, PARTIAL, or UNMET"
                ),
            }
        if ac_report is not None and ac_report["unmet"] > 0:
            return {
                "jobId": job_id,
                "file": str(decision_file),
                "valid": False,
                "stale": False,
                "decision": decision,
                "acSatisfaction": ac_report,
                "reason": (
                    f"decision.md cannot APPROVE with {ac_report['unmet']} UNMET acceptance criterion(a)"
                ),
            }

    if check_freshness:
        effective_branch = branch or f"factory/{job_id}"
        latest_commit_ts = _latest_code_commit_epoch(
            target, branch=effective_branch, worktree_path=worktree_path
        )
        if latest_commit_ts is not None and decision_file.stat().st_mtime < latest_commit_ts - 2:
            return {
                "jobId": job_id,
                "file": str(decision_file),
                "valid": False,
                "stale": True,
                "decision": decision,
                "acSatisfaction": ac_report,
                "reason": "decision.md is stale (older than latest code commit on feature branch)",
            }

    return {
        "jobId": job_id,
        "file": str(decision_file),
        "valid": True,
        "stale": False,
        "decision": decision,
        "acSatisfaction": ac_report,
        "reason": None,
    }


def inspect_refined_request(
    target: Path,
    job_id: str,
    worktree_path: str | None = None,
    require_ready: bool = True,
) -> dict:
    """Validate factory/jobs/<job-id>/refined-request.md produced by prompt-refiner."""
    artifact_root = _resolve_artifact_root(target, worktree_path)
    refined_file = artifact_root / "factory" / "jobs" / job_id / "refined-request.md"
    if not refined_file.is_file() and artifact_root != target:
        fallback = target / "factory" / "jobs" / job_id / "refined-request.md"
        if fallback.is_file():
            refined_file = fallback

    if not refined_file.is_file():
        return {
            "jobId": job_id,
            "file": str(refined_file),
            "valid": False,
            "status": None,
            "missingSections": list(REQUIRED_REFINED_REQUEST_SECTIONS),
            "reason": (
                "Missing factory/jobs/<job-id>/refined-request.md; run prompt-refiner to review "
                "the feature, cover edge cases, and confirm with the user before starting Spec Kit."
            ),
        }

    text = refined_file.read_text(encoding="utf-8-sig")
    if not text.strip():
        return {
            "jobId": job_id,
            "file": str(refined_file),
            "valid": False,
            "status": None,
            "missingSections": list(REQUIRED_REFINED_REQUEST_SECTIONS),
            "reason": "refined-request.md is empty",
        }

    lines = text.splitlines()
    first_line = _first_non_blank_line(lines)
    m = REFINED_STATUS_RE.match(first_line)
    if not m:
        return {
            "jobId": job_id,
            "file": str(refined_file),
            "valid": False,
            "status": None,
            "missingSections": [],
            "reason": (
                f"Invalid line-1 status in refined-request.md: {first_line!r} "
                "(expected 'STATUS: READY' or 'STATUS: NEEDS_CONFIRMATION')"
            ),
        }
    status = m.group(1)

    sections = _extract_sections(lines)
    missing: list[str] = []
    for sec in REQUIRED_REFINED_REQUEST_SECTIONS:
        body = sections.get(sec, "").strip()
        if not body or REFINED_PLACEHOLDER_RE.match(body):
            missing.append(sec)

    if missing:
        return {
            "jobId": job_id,
            "file": str(refined_file),
            "valid": False,
            "status": status,
            "missingSections": missing,
            "reason": f"refined-request.md missing or placeholder section(s): {', '.join(missing)}",
        }

    if require_ready and status != "READY":
        return {
            "jobId": job_id,
            "file": str(refined_file),
            "valid": False,
            "status": status,
            "missingSections": [],
            "reason": (
                "refined-request.md is awaiting user confirmation (STATUS: NEEDS_CONFIRMATION); "
                "confirm scope/edge cases with the user and update line 1 to 'STATUS: READY' before starting Spec Kit."
            ),
        }

    return {
        "jobId": job_id,
        "file": str(refined_file),
        "valid": True,
        "status": status,
        "missingSections": [],
        "reason": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify the WAIT FOR ALL parallel review barrier or approver decision gate."
    )
    parser.add_argument("--job", required=True, help="Factory job ID (e.g. 001-rate-limiting)")
    parser.add_argument("--round", type=int, help="Review round number (required unless --validate-decision)")
    parser.add_argument("--target", default=".", help="Target repository root (default: .)")
    parser.add_argument("--worktree-path", help="Optional active worktree directory path for this job.")
    parser.add_argument("--branch", help="Optional Git branch ref for freshness checking (default: factory/<job-id>).")
    parser.add_argument("--roles", help="Optional comma-separated role list overriding config.json.")
    parser.add_argument(
        "--check-freshness",
        action="store_true",
        help="Fail if any review or decision file is older than the latest code commit.",
    )
    parser.add_argument(
        "--validate-decision",
        action="store_true",
        help="Validate factory/jobs/<job-id>/decision.md instead of a review round.",
    )
    parser.add_argument(
        "--validate-refined-request",
        action="store_true",
        help="Validate factory/jobs/<job-id>/refined-request.md produced by prompt-refiner.",
    )
    parser.add_argument(
        "--require-ac-satisfaction",
        action="store_true",
        help="Require a populated ## Acceptance Criteria Satisfaction table with zero UNMET rows for APPROVE.",
    )
    parser.add_argument(
        "--require-falsification",
        action="store_true",
        help="Require ## Falsification Checks with concrete hypotheses on PASS reviews.",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()
    roles_override = (
        [r.strip().lower() for r in args.roles.split(",") if r.strip()]
        if args.roles
        else None
    )

    if args.validate_refined_request:
        report = inspect_refined_request(
            target,
            args.job,
            worktree_path=args.worktree_path,
            require_ready=True,
        )
        print(json.dumps(report, indent=2))
        return 0 if report["valid"] else 2

    if args.validate_decision:
        report = inspect_decision(
            target,
            args.job,
            check_freshness=args.check_freshness,
            worktree_path=args.worktree_path,
            branch=args.branch,
            require_ac_satisfaction=True if args.require_ac_satisfaction else None,
        )
        print(json.dumps(report, indent=2))
        return 0 if report["valid"] else 2

    if args.round is None or args.round < 1:
        print(json.dumps({"error": "--round (>= 1) is required unless --validate-decision is set"}), file=sys.stderr)
        return 1

    report = inspect_round(
        target,
        args.job,
        args.round,
        check_freshness=args.check_freshness,
        worktree_path=args.worktree_path,
        branch=args.branch,
        roles_override=roles_override,
        require_falsification=True if args.require_falsification else None,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["complete"] else 2


if __name__ == "__main__":
    sys.exit(main())
