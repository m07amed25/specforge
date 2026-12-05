"""Unit & integration tests for blast_radius.py, run_checks.py integration, and board.py enforcement."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BLAST_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "blast_radius.py"
RUN_CHECKS_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "run_checks.py"
BOARD_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "board.py"
INIT_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "init_factory.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_repo(root: Path) -> None:
    run_cmd(["git", "init", "-b", "main"], root)
    run_cmd(["git", "config", "user.name", "Test User"], root)
    run_cmd(["git", "config", "user.email", "test@example.com"], root)
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "core_utils.py").write_text(
        "def compute_tax(amount):\n    return amount * 0.1\n\ndef format_currency(v):\n    return f'${v:.2f}'\n",
        encoding="utf-8",
    )
    for i in range(6):
        (root / "src" / f"consumer_{i}.py").write_text(
            "from src.core_utils import compute_tax\n\ndef run():\n    return compute_tax(10)\n",
            encoding="utf-8",
        )
    run_cmd(["git", "add", "."], root)
    run_cmd(["git", "commit", "-m", "initial"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


def write_valid_review(path: Path, verdict: str = "PASS") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"VERDICT: {verdict}\n\n"
        "## Summary\n"
        "- Reviewed all modified files and verified blast-radius impact.\n\n"
        "## Evidence & File References\n"
        "- Verified modified files and tests.\n\n"
        "## Falsification Checks\n"
        "- Checked caller fan-in boundaries for breaking signature regressions.\n"
        "- Checked migration and workflow paths for destructive rollback gaps.\n\n"
        "## Findings\n"
        "- None.\n\n"
        f"## Final Verdict\nVERDICT: {verdict}\n",
        encoding="utf-8",
    )


class TestBlastRadiusAndAutoRouting(unittest.TestCase):
    def test_low_risk_small_change_with_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/001-small"], root)
            (root / "src" / "leaf.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
            (root / "tests").mkdir(exist_ok=True)
            (root / "tests" / "test_leaf.py").write_text("def test_greet():\n    assert True\n", encoding="utf-8")
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "small leaf + test"], root)

            proc = run_cmd(
                [sys.executable, str(BLAST_SCRIPT), "--target", str(root), "--base-branch", "main", "--branch", "HEAD"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["tier"], "LOW")
            self.assertFalse(report["requiresHumanApproval"])
            self.assertEqual(report["autoRoutedRoles"], [])

    def test_fan_in_public_api_and_domain_auto_routing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/002-high-impact"], root)

            # Modify high-fan-in core_utils.py and change public signature
            (root / "src" / "core_utils.py").write_text(
                "def compute_tax(amount, region='US'):\n    return amount * 0.15\n",
                encoding="utf-8",
            )
            # Add migration with destructive SQL -> routes `data`
            (root / "migrations").mkdir(exist_ok=True)
            (root / "migrations" / "001_drop_legacy.sql").write_text(
                "DROP TABLE legacy_orders;\n",
                encoding="utf-8",
            )
            # Add CI workflow -> routes `devops`
            (root / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
            (root / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
            # Add dependency manifest -> routes `security`
            (root / "requirements.txt").write_text("requests==2.32.0\n", encoding="utf-8")
            # Add UI component -> routes `ui`
            (root / "components").mkdir(exist_ok=True)
            (root / "components" / "Button.tsx").write_text("export function Button() { return null; }\n", encoding="utf-8")

            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "high impact multi-surface change"], root)

            proc = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "002-high-impact"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            br = report["blastRadius"]

            self.assertEqual(br["tier"], "CRITICAL")
            self.assertGreaterEqual(br["score"], 75)
            self.assertTrue(br["requiresHumanApproval"])
            self.assertEqual(br["summary"]["maxFanIn"], 6)
            self.assertEqual(br["summary"]["impactedDependents"], 6)
            self.assertTrue(any("compute_tax" in s for s in br["publicSymbolsRemoved"]))
            for expected_role in ("data", "devops", "security", "ui"):
                self.assertIn(expected_role, br["autoRoutedRoles"])

            checks_md = (root / "factory" / "jobs" / "002-high-impact" / "checks.md").read_text(encoding="utf-8")
            self.assertIn("## Blast-Radius Impact & Auto-Role Routing", checks_md)
            self.assertIn("`CRITICAL`", checks_md)
            self.assertIn("src/core_utils.py", checks_md)

    def test_board_enforces_auto_routed_roles_and_critical_human_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            # Configure custom role trigger too
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "profiles": {
                            "quick": {"roles": ["code"], "maxRounds": 1},
                        },
                        "blastRadius": {
                            "enabled": True,
                            "autoRouteRoles": True,
                            "escalateOnCritical": True,
                            "customRoleTriggers": {"perf": ["src/core_utils.py"]},
                        },
                    }
                ),
                encoding="utf-8",
            )

            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "003-gate", "--title", "Gate test", "--type", "quick"],
                root,
            )
            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "003-gate", "--stage", "implementing", "--sdd-phase", "implement"],
                root,
            )

            run_cmd(["git", "checkout", "-b", "factory/003-gate"], root)
            (root / "src" / "core_utils.py").write_text("def compute_tax(amount, mode='v2'):\n    return amount * 0.2\n", encoding="utf-8")
            (root / "migrations").mkdir(exist_ok=True)
            (root / "migrations" / "002_drop.sql").write_text("DROP TABLE old_sessions;\n", encoding="utf-8")
            (root / "Dockerfile").write_text("FROM python:3.12-slim\n", encoding="utf-8")
            (root / "requirements.txt").write_text("httpx==0.28.0\n", encoding="utf-8")
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "critical multi-domain change"], root)

            # Run checks (writes checks.json with CRITICAL risk + auto-routed data/devops/security/perf)
            chk = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "003-gate"],
                root,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # update-metrics syncs risk onto board.json
            um = run_cmd([sys.executable, str(BOARD_SCRIPT), "update-metrics", "--target", str(root), "--job", "003-gate"], root)
            self.assertEqual(um.returncode, 0, um.stderr)

            # start-round merges base profile (`code`) + auto-routed roles (`security`, `perf`, `data`, `devops`)
            sr = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "start-round", "--target", str(root), "--job", "003-gate", "--round", "1"],
                root,
            )
            self.assertEqual(sr.returncode, 0, sr.stderr)
            sr_data = json.loads(sr.stdout)
            for role in ("code", "security", "perf", "data", "devops"):
                self.assertIn(role, sr_data["effectiveRoles"])
            self.assertIn("data", sr_data["autoRoutedRoles"])
            self.assertIn("devops", sr_data["autoRoutedRoles"])
            self.assertIn("perf", sr_data["autoRoutedRoles"])

            # Writing ONLY `code` review must FAIL record-round WAIT FOR ALL barrier
            round_dir = root / "factory" / "jobs" / "003-gate" / "round-1"
            write_valid_review(round_dir / "review-code.md", "PASS")
            rr_fail = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "record-round", "--target", str(root), "--job", "003-gate", "--round", "1"],
                root,
            )
            self.assertEqual(rr_fail.returncode, 2)

            # Writing ALL effectiveRoles reviews passes WAIT FOR ALL
            for role in sr_data["effectiveRoles"]:
                write_valid_review(round_dir / f"review-{role}.md", "PASS")
            rr_ok = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "record-round", "--target", str(root), "--job", "003-gate", "--round", "1"],
                root,
            )
            self.assertEqual(rr_ok.returncode, 0, rr_ok.stdout + rr_ok.stderr)

            # Transition to approving
            tr_app = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "003-gate", "--stage", "approving"],
                root,
            )
            self.assertEqual(tr_app.returncode, 0, tr_app.stderr)

            # Write valid APPROVE decision.md
            (root / "factory" / "jobs" / "003-gate" / "decision.md").write_text(
                "APPROVE\n\n"
                "## Verification Evidence\n- All checks passed.\n\n"
                "## Rationale\n- Ready.\n\n"
                "## Recommended Next Action\n- Merge after human risk review.\n",
                encoding="utf-8",
            )

            # Transition approving -> merging MUST be blocked by CRITICAL blast-radius gate without --override
            tr_blocked = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "003-gate", "--stage", "merging", "--decision", "APPROVE"],
                root,
            )
            self.assertEqual(tr_blocked.returncode, 2)
            self.assertIn("Blast-radius risk gate failed", tr_blocked.stderr)

            # With --override (explicit human approval), transition succeeds
            tr_override = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "003-gate", "--stage", "merging", "--decision", "APPROVE", "--override"],
                root,
            )
            self.assertEqual(tr_override.returncode, 0, tr_override.stderr)

    def test_traceability_matrix_and_generate_pr_body(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)

            run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "004-trace",
                    "--title",
                    "Add API rate limiting",
                    "--type",
                    "feature",
                    "--issue",
                    "#42",
                    "--delivery-mode",
                    "pr",
                ],
                root,
            )
            run_cmd(["git", "checkout", "-b", "factory/004-trace"], root)

            # Create spec.md, tasks.md, request.md, build.md with traceability matrix, source & test files
            spec_dir = root / "specs" / "004-trace"
            spec_dir.mkdir(parents=True, exist_ok=True)
            (spec_dir / "spec.md").write_text(
                "# Spec\n\n"
                "- **FR-01**: Enforce sliding-window rate limits per API key.\n"
                "- **FR-02**: Return HTTP 429 with Retry-After header when exceeded.\n",
                encoding="utf-8",
            )
            (spec_dir / "tasks.md").write_text(
                "- [X] T001 Implement rate limiter in `src/rate_limit.py`\n"
                "- [ ] T002 Add metrics dashboard chart\n",
                encoding="utf-8",
            )

            job_dir = root / "factory" / "jobs" / "004-trace"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "request.md").write_text("# Request\n\nAdd sliding-window rate limiting for API routes.\n", encoding="utf-8")
            (job_dir / "build.md").write_text(
                "# Build Report\n\n"
                "## Spec-to-Code Traceability Matrix\n\n"
                "| ID | Description | Modified Files | Proving Tests |\n"
                "|---|---|---|---|\n"
                "| `FR-01` | Sliding-window rate limit | `src/rate_limit.py` | `test_rate_limit_window` |\n"
                "| `FR-02` | Return HTTP 429 | `src/rate_limit.py` | `test_rate_limit_429` |\n"
                "| `T001` | Implement limiter | `src/rate_limit.py` | `test_rate_limit_window` |\n",
                encoding="utf-8",
            )

            (root / "src" / "rate_limit.py").write_text(
                "def check_rate_limit(key: str) -> bool:\n    return True\n",
                encoding="utf-8",
            )
            (root / "tests").mkdir(exist_ok=True)
            (root / "tests" / "test_rate_limit.py").write_text(
                "def test_rate_limit_window():\n    assert True\n\n"
                "def test_rate_limit_429():\n    assert True\n",
                encoding="utf-8",
            )
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "implement rate limiting with tests"], root)

            chk = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "004-trace"],
                root,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
            report = json.loads(chk.stdout)
            trace = report["traceability"]
            self.assertTrue(trace["hasArtifacts"])
            self.assertTrue(trace["builderTableFound"])
            self.assertEqual(trace["summary"]["totalItems"], 4)
            self.assertEqual(trace["summary"]["mappedItems"], 3)
            self.assertEqual(trace["summary"]["unmappedIds"], ["T002"])
            self.assertEqual(trace["summary"]["coveragePct"], 75)
            self.assertIn("test_rate_limit_window", trace["summary"]["testNamesInDiff"])

            checks_md = (job_dir / "checks.md").read_text(encoding="utf-8")
            self.assertIn("## Spec-to-Code Traceability Matrix", checks_md)
            self.assertIn("`FR-01`", checks_md)
            self.assertIn("`test_rate_limit_window`", checks_md)

            pr_proc = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "generate-pr-body", "--target", str(root), "--job", "004-trace"],
                root,
            )
            self.assertEqual(pr_proc.returncode, 0, pr_proc.stdout + pr_proc.stderr)
            pr_meta = json.loads(pr_proc.stdout)
            self.assertTrue(pr_meta["ok"])
            self.assertEqual(pr_meta["traceabilityCoveragePct"], 75)

            pr_body = (job_dir / "pr-body.md").read_text(encoding="utf-8")
            self.assertIn("Closes #42", pr_body)
            self.assertIn("## Blast-Radius Impact & Auto-Role Routing", pr_body)
            self.assertIn("## Spec-to-Code Traceability Matrix", pr_body)
            self.assertIn("## Verification & Guardrails", pr_body)
            self.assertIn("## Rollback Plan", pr_body)
            self.assertIn("`FR-01`", pr_body)
            self.assertIn("`src/rate_limit.py`", pr_body)


if __name__ == "__main__":
    unittest.main()
