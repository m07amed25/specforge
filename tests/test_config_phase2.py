"""Tests for Phase 2 config schema: context, reviewPolicy, and modelPolicy."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from init_factory import load_factory_config, resolve_model_for_role  # noqa: E402


class TestPhase2ConfigSchema(unittest.TestCase):
    def test_defaults_when_config_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_factory_config(Path(tmp))
            self.assertTrue(cfg["context"]["enabled"])
            self.assertEqual(cfg["context"]["budgetChars"], 24000)
            self.assertEqual(cfg["context"]["maxCallersPerFile"], 5)
            self.assertTrue(cfg["context"]["includeLessons"])

            self.assertFalse(cfg["reviewPolicy"]["blindToBuildNarrative"])
            self.assertFalse(cfg["reviewPolicy"]["requireFalsificationHypotheses"])
            self.assertTrue(cfg["reviewPolicy"]["requireFalsificationOnHighRisk"])
            self.assertEqual(cfg["reviewPolicy"]["minFalsificationHypotheses"], 2)
            self.assertFalse(cfg["reviewPolicy"]["councilOnCritical"])

            self.assertEqual(cfg["modelPolicy"], {})
            self.assertIsNone(resolve_model_for_role(cfg, "security"))

    def test_parses_valid_context_review_policy_and_model_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "context": {
                            "enabled": False,
                            "budgetChars": 12000,
                            "maxCallersPerFile": 3,
                            "includeLessons": False,
                        },
                        "reviewPolicy": {
                            "blindToBuildNarrative": True,
                            "requireFalsificationHypotheses": True,
                            "requireFalsificationOnHighRisk": False,
                            "minFalsificationHypotheses": 3,
                            "councilOnCritical": True,
                        },
                        "modelPolicy": {
                            "builder": "sonnet-4",
                            "reviewer-security": "opus-4",
                            "code": "o3",
                            "approver": "gemini-pro",
                        },
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_factory_config(root)
            self.assertFalse(cfg["context"]["enabled"])
            self.assertEqual(cfg["context"]["budgetChars"], 12000)
            self.assertEqual(cfg["context"]["maxCallersPerFile"], 3)
            self.assertFalse(cfg["context"]["includeLessons"])

            self.assertTrue(cfg["reviewPolicy"]["blindToBuildNarrative"])
            self.assertTrue(cfg["reviewPolicy"]["requireFalsificationHypotheses"])
            self.assertFalse(cfg["reviewPolicy"]["requireFalsificationOnHighRisk"])
            self.assertEqual(cfg["reviewPolicy"]["minFalsificationHypotheses"], 3)
            self.assertTrue(cfg["reviewPolicy"]["councilOnCritical"])

            self.assertEqual(resolve_model_for_role(cfg, "builder"), "sonnet-4")
            self.assertEqual(resolve_model_for_role(cfg, "security"), "opus-4")
            self.assertEqual(resolve_model_for_role(cfg, "reviewer-security"), "opus-4")
            self.assertEqual(resolve_model_for_role(cfg, "code"), "o3")
            self.assertEqual(resolve_model_for_role(cfg, "reviewer-code"), "o3")
            self.assertEqual(resolve_model_for_role(cfg, "approver"), "gemini-pro")
            self.assertIsNone(resolve_model_for_role(cfg, "ux"))

    def test_ignores_invalid_types_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "context": {
                            "enabled": "yes",
                            "budgetChars": 100,
                            "maxCallersPerFile": -1,
                            "includeLessons": 1,
                        },
                        "reviewPolicy": {
                            "blindToBuildNarrative": "true",
                            "minFalsificationHypotheses": 0,
                            "councilOnCritical": 1,
                        },
                        "modelPolicy": {
                            "security": "",
                            "code": 123,
                            "": "ignored",
                            "valid": "gpt-5",
                        },
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_factory_config(root)
            self.assertTrue(cfg["context"]["enabled"])
            self.assertEqual(cfg["context"]["budgetChars"], 24000)
            self.assertEqual(cfg["context"]["maxCallersPerFile"], 5)
            self.assertTrue(cfg["context"]["includeLessons"])

            self.assertFalse(cfg["reviewPolicy"]["blindToBuildNarrative"])
            self.assertEqual(cfg["reviewPolicy"]["minFalsificationHypotheses"], 2)
            self.assertFalse(cfg["reviewPolicy"]["councilOnCritical"])

            self.assertEqual(cfg["modelPolicy"], {"valid": "gpt-5"})


if __name__ == "__main__":
    unittest.main()
