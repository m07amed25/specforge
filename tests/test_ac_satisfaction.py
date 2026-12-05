"""Tests for Acceptance Criteria (AC) Satisfaction Rubric in validate_round.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from validate_round import inspect_decision, parse_ac_satisfaction_table  # noqa: E402


def _write_decision(root: Path, job_id: str, content: str) -> None:
    job_dir = root / "factory" / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "decision.md").write_text(content, encoding="utf-8")


def _write_config(root: Path, require_ac: bool) -> None:
    (root / "factory").mkdir(parents=True, exist_ok=True)
    (root / "factory" / "config.json").write_text(
        json.dumps({"verification": {"requireAcSatisfaction": require_ac}}),
        encoding="utf-8",
    )


BASE_DECISION = """{verdict}

## Rationale
Checks and reviews verified.

## Verification Evidence
- All checks passed.

## Recommended Next Action
Merge to main.
"""

AC_SECTION_ALL_SATISFIED = """
## Acceptance Criteria Satisfaction

| AC | Requirement | Evidence | Status |
|---|---|---|---|
| AC-1 | Reject invalid tokens | `test_invalid_token` PASS | SATISFIED |
| AC-2 | Rate limit after 10 reqs | `test_rate_limit` PASS | SATISFIED |
"""

AC_SECTION_WITH_UNMET = """
## Acceptance Criteria Satisfaction

| AC | Requirement | Evidence | Status |
|---|---|---|---|
| AC-1 | Reject invalid tokens | `test_invalid_token` PASS | SATISFIED |
| AC-2 | Rate limit after 10 reqs | Missing coverage | UNMET |
"""


class TestAcSatisfactionRubric(unittest.TestCase):
    def test_parse_ac_satisfaction_table(self) -> None:
        parsed = parse_ac_satisfaction_table(AC_SECTION_WITH_UNMET)
        self.assertEqual(len(parsed["rows"]), 2)
        self.assertEqual(parsed["satisfied"], 1)
        self.assertEqual(parsed["unmet"], 1)
        self.assertEqual(parsed["partial"], 0)
        self.assertEqual(parsed["scorePct"], 50.0)

    def test_decision_without_ac_table_passes_when_not_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_decision(root, "001-demo", BASE_DECISION.format(verdict="APPROVE"))
            res = inspect_decision(root, "001-demo")
            self.assertTrue(res["valid"])
            self.assertEqual(res["decision"], "APPROVE")

    def test_decision_approve_fails_when_ac_required_and_table_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root, require_ac=True)
            _write_decision(root, "002-demo", BASE_DECISION.format(verdict="APPROVE"))
            res = inspect_decision(root, "002-demo")
            self.assertFalse(res["valid"])
            self.assertIn("acceptance criteria satisfaction", res["reason"].lower())

    def test_decision_approve_fails_when_any_ac_unmet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root, require_ac=True)
            _write_decision(
                root,
                "003-demo",
                BASE_DECISION.format(verdict="APPROVE") + AC_SECTION_WITH_UNMET,
            )
            res = inspect_decision(root, "003-demo")
            self.assertFalse(res["valid"])
            self.assertIn("UNMET", res["reason"])
            self.assertEqual(res["acSatisfaction"]["unmet"], 1)

    def test_decision_approve_passes_when_all_ac_satisfied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root, require_ac=True)
            _write_decision(
                root,
                "004-demo",
                BASE_DECISION.format(verdict="APPROVE") + AC_SECTION_ALL_SATISFIED,
            )
            res = inspect_decision(root, "004-demo")
            self.assertTrue(res["valid"])
            self.assertEqual(res["acSatisfaction"]["scorePct"], 100.0)
            self.assertEqual(res["acSatisfaction"]["satisfied"], 2)

    def test_decision_escalate_allowed_even_with_unmet_ac(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root, require_ac=True)
            _write_decision(
                root,
                "005-demo",
                BASE_DECISION.format(verdict="ESCALATE") + AC_SECTION_WITH_UNMET,
            )
            res = inspect_decision(root, "005-demo")
            self.assertTrue(res["valid"])
            self.assertEqual(res["decision"], "ESCALATE")
            self.assertEqual(res["acSatisfaction"]["unmet"], 1)


if __name__ == "__main__":
    unittest.main()
