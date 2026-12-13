"""Unit & integration tests for the pre-Spec-Kit Prompt Refiner stage, validator, config, and user confirmation gate."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "specforge" / "scripts"
INIT_SCRIPT = SCRIPTS_DIR / "init_factory.py"
BOARD_SCRIPT = SCRIPTS_DIR / "board.py"
VALIDATE_SCRIPT = SCRIPTS_DIR / "validate_round.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_repo(root: Path) -> None:
    run_cmd(["git", "init", "-b", "main"], root)
    run_cmd(["git", "config", "user.name", "Test User"], root)
    run_cmd(["git", "config", "user.email", "test@example.com"], root)
    (root / "app.py").write_text("X = 1\n", encoding="utf-8")
    run_cmd(["git", "add", "app.py"], root)
    run_cmd(["git", "commit", "-m", "initial"], root)
    run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)


VALID_REFINED_MD = """STATUS: READY

# Refined Feature Prompt: Add OAuth login

## Enhanced Feature Prompt
Add OAuth 2.0 login with PKCE support, CSRF state validation, account linking for verified emails, and graceful provider outage handling.

## Cases & Edge-Case Coverage
- **Happy Paths**: First-time sign-in, returning sign-in, token refresh.
- **Edge Cases & Boundaries**: Expired state token, missing email scope, concurrent callback replay.
- **Error, Empty & Recovery States**: Provider 5xx shows retryable banner without partial session creation.
- **Security, Auth & Privacy**: Strict redirect URI allowlist, constant-time state verification, HttpOnly Secure cookies.

## Acceptance Criteria
- [ ] AC-1: Valid OAuth callback establishes session and redirects to allowlisted next URL.
- [ ] AC-2: Replayed or mismatched state parameter returns HTTP 400 and logs warning.

## Non-Goals & Constraints
- Out of Scope: SAML/enterprise SSO.
- Constraints: Reuse existing session middleware without breaking password login.

