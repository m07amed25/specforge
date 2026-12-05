"""Tests for holdout scenario runner and run_checks.py holdout + mutation integration."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from verify_rules import run_holdout_scenarios  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}")


def _init_repo(root: Path) -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@specforge.local")
    _git(root, "config", "user.name", "SpecForge Test")
    (root / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "init")


class TestHoldoutScenariosAndIntegration(unittest.TestCase):
    def test_holdouts_disabled_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = run_holdout_scenarios(root, root, None)
            self.assertFalse(report["enabled"])
            self.assertFalse(report["checked"])
            self.assertTrue(report["passed"])

    def test_holdouts_missing_path_respects_fail_on_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skip_rep = run_holdout_scenarios(
                root,
                root,
                {
                    "enabled": True,
                    "path": "factory/holdouts",
                    "command": f'"{sys.executable}" -c "pass"',
                    "failOnMissing": False,
                },
            )
            self.assertTrue(skip_rep["enabled"])
            self.assertFalse(skip_rep["checked"])
            self.assertTrue(skip_rep["passed"])

            fail_rep = run_holdout_scenarios(
                root,
                root,
                {
                    "enabled": True,
                    "path": "factory/holdouts",
                    "command": f'"{sys.executable}" -c "pass"',
                    "failOnMissing": True,
                },
            )
            self.assertTrue(fail_rep["enabled"])
            self.assertFalse(fail_rep["checked"])
            self.assertFalse(fail_rep["passed"])

    def test_holdouts_runs_external_directory_and_sanitizes_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            holdout_dir = base / "secret_holdouts"
            repo.mkdir()
            holdout_dir.mkdir()

            (repo / "calc.py").write_text("def double(x):\n    return x * 2\n", encoding="utf-8")
            (holdout_dir / "test_hidden.py").write_text(
                "import os, sys, unittest\n"
                "sys.path.insert(0, os.environ['SPECFORGE_JOB_ROOT'])\n"
                "from calc import double\n"
                "class H(unittest.TestCase):\n"
                "    def test_secret_case(self):\n"
                "        self.assertEqual(double(21), 42)\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n",
                encoding="utf-8",
            )

            cmd = f'"{sys.executable}" -m unittest discover -s "{holdout_dir}"'
            ok_rep = run_holdout_scenarios(
                repo,
                repo,
                {
                    "enabled": True,
                    "path": str(holdout_dir),
                    "command": cmd,
                    "failOnMissing": True,
                },
            )
            self.assertTrue(ok_rep["checked"])
            self.assertTrue(ok_rep["passed"])
            self.assertEqual(ok_rep["exitCode"], 0)

            # Break implementation so holdout fails
            (repo / "calc.py").write_text("def double(x):\n    return x + 1\n", encoding="utf-8")
            fail_rep = run_holdout_scenarios(
                repo,
                repo,
                {
                    "enabled": True,
                    "path": str(holdout_dir),
                    "command": cmd,
                    "failOnMissing": True,
                },
            )
            self.assertTrue(fail_rep["checked"])
            self.assertFalse(fail_rep["passed"])
            self.assertNotEqual(fail_rep["exitCode"], 0)
            self.assertIn("FAILED", fail_rep["summary"])
            # Must not echo raw source assertion lines from the hidden holdout file
            self.assertNotIn("double(21)", fail_rep["summary"])

    def test_run_checks_cli_includes_holdouts_and_mutation_in_checks_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            holdout_dir = base / "holdouts"
            repo.mkdir()
            holdout_dir.mkdir()
            _init_repo(repo)
            _git(repo, "checkout", "-b", "factory/001-phase1")

            (repo / "logic.py").write_text(
                "def is_adult(age):\n"
                "    return age >= 18\n",
                encoding="utf-8",
            )
            (repo / "test_logic.py").write_text(
                "import unittest\n"
                "from logic import is_adult\n"
                "class T(unittest.TestCase):\n"
                "    def test_bounds(self):\n"
                "        self.assertTrue(is_adult(18))\n"
                "        self.assertFalse(is_adult(17))\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n",
                encoding="utf-8",
            )
            (holdout_dir / "test_h.py").write_text(
                "import os, sys, unittest\n"
                "sys.path.insert(0, os.environ['SPECFORGE_JOB_ROOT'])\n"
                "from logic import is_adult\n"
                "class H(unittest.TestCase):\n"
                "    def test_holdout(self):\n"
                "        self.assertTrue(is_adult(65))\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n",
                encoding="utf-8",
            )
            (repo / "factory").mkdir(parents=True, exist_ok=True)
            (repo / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "checks": {"test": f'"{sys.executable}" -m unittest test_logic.py'},
                        "holdouts": {
                            "enabled": True,
                            "path": str(holdout_dir),
                            "command": f'"{sys.executable}" -m unittest discover -s "{holdout_dir}"',
                            "failOnMissing": True,
                        },
                        "mutation": {
                            "enabled": True,
                            "minDiffMutationScore": 80.0,
                            "maxMutants": 10,
                            "timeoutPerMutant": 15,
                        },
                    }
                ),
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add is_adult")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "run_checks.py"),
                    "--target",
                    str(repo),
                    "--job",
                    "001-phase1",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + "\n" + proc.stderr)
            checks_json = json.loads(
                (repo / "factory" / "jobs" / "001-phase1" / "checks.json").read_text(encoding="utf-8")
            )
            self.assertTrue(checks_json["ok"])
            self.assertTrue(checks_json["holdouts"]["passed"])
            self.assertTrue(checks_json["mutation"]["passed"])
            self.assertEqual(checks_json["mutation"]["score"], 100.0)

            # Verify holdout failure yields exit code 2, and --skip-holdouts bypasses it
            (repo / "logic.py").write_text(
                "def is_adult(age):\n"
                "    return 18 <= age < 60\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "break senior holdout")

            fail_proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "run_checks.py"), "--target", str(repo), "--job", "001-phase1"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(fail_proc.returncode, 2)

            skip_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "run_checks.py"),
                    "--target",
                    str(repo),
                    "--job",
                    "001-phase1",
                    "--skip-holdouts",
                    "--skip-mutation",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(skip_proc.returncode, 0)

    def test_holdout_sanitizer_hides_pytest_paths_and_expands_env_vars_cross_os(self) -> None:
        from verify_rules import _sanitize_holdout_output

        pytest_out = (
            "FAILED ../holdouts/test_secret.py::test_secret_case - AssertionError: assert 0 == 42\n"
            "========================= 1 failed, 2 passed in 0.05s ========================="
        )
        sanitized = _sanitize_holdout_output(pytest_out, "")
        self.assertNotIn("test_secret", sanitized)
        self.assertNotIn("assert 0 == 42", sanitized)
        self.assertIn("1 failed, 2 passed", sanitized)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            holdout_dir = base / "holdouts"
            repo.mkdir()
            holdout_dir.mkdir()
            (holdout_dir / "test_env.py").write_text(
                "import unittest\n"
                "class T(unittest.TestCase):\n"
                "    def test_ok(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            rep = run_holdout_scenarios(
                repo,
                repo,
                {
                    "enabled": True,
                    "path": str(holdout_dir),
                    "command": f'"{sys.executable}" -m unittest discover -s "$SPECFORGE_HOLDOUT_DIR"',
                    "failOnMissing": True,
                },
            )
            self.assertTrue(rep["passed"], msg=rep)


if __name__ == "__main__":
    unittest.main()
