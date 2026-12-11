#!/usr/bin/env python3
"""Supply-chain, database migration safety, and API/schema contract gates for SpecForge.

Zero external dependencies (Python 3 standard library only):
  1. Supply-Chain & Lockfile Gate (`check_supply_chain`):
     - Manifest-vs-lockfile drift detection across JS/TS, Python, Rust, Go, Ruby, PHP
     - Optional vulnerability audit runner (`npm audit`, `pnpm audit`, `pip-audit`, `cargo audit`, `govulncheck`, or custom)
  2. Database Migration Safety Gate (`check_migrations`):
     - Destructive / lock-hazard DDL scanner (`DROP TABLE`, `DROP COLUMN`, `TRUNCATE`,
       `ADD COLUMN ... NOT NULL` without `DEFAULT`, `ALTER COLUMN ... TYPE`, non-concurrent index)
     - Optional rollback / down-migration check and dry-run command
  3. API & Schema Contract Breaking-Change Gate (`check_contracts`):
     - OpenAPI/Swagger (JSON full diff + lightweight YAML path/method diff)
     - GraphQL (`.graphql` / `.gql` removed types, fields, enum values)
     - Protobuf (`.proto` removed messages/services/RPCs/fields & changed wire tag numbers)
     - Optional external contract-diff command (e.g., `oasdiff`, `buf breaking`)
"""

from __future__ import annotations

import fnmatch
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import run_git  # noqa: E402

DEFAULT_SUPPLY_CHAIN_CONFIG: dict = {
    "enabled": False,
    "checkLockfileSync": True,
    "auditCommand": None,
    "failOnSeverity": "high",
    "failOnMissingTool": False,
    "timeout": 120,
}

DEFAULT_MIGRATIONS_CONFIG: dict = {
    "enabled": True,
    "paths": [],
    "strictLockChecks": False,
    "requireRollback": False,
    "dryRunCommand": None,
    "timeout": 120,
}

DEFAULT_CONTRACTS_CONFIG: dict = {
    "enabled": True,
    "paths": [],
    "allowBreaking": False,
    "command": None,
    "timeout": 120,
}

SEVERITY_ORDER = {"low": 1, "moderate": 2, "medium": 2, "high": 3, "critical": 4}

MANIFEST_LOCKFILES: dict[str, tuple[str, ...]] = {
    "package.json": ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock"),
    "pyproject.toml": ("uv.lock", "poetry.lock", "pdm.lock"),
    "Pipfile": ("Pipfile.lock",),
    "Cargo.toml": ("Cargo.lock",),
    "go.mod": ("go.sum",),
    "Gemfile": ("Gemfile.lock",),
    "composer.json": ("composer.lock",),
}

DEFAULT_MIGRATION_GLOBS: tuple[str, ...] = (
    "migrations/*.sql",
    "*/migrations/*.sql",
    "migrations/*.py",
    "*/migrations/*.py",
    "alembic/versions/*.py",
    "*/alembic/versions/*.py",
    "db/migrate/*",
    "*/db/migrate/*",
    "prisma/migrations/*.sql",
    "*/prisma/migrations/*.sql",
    "prisma/migrations/*/*.sql",
    "*/prisma/migrations/*/*.sql",
)

MIGRATION_SUPPRESS_MARKER = "specforge:allow-migration-hazard"

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}

CONTRACT_OPENAPI_GLOBS: tuple[str, ...] = (
    "*openapi*.json",
    "*openapi*.yml",
    "*openapi*.yaml",
    "*swagger*.json",
    "*swagger*.yml",
    "*swagger*.yaml",
)

# SQL / migration hazard rules: (rule_id, compiled_regex, base_severity, message)
MIGRATION_HAZARD_RULES: list[tuple[str, re.Pattern[str], str, str]] = [
    (
        "drop-table",
        re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE),
        "error",
        "Destructive DROP TABLE detected; use expand-and-contract or annotate with 'specforge:allow-migration-hazard'.",
    ),
    (
        "drop-column",
        re.compile(r"\bDROP\s+COLUMN\b", re.IGNORECASE),
        "error",
        "Destructive DROP COLUMN detected; verify zero active readers or annotate with 'specforge:allow-migration-hazard'.",
    ),
    (
        "truncate-table",
        re.compile(r"\bTRUNCATE\s+(?:TABLE\s+)?[A-Za-z_\"`]", re.IGNORECASE),
        "error",
        "Destructive TRUNCATE detected; annotate with 'specforge:allow-migration-hazard' if intentional.",
    ),
    (
        "not-null-without-default",
        re.compile(r"\bADD\s+(?:COLUMN\s+)?(?!CONSTRAINT\b).*\bNOT\s+NULL\b(?!.*\bDEFAULT\b)", re.IGNORECASE),
        "error",
        "ADD COLUMN ... NOT NULL without DEFAULT can fail on existing rows or lock the table.",
    ),
    (
        "alter-column-type",
        re.compile(r"\bALTER\s+COLUMN\b.*\bTYPE\b", re.IGNORECASE),
        "warning",
        "ALTER COLUMN ... TYPE may trigger a full table rewrite lock.",
    ),
    (
        "index-without-concurrently",
        re.compile(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b(?!\s+CONCURRENTLY\b)", re.IGNORECASE),
        "warning",
        "CREATE INDEX without CONCURRENTLY can block writes on large tables.",
    ),
]


