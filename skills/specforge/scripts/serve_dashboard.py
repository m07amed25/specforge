#!/usr/bin/env python3
"""Zero-dependency local HTTP server for the SpecForge Visual Dashboard.

Solves common local dashboard pain points while remaining 100% optional:
  - Always serves from the repository root so both `factory/` and `specs/` load inline
  - Transparently resolves `specs/<job-id>/*` and `factory/jobs/<job-id>/*` from active
    git worktrees recorded in `factory/board.json`
  - Exposes read-only `GET /api/diff/<job-id>` for live commit/diff inspection in the drawer
  - Exposes `GET /api/health` (including `repoRoot`, `port`, and `pid`) for progressive
    enhancement and idempotent server reuse
  - Supports non-blocking `--ensure` (auto-start background server, reuse if already running
    for this repo, auto-pick next free port, auto-open browser, print clickable link),
    `--status`, and `--stop`
  - Binds strictly to localhost (`127.0.0.1` / `localhost` / `::1`) with path-traversal protection
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import mimetypes
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import detect_git_info, run_git  # noqa: E402

SAFE_JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
MAX_DIFF_CHARS = 120_000
ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
PORT_FALLBACK_ATTEMPTS = 20


def _normalize_repo_key(repo_root: Path) -> str:
    return os.path.normcase(str(repo_root.resolve()))


def _same_repo_root(a: str | Path | None, b: str | Path | None) -> bool:
    if not a or not b:
        return False
    try:
        return _normalize_repo_key(Path(a)) == _normalize_repo_key(Path(b))
    except OSError:
        return False


def _format_host_for_url(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def _dashboard_url(host: str, port: int) -> str:
    return f"http://{_format_host_for_url(host)}:{port}/factory/dashboard.html"


def _health_url(host: str, port: int) -> str:
    return f"http://{_format_host_for_url(host)}:{port}/api/health"


def _state_file_path(repo_root: Path) -> Path:
    digest = hashlib.sha256(_normalize_repo_key(repo_root).encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / "specforge-dashboards" / f"{digest}.json"


def _read_state_file(state_path: Path) -> dict | None:
    if not state_path.is_file():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _write_state_file(state_path: Path, payload: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(f".{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, state_path)


def _remove_state_file(state_path: Path) -> None:
    try:
        state_path.unlink(missing_ok=True)
    except OSError:
        pass


def _probe_health(host: str, port: int, timeout: float = 0.6) -> dict | None:
    if not isinstance(port, int) or port <= 0:
        return None
    try:
        req = urllib.request.Request(_health_url(host, port), headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != HTTPStatus.OK:
                return None
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("ok") is True and data.get("mode") == "specforge-server":
                return data
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError, ValueError):
        return None
    return None


def _open_browser_safe(url: str) -> bool:
    if os.environ.get("SPECFORGE_NO_OPEN") == "1":
        return False
    if sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    ):
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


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
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "specforge-server",
                    "repoRoot": str(self.repo_root),
                    "port": self.server.server_address[1],
                    "pid": os.getpid(),
                },
            )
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


class _LocalThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"


class _IPv6ThreadingHTTPServer(_LocalThreadingHTTPServer):
    address_family = socket.AF_INET6


def _is_port_listening(host: str, port: int, timeout: float = 0.12) -> bool:
    if port <= 0:
        return False
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex((host, port)) == 0
    except OSError:
        return False


def create_server(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 8000,
    port_fallback: bool = False,
) -> ThreadingHTTPServer:
    handler = functools.partial(SpecForgeHandler, repo_root=repo_root.resolve())
    server_cls = _IPv6ThreadingHTTPServer if ":" in host else _LocalThreadingHTTPServer

    if not port_fallback or port == 0:
        return server_cls((host, port), handler)

    last_err: OSError | None = None
    for offset in range(PORT_FALLBACK_ATTEMPTS + 1):
        candidate = port + offset
        if candidate > 65535:
            break
        if _is_port_listening(host, candidate):
            continue
        try:
            return server_cls((host, candidate), handler)
        except OSError as exc:
            last_err = exc
    try:
        return server_cls((host, 0), handler)
    except OSError:
        if last_err is not None:
            raise last_err
        raise


def get_dashboard_status(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> dict:
    resolved_root = repo_root.resolve()
    state_path = _state_file_path(resolved_root)
    state = _read_state_file(state_path)

    if state:
        st_host = str(state.get("host") or host)
        st_port = state.get("port")
        if isinstance(st_port, int) and st_port > 0:
            health = _probe_health(st_host, st_port)
            if health and _same_repo_root(health.get("repoRoot"), resolved_root):
                url = _dashboard_url(st_host, st_port)
                return {
                    "ok": True,
                    "running": True,
                    "url": url,
                    "host": st_host,
                    "port": st_port,
                    "pid": health.get("pid") or state.get("pid"),
                    "repoRoot": str(resolved_root),
                    "message": f"Open the SpecForge dashboard: {url}",
                }
        _remove_state_file(state_path)

    if port > 0:
        health = _probe_health(host, port)
        if health and _same_repo_root(health.get("repoRoot"), resolved_root):
            url = _dashboard_url(host, port)
            return {
                "ok": True,
                "running": True,
                "url": url,
                "host": host,
                "port": port,
                "pid": health.get("pid"),
                "repoRoot": str(resolved_root),
                "message": f"Open the SpecForge dashboard: {url}",
            }

    return {
        "ok": True,
        "running": False,
        "url": None,
        "host": host,
        "port": None,
        "pid": None,
        "repoRoot": str(resolved_root),
        "message": "SpecForge dashboard server is not running.",
    }


def ensure_dashboard_server(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = True,
    open_if_running: bool = False,
    startup_timeout: float = 6.0,
) -> dict:
    resolved_root = repo_root.resolve()
    if host not in ALLOWED_LOCAL_HOSTS:
        host = "127.0.0.1"

    current = get_dashboard_status(resolved_root, host=host, port=port)
    if current["running"]:
        browser_opened = _open_browser_safe(current["url"]) if (open_browser and open_if_running) else False
        return {
            **current,
            "alreadyRunning": True,
            "browserOpened": browser_opened,
        }

    state_path = _state_file_path(resolved_root)
    _remove_state_file(state_path)

    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--target",
        str(resolved_root),
        "--host",
        host,
        "--port",
        str(port),
        "--no-open",
        "--port-auto",
    ]
    popen_kwargs: dict = {
        "cwd": str(resolved_root),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)

    deadline = time.monotonic() + startup_timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        state = _read_state_file(state_path)
        if state and state.get("pid") == proc.pid and isinstance(state.get("port"), int):
            bound_host = str(state.get("host") or host)
            bound_port = int(state["port"])
            health = _probe_health(bound_host, bound_port)
            if health and _same_repo_root(health.get("repoRoot"), resolved_root):
                url = _dashboard_url(bound_host, bound_port)
                browser_opened = _open_browser_safe(url) if open_browser else False
                # Detached background server is intentionally kept alive beyond this process.
                proc.returncode = 0
                return {
                    "ok": True,
                    "running": True,
                    "alreadyRunning": False,
                    "url": url,
                    "host": bound_host,
                    "port": bound_port,
                    "pid": proc.pid,
                    "repoRoot": str(resolved_root),
                    "browserOpened": browser_opened,
                    "message": f"Open the SpecForge dashboard: {url}",
                }
        time.sleep(0.05)

    try:
        proc.terminate()
    except OSError:
        pass
    return {
        "ok": False,
        "running": False,
        "alreadyRunning": False,
        "url": None,
        "host": host,
        "port": None,
        "pid": None,
        "repoRoot": str(resolved_root),
        "browserOpened": False,
        "error": "Timed out waiting for SpecForge dashboard server to start.",
    }


def stop_dashboard_server(repo_root: Path, host: str = "127.0.0.1", port: int = 8000) -> dict:
    resolved_root = repo_root.resolve()
    state_path = _state_file_path(resolved_root)
    status = get_dashboard_status(resolved_root, host=host, port=port)
    if not status["running"]:
        _remove_state_file(state_path)
        return {
            "ok": True,
            "stopped": False,
            "pid": None,
            "repoRoot": str(resolved_root),
            "message": "SpecForge dashboard server was not running.",
        }

    pid = status.get("pid")
    st_host = status.get("host") or host
    st_port = status.get("port")
    if isinstance(pid, int) and pid > 0 and pid != os.getpid():
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if not isinstance(st_port, int) or _probe_health(st_host, st_port, timeout=0.25) is None:
            break
        time.sleep(0.05)

    _remove_state_file(state_path)
    return {
        "ok": True,
        "stopped": True,
        "pid": pid,
        "repoRoot": str(resolved_root),
        "message": f"Stopped SpecForge dashboard server (PID {pid}).",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the SpecForge dashboard with live diff & worktree support.")
    parser.add_argument("--target", default=".", help="Repository root directory (default: .)")
    parser.add_argument("--host", default="127.0.0.1", help="Local bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port number (default: 8000; 0 for ephemeral)")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open browser window.")
    parser.add_argument(
        "--ensure",
        action="store_true",
        help="Ensure a background dashboard server is running for this repo, open browser once, and exit immediately.",
    )
    parser.add_argument(
        "--open-if-running",
        action="store_true",
        help="With --ensure, also open the browser tab even if the server was already running.",
    )
    parser.add_argument("--status", action="store_true", help="Check whether a dashboard server is running for this repo.")
    parser.add_argument("--stop", action="store_true", help="Stop the background dashboard server for this repo.")
    parser.add_argument(
        "--port-auto",
        action="store_true",
        help="Automatically fall back to the next free port if --port is busy.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    args = parser.parse_args()

    host = args.host.strip() if isinstance(args.host, str) else "127.0.0.1"
    if host not in ALLOWED_LOCAL_HOSTS:
        err = {"ok": False, "error": f"Host '{host}' is not allowed; only localhost bindings are permitted."}
        if args.json:
            print(json.dumps(err, indent=2))
        else:
            print(f"Error: {err['error']}", file=sys.stderr)
        return 2

    repo_root = Path(args.target).resolve()

    if args.status:
        res = get_dashboard_status(repo_root, host=host, port=args.port)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(res["message"])
        return 0

    if args.stop:
        res = stop_dashboard_server(repo_root, host=host, port=args.port)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(res["message"])
        return 0 if res["ok"] else 1

    if args.ensure:
        res = ensure_dashboard_server(
            repo_root,
            host=host,
            port=args.port,
            open_browser=not args.no_open,
            open_if_running=args.open_if_running,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            if res["ok"]:
                state_note = " (already running)" if res.get("alreadyRunning") else ""
                print(f"SpecForge dashboard serving {repo_root}{state_note}")
                print(res["message"])
            else:
                print(f"Error: {res.get('error', 'Failed to start dashboard server')}", file=sys.stderr)
        return 0 if res["ok"] else 1

    if not (repo_root / "factory" / "dashboard.html").is_file():
        print(
            f"Warning: {repo_root / 'factory' / 'dashboard.html'} not found. Run init_factory.py first.",
            file=sys.stderr,
        )

    server = create_server(repo_root, host=host, port=args.port, port_fallback=args.port_auto)
    actual_port = server.server_address[1]
    url = _dashboard_url(host, actual_port)
    state_path = _state_file_path(repo_root)
    _write_state_file(
        state_path,
        {
            "pid": os.getpid(),
            "host": host,
            "port": actual_port,
            "url": url,
            "repoRoot": str(repo_root),
        },
    )

    print(f"SpecForge dashboard serving {repo_root}")
    print(f"Open the SpecForge dashboard: {url}  (Ctrl+C to stop)")

    if not args.no_open:
        _open_browser_safe(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        cur = _read_state_file(state_path)
        if cur and cur.get("pid") == os.getpid():
            _remove_state_file(state_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
