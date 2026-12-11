#!/usr/bin/env python3
"""Deterministic verification checks, secret scanner, protected-path guardrail, and merge dry-run.

Zero external dependencies (Python 3 standard library only).
Writes machine-readable `factory/jobs/<job-id>/checks.json` and human-readable
`factory/jobs/<job-id>/checks.md` so `board.py` can programmatically enforce green
checks and safety guardrails before merging or opening a PR.

Exit codes:
  0 -> All configured checks passed and zero guardrail violations detected
  2 -> One or more checks failed, secrets leaked, protected paths touched, or merge conflict found
  1 -> Usage or filesystem error
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blast_radius import (  # noqa: E402
    analyze_blast_radius,
    build_traceability_matrix,
    render_blast_radius_markdown,
    render_traceability_markdown,
)
from init_factory import (  # noqa: E402
    detect_git_info,
    detect_project_checks,
    load_factory_config,
    run_git,
)
from mutate import render_mutation_markdown, run_diff_mutation  # noqa: E402
from supply_chain import (  # noqa: E402
    check_contracts,
    check_migrations,
    check_supply_chain,
    render_phase3_markdown,
)
from verify_rules import (  # noqa: E402
    check_architecture_rules,
    check_bugfix_tdd_evidence,
    check_diff_coverage,
    render_verification_extensions_markdown,
    run_holdout_scenarios,
    run_runtime_checks,
)

MAX_OUTPUT_CHARS = 4000

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("stripe-live-key", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("private-key-header", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    (
        "hardcoded-credential",
        re.compile(
            r"""(?i)\b(?:api[_-]?key|secret[_-]?key|private[_-]?key|access[_-]?token|auth[_-]?token|password)\b\s*[:=]\s*["']([^"'\s]{12,})["']"""
        ),
    ),
]

PLACEHOLDER_HINTS = ("example", "placeholder", "changeme", "dummy", "your_", "xxxx", "fake", "sample", "test_")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"... [truncated {len(text) - limit} chars] ...\n" + text[-limit:]


def _redact_match(val: str) -> str:
    if len(val) <= 8:
        return "***REDACTED***"
    return val[:4] + "..." + val[-2:]


def _git_ref_exists(repo_dir: Path, ref: str) -> bool:
    rc, _ = run_git(repo_dir, "rev-parse", "--verify", "--quiet", ref)
    return rc == 0


def _resolve_job_meta_from_board(target: Path, job_id: str) -> tuple[str | None, str | None]:
    board_path = target / "factory" / "board.json"
    if not board_path.is_file():
        return None, None
    try:
        board = json.loads(board_path.read_text(encoding="utf-8-sig"))
        for job in board.get("jobs", []):
            if job.get("id") == job_id:
                return job.get("worktreePath"), job.get("jobType")
    except (OSError, json.JSONDecodeError):
        pass
    return None, None


def _resolve_job_root(target: Path, worktree_path: str | None) -> Path:
    if worktree_path:
        wt = Path(worktree_path)
        if not wt.is_absolute():
            wt = (target / wt).resolve()
        if wt.is_dir():
            return wt
    return target


def scan_diff_for_secrets(repo_dir: Path, base_branch: str, branch_ref: str) -> list[dict]:
    """Scan added lines and file paths in base...branch for high-signal secret leaks."""
    findings: list[dict] = []

    rc_files, changed_out = run_git(repo_dir, "diff", "--name-only", f"{base_branch}...{branch_ref}")
    if rc_files == 0 and changed_out:
        for rel in changed_out.splitlines():
            norm = rel.strip().replace("\\", "/")
            base_name = Path(norm).name.lower()
            if base_name == ".env" or (
                base_name.startswith(".env.")
                and not any(base_name.endswith(suf) for suf in (".example", ".sample", ".template"))
            ):
                findings.append(
                    {
                        "rule": "committed-env-file",
                        "file": norm,
                        "snippet": base_name,
                    }
                )

    proc = subprocess.run(
        ["git", "diff", "-U0", "--no-color", f"{base_branch}...{branch_ref}", "--", ".", ":(exclude)factory/jobs"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return findings

    current_file = "<unknown>"
    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        added = line[1:]
        for rule, pat in SECRET_PATTERNS:
            for m in pat.finditer(added):
                matched = m.group(1) if m.lastindex else m.group(0)
                if rule == "hardcoded-credential" and any(h in matched.lower() for h in PLACEHOLDER_HINTS):
                    continue
                findings.append(
                    {
                        "rule": rule,
                        "file": current_file,
                        "snippet": _redact_match(matched),
                    }
                )
    return findings


def check_protected_paths(repo_dir: Path, base_branch: str, branch_ref: str, patterns: list[str]) -> list[str]:
    if not patterns:
        return []
    rc, changed_out = run_git(repo_dir, "diff", "--name-only", f"{base_branch}...{branch_ref}")
    if rc != 0 or not changed_out:
        return []

    hits: list[str] = []
    for raw in changed_out.splitlines():
        norm = raw.strip().replace("\\", "/")
        if not norm:
            continue
        for pat in patterns:
            p = pat.strip().replace("\\", "/")
            if not p:
                continue
            matched = (
                (p.endswith("/") and norm.startswith(p))
                or norm == p
                or fnmatch.fnmatch(norm, p)
            )
            if matched:
                hits.append(norm)
                break
    return sorted(set(hits))


def check_merge_dry_run(repo_dir: Path, base_branch: str, branch_ref: str) -> dict:
    """Detect merge conflicts between base_branch and branch_ref without touching the working tree."""
    if not _git_ref_exists(repo_dir, base_branch) or not _git_ref_exists(repo_dir, branch_ref):
        return {"checked": False, "hasConflict": False, "details": "Base or target ref not found"}

    proc = subprocess.run(
        ["git", "merge-tree", "--write-tree", base_branch, branch_ref],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        return {"checked": True, "hasConflict": False, "details": "Clean merge dry-run"}

    stderr_lower = proc.stderr.lower()
    if "unknown option" not in stderr_lower and "usage:" not in stderr_lower:
        conflict_lines = [
            ln.strip() for ln in proc.stdout.splitlines() if "CONFLICT" in ln or ln.strip()
        ][:20]
        return {
            "checked": True,
            "hasConflict": True,
            "details": "\n".join(conflict_lines) or "Merge conflict detected during git merge-tree dry-run",
        }

    # Fallback for older Git (<2.38): 3-way merge-tree using merge-base
    rc_mb, mb = run_git(repo_dir, "merge-base", base_branch, branch_ref)
    if rc_mb != 0 or not mb:
        return {"checked": False, "hasConflict": False, "details": "Unable to compute merge-base"}
    fb = subprocess.run(
        ["git", "merge-tree", mb, base_branch, branch_ref],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    has_conflict = "<<<<<<<" in fb.stdout or "changed in both" in fb.stdout
    return {
        "checked": True,
        "hasConflict": has_conflict,
        "details": "Merge conflict detected via 3-way merge-tree" if has_conflict else "Clean merge dry-run",
    }


def execute_checks(job_root: Path, commands: dict[str, str], timeout: int) -> list[dict]:
    results: list[dict] = []
    for name, cmd in commands.items():
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(job_root),
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            results.append(
                {
                    "name": name,
                    "command": cmd,
                    "passed": proc.returncode == 0,
                    "exitCode": proc.returncode,
                    "durationMs": elapsed_ms,
                    "stdout": _truncate(proc.stdout.strip()),
                    "stderr": _truncate(proc.stderr.strip()),
                }
            )
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            results.append(
                {
                    "name": name,
                    "command": cmd,
                    "passed": False,
                    "exitCode": 124,
                    "durationMs": elapsed_ms,
                    "stdout": _truncate(str(exc.stdout or "")),
                    "stderr": f"Command timed out after {timeout}s",
                }
            )
    return results


def render_checks_markdown(report: dict) -> str:
    verdict = "PASS" if report["ok"] else "FAIL"
    lines = [
        f"# Programmatic Verification & Guardrails Report (`{verdict}`)",
        "",
        f"- **Job ID**: `{report['jobId']}`",
        f"- **Branch**: `{report['branch']}` (base: `{report['baseBranch']}`)",
        f"- **Commit SHA**: `{report['commitSha'] or 'unknown'}`",
        f"- **Timestamp**: `{report['timestamp']}`",
        "",
        "## Executed Checks",
        "",
    ]
    if not report["checks"]:
        lines.append("_No explicit check commands configured (guardrail scanners only)._")
    else:
        lines.append("| Check | Status | Exit | Duration | Command |")
        lines.append("|---|---|---:|---:|---|")
        for c in report["checks"]:
            status = "PASS" if c["passed"] else "FAIL"
            lines.append(
                f"| `{c['name']}` | **{status}** | `{c['exitCode']}` | `{c['durationMs']}ms` | `{c['command']}` |"
            )
        for c in report["checks"]:
            if c["stdout"] or c["stderr"]:
                lines.extend(["", f"### Output: `{c['name']}`", ""])
                if c["stdout"]:
                    lines.extend(["```text", c["stdout"], "```"])
                if c["stderr"]:
                    lines.extend(["**stderr:**", "```text", c["stderr"], "```"])

    lines.extend(["", "## Safety Guardrails", ""])
    if report["secretFindings"]:
        lines.append(f"- **Secret Scanner**: **FAIL** ({len(report['secretFindings'])} finding(s))")
        for f in report["secretFindings"]:
            lines.append(f"  - `{f['rule']}` in `{f['file']}` (`{f['snippet']}`)")
    else:
        lines.append("- **Secret Scanner**: **PASS** (no hardcoded secrets or `.env` leaks detected)")

    if report["protectedPathHits"]:
        lines.append(f"- **Protected Paths**: **ESCALATE** ({len(report['protectedPathHits'])} protected path(s) modified)")
        for p in report["protectedPathHits"]:
            lines.append(f"  - `{p}`")
    else:
        lines.append("- **Protected Paths**: **PASS**")

    mc = report["mergeCheck"]
    if mc["hasConflict"]:
        lines.append(f"- **Merge Dry-Run**: **CONFLICT** — {mc['details']}")
    elif mc["checked"]:
        lines.append("- **Merge Dry-Run**: **PASS** (clean merge against base branch)")
    else:
        lines.append(f"- **Merge Dry-Run**: _Skipped_ ({mc['details']})")

    if report.get("blastRadius"):
        lines.extend(render_blast_radius_markdown(report["blastRadius"]))

    lines.extend(render_verification_extensions_markdown(report))
    lines.extend(render_phase3_markdown(report))

    if report.get("mutation") and report["mutation"].get("enabled"):
        lines.extend(render_mutation_markdown(report["mutation"]))

    if report.get("traceability") and report["traceability"].get("hasArtifacts"):
        lines.extend(render_traceability_markdown(report["traceability"]))

    return "\n".join(lines) + "\n"


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run configured repository checks, secret scanner, protected-path check, and merge dry-run."
    )
    parser.add_argument("--target", default=".", help="Primary repository root.")
    parser.add_argument("--job", required=True, help="Factory job ID.")
    parser.add_argument("--worktree-path", help="Optional active worktree path for this job.")
    parser.add_argument("--branch", help="Feature branch ref (default: factory/<job-id> or HEAD).")
    parser.add_argument("--base-branch", help="Base branch ref (default: detected default branch).")
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Auto-detect project checks if factory/config.json defines none.",
    )
    parser.add_argument(
        "--cmd",
        action="append",
        default=[],
        help="Additional/override check command in name=command format (repeatable).",
    )
    parser.add_argument("--timeout", type=int, default=300, help="Per-command timeout in seconds (default: 300).")
    parser.add_argument(
        "--allow-protected",
        action="store_true",
        help="Do not fail exit status on protected path hits (still recorded in report).",
    )
    parser.add_argument("--job-type", help="Optional job track (feature|bugfix|refactor|quick); auto-detected from board.json.")
    parser.add_argument(
        "--runtime-cmd",
        action="append",
        default=[],
        help="Additional runtime/UI verification command in name=command format (repeatable).",
    )
    parser.add_argument(
        "--skip-tdd-check",
        action="store_true",
        help="Skip bugfix Red-to-Green TDD evidence enforcement.",
    )
    parser.add_argument(
        "--skip-holdouts",
        action="store_true",
        help="Skip configured holdout scenario execution.",
    )
    parser.add_argument(
        "--skip-mutation",
        action="store_true",
        help="Skip configured diff-scoped mutation testing.",
    )
    parser.add_argument(
        "--skip-supply-chain",
        action="store_true",
        help="Skip supply-chain lockfile & vulnerability audit gates.",
    )
    parser.add_argument(
        "--skip-migrations",
        action="store_true",
        help="Skip database migration DDL safety checks.",
    )
    parser.add_argument(
        "--skip-contracts",
        action="store_true",
        help="Skip API/schema contract breaking-change checks.",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    board_wt, board_type = _resolve_job_meta_from_board(target, args.job)
    wt_path = args.worktree_path or board_wt
    job_type = args.job_type or board_type or "feature"
    job_root = _resolve_job_root(target, wt_path)
    config = load_factory_config(target)
    git_info = detect_git_info(target)

    base_branch = args.base_branch or git_info.get("defaultBranch") or "main"
    desired_branch = args.branch or f"factory/{args.job}"
    branch_ref = desired_branch if _git_ref_exists(job_root, desired_branch) else "HEAD"
    _, commit_sha = run_git(job_root, "rev-parse", branch_ref)

    commands = dict(config.get("checks", {}))
    if args.auto and not commands:
        commands = dict(detect_project_checks(job_root).get("detectedChecks", {}))
    for item in args.cmd:
        if "=" not in item:
            print(json.dumps({"ok": False, "error": f"Invalid --cmd '{item}'; expected name=command"}), file=sys.stderr)
            return 1
        k, v = item.split("=", 1)
        if k.strip() and v.strip():
            commands[k.strip().lower()] = v.strip()

    runtime_cfg = dict(config.get("runtimeChecks", {}))
    for item in args.runtime_cmd:
        if "=" not in item:
            print(json.dumps({"ok": False, "error": f"Invalid --runtime-cmd '{item}'; expected name=command"}), file=sys.stderr)
            return 1
        k, v = item.split("=", 1)
        if k.strip() and v.strip():
            runtime_cfg[k.strip().lower()] = v.strip()

    check_results = execute_checks(job_root, commands, timeout=args.timeout)
    secret_findings = scan_diff_for_secrets(job_root, base_branch, branch_ref)
    protected_hits = check_protected_paths(
        job_root, base_branch, branch_ref, config.get("protectedPaths", [])
    )
    merge_check = check_merge_dry_run(job_root, base_branch, branch_ref)
    blast_radius = analyze_blast_radius(
        job_root,
        base_branch,
        branch_ref,
        config=config,
        protected_hits=protected_hits,
    )
    traceability = build_traceability_matrix(
        job_root,
        args.job,
        base_branch,
        branch_ref,
    )
    arch_rules = config.get("architectureRules", {})
    arch_rules_active = bool(
        arch_rules.get("forbiddenImports")
        or arch_rules.get("forbiddenDependencies")
        or arch_rules.get("maxNewDependencies") is not None
    )
    arch_violations = check_architecture_rules(job_root, base_branch, branch_ref, arch_rules)
    ver_cfg = dict(config.get("verification", {}))
    if args.skip_tdd_check:
        ver_cfg["requireBugfixTddEvidence"] = False
    diff_coverage = check_diff_coverage(job_root, base_branch, branch_ref, ver_cfg)
    tdd_evidence = check_bugfix_tdd_evidence(job_root, args.job, job_type, base_branch, branch_ref, ver_cfg)
    runtime_report = run_runtime_checks(job_root, args.job, runtime_cfg, timeout=args.timeout)

    holdouts_cfg = dict(config.get("holdouts", {}))
    if args.skip_holdouts:
        holdouts_cfg["enabled"] = False
    holdouts_report = run_holdout_scenarios(job_root, target, holdouts_cfg, timeout=args.timeout)

    mutation_cfg = dict(config.get("mutation", {}))
    if args.skip_mutation:
        mutation_cfg["enabled"] = False
    mutation_report = run_diff_mutation(
        job_root,
        base_branch,
        branch_ref,
        commands.get("test"),
        mutation_cfg,
    )

    supply_cfg = dict(config.get("supplyChain", {}))
    if args.skip_supply_chain:
        supply_cfg["enabled"] = False
        supply_cfg["checkLockfileSync"] = False
    supply_report = check_supply_chain(job_root, base_branch, branch_ref, supply_cfg)

    mig_cfg = dict(config.get("migrations", {}))
    if args.skip_migrations:
        mig_cfg["enabled"] = False
    mig_report = check_migrations(job_root, base_branch, branch_ref, mig_cfg)

    contract_cfg = dict(config.get("contracts", {}))
    if args.skip_contracts:
        contract_cfg["enabled"] = False
    contract_report = check_contracts(job_root, base_branch, branch_ref, contract_cfg)

    checks_passed = all(c["passed"] for c in check_results)
    ok = (
        checks_passed
        and len(secret_findings) == 0
        and (args.allow_protected or len(protected_hits) == 0)
        and not merge_check["hasConflict"]
        and len(arch_violations) == 0
        and diff_coverage["passed"]
        and tdd_evidence["passed"]
        and runtime_report["allPassed"]
        and holdouts_report["passed"]
        and mutation_report["passed"]
        and supply_report["passed"]
        and mig_report["passed"]
        and contract_report["passed"]
    )

    report = {
        "ok": ok,
        "jobId": args.job,
        "jobType": job_type,
        "branch": branch_ref,
        "baseBranch": base_branch,
        "commitSha": commit_sha or None,
        "timestamp": utc_now(),
        "checks": check_results,
        "secretFindings": secret_findings,
        "protectedPathHits": protected_hits,
        "mergeCheck": merge_check,
        "blastRadius": blast_radius,
        "traceability": traceability,
        "architectureRulesActive": arch_rules_active,
        "architectureViolations": arch_violations,
        "diffCoverage": diff_coverage,
        "tddEvidence": tdd_evidence,
        "runtimeChecks": runtime_report,
        "holdouts": holdouts_report,
        "mutation": mutation_report,
        "supplyChain": supply_report,
        "migrations": mig_report,
        "contracts": contract_report,
    }

    job_dir = job_root / "factory" / "jobs" / args.job
    _write_atomic(job_dir / "checks.json", json.dumps(report, indent=2) + "\n")
    _write_atomic(job_dir / "checks.md", render_checks_markdown(report))

    print(json.dumps(report, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
