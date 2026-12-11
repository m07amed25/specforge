"""Tests for Phase 3 config blocks (prLoop, supplyChain, migrations, contracts)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from init_factory import load_factory_config  # noqa: E402


class TestConfigPhase3(unittest.TestCase):
    def test_defaults_when_no_config_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_factory_config(Path(tmp))
            self.assertEqual(cfg["prLoop"]["enabled"], True)
            self.assertEqual(cfg["prLoop"]["maxCiFixRounds"], 2)
            self.assertEqual(cfg["prLoop"]["cli"], "auto")
            self.assertEqual(cfg["supplyChain"]["enabled"], False)
            self.assertEqual(cfg["supplyChain"]["checkLockfileSync"], True)
            self.assertEqual(cfg["supplyChain"]["failOnSeverity"], "high")
            self.assertEqual(cfg["migrations"]["enabled"], False)
            self.assertEqual(cfg["migrations"]["strictLockChecks"], False)
            self.assertEqual(cfg["migrations"]["requireRollback"], False)
            self.assertEqual(cfg["contracts"]["enabled"], False)
            self.assertEqual(cfg["contracts"]["allowBreaking"], False)

    def test_custom_values_parsed_and_invalid_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "prLoop": {
                            "enabled": True,
                            "maxCiFixRounds": 4,
                            "autoSyncOnBehind": True,
                            "fetchFailedLogs": False,
                            "maxLogChars": 8000,
                            "cli": "gh",
                        },
                        "supplyChain": {
                            "enabled": True,
                            "checkLockfileSync": False,
                            "auditCommand": "npm audit --json",
                            "failOnSeverity": "moderate",
                            "failOnMissingTool": True,
                            "timeout": 90,
                        },
                        "migrations": {
                            "enabled": True,
                            "paths": ["sql/changes/*.sql"],
                            "strictLockChecks": True,
                            "requireRollback": True,
                            "dryRunCommand": "echo ok",
                            "timeout": 60,
                        },
                        "contracts": {
                            "enabled": True,
                            "paths": ["api/spec.json"],
                            "allowBreaking": True,
                            "command": "echo contract-ok",
                            "timeout": 45,
                        },
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_factory_config(root)
            self.assertEqual(cfg["prLoop"]["maxCiFixRounds"], 4)
            self.assertTrue(cfg["prLoop"]["autoSyncOnBehind"])
            self.assertFalse(cfg["prLoop"]["fetchFailedLogs"])
            self.assertEqual(cfg["prLoop"]["maxLogChars"], 8000)
            self.assertEqual(cfg["prLoop"]["cli"], "gh")

            self.assertTrue(cfg["supplyChain"]["enabled"])
            self.assertFalse(cfg["supplyChain"]["checkLockfileSync"])
            self.assertEqual(cfg["supplyChain"]["auditCommand"], "npm audit --json")
            self.assertEqual(cfg["supplyChain"]["failOnSeverity"], "moderate")
            self.assertTrue(cfg["supplyChain"]["failOnMissingTool"])
            self.assertEqual(cfg["supplyChain"]["timeout"], 90)

            self.assertEqual(cfg["migrations"]["paths"], ["sql/changes/*.sql"])
            self.assertTrue(cfg["migrations"]["strictLockChecks"])
            self.assertTrue(cfg["migrations"]["requireRollback"])
            self.assertEqual(cfg["migrations"]["dryRunCommand"], "echo ok")

            self.assertEqual(cfg["contracts"]["paths"], ["api/spec.json"])
            self.assertTrue(cfg["contracts"]["allowBreaking"])
            self.assertEqual(cfg["contracts"]["command"], "echo contract-ok")


if __name__ == "__main__":
    unittest.main()