def _truncate(text: str, limit: int = 3000) -> str:
    if len(text) <= limit:
        return text
    return f"... [truncated {len(text) - limit} chars] ...\n" + text[-limit:]


def _changed_files(repo_dir: Path, base_branch: str, branch_ref: str) -> list[str]:
    rc, out = run_git(repo_dir, "diff", "--name-only", f"{base_branch}...{branch_ref}")
    if rc != 0 or not out:
        return []
    return [ln.strip().replace("\\", "/") for ln in out.splitlines() if ln.strip()]


def _git_show_file(repo_dir: Path, ref: str, rel_path: str) -> str | None:
    proc = subprocess.run(
        ["git", "show", f"{ref}:{rel_path}"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def _matches_any_glob(rel_path: str, globs: tuple[str, ...] | list[str]) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    base = norm.rsplit("/", 1)[-1]
    for g in globs:
        pat = g.strip().replace("\\", "/").lstrip("./")
        if not pat:
            continue
        if fnmatch.fnmatch(norm, pat) or ("/" not in pat and fnmatch.fnmatch(base, pat)):
            return True
    return False


# ---------------------------------------------------------------------------
# 1. Supply-Chain & Lockfile Gate
# ---------------------------------------------------------------------------


def _manifest_diff_touches_deps(repo_dir: Path, base_branch: str, branch_ref: str, rel_path: str) -> bool:
    """Return True if a manifest diff plausibly modifies dependency declarations."""
    name = rel_path.rsplit("/", 1)[-1]
    if name not in ("package.json", "pyproject.toml"):
        return True
    rc, diff_out = run_git(repo_dir, "diff", "-U3", f"{base_branch}...{branch_ref}", "--", rel_path)
    if rc != 0:
        return True
    if name == "package.json":
        base_txt = _git_show_file(repo_dir, base_branch, rel_path)
        head_txt = _git_show_file(repo_dir, branch_ref, rel_path)
        if base_txt and head_txt:
            try:
                b_obj = json.loads(base_txt)
                h_obj = json.loads(head_txt)
                dep_keys = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
                return any(b_obj.get(k) != h_obj.get(k) for k in dep_keys)
            except json.JSONDecodeError:
                return True
    return "dependencies" in diff_out.lower()


def _detect_audit_command(repo_dir: Path) -> tuple[str | None, str | None]:
    """Return (tool_name, command) for the first matching ecosystem audit tool."""
    if (repo_dir / "pnpm-lock.yaml").is_file():
        return "pnpm", "pnpm audit --json"
    if (repo_dir / "package-lock.json").is_file() or (repo_dir / "package.json").is_file():
        return "npm", "npm audit --json"
    if (repo_dir / "Cargo.toml").is_file():
        return "cargo-audit", "cargo audit --json"
    if (repo_dir / "go.mod").is_file():
        return "govulncheck", "govulncheck ./..."
    if (repo_dir / "pyproject.toml").is_file() or (repo_dir / "requirements.txt").is_file():
        return "pip-audit", "pip-audit --format json"
    return None, None


def _parse_audit_severities(stdout: str, tool: str | None) -> dict[str, int] | None:
    """Parse structured vulnerability counts by severity when JSON output is available."""
    if not stdout or not stdout.strip():
        return None
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return None

    counts = {"critical": 0, "high": 0, "moderate": 0, "low": 0}
    if isinstance(data, dict):
        # npm / pnpm audit --json
        meta_vulns = (data.get("metadata") or {}).get("vulnerabilities")
        if isinstance(meta_vulns, dict):
            for k in ("critical", "high", "moderate", "low"):
                v = meta_vulns.get(k)
                if isinstance(v, int):
                    counts[k] = v
            return counts
        # cargo audit --json
        cargo_list = (data.get("vulnerabilities") or {}).get("list")
        if isinstance(cargo_list, list):
            for item in cargo_list:
                counts["high"] += 1
            return counts
        # pip-audit --format json (dict form)
        deps = data.get("dependencies")
        if isinstance(deps, list):
            for dep in deps:
                for _vuln in dep.get("vulns") or []:
                    counts["high"] += 1
            return counts
    elif isinstance(data, list) and tool == "pip-audit":
        for dep in data:
            if isinstance(dep, dict):
                for _vuln in dep.get("vulns") or []:
                    counts["high"] += 1
        return counts
    return None


def check_supply_chain(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    supply_cfg: dict | None = None,
) -> dict:
    """Check manifest/lockfile sync and (when enabled) run dependency vulnerability audit."""
    cfg = {**DEFAULT_SUPPLY_CHAIN_CONFIG, **(supply_cfg or {})}
    changed = set(_changed_files(repo_dir, base_branch, branch_ref))

    lockfile_issues: list[dict] = []
    if cfg.get("checkLockfileSync", True):
        for rel in sorted(changed):
            fname = rel.rsplit("/", 1)[-1]
            lock_candidates = MANIFEST_LOCKFILES.get(fname)
            if not lock_candidates:
                continue
            if not _manifest_diff_touches_deps(repo_dir, base_branch, branch_ref, rel):
                continue
            parent_rel = rel.rsplit("/", 1)[0] if "/" in rel else ""
            existing_locks: list[str] = []
            for lf in lock_candidates:
                lf_rel = f"{parent_rel}/{lf}" if parent_rel else lf
                if (repo_dir / lf_rel).is_file():
                    existing_locks.append(lf_rel)
            if existing_locks and not any(lf_rel in changed for lf_rel in existing_locks):
                lockfile_issues.append(
                    {
                        "manifest": rel,
                        "expectedLockfiles": existing_locks,
                        "reason": f"Dependency manifest `{rel}` changed without updating lockfile ({', '.join(existing_locks)}).",
                    }
                )

    audit_result: dict = {
        "enabled": bool(cfg.get("enabled", False)),
        "checked": False,
        "passed": True,
        "command": None,
        "exitCode": None,
        "durationMs": 0,
        "vulnerabilities": None,
        "failOnSeverity": str(cfg.get("failOnSeverity") or "high").lower(),
        "reason": "Vulnerability audit disabled (opt-in via config.supplyChain.enabled).",
    }

    if audit_result["enabled"]:
        custom_cmd = cfg.get("auditCommand")
        if isinstance(custom_cmd, str) and custom_cmd.strip():
            tool = custom_cmd.strip().split()[0]
            cmd = custom_cmd.strip()
        else:
            tool, cmd = _detect_audit_command(repo_dir)

        if not cmd:
            audit_result["reason"] = "No supported package manifest detected for automatic vulnerability audit."
        else:
            bin_name = cmd.split()[0]
            if not custom_cmd and shutil.which(bin_name) is None:
                fail_missing = bool(cfg.get("failOnMissingTool", False))
                audit_result["command"] = cmd
                audit_result["passed"] = not fail_missing
                audit_result["reason"] = (
                    f"Audit tool '{bin_name}' not found on PATH"
                    + (" (required by config)" if fail_missing else " (skipped).")
                )
            else:
                timeout = int(cfg.get("timeout") or 120)
                started = time.monotonic()
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(repo_dir),
                        shell=True,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=timeout,
                        check=False,
                    )
                    elapsed_ms = int((time.monotonic() - started) * 1000)
                    vulns = _parse_audit_severities(proc.stdout, tool)
                    threshold_name = audit_result["failOnSeverity"]
                    threshold_rank = SEVERITY_ORDER.get(threshold_name, 3)

                    if vulns is not None:
                        failing_count = sum(
                            cnt for sev, cnt in vulns.items() if SEVERITY_ORDER.get(sev, 0) >= threshold_rank
                        )
                        audit_passed = failing_count == 0
                        reason = (
                            "No vulnerabilities at or above threshold."
                            if audit_passed
                            else f"Found {failing_count} vulnerability(ies) at severity >= {threshold_name}."
                        )
                    else:
                        audit_passed = proc.returncode == 0
                        reason = (
                            "Audit command passed."
                            if audit_passed
                            else f"Audit command exited with code {proc.returncode}."
                        )

                    audit_result.update(
                        {
                            "checked": True,
                            "passed": audit_passed,
                            "command": cmd,
                            "exitCode": proc.returncode,
                            "durationMs": elapsed_ms,
                            "vulnerabilities": vulns,
                            "stdout": _truncate(proc.stdout.strip()),
                            "stderr": _truncate(proc.stderr.strip()),
                            "reason": reason,
                        }
                    )
                except subprocess.TimeoutExpired:
                    audit_result.update(
                        {
                            "checked": True,
                            "passed": False,
                            "command": cmd,
                            "exitCode": 124,
                            "durationMs": int((time.monotonic() - started) * 1000),
                            "reason": f"Audit command timed out after {timeout}s.",
                        }
                    )

    passed = len(lockfile_issues) == 0 and audit_result["passed"]
    return {
        "checked": bool(cfg.get("checkLockfileSync", True)) or audit_result["checked"],
        "passed": passed,
        "lockfileIssues": lockfile_issues,
        "audit": audit_result,
    }


# ---------------------------------------------------------------------------
# 2. Database Migration Safety Gate
# ---------------------------------------------------------------------------


def _extract_added_lines_for_file(repo_dir: Path, base_branch: str, branch_ref: str, rel_path: str) -> list[tuple[int, str]]:
    proc = subprocess.run(
        ["git", "diff", "-U0", "--no-color", f"{base_branch}...{branch_ref}", "--", rel_path],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return []
    added: list[tuple[int, str]] = []
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    cur_line = 0
    for line in proc.stdout.splitlines():
        m = hunk_re.match(line)
        if m:
            cur_line = int(m.group(1))
            continue
        if line.startswith("+++ "):
            continue
        if line.startswith("+"):
            added.append((cur_line, line[1:]))
            cur_line += 1
    return added


def check_migrations(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    mig_cfg: dict | None = None,
) -> dict:
    """Scan changed migration files for destructive/locking DDL, missing rollbacks, and optional dry-run."""
    cfg = {**DEFAULT_MIGRATIONS_CONFIG, **(mig_cfg or {})}
    if not cfg.get("enabled", True):
        return {
            "enabled": False,
            "checked": False,
            "passed": True,
            "filesScanned": [],
            "hazards": [],
            "missingRollbacks": [],
            "dryRun": None,
        }

    globs = list(DEFAULT_MIGRATION_GLOBS) + [str(p) for p in (cfg.get("paths") or []) if isinstance(p, str)]
    changed = _changed_files(repo_dir, base_branch, branch_ref)
    mig_files = [f for f in changed if _matches_any_glob(f, globs)]

    if not mig_files:
        return {
            "enabled": True,
            "checked": False,
            "passed": True,
            "filesScanned": [],
            "hazards": [],
            "missingRollbacks": [],
            "dryRun": None,
        }

    strict_locks = bool(cfg.get("strictLockChecks", False))
    hazards: list[dict] = []
    missing_rollbacks: list[str] = []

    for rel in mig_files:
        full_text = _git_show_file(repo_dir, branch_ref, rel)
        if full_text is None and (repo_dir / rel).is_file():
            full_text = (repo_dir / rel).read_text(encoding="utf-8-sig", errors="replace")
        file_suppressed = bool(full_text and MIGRATION_SUPPRESS_MARKER in full_text)

        # Skip scanning pure rollback/down files for destructive DDL
        is_down_file = rel.lower().endswith(".down.sql")
        if not is_down_file and not file_suppressed:
            for ln_no, content in _extract_added_lines_for_file(repo_dir, base_branch, branch_ref, rel):
                stripped = content.strip()
                if not stripped or stripped.startswith("--") or stripped.startswith("#"):
                    continue
                if MIGRATION_SUPPRESS_MARKER in stripped:
                    continue
                for rule_id, pattern, base_sev, msg in MIGRATION_HAZARD_RULES:
                    if pattern.search(stripped):
                        sev = "error" if (base_sev == "error" or strict_locks) else "warning"
                        hazards.append(
                            {
                                "file": rel,
                                "line": ln_no,
                                "rule": rule_id,
                                "severity": sev,
                                "snippet": stripped[:140],
                                "message": msg,
                            }
                        )

        if cfg.get("requireRollback", False) and not is_down_file:
            if rel.lower().endswith(".up.sql"):
                down_rel = rel[:-7] + ".down.sql"
                if not (repo_dir / down_rel).is_file() and _git_show_file(repo_dir, branch_ref, down_rel) is None:
                    missing_rollbacks.append(f"{rel} (expected matching `{down_rel}`)")
            elif rel.lower().endswith(".py") and full_text and "def upgrade" in full_text:
                m_down = re.search(r"def\s+downgrade\s*\([^)]*\)\s*(?:->[^:]+)?:\s*\n((?:[ \t]+.*\n?)*)", full_text)
                if not m_down:
                    missing_rollbacks.append(f"{rel} (missing `def downgrade()`)")
                else:
                    body_lines = [
                        ln.strip()
                        for ln in m_down.group(1).splitlines()
                        if ln.strip() and not ln.strip().startswith("#")
                    ]
                    if not body_lines or body_lines == ["pass"]:
                        missing_rollbacks.append(f"{rel} (`def downgrade()` is empty/`pass`)")

    dry_run_report = None
    dry_cmd = cfg.get("dryRunCommand")
    if isinstance(dry_cmd, str) and dry_cmd.strip():
        timeout = int(cfg.get("timeout") or 120)
        started = time.monotonic()
        try:
            proc = subprocess.run(
                dry_cmd.strip(),
                cwd=str(repo_dir),
                shell=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            dry_run_report = {
                "command": dry_cmd.strip(),
                "passed": proc.returncode == 0,
                "exitCode": proc.returncode,
                "durationMs": int((time.monotonic() - started) * 1000),
                "stdout": _truncate(proc.stdout.strip()),
                "stderr": _truncate(proc.stderr.strip()),
            }
        except subprocess.TimeoutExpired:
            dry_run_report = {
                "command": dry_cmd.strip(),
                "passed": False,
                "exitCode": 124,
                "durationMs": int((time.monotonic() - started) * 1000),
                "stdout": "",
                "stderr": f"Migration dry-run timed out after {timeout}s.",
            }

    has_error_hazards = any(h["severity"] == "error" for h in hazards)
    dry_ok = True if dry_run_report is None else dry_run_report["passed"]
    passed = (not has_error_hazards) and (len(missing_rollbacks) == 0) and dry_ok

    return {
        "enabled": True,
        "checked": True,
        "passed": passed,
        "filesScanned": mig_files,
        "hazards": hazards,
        "missingRollbacks": missing_rollbacks,
        "dryRun": dry_run_report,
    }


# ---------------------------------------------------------------------------
# 3. API & Schema Contract Breaking-Change Gate
# ---------------------------------------------------------------------------


def _diff_openapi_json(rel: str, base_txt: str, head_txt: str) -> list[dict]:
    findings: list[dict] = []
    try:
        base = json.loads(base_txt)
        head = json.loads(head_txt)
    except json.JSONDecodeError:
        return findings
    if not isinstance(base, dict) or not isinstance(head, dict):
        return findings

    base_paths = base.get("paths") or {}
    head_paths = head.get("paths") or {}
    if isinstance(base_paths, dict) and isinstance(head_paths, dict):
        for route, b_ops in base_paths.items():
            if not isinstance(b_ops, dict):
                continue
            if route not in head_paths:
                findings.append(
                    {"file": rel, "kind": "openapi", "rule": "removed-path", "detail": f"Removed endpoint path `{route}`."}
                )
                continue
            h_ops = head_paths.get(route) or {}
            if not isinstance(h_ops, dict):
                continue
            for method, b_op in b_ops.items():
                if method.lower() not in HTTP_METHODS or not isinstance(b_op, dict):
                    continue
                if method not in h_ops:
                    findings.append(
                        {
                            "file": rel,
                            "kind": "openapi",
                            "rule": "removed-method",
                            "detail": f"Removed `{method.upper()} {route}`.",
                        }
                    )
                    continue
                h_op = h_ops.get(method) or {}
                if not isinstance(h_op, dict):
                    continue
                # Newly required parameters
                b_req_params = {
                    (p.get("name"), p.get("in"))
                    for p in (b_op.get("parameters") or [])
                    if isinstance(p, dict) and p.get("required")
                }
                for p in h_op.get("parameters") or []:
                    if isinstance(p, dict) and p.get("required"):
                        key = (p.get("name"), p.get("in"))
                        if key not in b_req_params:
                            findings.append(
                                {
                                    "file": rel,
                                    "kind": "openapi",
                                    "rule": "new-required-param",
                                    "detail": f"Added required parameter `{key[0]}` ({key[1]}) to `{method.upper()} {route}`.",
                                }
                            )
                # Removed 2xx responses
                b_resps = b_op.get("responses") or {}
                h_resps = h_op.get("responses") or {}
                if isinstance(b_resps, dict) and isinstance(h_resps, dict):
                    for code in b_resps:
                        if str(code).startswith("2") and code not in h_resps:
                            findings.append(
                                {
                                    "file": rel,
                                    "kind": "openapi",
                                    "rule": "removed-2xx-response",
                                    "detail": f"Removed `{code}` response from `{method.upper()} {route}`.",
                                }
                            )

    # Components schemas: newly required properties or removed schemas
    b_schemas = (base.get("components") or {}).get("schemas") or {}
    h_schemas = (head.get("components") or {}).get("schemas") or {}
    if isinstance(b_schemas, dict) and isinstance(h_schemas, dict):
        for name, b_sc in b_schemas.items():
            if not isinstance(b_sc, dict):
                continue
            if name not in h_schemas:
                findings.append(
                    {"file": rel, "kind": "openapi", "rule": "removed-schema", "detail": f"Removed schema `{name}`."}
                )
                continue
            h_sc = h_schemas.get(name) or {}
            if not isinstance(h_sc, dict):
                continue
            b_req = set(b_sc.get("required") or [])
            h_req = set(h_sc.get("required") or [])
            for added_req in sorted(h_req - b_req):
                findings.append(
                    {
                        "file": rel,
                        "kind": "openapi",
                        "rule": "new-required-property",
                        "detail": f"Added newly required property `{added_req}` on schema `{name}`.",
                    }
                )
    return findings


def _parse_openapi_yaml_routes(text: str) -> dict[str, set[str]]:
    """Lightweight indentation-aware extractor for `paths: -> /route: -> method:` in YAML OpenAPI files."""
    routes: dict[str, set[str]] = {}
    in_paths = False
    paths_indent = -1
    cur_route: str | None = None
    route_indent = -1

    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()

        if not in_paths:
            if stripped == "paths:" or stripped.startswith("paths:"):
                in_paths = True
                paths_indent = indent
            continue

        if indent <= paths_indent:
            in_paths = False
            cur_route = None
            continue

        if stripped.startswith("/") and stripped.endswith(":"):
            cur_route = stripped[:-1].strip().strip("'\"")
            route_indent = indent
            routes.setdefault(cur_route, set())
        elif stripped.startswith(("\"/","'/")) and stripped.endswith(":"):
            cur_route = stripped[:-1].strip().strip("'\"")
            route_indent = indent
            routes.setdefault(cur_route, set())
        elif cur_route is not None and indent > route_indent and stripped.endswith(":"):
            key = stripped[:-1].strip().lower()
            if key in HTTP_METHODS:
                routes[cur_route].add(key)
    return routes


def _diff_openapi_yaml(rel: str, base_txt: str, head_txt: str) -> list[dict]:
    findings: list[dict] = []
    b_routes = _parse_openapi_yaml_routes(base_txt)
    h_routes = _parse_openapi_yaml_routes(head_txt)
    for route, b_methods in sorted(b_routes.items()):
        if route not in h_routes:
            findings.append(
                {"file": rel, "kind": "openapi", "rule": "removed-path", "detail": f"Removed endpoint path `{route}`."}
            )
            continue
        for method in sorted(b_methods - h_routes[route]):
            findings.append(
                {
                    "file": rel,
                    "kind": "openapi",
                    "rule": "removed-method",
                    "detail": f"Removed `{method.upper()} {route}`.",
                }
            )
    return findings


def _parse_graphql_blocks(text: str) -> dict[str, tuple[str, set[str]]]:
    """Parse top-level GraphQL type/interface/input/enum definitions and their member names."""
    blocks: dict[str, tuple[str, set[str]]] = {}
    pattern = re.compile(r"\b(type|interface|input|enum)\s+([A-Za-z_][A-Za-z0-9_]*)[^{]*\{([^}]*)\}", re.DOTALL)
    for kind, name, body in pattern.findall(text):
        members: set[str] = set()
        for line in body.splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean:
                continue
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)", clean)
            if m:
                members.add(m.group(1))
        blocks[name] = (kind, members)
    return blocks


def _diff_graphql(rel: str, base_txt: str, head_txt: str) -> list[dict]:
    findings: list[dict] = []
    b_blocks = _parse_graphql_blocks(base_txt)
    h_blocks = _parse_graphql_blocks(head_txt)
    for name, (kind, b_members) in sorted(b_blocks.items()):
        if name not in h_blocks:
            findings.append(
                {
                    "file": rel,
                    "kind": "graphql",
                    "rule": f"removed-{kind}",
                    "detail": f"Removed GraphQL {kind} `{name}`.",
                }
            )
            continue
        _, h_members = h_blocks[name]
        for removed in sorted(b_members - h_members):
            findings.append(
                {
                    "file": rel,
                    "kind": "graphql",
                    "rule": "removed-field",
                    "detail": f"Removed member `{removed}` from GraphQL {kind} `{name}`.",
                }
            )
    return findings


def _parse_proto_blocks(text: str) -> tuple[dict[str, dict[str, str]], dict[str, set[str]]]:
    """Parse top-level Protobuf messages ({name: {field: tag}}) and services ({name: {rpc}})."""
    messages: dict[str, dict[str, str]] = {}
    services: dict[str, set[str]] = {}
    msg_re = re.compile(r"\bmessage\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{([^}]*)\}", re.DOTALL)
    field_re = re.compile(r"(?:repeated|optional|required)?\s*[A-Za-z0-9_.<>]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\d+)\s*[;\[ ]")
    for name, body in msg_re.findall(text):
        fields: dict[str, str] = {}
        for line in body.splitlines():
            clean = line.split("//", 1)[0].strip()
            if not clean or clean.startswith(("reserved ", "option ", "oneof ")):
                continue
            m = field_re.search(clean)
            if m:
                fields[m.group(1)] = m.group(2)
        messages[name] = fields

    svc_re = re.compile(r"\bservice\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{([^}]*)\}", re.DOTALL)
    rpc_re = re.compile(r"\brpc\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
    for name, body in svc_re.findall(text):
        services[name] = set(rpc_re.findall(body))
    return messages, services


def _diff_proto(rel: str, base_txt: str, head_txt: str) -> list[dict]:
    findings: list[dict] = []
    b_msgs, b_svcs = _parse_proto_blocks(base_txt)
    h_msgs, h_svcs = _parse_proto_blocks(head_txt)

    for name, b_fields in sorted(b_msgs.items()):
        if name not in h_msgs:
            findings.append(
                {"file": rel, "kind": "protobuf", "rule": "removed-message", "detail": f"Removed message `{name}`."}
            )
            continue
        h_fields = h_msgs[name]
        for fname, b_tag in sorted(b_fields.items()):
            if fname not in h_fields:
                findings.append(
                    {
                        "file": rel,
                        "kind": "protobuf",
                        "rule": "removed-field",
                        "detail": f"Removed field `{fname}` (= {b_tag}) from message `{name}`.",
                    }
                )
            elif h_fields[fname] != b_tag:
                findings.append(
                    {
                        "file": rel,
                        "kind": "protobuf",
                        "rule": "changed-field-tag",
                        "detail": f"Changed wire tag of `{name}.{fname}` from `{b_tag}` to `{h_fields[fname]}`.",
                    }
                )

    for sname, b_rpcs in sorted(b_svcs.items()):
        if sname not in h_svcs:
            findings.append(
                {"file": rel, "kind": "protobuf", "rule": "removed-service", "detail": f"Removed service `{sname}`."}
            )
            continue
        for rpc in sorted(b_rpcs - h_svcs[sname]):
            findings.append(
                {
                    "file": rel,
                    "kind": "protobuf",
                    "rule": "removed-rpc",
                    "detail": f"Removed RPC `{rpc}` from service `{sname}`.",
                }
            )
    return findings


def _is_contract_file(rel: str, extra_globs: list[str]) -> str | None:
    low = rel.lower()
    if low.endswith((".graphql", ".gql")):
        return "graphql"
    if low.endswith(".proto"):
        return "protobuf"
    if _matches_any_glob(low, CONTRACT_OPENAPI_GLOBS):
        return "openapi-json" if low.endswith(".json") else "openapi-yaml"
    if extra_globs and _matches_any_glob(rel, extra_globs):
        if low.endswith(".json"):
            return "openapi-json"
        if low.endswith((".yml", ".yaml")):
            return "openapi-yaml"
    return None


def check_contracts(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    contract_cfg: dict | None = None,
) -> dict:
    """Detect breaking API/schema contract changes across OpenAPI, GraphQL, and Protobuf."""
    cfg = {**DEFAULT_CONTRACTS_CONFIG, **(contract_cfg or {})}
    if not cfg.get("enabled", True):
        return {
            "enabled": False,
            "checked": False,
            "passed": True,
            "filesScanned": [],
            "breakingChanges": [],
            "commandResult": None,
        }

    extra_globs = [str(p) for p in (cfg.get("paths") or []) if isinstance(p, str)]
    changed = _changed_files(repo_dir, base_branch, branch_ref)
    contract_targets: list[tuple[str, str]] = []
    for rel in changed:
        kind = _is_contract_file(rel, extra_globs)
        if kind:
            contract_targets.append((rel, kind))

    custom_cmd = cfg.get("command")
    if not contract_targets and not (isinstance(custom_cmd, str) and custom_cmd.strip()):
        return {
            "enabled": True,
            "checked": False,
            "passed": True,
            "filesScanned": [],
            "breakingChanges": [],
            "commandResult": None,
        }

    breaking: list[dict] = []
    for rel, kind in contract_targets:
        base_txt = _git_show_file(repo_dir, base_branch, rel)
        if base_txt is None:
            # Brand new contract file cannot break existing consumers
            continue
        head_txt = _git_show_file(repo_dir, branch_ref, rel)
        if head_txt is None:
            if (repo_dir / rel).is_file():
                head_txt = (repo_dir / rel).read_text(encoding="utf-8-sig", errors="replace")
            else:
                breaking.append(
                    {"file": rel, "kind": kind, "rule": "deleted-contract", "detail": f"Deleted contract file `{rel}`."}
                )
                continue

        if kind == "openapi-json":
            breaking.extend(_diff_openapi_json(rel, base_txt, head_txt))
        elif kind == "openapi-yaml":
            breaking.extend(_diff_openapi_yaml(rel, base_txt, head_txt))
        elif kind == "graphql":
            breaking.extend(_diff_graphql(rel, base_txt, head_txt))
        elif kind == "protobuf":
            breaking.extend(_diff_proto(rel, base_txt, head_txt))

    cmd_result = None
    if isinstance(custom_cmd, str) and custom_cmd.strip():
        timeout = int(cfg.get("timeout") or 120)
        started = time.monotonic()
        try:
            proc = subprocess.run(
                custom_cmd.strip(),
                cwd=str(repo_dir),
                shell=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            cmd_result = {
                "command": custom_cmd.strip(),
                "passed": proc.returncode == 0,
                "exitCode": proc.returncode,
                "durationMs": int((time.monotonic() - started) * 1000),
                "stdout": _truncate(proc.stdout.strip()),
                "stderr": _truncate(proc.stderr.strip()),
            }
        except subprocess.TimeoutExpired:
            cmd_result = {
                "command": custom_cmd.strip(),
                "passed": False,
                "exitCode": 124,
                "durationMs": int((time.monotonic() - started) * 1000),
                "stdout": "",
                "stderr": f"Contract check command timed out after {timeout}s.",
            }

    allow_breaking = bool(cfg.get("allowBreaking", False))
    cmd_ok = True if cmd_result is None else cmd_result["passed"]
    passed = (allow_breaking or len(breaking) == 0) and cmd_ok

    return {
        "enabled": True,
        "checked": True,
        "passed": passed,
        "allowBreaking": allow_breaking,
        "filesScanned": [r for r, _ in contract_targets],
        "breakingChanges": breaking,
        "commandResult": cmd_result,
    }


# ---------------------------------------------------------------------------
# Markdown Renderer (for checks.md)
# ---------------------------------------------------------------------------


def render_phase3_markdown(report: dict) -> list[str]:
    """Render Supply-Chain, Database Migration, and API Contract sections for checks.md."""
    lines: list[str] = []

    sc = report.get("supplyChain")
    if isinstance(sc, dict) and (sc.get("lockfileIssues") or (sc.get("audit") or {}).get("enabled")):
        st = "PASS" if sc.get("passed", True) else "FAIL"
        lines.extend(["", f"## Supply-Chain & Lockfile Gate (`{st}`)", ""])
        if sc.get("lockfileIssues"):
            for issue in sc["lockfileIssues"]:
                lines.append(f"- **Lockfile Drift**: {issue['reason']}")
        else:
            lines.append("- **Lockfile Sync**: **PASS**")
        audit = sc.get("audit") or {}
        if audit.get("enabled"):
            ast = "PASS" if audit.get("passed") else "FAIL"
            lines.append(f"- **Vulnerability Audit**: **{ast}** — {audit.get('reason', '')}")
            if audit.get("vulnerabilities"):
                v = audit["vulnerabilities"]
                lines.append(
                    f"  - Counts: critical={v.get('critical', 0)}, high={v.get('high', 0)}, "
                    f"moderate={v.get('moderate', 0)}, low={v.get('low', 0)}"
                )

    mig = report.get("migrations")
    if isinstance(mig, dict) and mig.get("checked"):
        st = "PASS" if mig.get("passed", True) else "FAIL"
        lines.extend(["", f"## Database Migration Safety (`{st}`)", ""])
        lines.append(f"- **Files Scanned**: {', '.join(f'`{f}`' for f in mig.get('filesScanned', []))}")
        if mig.get("hazards"):
            for h in mig["hazards"]:
                lines.append(
                    f"- **`{h['rule']}`** ({h['severity'].upper()}) at `{h['file']}:{h['line']}`: {h['message']}"
                )
        else:
            lines.append("- **DDL Hazard Scan**: **PASS** (no destructive or unguarded DDL detected)")
        for mr in mig.get("missingRollbacks") or []:
            lines.append(f"- **Missing Rollback**: {mr}")
        dr = mig.get("dryRun")
        if isinstance(dr, dict):
            dst = "PASS" if dr.get("passed") else "FAIL"
            lines.append(f"- **Dry-Run**: **{dst}** (`{dr.get('command')}`, exit `{dr.get('exitCode')}`)")

    con = report.get("contracts")
    if isinstance(con, dict) and con.get("checked"):
        st = "PASS" if con.get("passed", True) else "FAIL"
        lines.extend(["", f"## API & Schema Contract Compatibility (`{st}`)", ""])
        if con.get("filesScanned"):
            lines.append(f"- **Contracts Scanned**: {', '.join(f'`{f}`' for f in con['filesScanned'])}")
        if con.get("breakingChanges"):
            for bc in con["breakingChanges"]:
                lines.append(f"- **`{bc['rule']}`** in `{bc['file']}`: {bc['detail']}")
        else:
            lines.append("- **Breaking Changes**: **PASS** (no breaking contract removals detected)")
        cr = con.get("commandResult")
        if isinstance(cr, dict):
            cst = "PASS" if cr.get("passed") else "FAIL"
            lines.append(f"- **Contract Command**: **{cst}** (`{cr.get('command')}`, exit `{cr.get('exitCode')}`)")

    return lines
