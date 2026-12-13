#!/usr/bin/env python3
"""Verify SpecForge repository integrity, template sync, role contracts, scripts, and dashboard JS syntax.

Zero external dependencies (Python 3 stdlib; uses `node --check` if Node.js is available).
Exit code 0 if all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_ROLES = [
    "prompt-refiner.md",
    "spec-coordinator.md",
    "bug-investigator.md",
    "builder.md",
    "reviewer-security.md",
    "reviewer-ux.md",
    "reviewer-ui.md",
    "reviewer-code.md",
    "reviewer-qa.md",
    "reviewer-perf.md",
    "reviewer-data.md",
    "reviewer-devops.md",
    "approver.md",
]

REVIEWER_ROLES = [
    "reviewer-security.md",
    "reviewer-ux.md",
    "reviewer-ui.md",
    "reviewer-code.md",
    "reviewer-qa.md",
    "reviewer-perf.md",
    "reviewer-data.md",
    "reviewer-devops.md",
]

REQUIRED_SCRIPTS = [
    "init_factory.py",
    "board.py",
    "validate_round.py",
    "blast_radius.py",
    "verify_rules.py",
    "mutate.py",
    "context_pack.py",
    "supply_chain.py",
    "pr_loop.py",
    "run_checks.py",
    "serve_dashboard.py",
    "check_integrity.py",
]


def check_file_sync(root: Path, rel_a: str, rel_b: str, failures: list[str], checks: list[str]) -> None:
    a = root / rel_a
    b = root / rel_b
    if not a.is_file() or not b.is_file():
        failures.append(f"Missing file for sync check: {rel_a} <-> {rel_b}")
        return
    if a.read_bytes() != b.read_bytes():
        failures.append(f"Out of sync: {rel_a} differs from {rel_b}")
    else:
        checks.append(f"sync:{rel_a}=={rel_b}")


def check_dashboard_js(root: Path, failures: list[str], checks: list[str]) -> None:
    dash = root / "factory" / "dashboard.html"
    if not dash.is_file():
        failures.append("Missing factory/dashboard.html")
        return

    html = dash.read_text(encoding="utf-8")
    if "in Claude Code" in html:
        failures.append("factory/dashboard.html contains Claude-only copy ('in Claude Code')")
    if "renderedHash" in html:
        failures.append("factory/dashboard.html still contains duplicate renderedHash cache bug")
    if '<button type="button" class="\' + cardCls' in html:
        failures.append("factory/dashboard.html uses invalid <button> wrapper for job cards")
    if re.search(r"/factory\s", html):
        failures.append("factory/dashboard.html contains deprecated '/factory ' command copy (use '/specforge ')")

    m = re.search(r"<script>([\s\S]*?)</script>", html)
    if not m:
        failures.append("No inline <script> block found in factory/dashboard.html")
        return

    js = m.group(1)
    node_bin = shutil.which("node")
    if not node_bin:
        checks.append("dashboard-js:skipped(node-not-found)")
        return

    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(js)
        tmp_js = Path(tf.name)
    try:
        proc = subprocess.run([node_bin, "--check", str(tmp_js)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            failures.append(f"Dashboard inline JS failed `node --check`: {proc.stderr.strip()}")
        else:
            checks.append("dashboard-js:node-check-ok")
    finally:
        tmp_js.unlink(missing_ok=True)


def check_board_json(root: Path, failures: list[str], checks: list[str]) -> None:
    for rel in ("factory/board.json", "skills/specforge/assets/board.json"):
        p = root / rel
        if not p.is_file():
            failures.append(f"Missing {rel}")
            continue
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            failures.append(f"{rel} must be UTF-8 without BOM")
            continue
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            failures.append(f"Invalid JSON in {rel}: {exc}")
            continue
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("jobs"), list):
            failures.append(f"Invalid schema in {rel}")
        else:
            checks.append(f"board:{rel}")


def check_scripts(root: Path, failures: list[str], checks: list[str]) -> None:
    scripts_dir = root / "skills" / "specforge" / "scripts"
    for fname in REQUIRED_SCRIPTS:
        p = scripts_dir / fname
        if not p.is_file():
            failures.append(f"Missing SpecForge script: {p}")
            continue
        try:
            py_compile.compile(str(p), doraise=True)
            checks.append(f"script:{fname}")
        except py_compile.PyCompileError as exc:
            failures.append(f"Syntax error in {fname}: {exc}")


def check_roles_and_portable_assets(root: Path, failures: list[str], checks: list[str]) -> None:
    canonical_skill = root / "skills" / "specforge" / "SKILL.md"
    if not canonical_skill.is_file():
        failures.append("Missing canonical skill: skills/specforge/SKILL.md")
    else:
        skill_text = canonical_skill.read_text(encoding="utf-8")
        if not re.search(r"^name:\s*['\"]?specforge['\"]?\s*$", skill_text, re.MULTILINE):
            failures.append("skills/specforge/SKILL.md frontmatter must declare 'name: specforge'")
        else:
            checks.append("skill:skills/specforge/SKILL.md")

    roles_dir = root / "skills" / "specforge" / "references" / "roles"
    for fname in REQUIRED_ROLES:
        p = roles_dir / fname
        if not p.is_file():
            failures.append(f"Missing role playbook: {p}")
            continue
        text = p.read_text(encoding="utf-8")
        if "`the repo's native Spec Kit `" in text:
            failures.append(f"Broken nested backtick text in {fname}")
        if "## Superpowers Thinking Skills" not in text:
            failures.append(f"Missing '## Superpowers Thinking Skills' section in {fname}")
        if fname in REVIEWER_ROLES:
            if "VERDICT: PASS" not in text or "VERDICT: CHANGES" not in text:
                failures.append(f"Missing verdict contract in {fname}")
            if "## Evidence & File References" not in text or "## Final Verdict" not in text:
                failures.append(f"Missing required anti-rubber-stamp sections in {fname}")
        if fname == "approver.md":
            if "APPROVE" not in text or "ESCALATE" not in text:
                failures.append("Missing APPROVE/ESCALATE contract in approver.md")
        if fname == "prompt-refiner.md":
            for marker in (
                "STATUS: READY",
                "STATUS: NEEDS_CONFIRMATION",
                "## Enhanced Feature Prompt",
                "## Cases & Edge-Case Coverage",
                "## User Confirmation",
            ):
                if marker not in text:
                    failures.append(f"Missing required prompt-refiner contract marker {marker!r} in prompt-refiner.md")
        checks.append(f"role:{fname}")

    for rel in (
        "skills/specforge/assets/README.md",
        "skills/specforge/assets/constitution.md",
        "skills/specforge/assets/lessons.md",
        "skills/specforge/assets/impeccable.md",
    ):
        p = root / rel
        if not p.is_file():
            failures.append(f"Missing portable asset: {rel}")
            continue
        text = p.read_text(encoding="utf-8")
        if "Open Claude Code" in text or "native Claude Code skills" in text:
            failures.append(f"Portable asset {rel} contains Claude-Code-only instructions")
        elif re.search(r"/factory\s", text):
            failures.append(f"Portable asset {rel} contains deprecated '/factory ' command (use '/specforge ')")
        else:
            checks.append(f"portable:{rel}")

    claude_wrapper = root / ".claude" / "skills" / "specforge" / "SKILL.md"
    if claude_wrapper.is_file():
        wrapper_text = claude_wrapper.read_text(encoding="utf-8")
        if "skills/specforge/SKILL.md" not in wrapper_text:
            failures.append(".claude/skills/specforge/SKILL.md should delegate to canonical skills/specforge/SKILL.md")
        else:
            checks.append("wrapper:.claude/skills/specforge/SKILL.md")
    else:
        failures.append("Missing Claude Code wrapper: .claude/skills/specforge/SKILL.md")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify SpecForge repository integrity.")
    parser.add_argument("--root", default=".", help="SpecForge repository root (default: .)")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    failures: list[str] = []
    checks: list[str] = []

    check_file_sync(root, "factory/dashboard.html", "skills/specforge/assets/dashboard.html", failures, checks)
    check_file_sync(root, "factory/README.md", "skills/specforge/assets/README.md", failures, checks)
    check_file_sync(root, "factory/lessons.md", "skills/specforge/assets/lessons.md", failures, checks)
    check_file_sync(root, ".specify/memory/constitution.md", "skills/specforge/assets/constitution.md", failures, checks)
    check_dashboard_js(root, failures, checks)
    check_board_json(root, failures, checks)
    check_scripts(root, failures, checks)
    check_roles_and_portable_assets(root, failures, checks)

    report = {"ok": len(failures) == 0, "checksPassed": len(checks), "checks": checks, "failures": failures}
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
