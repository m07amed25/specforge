"""Tests for falsification-first review barrier and modelPolicy in board.py start-round."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from validate_round import count_falsification_hypotheses, inspect_round  # noqa: E402


def _write_review(root: Path, job_id: str, round_num: int, role: str, content: str) -> None:
    rdir = root / "factory" / "jobs" / job_id / f"round-{round_num}"
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / f"review-{role}.md").write_text(content, encoding="utf-8")


BASE_PASS_REVIEW = """VERDICT: PASS

## Summary
Reviewed implementation carefully.

## Evidence & File References
- `src/auth.py:12` verified token validation.

## Final Verdict
VERDICT: PASS
"""

NA_PASS_REVIEW = """VERDICT: PASS (N/A)

## Summary
No UI files modified.

## Evidence & File References
- `git diff --stat` shows backend-only changes.

## Final Verdict
VERDICT: PASS
"""

FALSIFICATION_GOOD = """
## Falsification Checks
- Attempted expired JWT replay with clock skew > 60s; rejected at `src/auth.py:24`.
- Tested malformed base64 payload with missing `sub` claim; raises 401 cleanly.
"""

FALSIFICATION_PLACEHOLDER = """
## Falsification Checks
- TBD
- N/A
- 
"""


class TestFalsificationReviewAndModelPolicy(unittest.TestCase):
    def test_count_falsification_hypotheses_ignores_placeholders(self) -> None:
        self.assertEqual(count_falsification_hypotheses(FALSIFICATION_GOOD), 2)
        self.assertEqual(count_falsification_hypotheses(FALSIFICATION_PLACEHOLDER), 0)
        gaming = (
            "- TBD - verify later\n"
            "- N/A (none needed)\n"
            "- -----------------\n"
            "- Checked edge cases thoroughly.\n"
            "- Checked edge cases thoroughly.\n"
            "  - indented sub-bullet should not count separately\n"
        )
        self.assertEqual(count_falsification_hypotheses(gaming), 1)

    def test_pass_fails_when_falsification_required_and_missing_or_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "roles": ["security", "ui"],
                        "reviewPolicy": {
                            "requireFalsificationHypotheses": True,
                            "minFalsificationHypotheses": 2,
                        },
                    }
                ),
                encoding="utf-8",
            )
            _write_review(root, "001-sec", 1, "security", BASE_PASS_REVIEW)
            _write_review(root, "001-sec", 1, "ui", NA_PASS_REVIEW)

            rep = inspect_round(root, "001-sec", 1)
            self.assertFalse(rep["complete"])
            self.assertEqual(rep["verdicts"]["security"], "invalid")
            # PASS (N/A) must remain exempt from falsification requirement
            self.assertEqual(rep["verdicts"]["ui"], "PASS")

            # Placeholder bullets must still fail
            _write_review(root, "001-sec", 1, "security", BASE_PASS_REVIEW + FALSIFICATION_PLACEHOLDER)
            rep_ph = inspect_round(root, "001-sec", 1)
            self.assertFalse(rep_ph["complete"])
            self.assertEqual(rep_ph["verdicts"]["security"], "invalid")

            # Real hypotheses pass
            _write_review(root, "001-sec", 1, "security", BASE_PASS_REVIEW + FALSIFICATION_GOOD)
            rep_ok = inspect_round(root, "001-sec", 1)
            self.assertTrue(rep_ok["complete"])
            self.assertTrue(rep_ok["allPass"])

    def test_auto_triggers_falsification_on_high_or_critical_blast_radius(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"roles": ["code"]}),
                encoding="utf-8",
            )
            job_dir = root / "factory" / "jobs" / "002-high"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "checks.json").write_text(
                json.dumps({"ok": True, "blastRadius": {"riskTier": "HIGH", "score": 60}}),
                encoding="utf-8",
            )
            _write_review(root, "002-high", 1, "code", BASE_PASS_REVIEW)

            rep = inspect_round(root, "002-high", 1)
            self.assertFalse(rep["complete"])
            self.assertTrue(rep["falsificationRequired"])
            self.assertEqual(rep["verdicts"]["code"], "invalid")

    def test_board_start_round_exposes_role_models_review_policy_and_council(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-b", "main"], cwd=str(root), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "t@t.local"], cwd=str(root), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=str(root), capture_output=True, check=True)
            (root / "README.md").write_text("# R\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(root), capture_output=True, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=str(root), capture_output=True, check=True)

            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "board.json").write_text(
                json.dumps({"schemaVersion": 2, "jobs": [], "metrics": {}}),
                encoding="utf-8",
            )
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "roles": ["security", "code"],
                        "reviewPolicy": {
                            "blindToBuildNarrative": True,
                            "councilOnCritical": True,
                        },
                        "modelPolicy": {
                            "security": "opus-4",
                            "code": "o3",
                        },
                    }
                ),
                encoding="utf-8",
            )

            subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "board.py"), "create-job", "--target", str(root), "--id", "003-mp", "--title", "MP Test", "--type", "quick"],
                capture_output=True,
                check=True,
            )
            subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "board.py"), "transition", "--target", str(root), "--job", "003-mp", "--stage", "implementing"],
                capture_output=True,
                check=True,
            )
            job_dir = root / "factory" / "jobs" / "003-mp"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "checks.json").write_text(
                json.dumps({"ok": True, "blastRadius": {"riskTier": "CRITICAL", "score": 85, "autoRoutedRoles": []}}),
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "board.py"), "start-round", "--target", str(root), "--job", "003-mp"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["roleModels"]["security"], "opus-4")
            self.assertEqual(data["roleModels"]["code"], "o3")
            self.assertTrue(data["reviewPolicy"]["blindToBuildNarrative"])
            self.assertEqual(data["councilRoles"], ["security", "code"])


if __name__ == "__main__":
    unittest.main()
