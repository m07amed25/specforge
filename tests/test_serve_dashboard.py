"""Unit & integration tests for skills/specforge/scripts/serve_dashboard.py."""

from __future__ import annotations

import json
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

                    # Traversal rejected
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base_url}/api/diff/..%2Fbad")
                    self.assertIn(ctx.exception.code, (400, 403, 404))
                finally:
                    server.shutdown()
                    server.server_close()
            finally:
                run_cmd(["git", "worktree", "remove", "--force", str(wt)], root)


if __name__ == "__main__":
    unittest.main()
