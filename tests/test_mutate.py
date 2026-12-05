"""Tests for zero-dependency diff-scoped mutation testing engine (mutate.py)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from mutate import generate_python_mutants, run_diff_mutation  # noqa: E402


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


class TestDiffMutationEngine(unittest.TestCase):
    def test_generate_python_mutants_targets_only_changed_lines(self) -> None:
        source = (
            "def untouched(a):\n"
            "    return a > 10\n"
            "\n"
            "def changed(x, y):\n"
            "    if x > 0 and y:\n"
            "        return True\n"
            "    return False\n"
        )
        mutants = generate_python_mutants(source, target_lines={5}, max_mutants=20)
        self.assertGreaterEqual(len(mutants), 2)
        for m in mutants:
            self.assertEqual(m["line"], 5)
            self.assertNotEqual(m["source"], source)
        capped = generate_python_mutants(source, target_lines={5, 6, 7}, max_mutants=2)
        self.assertEqual(len(capped), 2)

    def test_generate_python_mutants_handles_syntax_error_gracefully(self) -> None:
        broken = "def broken(:\n    if x > 1\n"
        self.assertEqual(generate_python_mutants(broken, target_lines={1, 2}), [])

    def test_run_diff_mutation_kills_and_reports_survivors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            _git(root, "checkout", "-b", "factory/001-mut")

            app_code = (
                "def classify(n):\n"
                "    if n > 0:\n"
                "        return 'pos'\n"
                "    return 'non-pos'\n"
                "\n"
                "def dead_branch(flag):\n"
                "    if flag == True:\n"
                "        return 1\n"
                "    return 0\n"
            )
            test_code = (
                "import unittest\n"
                "from app import classify\n"
                "\n"
                "class T(unittest.TestCase):\n"
                "    def test_classify(self):\n"
                "        self.assertEqual(classify(1), 'pos')\n"
                "        self.assertEqual(classify(0), 'non-pos')\n"
                "        self.assertEqual(classify(-1), 'non-pos')\n"
                "\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            )
            app_path = root / "app.py"
            app_path.write_text(app_code, encoding="utf-8")
            (root / "test_app.py").write_text(test_code, encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "feat: add classify and dead_branch")

            report = run_diff_mutation(
                root,
                base_branch="main",
                branch_ref="HEAD",
                test_cmd=f'"{sys.executable}" -m unittest test_app.py',
                mutation_cfg={
                    "enabled": True,
                    "minDiffMutationScore": 100.0,
                    "maxMutants": 20,
                    "timeoutPerMutant": 15,
                },
            )
            self.assertTrue(report["enabled"])
            self.assertTrue(report["checked"])
            self.assertGreater(report["totalMutants"], 0)
            self.assertGreater(report["killed"], 0)
            self.assertGreater(report["survived"], 0)
            self.assertFalse(report["passed"])
            self.assertEqual(app_path.read_text(encoding="utf-8"), app_code)

    def test_run_diff_mutation_restores_file_on_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            _git(root, "checkout", "-b", "factory/002-timeout")

            app_code = "def check(x):\n    return x > 0\n"
            app_path = root / "app.py"
            app_path.write_text(app_code, encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "feat: add check")

            slow_cmd = (
                f'"{sys.executable}" -c '
                '"import time, app; time.sleep(5) if app.check(0) else None"'
            )
            report = run_diff_mutation(
                root,
                base_branch="main",
                branch_ref="HEAD",
                test_cmd=slow_cmd,
                mutation_cfg={
                    "enabled": True,
                    "maxMutants": 1,
                    "timeoutPerMutant": 1,
                },
            )
            self.assertTrue(report["checked"])
            self.assertEqual(report["totalMutants"], 1)
            self.assertEqual(report["timedOut"], 1)
            self.assertEqual(app_path.read_text(encoding="utf-8"), app_code)

    def test_run_diff_mutation_zero_mutants_on_docs_only_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            _git(root, "checkout", "-b", "factory/003-docs")
            (root / "NOTES.md").write_text("Just docs.\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "docs: add notes")

            report = run_diff_mutation(
                root,
                base_branch="main",
                branch_ref="HEAD",
                test_cmd=f'"{sys.executable}" -c "pass"',
                mutation_cfg={
                    "enabled": True,
                    "minDiffMutationScore": 80.0,
                    "maxMutants": 20,
                    "timeoutPerMutant": 10,
                },
            )
            self.assertTrue(report["checked"])
            self.assertEqual(report["totalMutants"], 0)
            self.assertIsNone(report["score"])
            self.assertTrue(report["passed"])

    def test_generate_python_mutants_handles_multibyte_utf8_and_multiline_comments(self) -> None:
        utf8_src = (
            'def greet(a):\n'
            '    x = "✅✅" + "a+b"\n'
            '    return "—" == a and True\n'
        )
        mutants = generate_python_mutants(utf8_src, target_lines={2, 3}, max_mutants=20)
        # Must never corrupt the string literal "a+b" into "a-b"
        for m in mutants:
            self.assertNotIn('"a-b"', m["source"])
        # Line 3 has ==, and, True -> must generate mutants for all 3
        line3_ops = {m["operator"] for m in mutants if m["line"] == 3}
        self.assertEqual(line3_ops, {"compare", "boolop", "boolean"})

        comment_src = (
            "def f(a, b):\n"
            "    return (\n"
            "        a  # foo and bar\n"
            "        and b\n"
            "    )\n"
        )
        cmutants = generate_python_mutants(comment_src, target_lines={2, 3, 4}, max_mutants=10)
        self.assertEqual(len(cmutants), 1)
        self.assertIn("# foo and bar", cmutants[0]["source"])
        self.assertIn("or b", cmutants[0]["source"])

    def test_run_diff_mutation_aborts_when_baseline_test_command_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            _git(root, "checkout", "-b", "factory/004-broken-cmd")
            (root / "app.py").write_text("def check(x):\n    return x > 0\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "feat: add check")

            report = run_diff_mutation(
                root,
                base_branch="main",
                branch_ref="HEAD",
                test_cmd=f'"{sys.executable}" -c "import sys; sys.exit(1)"',
                mutation_cfg={"enabled": True, "minDiffMutationScore": 80.0, "maxMutants": 5},
            )
            self.assertFalse(report["checked"])
            self.assertFalse(report["passed"])
            self.assertIsNone(report["score"])
            self.assertIn("baseline", report["reason"].lower())

    def test_run_diff_mutation_skips_deleted_and_binary_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "old.py").write_text("x = 1 + 2\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "add old.py")
            _git(root, "checkout", "-b", "factory/005-edge")
            (root / "old.py").unlink()
            (root / "bin.py").write_bytes(b"\xff\xfe\x00\x01")
            _git(root, "add", "-A")
            _git(root, "commit", "-m", "delete old and add binary")

            report = run_diff_mutation(
                root,
                base_branch="main",
                branch_ref="HEAD",
                test_cmd=f'"{sys.executable}" -c "pass"',
                mutation_cfg={"enabled": True, "maxMutants": 5},
            )
            self.assertTrue(report["passed"])
            self.assertEqual(report["totalMutants"], 0)


if __name__ == "__main__":
    unittest.main()