## User Confirmation
- **Status**: Confirmed by user on 2026-12-13
- **Decisions & Adjustments**: User confirmed automatic linking only for verified provider emails.
"""


class TestPromptRefinerWorkflow(unittest.TestCase):
    def test_feature_job_blocks_specifying_until_refined_request_ready_and_confirmed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)

            # Default feature job starts in refining with afterRefine gate enabled
            cr = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-oauth-login",
                    "--title",
                    "Add OAuth login",
                    "--type",
                    "feature",
                ],
                root,
            )
            self.assertEqual(cr.returncode, 0, cr.stderr)
            job = json.loads(cr.stdout)["job"]
            self.assertEqual(job["stage"], "refining")
            self.assertEqual(job["sddPhase"], "refine")
            self.assertTrue(job["gates"]["afterRefine"])

            # 1. Missing refined-request.md -> blocked
            tr1 = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-oauth-login", "--stage", "specifying", "--sdd-phase", "specify"],
                root,
            )
            self.assertEqual(tr1.returncode, 2)
            self.assertIn("Missing factory/jobs/<job-id>/refined-request.md", tr1.stderr)

            # 2. STATUS: NEEDS_CONFIRMATION -> blocked
            ref_path = root / "factory" / "jobs" / "001-oauth-login" / "refined-request.md"
            ref_path.parent.mkdir(parents=True, exist_ok=True)
            ref_path.write_text(VALID_REFINED_MD.replace("STATUS: READY", "STATUS: NEEDS_CONFIRMATION", 1), encoding="utf-8")

            val_pending = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--target", str(root), "--job", "001-oauth-login", "--validate-refined-request"],
                root,
            )
            self.assertEqual(val_pending.returncode, 2)
            self.assertEqual(json.loads(val_pending.stdout)["status"], "NEEDS_CONFIRMATION")

            tr2 = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-oauth-login", "--stage", "specifying", "--sdd-phase", "specify"],
                root,
            )
            self.assertEqual(tr2.returncode, 2)
            self.assertIn("NEEDS_CONFIRMATION", tr2.stderr)

            # 3. Placeholder section -> blocked
            ref_path.write_text(
                "STATUS: READY\n\n## Enhanced Feature Prompt\nTBD\n\n"
                "## Cases & Edge-Case Coverage\nSome cases\n\n"
                "## Acceptance Criteria\n- AC-1\n\n"
                "## Non-Goals & Constraints\nNone\n\n"
                "## User Confirmation\nConfirmed\n",
                encoding="utf-8",
            )
            val_stub = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--target", str(root), "--job", "001-oauth-login", "--validate-refined-request"],
                root,
            )
            self.assertEqual(val_stub.returncode, 2)
            stub_rep = json.loads(val_stub.stdout)
            self.assertIn("enhanced feature prompt", stub_rep["missingSections"])
            self.assertIn("non-goals & constraints", stub_rep["missingSections"])

            # 4. Valid STATUS: READY, but refine gate not yet approved -> blocked on refine gate
            ref_path.write_text(VALID_REFINED_MD, encoding="utf-8")
            val_ok = run_cmd(
                [sys.executable, str(VALIDATE_SCRIPT), "--target", str(root), "--job", "001-oauth-login", "--validate-refined-request"],
                root,
            )
            self.assertEqual(val_ok.returncode, 0, val_ok.stdout + val_ok.stderr)
            self.assertTrue(json.loads(val_ok.stdout)["valid"])

            # Recover detects awaiting user confirmation
            rec_wait = run_cmd([sys.executable, str(BOARD_SCRIPT), "recover", "--target", str(root), "--job", "001-oauth-login"], root)
            self.assertEqual(rec_wait.returncode, 0, rec_wait.stderr)
            cp_wait = json.loads(rec_wait.stdout)["jobs"][0]
            self.assertEqual(cp_wait["detectedCheckpoint"], "refining_awaiting_confirmation")
            self.assertEqual(cp_wait["recommendedNextStage"], "refining")
            self.assertEqual(cp_wait["pendingGate"], "refine")

            tr3 = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-oauth-login", "--stage", "specifying", "--sdd-phase", "specify"],
                root,
            )
            self.assertEqual(tr3.returncode, 2)
            err3 = json.loads(tr3.stderr)
            self.assertEqual(err3["pendingGate"], "refine")

            # 5. Approve refine gate -> recover says refining_complete -> transition to specifying succeeds!
            ap = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "approve-gate", "--target", str(root), "--job", "001-oauth-login", "--gate", "refine", "--note", "User confirmed all cases"],
                root,
            )
            self.assertEqual(ap.returncode, 0, ap.stderr)
            self.assertIn("refine", json.loads(ap.stdout)["approvedGates"])

            rec_done = run_cmd([sys.executable, str(BOARD_SCRIPT), "recover", "--target", str(root), "--job", "001-oauth-login"], root)
            self.assertEqual(rec_done.returncode, 0, rec_done.stderr)
            cp_done = json.loads(rec_done.stdout)["jobs"][0]
            self.assertEqual(cp_done["detectedCheckpoint"], "refining_complete")
            self.assertEqual(cp_done["recommendedNextStage"], "specifying")

            tr_ok = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "001-oauth-login", "--stage", "specifying", "--sdd-phase", "specify"],
                root,
            )
            self.assertEqual(tr_ok.returncode, 0, tr_ok.stderr)
            self.assertEqual(json.loads(tr_ok.stdout)["job"]["stage"], "specifying")

    def test_skip_refine_flag_and_config_controls_tracks_and_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)

            # Verify default config from init_factory.py
            init_res = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(init_res.returncode, 0, init_res.stderr)
            pr_cfg = json.loads(init_res.stdout)["config"]["promptRefiner"]
            self.assertTrue(pr_cfg["enabled"])
            self.assertEqual(pr_cfg["tracks"], ["feature"])
            self.assertTrue(pr_cfg["requireUserConfirmation"])

            # --skip-refine starts a feature job directly in specifying
            cr_skip = run_cmd(
                [
                    sys.executable,
                    str(BOARD_SCRIPT),
                    "create-job",
                    "--target",
                    str(root),
                    "--id",
                    "001-skip-ref",
                    "--title",
                    "Direct feature",
                    "--type",
                    "feature",
                    "--skip-refine",
                ],
                root,
            )
            self.assertEqual(cr_skip.returncode, 0, cr_skip.stderr)
            job_skip = json.loads(cr_skip.stdout)["job"]
            self.assertEqual(job_skip["stage"], "specifying")
            self.assertFalse(job_skip["gates"]["afterRefine"])

            # Non-feature track (quick) starts directly in specifying by default
            cr_q = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "002-quick", "--title", "Quick chore", "--type", "quick"],
                root,
            )
            self.assertEqual(cr_q.returncode, 0, cr_q.stderr)
            self.assertEqual(json.loads(cr_q.stdout)["job"]["stage"], "specifying")

            # Custom config enabling promptRefiner for refactor without confirmation gate
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "promptRefiner": {
                            "enabled": True,
                            "tracks": ["feature", "refactor"],
                            "requireUserConfirmation": False,
                        }
                    }
                ),
                encoding="utf-8",
            )
            cr_ref = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "003-refactor", "--title", "Extract auth", "--type", "refactor"],
                root,
            )
            self.assertEqual(cr_ref.returncode, 0, cr_ref.stderr)
            job_ref = json.loads(cr_ref.stdout)["job"]
            self.assertEqual(job_ref["stage"], "refining")
            self.assertFalse(job_ref["gates"]["afterRefine"])

            # With valid refined-request.md and requireUserConfirmation=False, refactor can advance without approve-gate
            ref_path = root / "factory" / "jobs" / "003-refactor" / "refined-request.md"
            ref_path.parent.mkdir(parents=True, exist_ok=True)
            ref_path.write_text(VALID_REFINED_MD, encoding="utf-8")
            tr_ref = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "transition", "--target", str(root), "--job", "003-refactor", "--stage", "planning", "--sdd-phase", "characterize"],
                root,
            )
            self.assertEqual(tr_ref.returncode, 0, tr_ref.stderr)
            self.assertEqual(json.loads(tr_ref.stdout)["job"]["stage"], "planning")

            # Disabling promptRefiner globally starts features directly in specifying
            (root / "factory" / "config.json").write_text(
                json.dumps({"promptRefiner": {"enabled": False}}),
                encoding="utf-8",
            )
            cr_off = run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "004-off", "--title", "No refine", "--type", "feature"],
                root,
            )
            self.assertEqual(cr_off.returncode, 0, cr_off.stderr)
            self.assertEqual(json.loads(cr_off.stdout)["job"]["stage"], "specifying")

    def test_generate_pr_body_prefers_refined_request_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            run_cmd(["git", "checkout", "-b", "factory/001-oauth"], root)
            run_cmd(
                [sys.executable, str(BOARD_SCRIPT), "create-job", "--target", str(root), "--id", "001-oauth", "--title", "OAuth Login", "--type", "feature"],
                root,
            )
            job_dir = root / "factory" / "jobs" / "001-oauth"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "request.md").write_text("# Request\nadd oauth\n", encoding="utf-8")
            (job_dir / "refined-request.md").write_text(VALID_REFINED_MD, encoding="utf-8")

            pr_res = run_cmd([sys.executable, str(BOARD_SCRIPT), "generate-pr-body", "--target", str(root), "--job", "001-oauth"], root)
            self.assertEqual(pr_res.returncode, 0, pr_res.stderr)
            pr_text = (job_dir / "pr-body.md").read_text(encoding="utf-8")
            self.assertIn("PKCE support, CSRF state validation", pr_text)


if __name__ == "__main__":
    unittest.main()
