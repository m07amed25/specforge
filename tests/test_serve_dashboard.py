"""Unit & integration tests for skills/specforge/scripts/serve_dashboard.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "specforge" / "scripts"
INIT_SCRIPT = SCRIPTS_DIR / "init_factory.py"
BOARD_SCRIPT = SCRIPTS_DIR / "board.py"


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


class TestServeDashboard(unittest.TestCase):
    def test_serves_dashboard_worktree_artifacts_diff_api_and_blocks_traversal(self) -> None:
        sys.path.insert(0, str(SCRIPTS_DIR))
        import serve_dashboard  # type: ignore

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_cmd(["git", "init", "-b", "main"], root)
            run_cmd(["git", "config", "user.name", "Test User"], root)
            run_cmd(["git", "config", "user.email", "test@example.com"], root)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            run_cmd(["git", "add", "README.md"], root)
            run_cmd(["git", "commit", "-m", "init"], root)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)

            wt = root.parent / (root.name + "-wt-srv")
            try:
                res = run_cmd(["git", "worktree", "add", str(wt), "-b", "factory/001-srv", "main"], root)
                self.assertEqual(res.returncode, 0, res.stderr)
                run_cmd(
                    [
                        sys.executable,
                        str(BOARD_SCRIPT),
                        "create-job",
                        "--target",
                        str(root),
                        "--id",
                        "001-srv",
                        "--title",
                        "Server test",
                        "--worktree-path",
                        str(wt),
                    ],
                    root,
                )
                (wt / "specs" / "001-srv").mkdir(parents=True)
                (wt / "specs" / "001-srv" / "spec.md").write_text("# Worktree Spec\nHello!\n", encoding="utf-8")
                (wt / "feature.py").write_text("print('ok')\n", encoding="utf-8")
                run_cmd(["git", "add", "specs", "feature.py"], wt)
                run_cmd(["git", "commit", "-m", "add feature"], wt)

                server = serve_dashboard.create_server(root, host="127.0.0.1", port=0)
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    base_url = f"http://127.0.0.1:{port}"

                    # Board JSON served
                    with urllib.request.urlopen(f"{base_url}/factory/board.json") as r:
                        self.assertEqual(r.status, 200)
                        board = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(board["jobs"][0]["id"], "001-srv")

                    # Transparent worktree spec resolution
                    with urllib.request.urlopen(f"{base_url}/specs/001-srv/spec.md") as r:
                        self.assertEqual(r.status, 200)
                        self.assertIn("Worktree Spec", r.read().decode("utf-8"))

                    # Live diff API
                    with urllib.request.urlopen(f"{base_url}/api/diff/001-srv") as r:
                        self.assertEqual(r.status, 200)
                        diff_data = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(diff_data["ok"])
                        self.assertIn("feature.py", diff_data["stat"])
                        self.assertIn("print('ok')", diff_data["diff"])

                    # Health includes repoRoot, port, pid
                    with urllib.request.urlopen(f"{base_url}/api/health") as r:
                        self.assertEqual(r.status, 200)
                        health = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(health["ok"])
                        self.assertEqual(health["mode"], "specforge-server")
                        self.assertEqual(Path(health["repoRoot"]).resolve(), root.resolve())
                        self.assertEqual(health["port"], port)
                        self.assertIsInstance(health["pid"], int)

                    # Traversal rejected
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base_url}/api/diff/..%2Fbad")
                    self.assertIn(ctx.exception.code, (400, 403, 404))
                finally:
                    server.shutdown()
                    server.server_close()
            finally:
                run_cmd(["git", "worktree", "remove", "--force", str(wt)], root)

    def test_ensure_starts_background_reuses_same_repo_and_stops_cleanly(self) -> None:
        server_script = SCRIPTS_DIR / "serve_dashboard.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_cmd(["git", "init", "-b", "main"], root)
            run_cmd(["git", "config", "user.name", "Test User"], root)
            run_cmd(["git", "config", "user.email", "test@example.com"], root)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            run_cmd(["git", "add", "."], root)
            run_cmd(["git", "commit", "-m", "init factory"], root)

            try:
                first = run_cmd(
                    [sys.executable, str(server_script), "--target", str(root), "--ensure", "--port", "0", "--no-open", "--json"],
                    root,
                )
                self.assertEqual(first.returncode, 0, first.stderr)
                data1 = json.loads(first.stdout)
                self.assertTrue(data1["ok"])
                self.assertTrue(data1["running"])
                self.assertFalse(data1["alreadyRunning"])
                self.assertFalse(data1["browserOpened"])
                self.assertGreater(data1["port"], 0)
                self.assertTrue(data1["url"].endswith("/factory/dashboard.html"))
                self.assertIn(data1["url"], data1["message"])

                # Dashboard is actually live over HTTP
                with urllib.request.urlopen(data1["url"]) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("SpecForge", resp.read().decode("utf-8"))

                # No untracked files created inside repo
                status_git = run_cmd(["git", "status", "--porcelain"], root)
                self.assertEqual(status_git.stdout.strip(), "")

                # Second --ensure reuses existing server instead of spawning a duplicate
                second = run_cmd(
                    [sys.executable, str(server_script), "--target", str(root), "--ensure", "--port", "0", "--no-open", "--json"],
                    root,
                )
                self.assertEqual(second.returncode, 0, second.stderr)
                data2 = json.loads(second.stdout)
                self.assertTrue(data2["ok"])
                self.assertTrue(data2["running"])
                self.assertTrue(data2["alreadyRunning"])
                self.assertEqual(data2["url"], data1["url"])
                self.assertEqual(data2["pid"], data1["pid"])

                # --status reports running
                st = run_cmd(
                    [sys.executable, str(server_script), "--target", str(root), "--status", "--json"],
                    root,
                )
                self.assertEqual(st.returncode, 0, st.stderr)
                st_data = json.loads(st.stdout)
                self.assertTrue(st_data["running"])
                self.assertEqual(st_data["pid"], data1["pid"])
            finally:
                stopped = run_cmd(
                    [sys.executable, str(server_script), "--target", str(root), "--stop", "--json"],
                    root,
                )
                self.assertEqual(stopped.returncode, 0, stopped.stderr)
                stop_data = json.loads(stopped.stdout)
                self.assertTrue(stop_data["ok"])
                self.assertTrue(stop_data["stopped"])

            st_after = run_cmd(
                [sys.executable, str(server_script), "--target", str(root), "--status", "--json"],
                root,
            )
            self.assertEqual(st_after.returncode, 0, st_after.stderr)
            self.assertFalse(json.loads(st_after.stdout)["running"])

    def test_ensure_picks_free_port_when_preferred_port_belongs_to_other_repo(self) -> None:
        sys.path.insert(0, str(SCRIPTS_DIR))
        import serve_dashboard  # type: ignore

        server_script = SCRIPTS_DIR / "serve_dashboard.py"
        with tempfile.TemporaryDirectory() as tmp_a, tempfile.TemporaryDirectory() as tmp_b:
            repo_a = Path(tmp_a)
            repo_b = Path(tmp_b)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(repo_a)], repo_a)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(repo_b)], repo_b)

            server_a = serve_dashboard.create_server(repo_a, host="127.0.0.1", port=0)
            busy_port = server_a.server_address[1]
            thread_a = threading.Thread(target=server_a.serve_forever, daemon=True)
            thread_a.start()
            try:
                res_b = run_cmd(
                    [
                        sys.executable,
                        str(server_script),
                        "--target",
                        str(repo_b),
                        "--ensure",
                        "--port",
                        str(busy_port),
                        "--no-open",
                        "--json",
                    ],
                    repo_b,
                )
                self.assertEqual(res_b.returncode, 0, res_b.stderr)
                data_b = json.loads(res_b.stdout)
                self.assertTrue(data_b["ok"])
                self.assertFalse(data_b["alreadyRunning"])
                self.assertNotEqual(data_b["port"], busy_port)

                with urllib.request.urlopen(f"http://127.0.0.1:{data_b['port']}/api/health") as r:
                    health_b = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(Path(health_b["repoRoot"]).resolve(), repo_b.resolve())
            finally:
                run_cmd([sys.executable, str(server_script), "--target", str(repo_b), "--stop", "--json"], repo_b)
                server_a.shutdown()
                server_a.server_close()

    def test_ensure_opens_browser_on_first_start_only(self) -> None:
        from unittest import mock

        sys.path.insert(0, str(SCRIPTS_DIR))
        import serve_dashboard  # type: ignore

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_cmd([sys.executable, str(INIT_SCRIPT), "--target", str(root)], root)
            clean_env = {k: v for k, v in os.environ.items() if k != "SPECFORGE_NO_OPEN"}
            clean_env["DISPLAY"] = ":0"
            try:
                with (
                    mock.patch.dict(os.environ, clean_env, clear=True),
                    mock.patch.object(serve_dashboard.webbrowser, "open", return_value=True) as open_mock,
                ):
                    res1 = serve_dashboard.ensure_dashboard_server(root, host="127.0.0.1", port=0, open_browser=True)
                    self.assertTrue(res1["ok"])
                    self.assertFalse(res1["alreadyRunning"])
                    self.assertTrue(res1["browserOpened"])
                    open_mock.assert_called_once_with(res1["url"])

                    res2 = serve_dashboard.ensure_dashboard_server(root, host="127.0.0.1", port=0, open_browser=True)
                    self.assertTrue(res2["ok"])
                    self.assertTrue(res2["alreadyRunning"])
                    self.assertFalse(res2["browserOpened"])
                    open_mock.assert_called_once()
            finally:
                serve_dashboard.stop_dashboard_server(root)

    def test_open_browser_safe_respects_headless_linux_and_opt_out(self) -> None:
        from unittest import mock

        sys.path.insert(0, str(SCRIPTS_DIR))
        import serve_dashboard  # type: ignore

        url = "http://127.0.0.1:8000/factory/dashboard.html"
        with mock.patch.object(serve_dashboard.webbrowser, "open", return_value=True) as open_mock:
            with mock.patch.dict(os.environ, {"SPECFORGE_NO_OPEN": "1", "DISPLAY": ":0"}, clear=True):
                self.assertFalse(serve_dashboard._open_browser_safe(url))
            open_mock.assert_not_called()

            with (
                mock.patch.object(serve_dashboard.sys, "platform", "linux"),
                mock.patch.dict(os.environ, {}, clear=True),
            ):
                self.assertFalse(serve_dashboard._open_browser_safe(url))
            open_mock.assert_not_called()

            with (
                mock.patch.object(serve_dashboard.sys, "platform", "linux"),
                mock.patch.dict(os.environ, {"DISPLAY": ":0"}, clear=True),
            ):
                self.assertTrue(serve_dashboard._open_browser_safe(url))
            open_mock.assert_called_once_with(url)

    def test_dashboard_config_defaults_and_validation(self) -> None:
        sys.path.insert(0, str(SCRIPTS_DIR))
        from init_factory import load_factory_config  # type: ignore

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            defaults = load_factory_config(root)["dashboard"]
            self.assertEqual(defaults, {"autoOpen": True, "host": "127.0.0.1", "port": 8000})

            (root / "factory").mkdir(parents=True)
            (root / "factory" / "config.json").write_text(
                json.dumps({"dashboard": {"autoOpen": False, "host": "localhost", "port": 8123}}),
                encoding="utf-8",
            )
            custom = load_factory_config(root)["dashboard"]
            self.assertEqual(custom, {"autoOpen": False, "host": "localhost", "port": 8123})

            # Non-localhost hosts and invalid ports fall back safely
            (root / "factory" / "config.json").write_text(
                json.dumps({"dashboard": {"autoOpen": "yes", "host": "0.0.0.0", "port": -1}}),
                encoding="utf-8",
            )
            sanitized = load_factory_config(root)["dashboard"]
            self.assertEqual(sanitized, {"autoOpen": True, "host": "127.0.0.1", "port": 8000})


if __name__ == "__main__":
    unittest.main()
