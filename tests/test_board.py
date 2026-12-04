"""Unit tests for skills/factory/scripts/board.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOARD_SCRIPT = REPO_ROOT / "skills" / "factory" / "scripts" / "board.py"
INIT_SCRIPT = REPO_ROOT / "skills" / "factory" / "scripts" / "init_factory.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_repo_with_factory(root: Path) -> None:
    run_cmd(["git", "init", "-b", "main"], root)
    run_cmd(["git", "config", "user.name", "Test User"], root)
    run_cmd(["git", "config", "user.email", "test@example.com"], root)
    (root / "README.md").write_text("# Test\n", encoding="utf-8")
    run_cmd(["git", "add", "README.md"], root)
    run_cmd(["git", "commit", "-m", "init"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


def write_pass_reviews(root: Path, job_id: str, round_num: int, verdicts: dict[str, str] | None = None) -> None:
    verdicts = verdicts or {"security": "PASS", "ux": "PASS", "ui": "PASS", "code": "PASS"}
    round_dir = root / "factory" / "jobs" / job_id / f"round-{round_num}"
    round_dir.mkdir(parents=True, exist_ok=True)
    for role, verdict in verdicts.items():
        (round_dir / f"review-{role}.md").write_text(
            f"VERDICT: {verdict}\n\n"
            "## Summary\nChecked.\n\n"
            "## Findings\nNone.\n\n"
            "## Severity\nNone\n\n"
            "## Evidence & File References\n- `README.md:1`\n\n"
            "## Required Corrections\nNone.\n\n"
            f"## Final Verdict\nVERDICT: {verdict} — Verified.\n",
            encoding="utf-8",
        )


class TestBoardCLI(unittest.TestCase):
    def test_allocate_id_avoids_collisions_across_specs_jobs_board_and_branches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)
            (root / "factory" / "backlog.md").write_text(
                "# Factory Backlog\n\n"
                "- [ ] Add API rate limiting\n"
                "- [ ] Improve authentication error handling\n",
                encoding="utf-8",
            )
            (root / "specs" / "002-old-spec").mkdir(parents=True)
            (root / "factory" / "jobs" / "004-old-job").mkdir(parents=True)
            run_cmd(["git", "branch", "factory/006-existing-branch"], root)

            proc = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "allocate-id", "--target", str(root), "--title", "Add API Rate Limiting!"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["number"], "007")
            self.assertEqual(out["id"], "007-add-api-rate-limiting")
            self.assertEqual(out["branch"], "factory/007-add-api-rate-limiting")

    def test_create_job_and_enforce_state_machine_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)
            (root / "factory" / "backlog.md").write_text(
                "# Factory Backlog\n\n"
                "- [ ] Add API rate limiting\n"
                "- [ ] Improve authentication error handling\n",
                encoding="utf-8",
            )

            # Create job
            proc = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-rate-limit",
                    "--title",
                    "Add API rate limiting",
                    "--backlog-item",
                    "Add API rate limiting",
                    "--worktree-path",
                    "../wt-001-rate-limit",
                ],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            board = json.loads((root / "factory" / "board.json").read_text(encoding="utf-8"))
            self.assertEqual(len(board["jobs"]), 1)
            job = board["jobs"][0]
            self.assertEqual(job["stage"], "specifying")
            self.assertEqual(job["worktreePath"], "../wt-001-rate-limit")
            self.assertEqual(len(job["stageHistory"]), 1)

            # Illegal transition: specifying -> merged must fail!
            bad = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "transition",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--stage",
                    "merged",
                ],
                root,
            )
            self.assertNotEqual(bad.returncode, 0)

            # Walk valid transitions to review
            for stg, phase in [
                ("clarifying", "clarify"),
                ("planning", "plan"),
                ("tasks", "tasks"),
                ("analyzing", "analyze"),
                ("implementing", "implement"),
            ]:
                r = run_cmd(
                    [
                        sys.executable,
                        str(BOARD_SCRIPT),
                        "transition",
                        "--target",
                        str(root),
                        "--job",
                        "001-rate-limit",
                        "--stage",
                        stg,
                        "--sdd-phase",
                        phase,
                    ],
                    root,
                )
                self.assertEqual(r.returncode, 0, r.stderr)

            # Start round 1
            r = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "start-round", "--target", str(root), "--job", "001-rate-limit"],
                root,
            )
            self.assertEqual(r.returncode, 0, r.stderr)

            # Attempting review -> approving before reviews exist must fail!
            premature = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "transition",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--stage",
                    "approving",
                ],
                root,
            )
            self.assertNotEqual(premature.returncode, 0)

            # Write valid PASS reviews, record round, then transition to approving -> merging -> merged
            write_pass_reviews(root, "001-rate-limit", 1)
            rec = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "record-round",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--round",
                    "1",
                ],
                root,
            )
            self.assertEqual(rec.returncode, 0, rec.stderr)
            rec_out = json.loads(rec.stdout)
            self.assertEqual(rec_out["nextAction"], "invoke_approver")

            r = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "transition",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--stage",
                    "approving",
                ],
                root,
            )
            self.assertEqual(r.returncode, 0, r.stderr)

            # Approving -> merging without decision.md must fail
            no_dec = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "transition",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--stage",
                    "merging",
                    "--decision",
                    "APPROVE",
                ],
                root,
            )
            self.assertNotEqual(no_dec.returncode, 0)

            # Write valid APPROVE decision.md
            dec_path = root / "factory" / "jobs" / "001-rate-limit" / "decision.md"
            dec_path.write_text(
                "APPROVE\n\n## Rationale\nOK\n\n## Verification Evidence\n- Passed\n\n## Recommended Next Action\nMerge.\n",
                encoding="utf-8",
            )
            for stg in ("merging", "merged"):
                r = run_cmd(
                    [
                        sys.executable,
                        str(BOARD_SCRIPT),
                        "transition",
                        "--target",
                        str(root),
                        "--job",
                        "001-rate-limit",
                        "--stage",
                        stg,
                        "--decision",
                        "APPROVE",
                    ],
                    root,
                )
                self.assertEqual(r.returncode, 0, r.stderr)

            # Complete backlog item
            cb = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "complete-backlog",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                ],
                root,
            )
            self.assertEqual(cb.returncode, 0, cb.stderr)
            backlog_text = (root / "factory" / "backlog.md").read_text(encoding="utf-8")
            self.assertIn("- [x] Add API rate limiting", backlog_text)
            self.assertIn("- [ ] Improve authentication error handling", backlog_text)

    def test_recover_detects_exact_on_disk_checkpoint_and_update_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)
            (root / "factory" / "backlog.md").write_text(
                "# Factory Backlog\n\n"
                "- [ ] Add API rate limiting\n"
                "- [ ] Improve authentication error handling\n",
                encoding="utf-8",
            )
            run_cmd(["git", "checkout", "-b", "factory/001-demo"], root)
            run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-demo",
                    "--title",
                    "Demo feature",
                ],
                root,
            )

            spec_dir = root / "specs" / "001-demo"
            spec_dir.mkdir(parents=True)
            (spec_dir / "spec.md").write_text("# Spec\nClear requirements.\n", encoding="utf-8")
            (spec_dir / "plan.md").write_text("# Plan\nSimple architecture.\n", encoding="utf-8")
            (spec_dir / "tasks.md").write_text("- [X] T001 Setup\n- [ ] T002 Implement\n", encoding="utf-8")
            (root / "feature.py").write_text("x = 1\n", encoding="utf-8")
            run_cmd(["git", "add", "feature.py", "specs"], root)
            run_cmd(["git", "commit", "-m", "wip"], root)
            build_path = root / "factory" / "jobs" / "001-demo" / "build.md"
            build_path.parent.mkdir(parents=True)
            build_path.write_text("# Build Report\nDone.\n", encoding="utf-8")

            rec = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "recover", "--target", str(root), "--job", "001-demo"],
                root,
            )
            self.assertEqual(rec.returncode, 0, rec.stderr)
            rec_data = json.loads(rec.stdout)
            self.assertEqual(rec_data["jobs"][0]["detectedCheckpoint"], "implementing_complete")
            self.assertEqual(rec_data["jobs"][0]["recommendedNextStage"], "review")

            met = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "update-metrics",
                    "--target",
                    str(root),
                    "--job",
                    "001-demo",
                    "--base-branch",
                    "main",
                ],
                root,
            )
            self.assertEqual(met.returncode, 0, met.stderr)
            met_data = json.loads(met.stdout)
            self.assertEqual(met_data["metrics"]["tasksTotal"], 2)
            self.assertEqual(met_data["metrics"]["tasksDone"], 1)
            self.assertGreaterEqual(met_data["metrics"]["commits"], 1)


if __name__ == "__main__":
    unittest.main()
