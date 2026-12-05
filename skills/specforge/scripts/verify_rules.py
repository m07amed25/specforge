#!/usr/bin/env python3
"""Stronger deterministic verification checks for SpecForge.

Zero external dependencies (Python 3 standard library only):
  1. Diff-aware coverage (LCOV `lcov.info` & Cobertura `coverage.xml`)
  2. Bugfix Red-to-Green TDD evidence verification
  3. Architectural boundary (`forbiddenImports`) & dependency governance (`forbiddenDependencies`, `maxNewDependencies`)
  4. Live UI / Runtime verification hooks (Playwright/smoke commands, HTTP contract probes, and `evidence/` artifacts)
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blast_radius import DEPENDENCY_MANIFESTS, _is_ignored_path, _is_test_path  # noqa: E402
from init_factory import run_git  # noqa: E402

MAX_RUNTIME_OUTPUT_CHARS = 3000

DEFAULT_VERIFICATION_CONFIG: dict = {
    "minDiffCoverage": None,
    "coverageReportPath": None,
    "requireCoverageReport": False,
    "requireBugfixTddEvidence": True,
}

DEFAULT_ARCHITECTURE_RULES: dict = {
    "forbiddenImports": [],
    "forbiddenDependencies": [],
    "maxNewDependencies": None,
}

# Import extractors across Python, JS/TS, Go, Rust
IMPORT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*from\s+([A-Za-z0-9_.\-/]+)\s+import\b"),
    re.compile(r"^\s*import\s+([A-Za-z0-9_.\-/]+)"),
    re.compile(r"""(?:from\s+|require\s*\(\s*|import\s*\(\s*)["']([^"']+)["']"""),
    re.compile(r'^\s*"([A-Za-z0-9_./\-]+)"\s*$'),
    re.compile(r"^\s*use\s+([A-Za-z0-9_:]+)"),
]

CONSOLE_ERROR_RE = re.compile(
    r"\b(?:ConsoleError|PageError|Uncaught\s+(?:Error|TypeError|ReferenceError)|console\.error)\b",
    re.IGNORECASE,
)

TDD_HEADING_RE = re.compile(
    r"^#{1,3}\s+.*(?:red[- ]to[- ]green|tdd\s+evidence|failing\s+test|regression\s+test\s+evidence)",
    re.IGNORECASE,
)
TDD_FAIL_SIGNAL_RE = re.compile(r"\b(?:fail(?:ed|ure|ing)?|error|assertionerror|traceback|exit\s+code\s*[1-9]|red)\b", re.IGNORECASE)
TDD_PASS_SIGNAL_RE = re.compile(r"\b(?:pass(?:ed|ing)?|\bok\b|0\s+failed|green|exit\s+code\s*0)\b", re.IGNORECASE)


def _truncate(text: str, limit: int = MAX_RUNTIME_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"... [truncated {len(text) - limit} chars] ...\n" + text[-limit:]


def _matches_pattern(rel_path: str, pattern: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    p = pattern.strip().replace("\\", "/").lstrip("./")
    if not p:
        return False
    return (p.endswith("/") and norm.startswith(p)) or norm == p or fnmatch.fnmatch(norm, p)


def _extract_added_line_numbers(repo_dir: Path, base_branch: str, branch_ref: str) -> dict[str, set[int]]:
    """Return {rel_path: {1-based added/modified line numbers}} from `git diff -U0`."""
    proc = subprocess.run(
        ["git", "diff", "-U0", "--no-color", f"{base_branch}...{branch_ref}", "--", ".", ":(exclude)factory", ":(exclude)specs", ":(exclude).specify"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {}

    changed: dict[str, set[int]] = {}
    current_file = ""
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip().replace("\\", "/")
            continue
        if not current_file or _is_ignored_path(current_file) or _is_test_path(current_file):
            continue
        m = hunk_re.match(line)
        if m:
            start = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            if count > 0:
                bucket = changed.setdefault(current_file, set())
                for ln in range(start, start + count):
                    bucket.add(ln)
    return changed


def _parse_lcov(path: Path, repo_dir: Path) -> dict[str, dict[int, int]]:
    """Parse LCOV coverage file into {normalized_rel_path: {line_num: hits}}."""
    cov: dict[str, dict[int, int]] = {}
    current = ""
    repo_posix = repo_dir.resolve().as_posix().rstrip("/") + "/"
    for line in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        if line.startswith("SF:"):
            raw = line[3:].strip().replace("\\", "/")
            if raw.lower().startswith(repo_posix.lower()):
                raw = raw[len(repo_posix) :]
            current = raw.lstrip("./")
            cov.setdefault(current, {})
        elif line.startswith("DA:") and current:
            parts = line[3:].split(",")
            if len(parts) >= 2 and parts[0].isdigit():
                try:
                    hits = int(parts[1])
                except ValueError:
                    hits = 0
                cov[current][int(parts[0])] = hits
        elif line.strip() == "end_of_record":
            current = ""
    return cov


def _parse_cobertura_xml(path: Path, repo_dir: Path) -> dict[str, dict[int, int]]:
    """Parse Cobertura XML coverage file into {normalized_rel_path: {line_num: hits}}."""
    cov: dict[str, dict[int, int]] = {}
    tree = ET.parse(path)
    root = tree.getroot()
    repo_posix = repo_dir.resolve().as_posix().rstrip("/") + "/"
    for cls in root.iter("class"):
        filename = (cls.attrib.get("filename") or "").strip().replace("\\", "/")
        if not filename:
            continue
        if filename.lower().startswith(repo_posix.lower()):
            filename = filename[len(repo_posix) :]
        norm = filename.lstrip("./")
        line_map = cov.setdefault(norm, {})
        for ln in cls.iter("line"):
            num_s = ln.attrib.get("number", "")
            hits_s = ln.attrib.get("hits", "0")
            if num_s.isdigit():
                try:
                    line_map[int(num_s)] = int(hits_s)
                except ValueError:
                    line_map[int(num_s)] = 0
    return cov


def _find_coverage_report(repo_dir: Path, configured_path: str | None) -> Path | None:
    if configured_path:
        p = Path(configured_path)
        if not p.is_absolute():
            p = repo_dir / p
        return p if p.is_file() else None

    for candidate in (
        "coverage/lcov.info",
        "lcov.info",
        "coverage.xml",
        "coverage/cobertura-coverage.xml",
    ):
        p = repo_dir / candidate
        if p.is_file():
            return p
    return None


def check_diff_coverage(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    verification_cfg: dict | None = None,
) -> dict:
    """Compute diff-aware line coverage against LCOV or Cobertura XML if available/configured."""
    cfg = {**DEFAULT_VERIFICATION_CONFIG, **(verification_cfg or {})}
    min_cov = cfg.get("minDiffCoverage")
    require_report = bool(cfg.get("requireCoverageReport", False))
    cov_path = _find_coverage_report(repo_dir, cfg.get("coverageReportPath"))

    if cov_path is None:
        failed = require_report and min_cov is not None
        return {
            "checked": False,
            "passed": not failed,
            "reportPath": None,
            "minDiffCoverage": min_cov,
            "diffCoveragePct": None,
            "changedExecutableLines": 0,
            "coveredChangedLines": 0,
            "uncoveredByFile": {},
            "reason": "Coverage report not found" + (" (required by config)" if failed else " (skipped)"),
        }

    try:
        if cov_path.suffix.lower() == ".xml":
            cov_data = _parse_cobertura_xml(cov_path, repo_dir)
        else:
            cov_data = _parse_lcov(cov_path, repo_dir)
    except (OSError, ET.ParseError) as exc:
        return {
            "checked": False,
            "passed": False if min_cov is not None else True,
            "reportPath": str(cov_path),
            "minDiffCoverage": min_cov,
            "diffCoveragePct": None,
            "changedExecutableLines": 0,
            "coveredChangedLines": 0,
            "uncoveredByFile": {},
            "reason": f"Failed to parse coverage report: {exc}",
        }

    added_lines = _extract_added_line_numbers(repo_dir, base_branch, branch_ref)
    total_exec = 0
    total_covered = 0
    uncovered_by_file: dict[str, list[int]] = {}

    for rel, lines in added_lines.items():
        # Match exact path or suffix match for nested source roots
        file_cov = cov_data.get(rel)
        if file_cov is None:
            for k, v in cov_data.items():
                if k.endswith("/" + rel) or rel.endswith("/" + k):
                    file_cov = v
                    break
        if not file_cov:
            continue
        uncovered: list[int] = []
        for ln in sorted(lines):
            if ln in file_cov:
                total_exec += 1
                if file_cov[ln] > 0:
                    total_covered += 1
                else:
                    uncovered.append(ln)
        if uncovered:
            uncovered_by_file[rel] = uncovered[:25]

    pct = round((total_covered / total_exec) * 100, 1) if total_exec > 0 else 100.0
    passed = True if min_cov is None else (pct >= float(min_cov))
    return {
        "checked": True,
        "passed": passed,
        "reportPath": cov_path.relative_to(repo_dir).as_posix() if cov_path.is_relative_to(repo_dir) else str(cov_path),
        "minDiffCoverage": min_cov,
        "diffCoveragePct": pct,
        "changedExecutableLines": total_exec,
        "coveredChangedLines": total_covered,
        "uncoveredByFile": uncovered_by_file,
        "reason": f"Diff coverage {pct}% ({total_covered}/{total_exec} executable changed lines)",
    }


def check_bugfix_tdd_evidence(
    repo_dir: Path,
    job_id: str,
    job_type: str | None,
    base_branch: str,
    branch_ref: str,
    verification_cfg: dict | None = None,
) -> dict:
    """For bugfix tracks, verify regression test file changes AND red-to-green evidence in build.md."""
    cfg = {**DEFAULT_VERIFICATION_CONFIG, **(verification_cfg or {})}
    if (job_type or "").strip().lower() != "bugfix" or not cfg.get("requireBugfixTddEvidence", True):
        return {"enforced": False, "passed": True, "reason": "Not a bugfix track or TDD check disabled"}

    rc, changed_out = run_git(repo_dir, "diff", "--name-only", f"{base_branch}...{branch_ref}")
    changed = [ln.strip().replace("\\", "/") for ln in changed_out.splitlines() if ln.strip()] if rc == 0 else []
    test_files = [p for p in changed if _is_test_path(p)]

    build_md = repo_dir / "factory" / "jobs" / job_id / "build.md"
    missing: list[str] = []

    if not test_files:
        missing.append("No regression test file added or modified in git diff")

    has_section = False
    has_red = False
    has_green = False
    if build_md.is_file():
        lines = build_md.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
        in_sec = False
        sec_lines: list[str] = []
        for ln in lines:
            if TDD_HEADING_RE.match(ln.strip()):
                has_section = True
                in_sec = True
                continue
            if in_sec and re.match(r"^#{1,3}\s+", ln.strip()):
                break
            if in_sec:
                sec_lines.append(ln)
        body = "\n".join(sec_lines)
        has_red = bool(TDD_FAIL_SIGNAL_RE.search(body))
        has_green = bool(TDD_PASS_SIGNAL_RE.search(body))
        if not has_section:
            missing.append("build.md missing `## Red-to-Green TDD Evidence` section")
        else:
            if not has_red:
                missing.append("build.md TDD section missing before-fix failing test evidence")
            if not has_green:
                missing.append("build.md TDD section missing after-fix passing test evidence")
    else:
        missing.append("factory/jobs/<job-id>/build.md not found")

    return {
        "enforced": True,
        "passed": len(missing) == 0,
        "testFilesChanged": test_files,
        "hasTddSection": has_section,
        "hasBeforeFailureProof": has_red,
        "hasAfterPassProof": has_green,
        "missing": missing,
    }


def _extract_added_dependencies(repo_dir: Path, base_branch: str, branch_ref: str) -> list[dict]:
    """Extract newly added dependency names from modified manifest diffs."""
    proc = subprocess.run(
        ["git", "diff", "-U0", "--no-color", f"{base_branch}...{branch_ref}"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []

    added_deps: list[dict] = []
    seen: set[tuple[str, str]] = set()
    current_file = ""

    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip().replace("\\", "/")
            continue
        if not current_file or Path(current_file).name.lower() not in DEPENDENCY_MANIFESTS:
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        added = line[1:].strip()
        if not added or added.startswith("#") or added.startswith("//"):
            continue

        fname = Path(current_file).name.lower()
        pkg: str | None = None
        if fname == "package.json":
            m = re.match(r'^"(@?[a-zA-Z0-9_.\-/]+)"\s*:\s*"[\^~>=<\d\*]', added)
            if m:
                pkg = m.group(1)
        elif fname.startswith("requirements") and fname.endswith(".txt"):
            m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(?:[=<>!~]|$)", added)
            if m and not m.group(1).startswith("-"):
                pkg = m.group(1)
        elif fname == "pyproject.toml":
            m = re.match(r'^["\']([A-Za-z0-9_.\-]+)\s*[=<>!~]', added)
            if m:
                pkg = m.group(1)
        elif fname == "go.mod":
            m = re.match(r"^(?:require\s+)?([a-zA-Z0-9.\-/]+)\s+v\d", added)
            if m:
                pkg = m.group(1)
        elif fname == "cargo.toml":
            m = re.match(r'^([A-Za-z0-9_\-]+)\s*=\s*(?:"|\{)', added)
            if m and m.group(1) not in ("name", "version", "edition", "authors", "license", "description"):
                pkg = m.group(1)

        if pkg:
            key = (current_file, pkg.lower())
            if key not in seen:
                seen.add(key)
                added_deps.append({"file": current_file, "package": pkg})

    return added_deps


def check_architecture_rules(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    arch_rules: dict | None = None,
) -> list[dict]:
    """Deterministically enforce forbiddenImports, forbiddenDependencies, and maxNewDependencies."""
    rules = {**DEFAULT_ARCHITECTURE_RULES, **(arch_rules or {})}
    forbidden_imports = rules.get("forbiddenImports") or []
    forbidden_deps = [d.strip().lower() for d in (rules.get("forbiddenDependencies") or []) if isinstance(d, str) and d.strip()]
    max_new_deps = rules.get("maxNewDependencies")

    if not forbidden_imports and not forbidden_deps and max_new_deps is None:
        return []

    violations: list[dict] = []
    rc, changed_out = run_git(repo_dir, "diff", "--name-only", f"{base_branch}...{branch_ref}")
    changed_files = [
        ln.strip().replace("\\", "/")
        for ln in changed_out.splitlines()
        if ln.strip() and not _is_ignored_path(ln.strip())
    ] if rc == 0 else []

    # 1. Forbidden layer/module imports
    if forbidden_imports:
        for rel in changed_files:
            full = repo_dir / rel
            if not full.is_file():
                continue
            applicable = [
                r for r in forbidden_imports
                if isinstance(r, dict) and r.get("from") and _matches_pattern(rel, str(r["from"]))
            ]
            if not applicable:
                continue
            try:
                lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue

            for lineno, line in enumerate(lines, start=1):
                for pat in IMPORT_PATTERNS:
                    m = pat.search(line)
                    if not m:
                        continue
                    imp = m.group(1).strip().replace("\\", "/")
                    for rule in applicable:
                        disallowed = rule.get("disallow") or []
                        for bad in disallowed:
                            bad_s = str(bad).strip().replace("\\", "/")
                            if not bad_s:
                                continue
                            bad_dotted = bad_s.rstrip("/").replace("/", ".")
                            if (
                                bad_s in imp
                                or bad_dotted in imp
                                or fnmatch.fnmatch(imp, bad_s)
                            ):
                                violations.append(
                                    {
                                        "rule": "forbidden-import",
                                        "file": rel,
                                        "line": lineno,
                                        "import": imp,
                                        "disallowed": bad_s,
                                        "reason": rule.get("reason") or f"`{rule['from']}` must not import `{bad_s}`",
                                    }
                                )
                                break
                    break

    # 2. Dependency governance
    if forbidden_deps or max_new_deps is not None:
        added_deps = _extract_added_dependencies(repo_dir, base_branch, branch_ref)
        for dep in added_deps:
            if dep["package"].lower() in forbidden_deps:
                violations.append(
                    {
                        "rule": "forbidden-dependency",
                        "file": dep["file"],
                        "package": dep["package"],
                        "reason": f"Package `{dep['package']}` is banned by architectureRules.forbiddenDependencies",
                    }
                )
        if isinstance(max_new_deps, int) and len(added_deps) > max_new_deps:
            pkgs = ", ".join(d["package"] for d in added_deps[:8])
            violations.append(
                {
                    "rule": "max-new-dependencies",
                    "file": added_deps[0]["file"],
                    "count": len(added_deps),
                    "limit": max_new_deps,
                    "reason": f"Added {len(added_deps)} new dependencies (limit: {max_new_deps}): {pkgs}",
                }
            )

    return violations


def run_runtime_checks(
    job_root: Path,
    job_id: str,
    runtime_checks: dict | None = None,
    timeout: int = 180,
) -> dict:
    """Execute configured UI/API runtime smoke checks and inventory evidence/ artifacts."""
    results: list[dict] = []
    checks_cfg = runtime_checks or {}

    for name, spec in checks_cfg.items():
        started = time.monotonic()
        if isinstance(spec, dict) and spec.get("url"):
            url = str(spec["url"])
            method = str(spec.get("method", "GET")).upper()
            expect_status = int(spec.get("expectStatus", 200))
            expect_body = spec.get("expectBody")
            req_timeout = int(spec.get("timeout", min(timeout, 30)))
            try:
                req = urllib.request.Request(url, method=method)
                with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                    status = resp.getcode()
                    body = resp.read(8192).decode("utf-8", errors="ignore")
                elapsed_ms = int((time.monotonic() - started) * 1000)
                body_ok = True if not expect_body else (str(expect_body) in body)
                passed = (status == expect_status) and body_ok
                results.append(
                    {
                        "name": name,
                        "kind": "http",
                        "target": f"{method} {url}",
                        "passed": passed,
                        "statusCode": status,
                        "expectedStatus": expect_status,
                        "consoleErrorsDetected": False,
                        "durationMs": elapsed_ms,
                        "detail": "OK" if passed else f"Expected status {expect_status}" + (f" & body containing '{expect_body}'" if expect_body else ""),
                    }
                )
            except (urllib.error.URLError, OSError, ValueError) as exc:
                elapsed_ms = int((time.monotonic() - started) * 1000)
                results.append(
                    {
                        "name": name,
                        "kind": "http",
                        "target": f"{method} {url}",
                        "passed": False,
                        "statusCode": None,
                        "expectedStatus": expect_status,
                        "consoleErrorsDetected": False,
                        "durationMs": elapsed_ms,
                        "detail": str(exc),
                    }
                )
        else:
            cmd = spec.get("command") if isinstance(spec, dict) else str(spec)
            if not cmd or not str(cmd).strip():
                continue
            try:
                proc = subprocess.run(
                    str(cmd),
                    cwd=str(job_root),
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                elapsed_ms = int((time.monotonic() - started) * 1000)
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                console_err = bool(CONSOLE_ERROR_RE.search(combined))
                fail_on_console = bool(spec.get("failOnConsoleError", True)) if isinstance(spec, dict) else True
                passed = (proc.returncode == 0) and (not (fail_on_console and console_err))
                results.append(
                    {
                        "name": name,
                        "kind": "command",
                        "target": str(cmd),
                        "passed": passed,
                        "exitCode": proc.returncode,
                        "consoleErrorsDetected": console_err,
                        "durationMs": elapsed_ms,
                        "stdout": _truncate((proc.stdout or "").strip()),
                        "stderr": _truncate((proc.stderr or "").strip()),
                    }
                )
            except subprocess.TimeoutExpired:
                elapsed_ms = int((time.monotonic() - started) * 1000)
                results.append(
                    {
                        "name": name,
                        "kind": "command",
                        "target": str(cmd),
                        "passed": False,
                        "exitCode": 124,
                        "consoleErrorsDetected": False,
                        "durationMs": elapsed_ms,
                        "stderr": f"Runtime check timed out after {timeout}s",
                    }
                )

    # Inventory runtime evidence artifacts (screenshots, traces, console logs) under factory/jobs/<job-id>/evidence/
    evidence_dir = job_root / "factory" / "jobs" / job_id / "evidence"
    evidence_files: list[str] = []
    if evidence_dir.is_dir():
        for p in sorted(evidence_dir.rglob("*")):
            if p.is_file():
                evidence_files.append(p.relative_to(job_root).as_posix())

    return {
        "results": results,
        "allPassed": all(r["passed"] for r in results),
        "evidenceFiles": evidence_files[:30],
    }


def _sanitize_holdout_output(stdout: str, stderr: str) -> str:
    """Extract only aggregate test summary lines without leaking hidden holdout source/names."""
    combined = "\n".join(part for part in (stdout, stderr) if part).splitlines()
    keep: list[str] = []
    summary_re = re.compile(
        r"^(?:Ran\s+\d+\s+test|OK\b|FAILED\s*\(|=+\s*.*\d+\s+(?:passed|failed|error).*?=+$|Timeout\b)",
        re.IGNORECASE,
    )
    for line in combined:
        stripped = line.strip()
        if not stripped:
            continue
        if summary_re.match(stripped):
            keep.append(stripped)
    if not keep:
        return "Holdout suite returned non-zero exit status (raw source output redacted)."
    return "\n".join(keep[:20])


def run_holdout_scenarios(
    job_root: Path,
    primary_root: Path,
    holdouts_cfg: dict | None,
    timeout: int = 120,
) -> dict:
    """Execute isolated holdout scenarios invisible to the Builder."""
    cfg = holdouts_cfg or {}
    enabled = bool(cfg.get("enabled", False))
    raw_path = str(cfg.get("path") or "factory/holdouts").strip()
    cmd = cfg.get("command")
    fail_on_missing = bool(cfg.get("failOnMissing", False))
    effective_timeout = int(cfg.get("timeout") or timeout or 120)

    if not enabled:
        return {
            "enabled": False,
            "checked": False,
            "passed": True,
            "path": raw_path,
            "command": cmd,
            "exitCode": None,
            "durationMs": 0,
            "summary": "",
            "reason": "Holdout scenarios disabled in config.",
        }

    holdout_path = Path(raw_path)
    if not holdout_path.is_absolute():
        holdout_path = (primary_root / holdout_path).resolve()
    else:
        holdout_path = holdout_path.resolve()

    if not holdout_path.exists():
        return {
            "enabled": True,
            "checked": False,
            "passed": not fail_on_missing,
            "path": raw_path,
            "command": cmd,
            "exitCode": None,
            "durationMs": 0,
            "summary": "",
            "reason": (
                f"Holdout path not found: {raw_path}"
                if fail_on_missing
                else f"Holdout path not found ({raw_path}); skipped (failOnMissing=false)."
            ),
        }

    if not cmd or not str(cmd).strip():
        return {
            "enabled": True,
            "checked": False,
            "passed": False,
            "path": raw_path,
            "command": None,
            "exitCode": None,
            "durationMs": 0,
            "summary": "",
            "reason": "Holdout scenarios enabled but no holdouts.command configured.",
        }

    env = dict(os.environ)
    env["SPECFORGE_HOLDOUT_DIR"] = str(holdout_path)
    env["SPECFORGE_JOB_ROOT"] = str(job_root.resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    # Expand $SPECFORGE_* placeholders cross-platform so POSIX-style commands work on Windows cmd.exe too
    expanded_cmd = str(cmd)
    for var_name, var_val in (
        ("SPECFORGE_HOLDOUT_DIR", str(holdout_path)),
        ("SPECFORGE_JOB_ROOT", str(job_root.resolve())),
    ):
        expanded_cmd = expanded_cmd.replace(f"${{{var_name}}}", var_val)
        expanded_cmd = expanded_cmd.replace(f"${var_name}", var_val)

    started = time.monotonic()
    try:
        proc = subprocess.run(
            expanded_cmd,
            cwd=str(job_root),
            shell=True,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            env=env,
            check=False,
        )
        elapsed_ms = int((time.monotonic() - started) * 1000)
        passed = proc.returncode == 0
        summary = "Holdout scenarios passed." if passed else _sanitize_holdout_output(proc.stdout, proc.stderr)
        return {
            "enabled": True,
            "checked": True,
            "passed": passed,
            "path": raw_path,
            "command": str(cmd),
            "exitCode": proc.returncode,
            "durationMs": elapsed_ms,
            "summary": summary,
            "reason": "Holdout scenarios passed." if passed else f"Holdout scenarios failed (exit {proc.returncode}).",
        }
    except subprocess.TimeoutExpired:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return {
            "enabled": True,
            "checked": True,
            "passed": False,
            "path": raw_path,
            "command": str(cmd),
            "exitCode": 124,
            "durationMs": elapsed_ms,
            "summary": f"Holdout scenarios timed out after {effective_timeout}s.",
            "reason": f"Holdout scenarios timed out after {effective_timeout}s.",
        }


def render_verification_extensions_markdown(report: dict) -> list[str]:
    """Render diff coverage, bugfix TDD, architecture rules, and runtime checks into checks.md."""
    lines: list[str] = []

    # Architecture Violations
    arch = report.get("architectureViolations")
    if arch is not None:
        if arch:
            lines.extend(["", "## Architectural & Dependency Rules (`FAIL`)", ""])
            for v in arch:
                loc = f"`{v['file']}:{v['line']}`" if v.get("line") else f"`{v['file']}`"
                lines.append(f"- **`{v['rule']}`** at {loc}: {v['reason']}")
        elif report.get("architectureRulesActive"):
            lines.extend(["", "## Architectural & Dependency Rules (`PASS`)", "", "- Zero forbidden imports or dependency rule violations."])

    # Diff-Aware Coverage
    dc = report.get("diffCoverage")
    if isinstance(dc, dict) and (dc.get("checked") or dc.get("minDiffCoverage") is not None):
        status = "PASS" if dc.get("passed", True) else "FAIL"
        lines.extend(["", f"## Diff-Aware Coverage (`{status}`)", ""])
        lines.append(f"- **Summary**: {dc.get('reason')}")
        if dc.get("reportPath"):
            lines.append(f"- **Report**: `{dc['reportPath']}`")
        if dc.get("minDiffCoverage") is not None:
            lines.append(f"- **Threshold**: `>= {dc['minDiffCoverage']}%`")
        uncov = dc.get("uncoveredByFile") or {}
        if uncov:
            lines.append("- **Uncovered Changed Lines**:")
            for f, lns in list(uncov.items())[:10]:
                lines.append(f"  - `{f}`: lines {', '.join(str(x) for x in lns[:12])}")

    # Bugfix Red-to-Green TDD Evidence
    tdd = report.get("tddEvidence")
    if isinstance(tdd, dict) and tdd.get("enforced"):
        status = "PASS" if tdd.get("passed") else "FAIL"
        lines.extend(["", f"## Bugfix Red-to-Green TDD Evidence (`{status}`)", ""])
        if tdd.get("passed"):
            tfiles = ", ".join(f"`{f}`" for f in tdd.get("testFilesChanged", [])[:5])
            lines.append(f"- Verified regression test(s) in diff ({tfiles}) and before-fix failure / after-fix pass proof in `build.md`.")
        else:
            for item in tdd.get("missing", []):
                lines.append(f"- **Missing**: {item}")

    # Live UI / Runtime Verification
    rt = report.get("runtimeChecks")
    if isinstance(rt, dict) and (rt.get("results") or rt.get("evidenceFiles")):
        status = "PASS" if rt.get("allPassed", True) else "FAIL"
        lines.extend(["", f"## Live UI & Runtime Verification (`{status}`)", ""])
        if rt.get("results"):
            lines.append("| Check | Kind | Status | Duration | Target |")
            lines.append("|---|---|---|---:|---|")
            for r in rt["results"]:
                st = "PASS" if r["passed"] else "FAIL"
                extra = " (console error)" if r.get("consoleErrorsDetected") else ""
                lines.append(f"| `{r['name']}` | `{r['kind']}` | **{st}{extra}** | `{r['durationMs']}ms` | `{r['target']}` |")
        if rt.get("evidenceFiles"):
            lines.append("")
            lines.append("**Attached Runtime Evidence (`evidence/`):**")
            for ef in rt["evidenceFiles"]:
                lines.append(f"- `{ef}`")

    # Holdout Scenarios
    ho = report.get("holdouts")
    if isinstance(ho, dict) and ho.get("enabled"):
        status = "PASS" if ho.get("passed") else "FAIL"
        lines.extend(["", f"## Holdout Scenarios (`{status}`)", ""])
        lines.append(f"- **Summary**: {ho.get('reason', '')}")
        if ho.get("checked") and ho.get("durationMs") is not None:
            lines.append(f"- **Exit Code**: `{ho.get('exitCode')}` (`{ho.get('durationMs')}ms`)")
        if ho.get("summary") and not ho.get("passed"):
            lines.extend(["```text", ho["summary"], "```"])

    return lines
