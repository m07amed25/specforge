"""Tests for Phase 1 config schema: holdouts, mutation, and requireAcSatisfaction."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from init_factory import load_factory_config  # noqa: E402


class TestPhase1ConfigSchema(unittest.TestCase):
    def test_defaults_when_config_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_factory_config(Path(tmp))
            self.assertEqual(cfg["holdouts"]["enabled"], False)
            self.assertEqual(cfg["holdouts"]["path"], "factory/holdouts")
            self.assertIsNone(cfg["holdouts"]["command"])
            self.assertEqual(cfg["holdouts"]["failOnMissing"], False)
            self.assertEqual(cfg["holdouts"]["timeout"], 120)

            self.assertEqual(cfg["mutation"]["enabled"], False)
            self.assertIsNone(cfg["mutation"]["command"])
            self.assertIsNone(cfg["mutation"]["minDiffMutationScore"])
            self.assertEqual(cfg["mutation"]["maxMutants"], 20)
            self.assertEqual(cfg["mutation"]["timeoutPerMutant"], 30)

            self.assertEqual(cfg["verification"]["requireAcSatisfaction"], False)

    def test_parses_valid_holdouts_mutation_and_ac_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "holdouts": {
                            "enabled": True,
                            "path": "../external-holdouts",
                            "command": "python -m unittest discover -s $SPECFORGE_HOLDOUT_DIR",
                            "failOnMissing": True,
                            "timeout": 90,
                        },
                        "mutation": {
                            "enabled": True,
                            "command": "python -m unittest discover -s tests",
                            "minDiffMutationScore": 75.5,
                            "maxMutants": 15,
                            "timeoutPerMutant": 10,
                        },
                        "verification": {
                            "requireAcSatisfaction": True,
                        },
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_factory_config(root)
            self.assertTrue(cfg["holdouts"]["enabled"])
            self.assertEqual(cfg["holdouts"]["path"], "../external-holdouts")
            self.assertEqual(
                cfg["holdouts"]["command"],
                "python -m unittest discover -s $SPECFORGE_HOLDOUT_DIR",
            )
            self.assertTrue(cfg["holdouts"]["failOnMissing"])
            self.assertEqual(cfg["holdouts"]["timeout"], 90)

            self.assertTrue(cfg["mutation"]["enabled"])
            self.assertEqual(cfg["mutation"]["command"], "python -m unittest discover -s tests")
            self.assertEqual(cfg["mutation"]["minDiffMutationScore"], 75.5)
            self.assertEqual(cfg["mutation"]["maxMutants"], 15)
            self.assertEqual(cfg["mutation"]["timeoutPerMutant"], 10)

            self.assertTrue(cfg["verification"]["requireAcSatisfaction"])

    def test_ignores_invalid_types_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "holdouts": {
                            "enabled": "yes",
                            "path": 123,
                            "timeout": -10,
                            "failOnMissing": "nope",
                        },
                        "mutation": {
                            "enabled": 1,
                            "minDiffMutationScore": 150,
                            "maxMutants": -5,
                            "timeoutPerMutant": 0,
                        },
                        "verification": {
                            "requireAcSatisfaction": "true",
                        },
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_factory_config(root)
            self.assertEqual(cfg["holdouts"]["enabled"], False)
            self.assertEqual(cfg["holdouts"]["path"], "factory/holdouts")
            self.assertEqual(cfg["holdouts"]["timeout"], 120)
            self.assertEqual(cfg["holdouts"]["failOnMissing"], False)

            self.assertEqual(cfg["mutation"]["enabled"], False)
            self.assertIsNone(cfg["mutation"]["minDiffMutationScore"])
            self.assertEqual(cfg["mutation"]["maxMutants"], 20)
            self.assertEqual(cfg["mutation"]["timeoutPerMutant"], 30)

            self.assertEqual(cfg["verification"]["requireAcSatisfaction"], False)


if __name__ == "__main__":
    unittest.main()
