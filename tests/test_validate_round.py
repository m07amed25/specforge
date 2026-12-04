"""Unit tests for skills/factory/scripts/validate_round.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VALIDATE_SCRIPT = REPO_ROOT / "skills" / "factory" / "scripts" / "validate_round.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def write_valid_review(path: Path, verdict: str = "PASS", na: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"VERDICT: {verdict}" + (" (N/A)" if na and verdict == "PASS" else "")
    body = (
        f"{header}\n\n"
        "## Summary\n"
        "Inspected all changed files against spec and constitution.\n\n"
        "## Findings\n"
        "No actionable issues found.\n\n"
        "## Severity\n"
        "None\n\n"
        "## Evidence & File References\n"
        "- Inspected `src/app.py:1-40` and verified test suite output in `build.md`.\n\n"
        "## Required Corrections\n"
        "None.\n\n"
        "## Final Verdict\n"
        f"{header} — Verified against specification and diff.\n"
    )
    path.write_text(body, encoding="utf-8")


class TestValidateRound(unittest.TestCase):
    def test_accepts_four_complete_pass_reviews_including_na_and_leading_blank_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            round_dir = root / "factory" / "jobs" / "001-demo" / "round-1"
            write_valid_review(round_dir / "review-security.md", "PASS")
            write_valid_review(round_dir / "review-ux.md", "PASS")
            write_valid_review(round_dir / "review-ui.md", "PASS", na=True)
            write_valid_review(round_dir / "review-code.md", "PASS")
            # Prepend a leading blank line to code review
            code_path = round_dir / "review-code.md"
            code_path.write_text("\n" + code_path.read_text(encoding="utf-8"), encoding="utf-8")

            proc = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--job", "001-demo", "--round", "1", "--target", str(root)],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["complete"])
            self.assertTrue(report["allPass"])
            self.assertEqual(report["nextAction"], "invoke_approver")
            self.assertEqual(report["verdicts"]["ui"], "PASS")

    def test_rejects_one_line_rubber_stamp_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            round_dir = root / "factory" / "jobs" / "001-demo" / "round-1"
            write_valid_review(round_dir / "review-security.md", "PASS")
            write_valid_review(round_dir / "review-ux.md", "PASS")
            write_valid_review(round_dir / "review-ui.md", "PASS")
            # Bare 1-line rubber stamp must be rejected
            (round_dir / "review-code.md").write_text("VERDICT: PASS\n", encoding="utf-8")

            proc = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--job", "001-demo", "--round", "1", "--target", str(root)],
                root,
            )
            self.assertEqual(proc.returncode, 2)
            report = json.loads(proc.stdout)
            self.assertFalse(report["complete"])
            self.assertEqual(report["verdicts"]["code"], "invalid")
            self.assertEqual(report["invalid"][0]["role"], "code")

    def test_rejects_mismatched_line1_and_final_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            round_dir = root / "factory" / "jobs" / "001-demo" / "round-1"
            write_valid_review(round_dir / "review-security.md", "PASS")
            write_valid_review(round_dir / "review-ux.md", "PASS")
            write_valid_review(round_dir / "review-ui.md", "PASS")
            write_valid_review(round_dir / "review-code.md", "PASS")
            code_path = round_dir / "review-code.md"
            text = code_path.read_text(encoding="utf-8").replace(
                "VERDICT: PASS — Verified", "VERDICT: CHANGES — Actually broken"
            )
            code_path.write_text(text, encoding="utf-8")

            proc = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--job", "001-demo", "--round", "1", "--target", str(root)],
                root,
            )
            self.assertEqual(proc.returncode, 2)
            report = json.loads(proc.stdout)
            self.assertFalse(report["complete"])
            self.assertIn("mismatch", report["invalid"][0]["reason"].lower())

    def test_respects_custom_roles_and_max_rounds_in_config_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"roles": ["security", "code"], "maxRounds": 3}),
                encoding="utf-8",
            )
            round_dir = root / "factory" / "jobs" / "001-demo" / "round-2"
            write_valid_review(round_dir / "review-security.md", "PASS")
            write_valid_review(round_dir / "review-code.md", "CHANGES")

            proc = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--job", "001-demo", "--round", "2", "--target", str(root)],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["complete"])
            # Because maxRounds is 3, round 2 CHANGES should initiate rework instead of escalating
            self.assertEqual(report["nextAction"], "initiate_rework")

    def test_check_freshness_flags_stale_review_older_than_latest_code_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_cmd(["git", "init", "-b", "main"], root)
            run_cmd(["git", "config", "user.name", "Test"], root)
            run_cmd(["git", "config", "user.email", "test@example.com"], root)
            (root / "app.py").write_text("v1\n", encoding="utf-8")
            run_cmd(["git", "add", "app.py"], root)
            run_cmd(["git", "commit", "-m", "v1"], root)

            round_dir = root / "factory" / "jobs" / "001-demo" / "round-1"
            for role in ("security", "ux", "ui", "code"):
                write_valid_review(round_dir / f"review-{role}.md", "PASS")

            # Backdate security review to 1 hour ago so it's strictly older than commit
            old_ts = time.time() - 3600
            sec_file = round_dir / "review-security.md"
            os.utime(sec_file, (old_ts, old_ts))

            proc = run_cmd(
                [
                    sys.executable,
                    str(VALIDATE_SCRIPT),
                    "--job",
                    "001-demo",
                    "--round",
                    "1",
                    "--target",
                    str(root),
                    "--check-freshness",
                ],
                root,
            )
            self.assertEqual(proc.returncode, 2)
            report = json.loads(proc.stdout)
            self.assertFalse(report["complete"])
            self.assertIn("security", report["stale"])

    def test_validate_decision_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dec_path = root / "factory" / "jobs" / "001-demo" / "decision.md"
            dec_path.parent.mkdir(parents=True)
            dec_path.write_text(
                "APPROVE\n\n"
                "## Rationale\nAll criteria verified.\n\n"
                "## Verification Evidence\n- Tests passed.\n\n"
                "## Outstanding Risks\nNone identified.\n\n"
                "## Recommended Next Action\nMerge factory/001-demo into main.\n",
                encoding="utf-8",
            )
            proc = run_cmd(
                [
                    sys.executable,
                    str(VALIDATE_SCRIPT),
                    "--job",
                    "001-demo",
                    "--target",
                    str(root),
                    "--validate-decision",
                ],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["valid"])
            self.assertEqual(report["decision"], "APPROVE")

            # Now test invalid 1-line decision
            dec_path.write_text("APPROVE\n", encoding="utf-8")
            proc2 = run_cmd(
                [
                    sys.executable,
                    str(VALIDATE_SCRIPT),
                    "--job",
                    "001-demo",
                    "--target",
                    str(root),
                    "--validate-decision",
                ],
                root,
            )
            self.assertEqual(proc2.returncode, 2)
            report2 = json.loads(proc2.stdout)
            self.assertFalse(report2["valid"])


if __name__ == "__main__":
    unittest.main()
