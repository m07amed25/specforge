"""Unit tests for skills/specforge/scripts/board.py."""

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
            self.assertEqual(job["stage"], "refining")
            self.assertEqual(job["sddPhase"], "refine")
            self.assertTrue(job["gates"]["afterRefine"])
            self.assertEqual(job["worktreePath"], "../wt-001-rate-limit")
            self.assertEqual(len(job["stageHistory"]), 1)

            # Illegal transition: refining -> merged must fail!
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

            # Complete prompt refinement + user confirmation gate before entering Spec Kit
            refined_path = root / "factory" / "jobs" / "001-rate-limit" / "refined-request.md"
            refined_path.parent.mkdir(parents=True, exist_ok=True)
            refined_path.write_text(
                "STATUS: READY\n\n"
                "# Refined Feature Prompt: Add API rate limiting\n\n"
                "## Enhanced Feature Prompt\nAdd sliding-window API rate limiting across /api/v1/* endpoints.\n\n"
                "## Cases & Edge-Case Coverage\n- Happy paths, 429 burst limits, Retry-After header, Redis outage fallback.\n\n"
                "## Acceptance Criteria\n- [ ] AC-1: Requests over limit return HTTP 429 with Retry-After.\n\n"
                "## Non-Goals & Constraints\n- Do not change existing auth middleware signatures.\n\n"
                "## User Confirmation\n- Confirmed by user as drafted.\n",
                encoding="utf-8",
            )
            ap_ref = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "approve-gate",
                    "--target",
                    str(root),
                    "--job",
                    "001-rate-limit",
                    "--gate",
                    "refine",
                    "--note",
                    "Confirmed scope and edge cases",
                ],
                root,
            )
            self.assertEqual(ap_ref.returncode, 0, ap_ref.stderr)

            # Walk valid transitions from refining -> specifying -> ... -> implementing
            for stg, phase in [
                ("specifying", "specify"),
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

    def test_start_round_blocks_bypass_from_specifying(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)
            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "001-guard", "--title", "Guard test"],
                root,
            )
            res = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "start-round", "--target", str(root), "--job", "001-guard"],
                root,
            )
            self.assertEqual(res.returncode, 2)
            err = json.loads(res.stderr)
            self.assertFalse(err["ok"])

    def test_worktree_resolution_and_non_main_default_branch_metrics_and_recover(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_cmd(["git", "init", "-b", "trunk"], root)
            run_cmd(["git", "config", "user.name", "Test User"], root)
            run_cmd(["git", "config", "user.email", "test@example.com"], root)
            (root / "README.md").write_text("# Trunk\n", encoding="utf-8")
            run_cmd(["git", "add", "README.md"], root)
            run_cmd(["git", "commit", "-m", "init"], root)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)

            wt = root.parent / (root.name + "-wt-001")
            try:
                res = run_cmd(["git", "worktree", "add", str(wt), "-b", "factory/001-wt-job", "trunk"], root)
                self.assertEqual(res.returncode, 0, res.stderr)
                run_cmd(
                    [
                        sys.executable,
                        str(BOARD_SCRIPT),
                        "create-job",
                        "--target",
                        str(root),
                        "--id",
                        "001-wt-job",
                        "--title",
                        "Worktree feature",
                        "--worktree-path",
                        str(wt),
                    ],
                    root,
                )
                # Populate specs and build.md ONLY inside worktree
                spec_dir = wt / "specs" / "001-wt-job"
                spec_dir.mkdir(parents=True)
                (spec_dir / "spec.md").write_text("# Spec\nClear.\n", encoding="utf-8")
                (spec_dir / "plan.md").write_text("# Plan\nClean.\n", encoding="utf-8")
                (spec_dir / "tasks.md").write_text("- [X] T001 One\n- [X] T002 Two\n", encoding="utf-8")
                (wt / "feature.py").write_text("ok = True\n", encoding="utf-8")
                run_cmd(["git", "add", "specs", "feature.py"], wt)
                run_cmd(["git", "commit", "-m", "implement in worktree"], wt)
                build_path = wt / "factory" / "jobs" / "001-wt-job" / "build.md"
                build_path.parent.mkdir(parents=True)
                build_path.write_text("# Build\nDone.\n", encoding="utf-8")

                # update-metrics WITHOUT --base-branch should auto-detect trunk and read tasks.md from worktree
                met = run_cmd(
                    [sys.executable, str(BOARD_SCRIPT), "update-metrics", "--target", str(root), "--job", "001-wt-job"],
                    root,
                )
                self.assertEqual(met.returncode, 0, met.stderr)
                m = json.loads(met.stdout)["metrics"]
                self.assertEqual(m["tasksTotal"], 2)
                self.assertEqual(m["tasksDone"], 2)
                self.assertEqual(m["commits"], 1)

                # recover should inspect worktree artifacts and find implementing_complete
                rec = run_cmd(
                    [sys.executable, str(BOARD_SCRIPT), "recover", "--target", str(root), "--job", "001-wt-job"],
                    root,
                )
                self.assertEqual(rec.returncode, 0, rec.stderr)
                cp = json.loads(rec.stdout)["jobs"][0]
                self.assertEqual(cp["detectedCheckpoint"], "implementing_complete")
                self.assertEqual(cp["recommendedNextStage"], "review")
            finally:
                run_cmd(["git", "worktree", "remove", "--force", str(wt)], root)

    def test_job_profiles_cancel_backlog_pr_checks_gate_and_changelog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)

            # add-backlog
            ab = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "add-backlog",
                    "--target",
                    str(root),
                    "--item",
                    "Fix login timeout",
                    "--type",
                    "bugfix",
                    "--depends",
                    "001-auth",
                ],
                root,
            )
            self.assertEqual(ab.returncode, 0, ab.stderr)
            bl_text = (root / "factory" / "backlog.md").read_text(encoding="utf-8")
            self.assertIn("- [ ] [bugfix] [depends: 001-auth] Fix login timeout", bl_text)

            # create bugfix job with PR delivery mode & issue ref
            cj = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-fix-login",
                    "--title",
                    "Fix login timeout",
                    "--type",
                    "bugfix",
                    "--issue",
                    "#42",
                    "--delivery-mode",
                    "pr",
                ],
                root,
            )
            self.assertEqual(cj.returncode, 0, cj.stderr)
            job = json.loads(cj.stdout)["job"]
            self.assertEqual(job["jobType"], "bugfix")
            self.assertEqual(job["issueRef"], "#42")
            self.assertEqual(job["deliveryMode"], "pr")
            # bugfix profile defaults to security + code roles
            self.assertEqual(set(job["reviews"].keys()), {"security", "code"})

            # Walk bugfix straight from specifying -> implementing (or standard phases)
            for stg in ("clarifying", "planning", "tasks", "analyzing", "implementing"):
                r = run_cmd([sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-fix-login", "--stage", stg], root)
                self.assertEqual(r.returncode, 0, r.stderr)

            r = run_cmd([sys.executable, str(BOARD_SCRIPT), "start-round", "--target", str(root), "--job", "001-fix-login"], root)
            self.assertEqual(r.returncode, 0, r.stderr)
            write_pass_reviews(root, "001-fix-login", 1, {"security": "PASS", "code": "PASS"})
            rec = run_cmd([sys.executable, str(BOARD_SCRIPT), "record-round", "--target", str(root), "--job", "001-fix-login", "--round", "1"], root)
            self.assertEqual(rec.returncode, 0, rec.stderr)
            self.assertEqual(json.loads(rec.stdout)["nextAction"], "invoke_approver")

            r = run_cmd([sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-fix-login", "--stage", "approving"], root)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Write valid decision.md + FAILED checks.json -> approving -> pr-open MUST be blocked!
            job_dir = root / "factory" / "jobs" / "001-fix-login"
            (job_dir / "decision.md").write_text(
                "APPROVE\n\n## Rationale\nOK\n\n## Verification Evidence\n- OK\n\n## Recommended Next Action\nOpen PR.\n",
                encoding="utf-8",
            )
            (job_dir / "checks.json").write_text(json.dumps({"ok": False, "checks": []}), encoding="utf-8")
            blocked = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-fix-login", "--stage", "pr-open", "--decision", "APPROVE"],
                root,
            )
            self.assertEqual(blocked.returncode, 2)

            # Now write passing checks.json -> approving -> pr-open -> record-pr -> merged succeeds!
            (job_dir / "checks.json").write_text(json.dumps({"ok": True, "checks": []}), encoding="utf-8")
            ok_pr = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-fix-login", "--stage", "pr-open", "--decision", "APPROVE"],
                root,
            )
            self.assertEqual(ok_pr.returncode, 0, ok_pr.stderr)
            rp = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "record-pr",
                    "--target",
                    str(root),
                    "--job",
                    "001-fix-login",
                    "--url",
                    "https://github.com/org/repo/pull/99",
                    "--status",
                    "ci-passed",
                ],
                root,
            )
            self.assertEqual(rp.returncode, 0, rp.stderr)
            self.assertEqual(json.loads(rp.stdout)["job"]["prUrl"], "https://github.com/org/repo/pull/99")
            m_res = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-fix-login", "--stage", "merged", "--decision", "APPROVE"],
                root,
            )
            self.assertEqual(m_res.returncode, 0, m_res.stderr)

            # Cancel a second job
            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "002-cancel-me", "--title", "Temp experiment", "--type", "quick"],
                root,
            )
            can = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "cancel-job", "--target", str(root), "--job", "002-cancel-me", "--reason", "No longer needed"],
                root,
            )
            self.assertEqual(can.returncode, 0, can.stderr)
            self.assertEqual(json.loads(can.stdout)["job"]["stage"], "cancelled")

            # Cannot cancel already merged job
            bad_can = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "cancel-job", "--target", str(root), "--job", "001-fix-login", "--reason", "Too late"],
                root,
            )
            self.assertEqual(bad_can.returncode, 2)

            # Changelog includes merged bugfix job, excludes cancelled job
            cl = run_cmd([sys.executable, str(BOARD_SCRIPT), "changelog", "--target", str(root)], root)
            self.assertEqual(cl.returncode, 0, cl.stderr)
            cl_out = json.loads(cl.stdout)
            self.assertIn("### Bug Fixes", cl_out["markdown"])
            self.assertIn("Fix login timeout", cl_out["markdown"])
            self.assertNotIn("Temp experiment", cl_out["markdown"])

    def test_create_job_and_start_round_emit_role_skills_with_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo_with_factory(root)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "superpowers": {
                            "enabled": True,
                            "roleSkills": {
                                "prompt-refiner": ["brainstorming", "writing-plans"],
                                "security": ["requesting-code-review"],
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )

            created = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-sp-board",
                    "--title",
                    "Superpowers board test",
                    "--type",
                    "bugfix",
                ],
                root,
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            created_data = json.loads(created.stdout)
            self.assertIn("roleSkills", created_data)
            self.assertEqual(created_data["roleSkills"]["prompt-refiner"], ["brainstorming", "writing-plans"])
            self.assertEqual(created_data["roleSkills"]["bug-investigator"], ["systematic-debugging"])
            self.assertEqual(created_data["roleSkills"]["security"], ["requesting-code-review"])
            self.assertEqual(
                created_data["roleSkills"]["code"],
                ["requesting-code-review", "verification-before-completion"],
            )

            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-sp-board", "--stage", "implementing"],
                root,
            )
            started = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "start-round", "--target", str(root), "--job", "001-sp-board", "--round", "1"],
                root,
            )
            self.assertEqual(started.returncode, 0, started.stderr)
            started_data = json.loads(started.stdout)
            self.assertIn("roleSkills", started_data)
            self.assertEqual(started_data["roleSkills"]["security"], ["requesting-code-review"])
            self.assertEqual(
                started_data["roleSkills"]["code"],
                ["requesting-code-review", "verification-before-completion"],
            )

            # Disabled superpowers returns empty skill lists
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": False}}),
                encoding="utf-8",
            )
            created_off = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "002-sp-off",
                    "--title",
                    "Disabled superpowers test",
                    "--type",
                    "quick",
                ],
                root,
            )
            self.assertEqual(created_off.returncode, 0, created_off.stderr)
            off_skills = json.loads(created_off.stdout)["roleSkills"]
            self.assertTrue(all(v == [] for v in off_skills.values()))


if __name__ == "__main__":
    unittest.main()
