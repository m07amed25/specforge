"""Unit & integration tests for HITL checkpoint gates (--pause-after / config.gates) and token/cost budgets."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOARD_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "board.py"
INIT_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "init_factory.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_repo(root: Path) -> None:
    run_cmd(["git", "init", "-b", "main"], root)
    run_cmd(["git", "config", "user.name", "Test User"], root)
    run_cmd(["git", "config", "user.email", "test@example.com"], root)
    (root / "app.py").write_text("X = 1\n", encoding="utf-8")
    run_cmd(["git", "add", "app.py"], root)
    run_cmd(["git", "commit", "-m", "initial"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


class TestHitlGatesAndBudgets(unittest.TestCase):
    def test_pause_after_plan_gate_blocks_implementing_until_approved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)

            # Create job with --pause-after plan
            cr = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-plan-gate",
                    "--title",
                    "Test plan gate",
                    "--type",
                    "refactor",
                    "--pause-after",
                    "plan",
                ],
                root,
            )
            self.assertEqual(cr.returncode, 0, cr.stderr)
            job = json.loads(cr.stdout)["job"]
            self.assertTrue(job["gates"]["afterPlan"])
            self.assertEqual(job["approvedGates"], [])

            # Advance to planning
            tr_plan = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-plan-gate", "--stage", "planning", "--sdd-phase", "plan"],
                root,
            )
            self.assertEqual(tr_plan.returncode, 0, tr_plan.stderr)

            # Transitioning to implementing MUST be blocked by the plan gate
            tr_blocked = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-plan-gate", "--stage", "implementing", "--sdd-phase", "implement"],
                root,
            )
            self.assertEqual(tr_blocked.returncode, 2)
            self.assertIn("Human checkpoint gate 'plan'", tr_blocked.stderr)

            # Approve the plan gate
            ap = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "approve-gate", "--target", str(root), "--job", "001-plan-gate", "--gate", "plan", "--note", "Plan looks solid"],
                root,
            )
            self.assertEqual(ap.returncode, 0, ap.stderr)
            self.assertIn("plan", json.loads(ap.stdout)["approvedGates"])

            # Now transition to implementing succeeds
            tr_ok = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-plan-gate", "--stage", "implementing", "--sdd-phase", "implement"],
                root,
            )
            self.assertEqual(tr_ok.returncode, 0, tr_ok.stderr)

    def test_record_usage_warns_and_halts_on_budget_exceeded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "budgets": {
                            "maxTokensPerJob": 10000,
                            "maxCostUsdPerJob": 1.0,
                            "warnAtPct": 80,
                            "haltOnExceed": True,
                        }
                    }
                ),
                encoding="utf-8",
            )

            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "002-budget", "--title", "Budget test", "--type", "quick"],
                root,
            )

            # 8500 tokens -> 85% -> warning true, exceeded false
            u1 = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "record-usage",
                    "--target",
                    str(root),
                    "--job",
                    "002-budget",
                    "--tokens-in",
                    "7000",
                    "--tokens-out",
                    "1500",
                    "--cost-usd",
                    "0.40",
                    "--stage",
                    "specifying",
                ],
                root,
            )
            self.assertEqual(u1.returncode, 0, u1.stderr)
            d1 = json.loads(u1.stdout)
            self.assertTrue(d1["budgetWarning"])
            self.assertFalse(d1["budgetExceeded"])
            self.assertEqual(d1["telemetry"]["totalTokens"], 8500)

            # Add 3000 more tokens -> 11500 (> 10000 cap) -> exceeded true
            u2 = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "record-usage",
                    "--target",
                    str(root),
                    "--job",
                    "002-budget",
                    "--tokens-in",
                    "2500",
                    "--tokens-out",
                    "500",
                    "--cost-usd",
                    "0.25",
                    "--stage",
                    "specifying",
                ],
                root,
            )
            self.assertEqual(u2.returncode, 0, u2.stderr)
            d2 = json.loads(u2.stdout)
            self.assertTrue(d2["budgetExceeded"])
            self.assertEqual(d2["telemetry"]["totalTokens"], 11500)
            self.assertAlmostEqual(d2["telemetry"]["costUsd"], 0.65, places=3)

            # Forward active transition MUST be blocked by budget cap
            tr_blocked = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "002-budget", "--stage", "implementing", "--sdd-phase", "implement"],
                root,
            )
            self.assertEqual(tr_blocked.returncode, 2)
            self.assertIn("Budget cap exceeded", tr_blocked.stderr)

            # Escalating to needs-human is still permitted
            tr_esc = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "002-budget", "--stage", "needs-human", "--escalation-reason", "Budget cap reached"],
                root,
            )
            self.assertEqual(tr_esc.returncode, 0, tr_esc.stderr)

            # Override after human confirmation allows resuming
            tr_over = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "002-budget", "--stage", "implementing", "--sdd-phase", "implement", "--override"],
                root,
            )
            self.assertEqual(tr_over.returncode, 0, tr_over.stderr)


if __name__ == "__main__":
    unittest.main()
