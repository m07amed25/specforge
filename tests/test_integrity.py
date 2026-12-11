"""Integration & repository integrity tests for SpecForge."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INTEGRITY_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "check_integrity.py"


class TestIntegrity(unittest.TestCase):
    def test_architecture_documents_every_script(self) -> None:
        documented = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        scripts = list((REPO_ROOT / "skills" / "specforge" / "scripts").glob("*.py"))
        self.assertEqual(len(scripts), 12)
        for script in scripts:
            self.assertIn(f"`skills/specforge/scripts/{script.name}`", documented)

    def test_repository_passes_all_integrity_checks(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(INTEGRITY_SCRIPT), "--root", str(REPO_ROOT)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"], json.dumps(report, indent=2))
        self.assertEqual(report["failures"], [])


if __name__ == "__main__":
    unittest.main()
