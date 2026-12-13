"""Unit tests for skills/specforge/scripts/init_factory.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "skills" / "specforge" / "scripts" / "init_factory.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def init_git_repo(path: Path, branch: str = "main") -> None:
    run_cmd(["git", "init", "-b", branch], path)
    run_cmd(["git", "config", "user.name", "Test User"], path)
    run_cmd(["git", "config", "user.email", "test@example.com"], path)
    (path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    run_cmd(["git", "add", "README.md"], path)
    run_cmd(["git", "commit", "-m", "initial commit"], path)


class TestInitFactory(unittest.TestCase):
    def test_scaffolds_factory_and_detects_clean_git_and_speckit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="trunk")
            specify_dir = root / ".specify"
            (specify_dir / "scripts" / "bash").mkdir(parents=True)
            (specify_dir / "memory").mkdir(parents=True)
            (specify_dir / "integration.json").write_text(
                json.dumps(
                    {
                        "version": "1.5.0",
                        "default_integration": "codex",
                        "integration_settings": {
                            "codex": {"script": "sh", "invoke_separator": "."}
                        },
                    }
                ),
                encoding="utf-8",
            )
            run_cmd(["git", "add", ".specify"], root)
            run_cmd(["git", "commit", "-m", "init speckit"], root)

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertTrue(data["ok"])
            self.assertTrue((root / "factory" / "board.json").is_file())
            self.assertTrue((root / "factory" / "dashboard.html").is_file())
            self.assertTrue(data["git"]["isRepo"])
            self.assertTrue(data["git"]["hasCommits"])
            self.assertEqual(data["git"]["defaultBranch"], "trunk")
            self.assertEqual(data["git"]["dirtyUserFiles"], [])
            self.assertFalse(data["git"]["dirty"])
            self.assertTrue(data["speckit"]["installed"])
            self.assertEqual(data["speckit"]["invokeSeparator"], ".")
            self.assertEqual(data["speckit"]["commands"]["specify"], "/speckit.specify")
            self.assertEqual(data["config"]["roles"], ["security", "ux", "ui", "code"])
            self.assertEqual(data["config"]["maxRounds"], 2)

    def test_separates_dirty_factory_files_from_dirty_user_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            run_cmd(["git", "add", "factory"], root)
            run_cmd(["git", "commit", "-m", "add factory"], root)

            # Mutate factory/board.json only — should NOT mark dirtyUserFiles
            board_path = root / "factory" / "board.json"
            board_path.write_text('{"version": 1, "jobs": []}\n', encoding="utf-8")

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertFalse(data["git"]["dirty"])
            self.assertEqual(data["git"]["dirtyUserFiles"], [])
            self.assertIn("factory/board.json", data["git"]["dirtyFactoryFiles"])
            self.assertTrue(data["git"]["hasFactoryChanges"])

            # Now mutate a user file — MUST mark dirty=True
            (root / "app.py").write_text("print('hi')\n", encoding="utf-8")
            proc2 = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            data2 = json.loads(proc2.stdout)
            self.assertTrue(data2["git"]["dirty"])
            self.assertIn("app.py", data2["git"]["dirtyUserFiles"])

    def test_reads_custom_factory_config_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            (root / "factory").mkdir()
            (root / "factory" / "config.json").write_text(
                json.dumps({"roles": ["security", "code", "perf"], "maxRounds": 3, "worktreeMode": "always"}),
                encoding="utf-8",
            )

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["config"]["roles"], ["security", "code", "perf"])
            self.assertEqual(data["config"]["maxRounds"], 3)
            self.assertEqual(data["config"]["worktreeMode"], "always")

    def test_init_constitution_copies_portable_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            (root / ".specify" / "memory").mkdir(parents=True)

            proc = run_cmd(
                [sys.executable, str(INIT_SCRIPT), "--target", str(root), "--init-constitution"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            const_path = root / ".specify" / "memory" / "constitution.md"
            self.assertTrue(const_path.is_file())
            text = const_path.read_text(encoding="utf-8")
            self.assertNotIn("native Claude Code skills", text)

    def test_warns_when_detached_head_has_no_default_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="feature-only")
            run_cmd(["git", "checkout", "--detach", "HEAD"], root)

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertIsNone(data["git"]["defaultBranch"])
            self.assertTrue(data["git"]["defaultBranchWarning"])

    def test_surfaces_config_warning_for_invalid_config_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            (root / "factory").mkdir()
            (root / "factory" / "config.json").write_text("{ invalid json", encoding="utf-8")

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertIsNotNone(data["config"]["warning"])
            self.assertIn("Invalid JSON", data["config"]["warning"])

    def test_loads_v3_config_fields_and_scaffolds_lessons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            (root / "factory").mkdir()
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "roles": ["security", "code", "qa"],
                        "maxRounds": 3,
                        "worktreeMode": "always",
                        "deliveryMode": "pr",
                        "checks": {"test": "python -m unittest", "lint": "ruff check ."},
                        "protectedPaths": [".github/workflows/", "migrations/"],
                        "profiles": {
                            "bugfix": {"roles": ["code", "security", "qa"], "maxRounds": 2},
                            "quick": {"roles": ["code"], "maxRounds": 1},
                        },
                    }
                ),
                encoding="utf-8",
            )

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            cfg = data["config"]
            self.assertEqual(cfg["deliveryMode"], "pr")
            self.assertEqual(cfg["checks"]["test"], "python -m unittest")
            self.assertEqual(cfg["protectedPaths"], [".github/workflows/", "migrations/"])
            self.assertEqual(cfg["profiles"]["bugfix"]["roles"], ["code", "security", "qa"])
            self.assertEqual(cfg["profiles"]["quick"]["maxRounds"], 1)
            self.assertTrue((root / "factory" / "lessons.md").is_file())

    def test_doctor_mode_detects_project_checks_and_agent_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            (root / "package.json").write_text(
                json.dumps(
                    {
                        "name": "demo-app",
                        "scripts": {
                            "lint": "eslint .",
                            "typecheck": "tsc --noEmit",
                            "test": "vitest run",
                            "build": "vite build",
                        },
                    }
                ),
                encoding="utf-8",
            )
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")

            proc = run_cmd(
                [sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only", "--doctor"],
                root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            doctor = data["doctor"]
            self.assertIn("node", doctor["detectedStacks"])
            self.assertIn("lint", doctor["detectedChecks"])
            self.assertIn("test", doctor["detectedChecks"])
            self.assertIn("build", doctor["detectedChecks"])
            self.assertTrue(doctor["hasCI"])
            self.assertIsInstance(doctor["score"], int)
            self.assertIsInstance(doctor["recommendations"], list)

    def test_prerequisites_in_json_and_cli_mode_ready_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # Non-git directory: JSON includes prerequisites with ok=False, --prereqs exits 1 without scaffolding
            proc_json = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(proc_json.returncode, 0, proc_json.stderr)
            data = json.loads(proc_json.stdout)
            prereqs = data["prerequisites"]
            self.assertFalse(prereqs["ok"])
            self.assertFalse(prereqs["featureReady"])
            self.assertIn("gitRepo", prereqs["missingRequired"])
            self.assertIn("speckit", prereqs["warnings"])

            proc_cli_fail = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--prereqs"], root)
            self.assertEqual(proc_cli_fail.returncode, 1)
            self.assertIn("[FAIL] Git repository & base branch", proc_cli_fail.stdout)
            self.assertIn("Fix:", proc_cli_fail.stdout)
            self.assertIn("Result: NOT READY", proc_cli_fail.stdout)
            self.assertFalse((root / "factory").exists())
            self.assertFalse((root / ".impeccable.md").exists())

            # Initialize git (without Spec Kit): --prereqs exits 0 with warning for SDD feature track
            init_git_repo(root, branch="main")
            proc_cli_warn = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--prereqs"], root)
            self.assertEqual(proc_cli_warn.returncode, 0, proc_cli_warn.stderr)
            self.assertIn("[PASS] Git repository & base branch", proc_cli_warn.stdout)
            self.assertIn("[WARN] GitHub Spec Kit (.specify/)", proc_cli_warn.stdout)
            self.assertIn("READY FOR NON-SDD TRACKS", proc_cli_warn.stdout)
            self.assertFalse((root / "factory").exists())
            self.assertFalse((root / ".impeccable.md").exists())

            # Add .specify/: --prereqs reports full READY
            (root / ".specify").mkdir()
            proc_cli_ok = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--prereqs"], root)
            self.assertEqual(proc_cli_ok.returncode, 0, proc_cli_ok.stderr)
            self.assertIn("[PASS] GitHub Spec Kit (.specify/)", proc_cli_ok.stdout)
            self.assertIn("Result: READY (all required prerequisites and Spec Kit detected).", proc_cli_ok.stdout)

    def test_scaffolds_impeccable_context_and_keeps_git_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            (root / "package.json").write_text(
                json.dumps({"name": "demo-web", "dependencies": {"react": "^19.0.0"}}),
                encoding="utf-8",
            )
            run_cmd(["git", "add", "package.json"], root)
            run_cmd(["git", "commit", "-m", "add web app"], root)

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertTrue(data["frontend"]["detected"])
            self.assertIn("web", data["frontend"]["kinds"])
            self.assertTrue((root / ".impeccable.md").is_file())
            self.assertFalse(data["git"]["dirty"])
            self.assertEqual(data["git"]["dirtyUserFiles"], [])
            self.assertIn(".impeccable.md", data["git"]["dirtyFactoryFiles"])
            self.assertTrue(data["impeccable"]["enabled"])
            self.assertTrue(data["impeccable"]["applicable"])
            self.assertTrue(data["impeccable"]["contextExists"])
            self.assertEqual(data["impeccable"]["contextFile"], ".impeccable.md")
            self.assertEqual(data["impeccable"]["installCommand"], "npx skills add pbakaus/impeccable")
            self.assertEqual(data["impeccable"]["initCommand"], "/impeccable init")

    def test_detects_installed_impeccable_skill_and_passes_prereqs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            (root / "index.html").write_text("<!doctype html><html></html>\n", encoding="utf-8")
            skill_dir = root / ".claude" / "skills" / "impeccable"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("# Impeccable\n", encoding="utf-8")

            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertTrue(data["impeccable"]["installed"])
            self.assertFalse((root / ".impeccable.md").exists())
            imp_check = next(c for c in data["prerequisites"]["checks"] if c["id"] == "impeccable")
            self.assertEqual(imp_check["status"], "pass")
            self.assertTrue(imp_check["ok"])

    def test_impeccable_config_disabled_require_for_ui_and_custom_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            (root / "factory").mkdir()
            (root / "factory" / "config.json").write_text(
                json.dumps({"impeccable": {"enabled": False}}),
                encoding="utf-8",
            )
            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertFalse((root / ".impeccable.md").exists())
            imp_check = next(c for c in data["prerequisites"]["checks"] if c["id"] == "impeccable")
            self.assertEqual(imp_check["status"], "info")

            # Custom contextFile without overwriting existing file
            (root / "PRODUCT.md").write_text("# Custom Product\n", encoding="utf-8")
            (root / "factory" / "config.json").write_text(
                json.dumps({"impeccable": {"enabled": True, "contextFile": "PRODUCT.md"}}),
                encoding="utf-8",
            )
            proc2 = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertEqual((root / "PRODUCT.md").read_text(encoding="utf-8"), "# Custom Product\n")

            # requireForUi fails prereqs when skill is not installed locally (using isolated HOME)
            (root / "factory" / "config.json").write_text(
                json.dumps({"impeccable": {"enabled": True, "onlyForFrontend": False, "requireForUi": True}}),
                encoding="utf-8",
            )
            import importlib.util

            spec = importlib.util.spec_from_file_location("init_factory_mod", INIT_SCRIPT)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cfg = mod.load_factory_config(root)
            imp_info = mod.detect_impeccable_info(root, cfg, home_dir=root / "_fake_home")
            self.assertFalse(imp_info["installed"])
            git_info = mod.detect_git_info(root)
            sk_info = mod.detect_speckit_info(root)
            prereqs = mod.detect_prerequisites(root, git_info, sk_info, cfg, imp_info)
            imp_check_req = next(c for c in prereqs["checks"] if c["id"] == "impeccable")
            self.assertTrue(imp_check_req["required"])
            self.assertEqual(imp_check_req["status"], "fail")
            self.assertFalse(prereqs["ok"])
            self.assertIn("impeccable", prereqs["missingRequired"])

    def test_custom_context_file_scaffolding_stays_clean_and_blocks_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            root = parent / "repo"
            root.mkdir()
            init_git_repo(root, branch="main")
            (root / "factory").mkdir()

            # New custom contextFile inside repo: scaffolded cleanly without dirtyUserFiles
            (root / "factory" / "config.json").write_text(
                json.dumps({"impeccable": {"enabled": True, "onlyForFrontend": False, "contextFile": "docs/DESIGN.md"}}),
                encoding="utf-8",
            )
            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue((root / "docs" / "DESIGN.md").is_file())
            self.assertFalse(data["git"]["dirty"])
            self.assertEqual(data["git"]["dirtyUserFiles"], [])
            self.assertIn("docs/DESIGN.md", data["git"]["dirtyFactoryFiles"])

            # Path traversal rejected with config.warning and never written outside repo
            (root / "factory" / "config.json").write_text(
                json.dumps({"impeccable": {"enabled": True, "contextFile": "../escaped.md"}}),
                encoding="utf-8",
            )
            proc_bad = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            self.assertEqual(proc_bad.returncode, 0, proc_bad.stderr)
            data_bad = json.loads(proc_bad.stdout)
            self.assertFalse((parent / "escaped.md").exists())
            self.assertIsNotNone(data_bad["config"]["warning"])
            self.assertEqual(data_bad["config"]["impeccable"]["contextFile"], ".impeccable.md")

    def test_install_impeccable_handles_missing_npx_timeout_and_cli_failure(self) -> None:
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("init_factory_mod", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            with patch.object(mod.shutil, "which", return_value=None):
                res = mod.install_impeccable(root)
            self.assertFalse(res["ok"])
            self.assertTrue(res["attempted"])
            self.assertIn("npx", res["error"])

            # Timeout handled cleanly and non-interactive flags passed
            with patch.object(mod.shutil, "which", return_value="npx"), patch.object(
                mod.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(cmd="npx", timeout=120),
            ) as mock_run:
                res_to = mod.install_impeccable(root)
            self.assertFalse(res_to["ok"])
            self.assertIn("timed out", res_to["error"].lower())
            called_args = mock_run.call_args[0][0]
            called_kwargs = mock_run.call_args[1]
            self.assertIn("-y", called_args)
            self.assertEqual(called_kwargs.get("stdin"), subprocess.DEVNULL)
            self.assertEqual(called_kwargs.get("encoding"), "utf-8")

            # --check-only --install-impeccable must remain read-only
            proc_ro = run_cmd(
                [sys.executable, str(INIT_SCRIPT), "--target", str(root), "--check-only", "--install-impeccable"],
                root,
            )
            self.assertEqual(proc_ro.returncode, 0, proc_ro.stderr)
            data_ro = json.loads(proc_ro.stdout)
            self.assertNotIn("impeccableInstall", data_ro)
            self.assertFalse((root / ".impeccable.md").exists())

    def test_detect_impeccable_ignores_unreadable_home_candidates(self) -> None:
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("init_factory_mod", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            fake_home = Path(tmp) / "restricted-home"
            fake_home.mkdir()
            (root / ".claude" / "skills" / "impeccable").mkdir(parents=True)

            orig_is_dir = Path.is_dir

            def guarded_is_dir(path_self: Path) -> bool:
                if str(path_self).startswith(str(fake_home)):
                    raise PermissionError(13, "Access is denied", str(path_self))
                return orig_is_dir(path_self)

            with patch.object(Path, "is_dir", guarded_is_dir):
                info = mod.detect_impeccable_info(
                    root,
                    {"impeccable": {"enabled": True, "contextFile": ".impeccable.md"}},
                    home_dir=fake_home,
                )

            self.assertTrue(info["installed"])
            self.assertEqual(info["skillLocations"], [".claude/skills/impeccable"])

    def test_skips_impeccable_on_backend_repo_even_with_factory_dashboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            (root / "pyproject.toml").write_text("[project]\nname = 'api-service'\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("print('ok')\n", encoding="utf-8")
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "add backend"], root)

            # First init scaffolds factory/dashboard.html — must NOT trigger frontend detection or .impeccable.md
            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--doctor"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertTrue((root / "factory" / "dashboard.html").is_file())
            self.assertFalse(data["frontend"]["detected"])
            self.assertEqual(data["frontend"]["kinds"], [])
            self.assertFalse(data["impeccable"]["applicable"])
            self.assertFalse((root / ".impeccable.md").exists())
            imp_check = next(c for c in data["prerequisites"]["checks"] if c["id"] == "impeccable")
            self.assertEqual(imp_check["status"], "info")
            self.assertTrue(imp_check["ok"])
            self.assertFalse(any("impeccable" in r.lower() for r in data["doctor"]["recommendations"]))

            # Running --install-impeccable on a backend repo without --force-impeccable skips cleanly
            proc_inst = run_cmd(
                [sys.executable, str(INIT_SCRIPT), "--target", str(root), "--install-impeccable"],
                root,
            )
            self.assertEqual(proc_inst.returncode, 0, proc_inst.stderr)
            data_inst = json.loads(proc_inst.stdout)
            self.assertTrue(data_inst["impeccableInstall"]["skipped"])
            self.assertTrue(data_inst["impeccableInstall"]["ok"])
            self.assertFalse((root / ".impeccable.md").exists())

    def test_detects_frontend_web_mobile_desktop_monorepo_and_malformed_json(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("init_factory_mod", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # 1. Monorepo web app (apps/web/package.json with next)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "apps" / "web").mkdir(parents=True)
            (root / "apps" / "web" / "package.json").write_text(
                json.dumps({"dependencies": {"next": "^15.0.0"}}),
                encoding="utf-8",
            )
            info = mod.detect_frontend_info(root)
            self.assertTrue(info["detected"])
            self.assertIn("web", info["kinds"])

        # 2. Flutter mobile app
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pubspec.yaml").write_text("name: my_app\ndependencies:\n  flutter:\n    sdk: flutter\n", encoding="utf-8")
            info = mod.detect_frontend_info(root)
            self.assertTrue(info["detected"])
            self.assertIn("mobile", info["kinds"])

        # 3. Desktop Tauri app
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src-tauri").mkdir()
            (root / "src-tauri" / "tauri.conf.json").write_text("{}", encoding="utf-8")
            info = mod.detect_frontend_info(root)
            self.assertTrue(info["detected"])
            self.assertIn("desktop", info["kinds"])

        # 4. Malformed package.json never crashes
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text("{ broken json", encoding="utf-8")
            info = mod.detect_frontend_info(root)
            self.assertFalse(info["detected"])

    def test_force_impeccable_scaffolds_on_greenfield_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--force-impeccable"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertFalse(data["frontend"]["detected"])
            self.assertTrue(data["impeccable"]["applicable"])
            self.assertTrue((root / ".impeccable.md").is_file())

    def test_superpowers_config_parsing_sanitization_and_role_resolution(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("init_factory_sp_cfg", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "factory").mkdir(parents=True)
            # Defaults when no config.json exists
            default_cfg = mod.load_factory_config(root)
            self.assertTrue(default_cfg["superpowers"]["enabled"])
            self.assertEqual(default_cfg["superpowers"]["injectMode"], "auto")
            self.assertEqual(default_cfg["superpowers"]["maxSkillChars"], 4000)
            self.assertFalse(default_cfg["superpowers"]["requireInstalled"])
            self.assertEqual(mod.resolve_superpowers_for_role(default_cfg, "prompt-refiner"), ["brainstorming"])
            self.assertEqual(mod.resolve_superpowers_for_role(default_cfg, "spec-coordinator"), ["writing-plans"])
            self.assertEqual(mod.resolve_superpowers_for_role(default_cfg, "bug-investigator"), ["systematic-debugging"])
            self.assertIn("test-driven-development", mod.resolve_superpowers_for_role(default_cfg, "builder"))
            self.assertEqual(
                mod.resolve_superpowers_for_role(default_cfg, "reviewer-security"),
                ["requesting-code-review", "verification-before-completion"],
            )
            self.assertEqual(
                mod.resolve_superpowers_for_role(default_cfg, "security"),
                ["requesting-code-review", "verification-before-completion"],
            )
            self.assertEqual(
                mod.resolve_superpowers_for_role(default_cfg, "approver"),
                ["verification-before-completion"],
            )

            # Custom overrides + invalid/traversal values sanitized safely
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "superpowers": {
                            "enabled": True,
                            "injectMode": "invalid-mode",
                            "maxSkillChars": 999999,
                            "requireInstalled": True,
                            "roleSkills": {
                                "builder": [],
                                "security": ["requesting-code-review", "../../etc/passwd", "BAD SLUG!"],
                                "reviewer": ["verification-before-completion"],
                                "../escape": ["brainstorming"],
                                "approver": "not-a-list",
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )
            cfg = mod.load_factory_config(root)
            self.assertEqual(cfg["superpowers"]["injectMode"], "auto")
            self.assertEqual(cfg["superpowers"]["maxSkillChars"], 4000)
            self.assertTrue(cfg["superpowers"]["requireInstalled"])
            self.assertEqual(mod.resolve_superpowers_for_role(cfg, "builder"), [])
            self.assertEqual(mod.resolve_superpowers_for_role(cfg, "security"), ["requesting-code-review"])
            self.assertEqual(mod.resolve_superpowers_for_role(cfg, "reviewer-security"), ["requesting-code-review"])
            self.assertEqual(mod.resolve_superpowers_for_role(cfg, "code"), ["verification-before-completion"])
            self.assertNotIn("../escape", cfg["superpowers"]["roleSkills"])

            # Master disable suppresses all roles
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": False}}),
                encoding="utf-8",
            )
            disabled_cfg = mod.load_factory_config(root)
            self.assertEqual(mod.resolve_superpowers_for_role(disabled_cfg, "prompt-refiner"), [])
            self.assertEqual(mod.resolve_superpowers_for_role(disabled_cfg, "builder"), [])

    def test_detect_superpowers_across_repo_and_global_plugin_paths(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("init_factory_sp_det", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            home = base / "home"
            root.mkdir()
            home.mkdir()

            # Repo-local skill overrides global plugin skill of same slug
            repo_bs = root / ".agents" / "skills" / "brainstorming" / "SKILL.md"
            repo_bs.parent.mkdir(parents=True)
            repo_bs.write_text("---\nname: brainstorming\n---\n# Repo Brainstorming\n", encoding="utf-8")

            global_bs = home / ".gemini" / "config" / "plugins" / "superpowers" / "skills" / "brainstorming" / "SKILL.md"
            global_bs.parent.mkdir(parents=True)
            global_bs.write_text("---\nname: brainstorming\n---\n# Global Brainstorming\n", encoding="utf-8")

            global_tdd = home / ".gemini" / "config" / "plugins" / "superpowers" / "skills" / "test-driven-development" / "SKILL.md"
            global_tdd.parent.mkdir(parents=True)
            global_tdd.write_text("# TDD\n", encoding="utf-8")

            claude_wp = (
                home / ".claude" / "plugins" / "cache" / "obra" / "superpowers" / "1.0.0" / "skills" / "writing-plans" / "SKILL.md"
            )
            claude_wp.parent.mkdir(parents=True)
            claude_wp.write_text("# Writing Plans\n", encoding="utf-8")

            cfg = mod.load_factory_config(root)
            info = mod.detect_superpowers_info(root, cfg, home_dir=home)
            self.assertTrue(info["installed"])
            self.assertEqual(info["installedCount"], 3)
            self.assertEqual(info["installedSkills"], ["brainstorming", "test-driven-development", "writing-plans"])
            self.assertIn("systematic-debugging", info["missingCoreSkills"])
            self.assertEqual(info["skillPaths"]["brainstorming"], ".agents/skills/brainstorming/SKILL.md")
            self.assertTrue(info["skillPaths"]["test-driven-development"].startswith("~/"))
            self.assertTrue(info["skillPaths"]["writing-plans"].startswith("~/"))

            resolved = mod.resolve_superpowers_skill_files(root, cfg, home_dir=home)
            self.assertEqual(resolved["brainstorming"], repo_bs.resolve())
            self.assertEqual(resolved["test-driven-development"], global_tdd.resolve())
            self.assertEqual(resolved["writing-plans"], claude_wp.resolve())

    def test_superpowers_prereqs_doctor_and_disabled_mode(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("init_factory_sp_pr", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            empty_home = base / "empty_home"
            root.mkdir()
            empty_home.mkdir()
            init_git_repo(root, branch="main")

            # 1. Uninstalled + default requireInstalled=False -> warn (not required)
            cfg = mod.load_factory_config(root)
            git_info = mod.detect_git_info(root)
            sk_info = mod.detect_speckit_info(root)
            imp_info = mod.detect_impeccable_info(root, cfg, home_dir=empty_home)
            sp_info = mod.detect_superpowers_info(root, cfg, home_dir=empty_home)
            prereqs = mod.detect_prerequisites(root, git_info, sk_info, cfg, imp_info, sp_info)
            sp_check = next(c for c in prereqs["checks"] if c["id"] == "superpowers")
            self.assertEqual(sp_check["status"], "warn")
            self.assertFalse(sp_check["required"])
            self.assertEqual(sp_check["fix"], mod.SUPERPOWERS_INSTALL_CMD)
            self.assertTrue(prereqs["ok"])

            doctor = mod.run_doctor(root, git_info, sk_info, cfg, imp_info, sp_info)
            self.assertEqual(doctor["maxScore"], 100)
            self.assertFalse(doctor["readiness"]["superpowersConfigured"])
            self.assertTrue(any("superpowers" in r.lower() for r in doctor["recommendations"]))

            # 2. Uninstalled + requireInstalled=True -> fail (required)
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": True, "requireInstalled": True}}),
                encoding="utf-8",
            )
            cfg_req = mod.load_factory_config(root)
            sp_req = mod.detect_superpowers_info(root, cfg_req, home_dir=empty_home)
            prereqs_req = mod.detect_prerequisites(root, git_info, sk_info, cfg_req, imp_info, sp_req)
            sp_check_req = next(c for c in prereqs_req["checks"] if c["id"] == "superpowers")
            self.assertEqual(sp_check_req["status"], "fail")
            self.assertTrue(sp_check_req["required"])
            self.assertFalse(prereqs_req["ok"])

            # 3. Disabled -> info (ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": False}}),
                encoding="utf-8",
            )
            cfg_off = mod.load_factory_config(root)
            sp_off = mod.detect_superpowers_info(root, cfg_off, home_dir=empty_home)
            prereqs_off = mod.detect_prerequisites(root, git_info, sk_info, cfg_off, imp_info, sp_off)
            sp_check_off = next(c for c in prereqs_off["checks"] if c["id"] == "superpowers")
            self.assertEqual(sp_check_off["status"], "info")
            self.assertTrue(sp_check_off["ok"])

            # 4. Installed -> pass (ok=True)
            skill_md = root / ".agents" / "skills" / "brainstorming" / "SKILL.md"
            skill_md.parent.mkdir(parents=True)
            skill_md.write_text("# Brainstorming\n", encoding="utf-8")
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": True, "requireInstalled": True}}),
                encoding="utf-8",
            )
            cfg_on = mod.load_factory_config(root)
            sp_on = mod.detect_superpowers_info(root, cfg_on, home_dir=empty_home)
            prereqs_on = mod.detect_prerequisites(root, git_info, sk_info, cfg_on, imp_info, sp_on)
            sp_check_on = next(c for c in prereqs_on["checks"] if c["id"] == "superpowers")
            self.assertEqual(sp_check_on["status"], "pass")
            self.assertTrue(sp_check_on["ok"])
            self.assertTrue(prereqs_on["ok"])

    def test_install_superpowers_flag_mocked_and_disabled_skip(self) -> None:
        import importlib.util
        from unittest import mock

        spec = importlib.util.spec_from_file_location("init_factory_sp_inst", INIT_SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root, branch="main")
            (root / "factory").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"superpowers": {"enabled": False}}),
                encoding="utf-8",
            )
            proc = run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root), "--install-superpowers"], root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["superpowersInstall"]["skipped"])
            self.assertTrue(data["superpowersInstall"]["ok"])

            with mock.patch.object(mod.shutil, "which", return_value=None):
                res_missing = mod.install_superpowers(root)
                self.assertFalse(res_missing["ok"])
                self.assertIn("npx not found", res_missing["error"])

            fake_proc = subprocess.CompletedProcess(
                args=["npx", "--yes", "skills", "add", "obra/superpowers", "-y"],
                returncode=0,
                stdout="installed superpowers",
                stderr="",
            )
            with mock.patch.object(mod.shutil, "which", return_value="npx"), mock.patch.object(
                mod.subprocess, "run", return_value=fake_proc
            ) as mock_run:
                res_ok = mod.install_superpowers(root)
                self.assertTrue(res_ok["ok"])
                self.assertTrue(res_ok["attempted"])
                called_cmd = mock_run.call_args[0][0]
                self.assertEqual(called_cmd, ["npx", "--yes", "skills", "add", "obra/superpowers", "-y"])


if __name__ == "__main__":
    unittest.main()
