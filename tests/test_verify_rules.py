"""Unit & integration tests for verify_rules.py and run_checks.py extended verification gates."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_CHECKS_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "run_checks.py"
INIT_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "init_factory.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_repo(root: Path) -> None:
    run_cmd(["git", "init", "-b", "main"], root)
    run_cmd(["git", "config", "user.name", "Test User"], root)
    run_cmd(["git", "config", "user.email", "test@example.com"], root)
    (root / "src" / "ui").mkdir(parents=True, exist_ok=True)
    (root / "src" / "db").mkdir(parents=True, exist_ok=True)
    (root / "src" / "db" / "client.py").write_text("def query():\n    return []\n", encoding="utf-8")
    (root / "src" / "ui" / "view.py").write_text("def render():\n    return 'ok'\n", encoding="utf-8")
    (root / "requirements.txt").write_text("requests==2.32.0\n", encoding="utf-8")
    run_cmd(["git", "add", "."], root)
    run_cmd(["git", "commit", "-m", "initial"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


class TestVerifyRules(unittest.TestCase):
    def test_diff_coverage_lcov_pass_and_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "factory" / "config.json").write_text(
                json.dumps({"verification": {"minDiffCoverage": 80, "coverageReportPath": "coverage/lcov.info"}}),
                encoding="utf-8",
            )
            run_cmd(["git", "checkout", "-b", "factory/001-cov"], root)
            (root / "src" / "calc.py").write_text(
                "def add(a, b):\n    if a < 0:\n        return 0\n    return a + b\n",
                encoding="utf-8",
            )
            run_cmd(["git", "add", "src/calc.py"], root)
            run_cmd(["git", "commit", "-m", "add calc"], root)

            # LCOV with only 1 of 4 lines covered -> 25% (< 80%) -> FAIL (exit 2)
            (root / "coverage").mkdir(exist_ok=True)
            (root / "coverage" / "lcov.info").write_text(
                "SF:src/calc.py\nDA:1,1\nDA:2,0\nDA:3,0\nDA:4,0\nend_of_record\n",
                encoding="utf-8",
            )
            p_fail = run_cmd([sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "001-cov"], root)
            self.assertEqual(p_fail.returncode, 2)
            rep_fail = json.loads(p_fail.stdout)
            self.assertFalse(rep_fail["ok"])
            self.assertFalse(rep_fail["diffCoverage"]["passed"])
            self.assertEqual(rep_fail["diffCoverage"]["diffCoveragePct"], 25.0)
            self.assertEqual(rep_fail["diffCoverage"]["uncoveredByFile"]["src/calc.py"], [2, 3, 4])

            # LCOV with 4 of 4 lines covered -> 100% (>= 80%) -> PASS (exit 0)
            (root / "coverage" / "lcov.info").write_text(
                "SF:src/calc.py\nDA:1,1\nDA:2,1\nDA:3,1\nDA:4,1\nend_of_record\n",
                encoding="utf-8",
            )
            p_pass = run_cmd([sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "001-cov"], root)
            self.assertEqual(p_pass.returncode, 0, p_pass.stdout + p_pass.stderr)
            rep_pass = json.loads(p_pass.stdout)
            self.assertTrue(rep_pass["ok"])
            self.assertTrue(rep_pass["diffCoverage"]["passed"])
            self.assertEqual(rep_pass["diffCoverage"]["diffCoveragePct"], 100.0)

    def test_bugfix_tdd_evidence_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/002-bug"], root)
            (root / "src" / "ui" / "view.py").write_text("def render():\n    return 'fixed'\n", encoding="utf-8")
            run_cmd(["git", "add", "src/ui/view.py"], root)
            run_cmd(["git", "commit", "-m", "fix without test or tdd evidence"], root)

            # Without test or build.md TDD evidence -> FAIL (exit 2)
            p_fail = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "002-bug", "--job-type", "bugfix"],
                root,
            )
            self.assertEqual(p_fail.returncode, 2)
            rep_fail = json.loads(p_fail.stdout)
            self.assertFalse(rep_fail["tddEvidence"]["passed"])
            self.assertGreaterEqual(len(rep_fail["tddEvidence"]["missing"]), 2)

            # Add regression test + Red-to-Green TDD Evidence in build.md -> PASS (exit 0)
            (root / "tests").mkdir(exist_ok=True)
            (root / "tests" / "test_view.py").write_text("def test_render_fixed():\n    assert True\n", encoding="utf-8")
            job_dir = root / "factory" / "jobs" / "002-bug"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "build.md").write_text(
                "# Build Report\n\n"
                "## Red-to-Green TDD Evidence\n"
                "- Before fix: `python -m unittest tests/test_view.py` -> FAILED (AssertionError: expected 'fixed')\n"
                "- After fix: `python -m unittest tests/test_view.py` -> OK (1 test passed)\n",
                encoding="utf-8",
            )
            run_cmd(["git", "add", "tests/test_view.py"], root)
            run_cmd(["git", "commit", "-m", "add regression test"], root)

            p_pass = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "002-bug", "--job-type", "bugfix"],
                root,
            )
            self.assertEqual(p_pass.returncode, 0, p_pass.stdout + p_pass.stderr)
            rep_pass = json.loads(p_pass.stdout)
            self.assertTrue(rep_pass["tddEvidence"]["passed"])

    def test_architecture_rules_block_forbidden_imports_and_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "architectureRules": {
                            "forbiddenImports": [
                                {"from": "src/ui/", "disallow": ["src/db/"], "reason": "UI must not import DB"}
                            ],
                            "forbiddenDependencies": ["moment"],
                            "maxNewDependencies": 1,
                        }
                    }
                ),
                encoding="utf-8",
            )
            run_cmd(["git", "checkout", "-b", "factory/003-arch"], root)
            (root / "src" / "ui" / "view.py").write_text(
                "from src.db.client import query\n\ndef render():\n    return query()\n",
                encoding="utf-8",
            )
            (root / "requirements.txt").write_text(
                "requests==2.32.0\nmoment==0.12.1\nhttpx==0.28.0\n",
                encoding="utf-8",
            )
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "violate architecture and deps"], root)

            proc = run_cmd([sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "003-arch"], root)
            self.assertEqual(proc.returncode, 2)
            rep = json.loads(proc.stdout)
            self.assertFalse(rep["ok"])
            rules_hit = {v["rule"] for v in rep["architectureViolations"]}
            self.assertIn("forbidden-import", rules_hit)
            self.assertIn("forbidden-dependency", rules_hit)
            self.assertIn("max-new-dependencies", rules_hit)

    def test_runtime_checks_console_error_detection_and_evidence_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/004-rt"], root)
            (root / "src" / "ui" / "view.py").write_text("def render():\n    return 'v2'\n", encoding="utf-8")
            run_cmd(["git", "add", "src/ui/view.py"], root)
            run_cmd(["git", "commit", "-m", "update view"], root)

            ev_dir = root / "factory" / "jobs" / "004-rt" / "evidence"
            ev_dir.mkdir(parents=True, exist_ok=True)
            (ev_dir / "home-desktop.png").write_bytes(b"PNG-MOCK")

            # Passing smoke command
            p_ok = run_cmd(
                [
                    sys.executable,
                    str(RUN_CHECKS_SCRIPT),
                    "--target",
                    str(root),
                    "--job",
                    "004-rt",
                    "--runtime-cmd",
                    f'smoke="{sys.executable}" -c "print(\'smoke-ok\')"',
                ],
                root,
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
            rep_ok = json.loads(p_ok.stdout)
            self.assertTrue(rep_ok["runtimeChecks"]["allPassed"])
            self.assertIn("factory/jobs/004-rt/evidence/home-desktop.png", rep_ok["runtimeChecks"]["evidenceFiles"])

            # ConsoleError in output fails runtime check even if command exits 0
            p_err = run_cmd(
                [
                    sys.executable,
                    str(RUN_CHECKS_SCRIPT),
                    "--target",
                    str(root),
                    "--job",
                    "004-rt",
                    "--runtime-cmd",
                    f'smoke="{sys.executable}" -c "print(\'Uncaught TypeError: x is undefined\')"',
                ],
                root,
            )
            self.assertEqual(p_err.returncode, 2)
            rep_err = json.loads(p_err.stdout)
            self.assertFalse(rep_err["ok"])
            self.assertFalse(rep_err["runtimeChecks"]["allPassed"])
            self.assertTrue(rep_err["runtimeChecks"]["results"][0]["consoleErrorsDetected"])


if __name__ == "__main__":
    unittest.main()
