"""Unit tests for Phase 3 PR/CI loop, triage fencing, and safe merge-sync (pr_loop.py)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from board import load_board  # noqa: E402
from pr_loop import (  # noqa: E402
    advance_pr_loop,
    classify_pr_state,
    compute_next_action,
    inspect_pr_loop,
    sanitize_ci_log,
    sync_branch_with_base,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


def _init_repo_with_job(root: Path, job_id: str = "001-demo", stage: str = "pr-open") -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test User")
    (root / "app.txt").write_text("line1\n", encoding="utf-8")
    (root / "factory").mkdir(parents=True, exist_ok=True)
    (root / "factory" / "board.json").write_text(
        json.dumps(
            {
                "version": 1,
                "jobs": [
                    {
                        "id": job_id,
                        "title": "Demo job",
                        "jobType": "feature",
                        "branch": f"factory/{job_id}",
                        "stage": stage,
                        "deliveryMode": "pr",
                        "prUrl": "https://github.com/org/repo/pull/42",
                        "prStatus": "open",
                        "ciFixRounds": 0,
                        "stageHistory": [],
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _git(root, "add", ".")
    _git(root, "commit", "-m", "initial")
    _git(root, "checkout", "-b", f"factory/{job_id}")
    (root / "feature.txt").write_text("feature work\n", encoding="utf-8")
    _git(root, "add", "feature.txt")
    _git(root, "commit", "-m", "feature commit")


class TestPrLoopClassification(unittest.TestCase):
    def test_classify_ci_failed_and_next_action(self) -> None:
        raw = {
            "state": "OPEN",
            "url": "https://github.com/org/repo/pull/42",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "UNSTABLE",
            "statusCheckRollup": [
                {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
                {
                    "name": "lint",
                    "status": "COMPLETED",
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://github.com/org/repo/actions/runs/987654/job/111",
                },
            ],
        }
        classified = classify_pr_state(raw)
        self.assertEqual(classified["prStatus"], "ci-failed")
        self.assertEqual(classified["summary"]["failed"], 1)
        self.assertEqual(classified["checks"][1]["runId"], "987654")

        action, _ = compute_next_action(classified, ci_fix_rounds_used=0, max_ci_fix_rounds=2)
        self.assertEqual(action, "initiate_ci_rework")

        action_exhausted, _ = compute_next_action(classified, ci_fix_rounds_used=2, max_ci_fix_rounds=2)
        self.assertEqual(action_exhausted, "escalate_needs_human")

    def test_classify_behind_merged_and_conflict(self) -> None:
        behind = classify_pr_state(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "BEHIND",
                "statusCheckRollup": [{"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}],
            }
        )
        self.assertTrue(behind["behindBase"])
        self.assertEqual(compute_next_action(behind)[0], "sync_branch")

        merged = classify_pr_state({"state": "MERGED", "statusCheckRollup": []})
        self.assertEqual(merged["prStatus"], "merged")
        self.assertEqual(compute_next_action(merged)[0], "complete_merged")

        conflict = classify_pr_state({"state": "OPEN", "mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"})
        self.assertTrue(conflict["hasConflicts"])
        self.assertEqual(compute_next_action(conflict)[0], "escalate_needs_human")

    def test_sanitize_ci_log_strips_ansi_and_truncates(self) -> None:
        raw = "\x1b[31mERROR\x1b[0m\x07: " + ("x" * 200)
        cleaned = sanitize_ci_log(raw, max_chars=50)
        self.assertNotIn("\x1b", cleaned)
        self.assertNotIn("\x07", cleaned)
        self.assertIn("truncated", cleaned)


class TestPrLoopIntegration(unittest.TestCase):
    def test_inspect_writes_fenced_ci_triage_and_advance_updates_board(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo_with_job(root)

            def fake_runner(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
                if cmd[:3] == ["gh", "pr", "view"]:
                    return (
                        0,
                        json.dumps(
                            {
                                "state": "OPEN",
                                "url": "https://github.com/org/repo/pull/42",
                                "mergeable": "MERGEABLE",
                                "mergeStateStatus": "UNSTABLE",
                                "statusCheckRollup": [
                                    {
                                        "name": "pytest",
                                        "status": "COMPLETED",
                                        "conclusion": "FAILURE",
                                        "detailsUrl": "https://github.com/org/repo/actions/runs/555123/job/1",
                                    }
                                ],
                            }
                        ),
                        "",
                    )
                if cmd[:3] == ["gh", "run", "view"]:
                    return (0, "\x1b[31mAssertionError: expected 2 got 1\x1b[0m\n", "")
                return (1, "", "unexpected command")

            res = inspect_pr_loop(root, "001-demo", runner=fake_runner, cli_override="gh")
            self.assertTrue(res["ok"])
            self.assertEqual(res["prStatus"], "ci-failed")
            self.assertEqual(res["nextAction"], "initiate_ci_rework")
            self.assertEqual(len(res["failedLogs"]), 1)

            triage_md = (root / "factory" / "jobs" / "001-demo" / "ci-triage.md").read_text(encoding="utf-8")
            self.assertIn("<untrusted-ci-log>", triage_md)
            self.assertIn("AssertionError: expected 2 got 1", triage_md)
            self.assertNotIn("\x1b[31m", triage_md)

            # Now simulate remote merge and advance --auto-complete
            def merged_runner(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
                return (
                    0,
                    json.dumps(
                        {
                            "state": "MERGED",
                            "url": "https://github.com/org/repo/pull/42",
                            "statusCheckRollup": [],
                        }
                    ),
                    "",
                )

            adv = advance_pr_loop(root, "001-demo", auto_complete=True, runner=merged_runner, cli_override="gh")
            self.assertTrue(adv["ok"])
            self.assertEqual(adv["transitionedTo"], "merged")
            _, board = load_board(root)
            self.assertEqual(board["jobs"][0]["stage"], "merged")
            self.assertEqual(board["jobs"][0]["prStatus"], "merged")

    def test_sync_branch_clean_merge_and_conflict_abort(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo_with_job(root)

            # Advance main with a non-conflicting file
            _git(root, "checkout", "main")
            (root / "other.txt").write_text("upstream change\n", encoding="utf-8")
            _git(root, "add", "other.txt")
            _git(root, "commit", "-m", "upstream commit")

            res = sync_branch_with_base(root, "001-demo", base_branch="main")
            self.assertTrue(res["ok"])
            self.assertTrue(res["synced"])
            self.assertTrue(res["needsPush"])
            self.assertTrue((root / "other.txt").is_file())

            # Running sync again is a clean no-op
            res2 = sync_branch_with_base(root, "001-demo", base_branch="main")
            self.assertTrue(res2["ok"])
            self.assertTrue(res2["alreadyUpToDate"])
            self.assertFalse(res2["needsPush"])

            # Create a real conflict on app.txt and confirm merge is aborted cleanly
            (root / "app.txt").write_text("feature version\n", encoding="utf-8")
            _git(root, "add", "app.txt")
            _git(root, "commit", "-m", "edit app on feature")

            _git(root, "checkout", "main")
            (root / "app.txt").write_text("main version\n", encoding="utf-8")
            _git(root, "add", "app.txt")
            _git(root, "commit", "-m", "edit app on main")

            res_conflict = sync_branch_with_base(root, "001-demo", base_branch="main")
            self.assertFalse(res_conflict["ok"])
            self.assertTrue(res_conflict["hasConflict"])
            self.assertIn("app.txt", res_conflict["conflicts"])
            # Working tree must be clean (merge was aborted)
            status = subprocess.run(
                ["git", "status", "--porcelain"], cwd=str(root), capture_output=True, text=True, check=True
            ).stdout.strip()
            self.assertEqual(status, "")


if __name__ == "__main__":
    unittest.main()
