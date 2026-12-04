#!/usr/bin/env python3
"""Enforce the WAIT FOR ALL parallel review barrier for a factory job round.

Checks all four review files in factory/jobs/<job-id>/round-<round>/:
  - review-security.md
  - review-ux.md
  - review-ui.md
  - review-code.md

Verifies each file exists, is non-empty, and starts on line 1 with:
  VERDICT: PASS   or   VERDICT: CHANGES

Exit codes:
  0 -> All 4 reviews exist and have valid verdicts (barrier satisfied)
  2 -> Incomplete or invalid review files (barrier NOT satisfied)
  1 -> Usage or filesystem error
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROLES = ("security", "ux", "ui", "code")
VERDICT_RE = re.compile(r"^VERDICT:\s*(PASS|CHANGES)\s*$")


def inspect_round(target: Path, job_id: str, round_num: int) -> dict:
    round_dir = target / "factory" / "jobs" / job_id / f"round-{round_num}"
    verdicts: dict[str, str] = {}
    missing: list[str] = []
    invalid: list[dict] = []

    for role in ROLES:
        review_file = round_dir / f"review-{role}.md"
        if not review_file.is_file():
            missing.append(role)
            verdicts[role] = "pending"
            continue

        content = review_file.read_text(encoding="utf-8-sig")
        lines = content.splitlines()
        first_line = lines[0].strip() if lines else ""
        match = VERDICT_RE.match(first_line)
        if not match:
            invalid.append(
                {
                    "role": role,
                    "file": str(review_file),
                    "firstLine": first_line,
                    "reason": "Line 1 must be strictly 'VERDICT: PASS' or 'VERDICT: CHANGES'",
                }
            )
            verdicts[role] = "invalid"
        else:
            verdicts[role] = match.group(1)

    complete = len(missing) == 0 and len(invalid) == 0
    all_pass = complete and all(v == "PASS" for v in verdicts.values())
    failing_roles = [r for r, v in verdicts.items() if v == "CHANGES"]

    next_action = "wait"
    if complete:
        if all_pass:
            next_action = "invoke_approver"
        elif round_num < 2:
            next_action = "initiate_rework"
        else:
            next_action = "escalate_needs_human"

    return {
        "jobId": job_id,
        "round": round_num,
        "roundDir": str(round_dir),
        "complete": complete,
        "allPass": all_pass,
        "verdicts": verdicts,
        "failingRoles": failing_roles,
        "missing": missing,
        "invalid": invalid,
        "nextAction": next_action,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify the WAIT FOR ALL parallel review barrier."
    )
    parser.add_argument("--job", required=True, help="Factory job ID (e.g. 001-rate-limiting)")
    parser.add_argument("--round", type=int, required=True, help="Review round number (1 or 2)")
    parser.add_argument("--target", default=".", help="Target repository root (default: .)")
    args = parser.parse_args()

    if args.round < 1:
        print(json.dumps({"error": "--round must be >= 1"}), file=sys.stderr)
        return 1

    target = Path(args.target).resolve()
    report = inspect_round(target, args.job, args.round)
    print(json.dumps(report, indent=2))
    return 0 if report["complete"] else 2


if __name__ == "__main__":
    sys.exit(main())
