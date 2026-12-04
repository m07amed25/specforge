"""Unit & integration tests for skills/specforge/scripts/run_checks.py."""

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
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    run_cmd(["git", "add", "app.py"], root)
    run_cmd(["git", "commit", "-m", "initial"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


class TestRunChecks(unittest.TestCase):
    def test_runs_configured_checks_and_writes_json_and_markdown_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "checks": {
                            "unit": f'"{sys.executable}" -c "print(\'unit-ok\')"',
                        }
                    }
                ),
                encoding="utf-8",
            )
            run_cmd(["git", "checkout", "-b", "factory/001-clean"], root)
            (root / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
            run_cmd(["git", "add", "app.py"], root)
            run_cmd(["git", "commit", "-m", "update value"], root)

            proc = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "001-clean"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["ok"])
            self.assertEqual(report["checks"][0]["name"], "unit")
            self.assertEqual(report["checks"][0]["exitCode"], 0)
            self.assertTrue((root / "factory" / "jobs" / "001-clean" / "checks.json").is_file())
            self.assertTrue((root / "factory" / "jobs" / "001-clean" / "checks.md").is_file())

            # Now configure a failing check and verify exit code 2
            (root / "factory" / "config.json").write_text(
                json.dumps({"checks": {"unit": f'"{sys.executable}" -c "import sys; sys.exit(1)"'}}),
                encoding="utf-8",
            )
            proc2 = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "001-clean"],
                root,
            )
            self.assertEqual(proc2.returncode, 2)
            report2 = json.loads(proc2.stdout)
            self.assertFalse(report2["ok"])

    def test_detects_leaked_secrets_and_protected_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "factory" / "config.json").write_text(
                json.dumps({"protectedPaths": [".github/workflows/", "migrations/"]}),
                encoding="utf-8",
            )
            run_cmd(["git", "checkout", "-b", "factory/002-risky"], root)
            fake_aws = "AKIA" + "IOSFODNN7EXAMPLE"
            (root / "config.py").write_text(f'AWS_KEY = "{fake_aws}"\n', encoding="utf-8")
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "deploy.yml").write_text("name: Deploy\n", encoding="utf-8")
            run_cmd(["git", "add", "config.py", ".github"], root)
            run_cmd(["git", "commit", "-m", "add risky changes"], root)

            proc = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "002-risky"],
                root,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertFalse(report["ok"])
            self.assertGreaterEqual(len(report["secretFindings"]), 1)
            self.assertIn(".github/workflows/deploy.yml", report["protectedPathHits"])

    def test_detects_merge_conflict_dry_run_without_mutating_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/003-conflict"], root)
            (root / "app.py").write_text("VALUE = 'branch'\n", encoding="utf-8")
            run_cmd(["git", "add", "app.py"], root)
            run_cmd(["git", "commit", "-m", "branch change"], root)

            run_cmd(["git", "checkout", "main"], root)
            (root / "app.py").write_text("VALUE = 'main'\n", encoding="utf-8")
            run_cmd(["git", "add", "app.py"], root)
            run_cmd(["git", "commit", "-m", "main change"], root)

            run_cmd(["git", "checkout", "factory/003-conflict"], root)
            proc = run_cmd(
                [sys.executable, str(RUN_CHECKS_SCRIPT), "--target", str(root), "--job", "003-conflict"],
                root,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertFalse(report["ok"])
            self.assertTrue(report["mergeCheck"]["hasConflict"])
            # Working tree must remain completely untouched (app.py still branch version)
            self.assertEqual((root / "app.py").read_text(encoding="utf-8"), "VALUE = 'branch'\n")


if __name__ == "__main__":
    unittest.main()
