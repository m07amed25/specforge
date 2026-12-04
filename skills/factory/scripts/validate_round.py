#!/usr/bin/env python3
"""Enforce the WAIT FOR ALL parallel review barrier and decision gate validation.

Checks all configured review files in factory/jobs/<job-id>/round-<round>/:
  Default roles: security, ux, ui, code (overridable via factory/config.json)

Verifies each file:
  - Exists and is non-empty
  - First non-blank line is strictly:
      VERDICT: PASS   |   VERDICT: PASS (N/A)   |   VERDICT: CHANGES
  - Contains required anti-rubber-stamp sections:
      ## Summary, ## Evidence & File References, ## Final Verdict
  - Final Verdict section agrees with line 1 verdict
  - (Optional --check-freshness) File mtime is not strictly older than the latest code commit

Also supports --validate-decision to verify factory/jobs/<job-id>/decision.md.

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

VERDICT_RE = re.compile(r"^VERDICT:\s*(PASS|CHANGES)(?:\s*\(N/A\))?\s*$")
DECISION_RE = re.compile(r"^(APPROVE|ESCALATE)\s*$")
FINAL_VERDICT_RE = re.compile(r"VERDICT:\s*(PASS|CHANGES)")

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


def _latest_code_commit_epoch(target: Path) -> int | None:
    """Return Unix timestamp of latest commit touching files outside factory/jobs/."""
    try:
        proc = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", ".", ":(exclude)factory/jobs"],
            cwd=str(target),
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
) -> dict:
    config = load_factory_config(target)
    roles: list[str] = config["roles"]
    max_rounds: int = config["maxRounds"]

    round_dir = target / "factory" / "jobs" / job_id / f"round-{round_num}"
    verdicts: dict[str, str] = {}
    missing: list[str] = []
    invalid: list[dict] = []
    stale: list[str] = []

    latest_commit_ts = _latest_code_commit_epoch(target) if check_freshness else None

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
        if final_match and final_match.group(1) != verdict:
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
        "nextAction": next_action,
    }


def inspect_decision(target: Path, job_id: str) -> dict:
    decision_file = target / "factory" / "jobs" / job_id / "decision.md"
    if not decision_file.is_file():
        return {
            "jobId": job_id,
            "file": str(decision_file),
            "valid": False,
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
            "decision": decision,
            "reason": f"decision.md missing required non-empty sections: {', '.join(missing_sections)}",
        }

    return {
        "jobId": job_id,
        "file": str(decision_file),
        "valid": True,
        "decision": decision,
        "reason": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify the WAIT FOR ALL parallel review barrier or approver decision gate."
    )
    parser.add_argument("--job", required=True, help="Factory job ID (e.g. 001-rate-limiting)")
    parser.add_argument("--round", type=int, help="Review round number (required unless --validate-decision)")
    parser.add_argument("--target", default=".", help="Target repository root (default: .)")
    parser.add_argument(
        "--check-freshness",
        action="store_true",
        help="Fail if any review file is older than the latest code commit.",
    )
    parser.add_argument(
        "--validate-decision",
        action="store_true",
        help="Validate factory/jobs/<job-id>/decision.md instead of a review round.",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()

    if args.validate_decision:
        report = inspect_decision(target, args.job)
        print(json.dumps(report, indent=2))
        return 0 if report["valid"] else 2

    if args.round is None or args.round < 1:
        print(json.dumps({"error": "--round (>= 1) is required unless --validate-decision is set"}), file=sys.stderr)
        return 1

    report = inspect_round(target, args.job, args.round, check_freshness=args.check_freshness)
    print(json.dumps(report, indent=2))
    return 0 if report["complete"] else 2


if __name__ == "__main__":
    sys.exit(main())
