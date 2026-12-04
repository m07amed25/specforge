#!/usr/bin/env python3
"""Zero-dependency local HTTP server for the SpecForge Visual Dashboard.

Solves common local dashboard pain points while remaining 100% optional:
  - Always serves from the repository root so both `factory/` and `specs/` load inline
  - Transparently resolves `specs/<job-id>/*` and `factory/jobs/<job-id>/*` from active
    git worktrees recorded in `factory/board.json`
  - Exposes read-only `GET /api/diff/<job-id>` for live commit/diff inspection in the drawer
  - Exposes `GET /api/health` for progressive enhancement in `dashboard.html`
  - Binds strictly to localhost (`127.0.0.1`) with path-traversal protection
"""

from __future__ import annotations

import argparse
import functools
import json
import mimetypes
import re
import sys
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import detect_git_info, run_git  # noqa: E402

SAFE_JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
MAX_DIFF_CHARS = 120_000


def _load_board_jobs(repo_root: Path) -> list[dict]:
    board_path = repo_root / "factory" / "board.json"
    if not board_path.is_file():
        return []
    try:
        data = json.loads(board_path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get("jobs"), list):
            return data["jobs"]
    except (OSError, json.JSONDecodeError):
        pass
    return []


def _find_job_worktree(repo_root: Path, job_id: str) -> Path | None:
    for job in _load_board_jobs(repo_root):
        if job.get("id") == job_id and job.get("worktreePath"):
            wt = Path(job["worktreePath"])
            if not wt.is_absolute():
                wt = (repo_root / wt).resolve()
            else:
                wt = wt.resolve()
            if wt.is_dir():
                return wt
    return None


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _resolve_worktree_artifact(repo_root: Path, url_path: str) -> Path | None:
    """Resolve /specs/<job-id>/... or /factory/jobs/<job-id>/... inside an active worktree."""
    parts = [p for p in url_path.split("/") if p]
    if any(p in (".", "..") for p in parts):
        return None

    job_id: str | None = None
    if len(parts) >= 3 and parts[0] == "specs":
        job_id = parts[1]
    elif len(parts) >= 4 and parts[0] == "factory" and parts[1] == "jobs":
        job_id = parts[2]
    else:
        return None

    if not SAFE_JOB_ID_RE.match(job_id):
        return None

    wt = _find_job_worktree(repo_root, job_id)
    if wt is None:
        return None

    candidate = (wt / Path(*parts)).resolve()
    if not _is_within(candidate, wt) or not candidate.is_file():
        return None
    return candidate


def _build_diff_payload(repo_root: Path, job_id: str) -> tuple[int, dict]:
    if not SAFE_JOB_ID_RE.match(job_id):
        return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid job ID"}

    jobs = _load_board_jobs(repo_root)
    job = next((j for j in jobs if j.get("id") == job_id), None)
    branch = job.get("branch") if job else f"factory/{job_id}"
    git_info = detect_git_info(repo_root)
    base_branch = git_info.get("defaultBranch") or "main"

    rc_ref, _ = run_git(repo_root, "rev-parse", "--verify", "--quiet", branch)
    if rc_ref != 0:
        return HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Branch '{branch}' not found"}

    _, stat = run_git(repo_root, "diff", "--stat", f"{base_branch}...{branch}")
    _, commits_raw = run_git(repo_root, "log", "--oneline", f"{base_branch}..{branch}")
    _, diff_raw = run_git(
        repo_root,
        "diff",
        "--no-color",
        f"{base_branch}...{branch}",
        "--",
        ".",
        ":(exclude)factory/jobs",
    )
    truncated = len(diff_raw) > MAX_DIFF_CHARS
    diff_text = diff_raw[:MAX_DIFF_CHARS] if truncated else diff_raw

    return HTTPStatus.OK, {
        "ok": True,
        "jobId": job_id,
        "branch": branch,
        "baseBranch": base_branch,
        "stat": stat,
        "commits": [ln for ln in commits_raw.splitlines() if ln.strip()],
        "diff": diff_text,
        "truncated": truncated,
    }


class SpecForgeHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, repo_root: Path, **kwargs):
        self.repo_root = repo_root.resolve()
        super().__init__(*args, directory=str(self.repo_root), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, file_path: Path) -> None:
        ctype, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix.lower() in (".md", ".txt", ".yaml", ".yml", ".toml"):
            ctype = "text/plain; charset=utf-8"
        elif ctype is None:
            ctype = "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        decoded_path = urllib.parse.unquote(parsed.path)

        if ".." in decoded_path.split("/") or "\\" in decoded_path:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Path traversal forbidden"})
            return

        if decoded_path in ("/", "/index.html"):
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/factory/dashboard.html")
            self.end_headers()
            return

        if decoded_path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True, "mode": "specforge-server"})
            return

        if decoded_path.startswith("/api/diff/"):
            job_id = decoded_path[len("/api/diff/") :]
            status, payload = _build_diff_payload(self.repo_root, job_id)
            self._send_json(status, payload)
            return

        # Serve regular file from repo_root, falling back transparently to active worktree
        rel_parts = [p for p in decoded_path.split("/") if p]
        primary_path = (self.repo_root / Path(*rel_parts)).resolve() if rel_parts else self.repo_root
        if not _is_within(primary_path, self.repo_root):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Forbidden path"})
            return

        if primary_path.is_file():
            self._send_file(primary_path)
            return

        wt_file = _resolve_worktree_artifact(self.repo_root, decoded_path)
        if wt_file is not None:
            self._send_file(wt_file)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "File not found")


def create_server(repo_root: Path, host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    handler = functools.partial(SpecForgeHandler, repo_root=repo_root.resolve())
    return ThreadingHTTPServer((host, port), handler)


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the SpecForge dashboard with live diff & worktree support.")
    parser.add_argument("--target", default=".", help="Repository root directory (default: .)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port number (default: 8000)")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open browser window.")
    args = parser.parse_args()

    repo_root = Path(args.target).resolve()
    if not (repo_root / "factory" / "dashboard.html").is_file():
        print(
            f"Warning: {repo_root / 'factory' / 'dashboard.html'} not found. Run init_factory.py first.",
            file=sys.stderr,
        )

    server = create_server(repo_root, host=args.host, port=args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/factory/dashboard.html"
    print(f"SpecForge dashboard serving {repo_root}")
    print(f"Open: {url}  (Ctrl+C to stop)")

    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
