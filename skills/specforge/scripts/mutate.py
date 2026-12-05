#!/usr/bin/env python3
"""Zero-dependency diff-scoped mutation testing engine for SpecForge.

Targets ONLY added/modified non-test lines in `base_branch...branch_ref` so
mutation verification stays fast and focused on the current change.
Always restores original file bytes in a `finally` block even on timeout/error.

Exit codes:
  0 -> Mutation check passed (or disabled / zero mutable lines)
  2 -> Diff mutation score fell below `minDiffMutationScore`
  1 -> Usage or filesystem error
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blast_radius import _is_ignored_path, _is_test_path  # noqa: E402
from init_factory import DEFAULT_MUTATION, detect_git_info, load_factory_config  # noqa: E402
from verify_rules import _extract_added_line_numbers  # noqa: E402

COMPARE_SWAPS: dict[type[ast.cmpop], tuple[str, str]] = {
    ast.Gt: (">", ">="),
    ast.GtE: (">=", ">"),
    ast.Lt: ("<", "<="),
    ast.LtE: ("<=", "<"),
    ast.Eq: ("==", "!="),
    ast.NotEq: ("!=", "=="),
}

BINOP_SWAPS: dict[type[ast.operator], tuple[str, str]] = {
    ast.Add: ("+", "-"),
    ast.Sub: ("-", "+"),
}

BOOLOP_SWAPS: dict[type[ast.boolop], tuple[str, str]] = {
    ast.And: ("and", "or"),
    ast.Or: ("or", "and"),
}


def _line_offsets_bytes(src_bytes: bytes) -> list[int]:
    """Return 0-based UTF-8 byte offset of each 1-based line start (index 0 unused)."""
    offsets = [0, 0]
    pos = 0
    for line in src_bytes.splitlines(keepends=True):
        pos += len(line)
        offsets.append(pos)
    return offsets


def _span_to_slice(offsets: list[int], lineno: int, col: int, end_lineno: int, end_col: int) -> tuple[int, int]:
    start = offsets[lineno] + col
    end = offsets[end_lineno] + end_col
    return start, end


def _replace_first_code_token(segment: bytes, old_tok: bytes, new_tok: bytes, word_boundary: bool = False) -> bytes | None:
    """Replace first occurrence of `old_tok` outside `# ...` Python comments."""
    out: list[bytes] = []
    replaced = False
    for raw_line in segment.splitlines(keepends=True):
        if replaced:
            out.append(raw_line)
            continue
        # Split code portion from inline comment (#...)
        hash_idx = raw_line.find(b"#")
        code_part = raw_line[:hash_idx] if hash_idx >= 0 else raw_line
        comment_part = raw_line[hash_idx:] if hash_idx >= 0 else b""
        if word_boundary:
            m = re.search(rb"\b" + re.escape(old_tok) + rb"\b", code_part)
            if m:
                code_part = code_part[: m.start()] + new_tok + code_part[m.end() :]
                replaced = True
        else:
            idx = code_part.find(old_tok)
            if idx >= 0:
                code_part = code_part[:idx] + new_tok + code_part[idx + len(old_tok) :]
                replaced = True
        out.append(code_part + comment_part)
    return b"".join(out) if replaced else None


def generate_python_mutants(source: str, target_lines: set[int], max_mutants: int = 20) -> list[dict]:
    """Generate single-mutation variants restricted to `target_lines` in Python source."""
    if not target_lines or max_mutants <= 0:
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    src_bytes = source.encode("utf-8")
    offsets = _line_offsets_bytes(src_bytes)
    mutants: list[dict] = []
    seen_sources: set[str] = {source}

    def _add(line: int, operator: str, original: str, mutated: str, start: int, end: int, replacement: bytes) -> None:
        if len(mutants) >= max_mutants:
            return
        try:
            candidate = (src_bytes[:start] + replacement + src_bytes[end:]).decode("utf-8")
        except UnicodeDecodeError:
            return
        if candidate in seen_sources:
            return
        try:
            ast.parse(candidate)
        except SyntaxError:
            return
        seen_sources.add(candidate)
        mutants.append(
            {
                "id": f"M{len(mutants) + 1}",
                "line": line,
                "operator": operator,
                "original": original,
                "mutated": mutated,
                "source": candidate,
            }
        )

    for node in ast.walk(tree):
        if len(mutants) >= max_mutants:
            break
        lineno = getattr(node, "lineno", None)
        end_lineno = getattr(node, "end_lineno", None)
        col = getattr(node, "col_offset", None)
        end_col = getattr(node, "end_col_offset", None)
        if lineno is None or end_lineno is None or col is None or end_col is None:
            continue
        if lineno not in target_lines:
            continue

        start, end = _span_to_slice(offsets, lineno, col, end_lineno, end_col)
        segment = src_bytes[start:end]

        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            swap = COMPARE_SWAPS.get(type(node.ops[0]))
            if swap:
                old_op, new_op = swap
                left_end = _span_to_slice(
                    offsets,
                    node.left.lineno,
                    node.left.col_offset,
                    node.left.end_lineno or node.left.lineno,
                    node.left.end_col_offset or node.left.col_offset,
                )[1]
                right_start = _span_to_slice(
                    offsets,
                    node.comparators[0].lineno,
                    node.comparators[0].col_offset,
                    node.comparators[0].end_lineno or node.comparators[0].lineno,
                    node.comparators[0].end_col_offset or node.comparators[0].col_offset,
                )[0]
                op_slice = src_bytes[left_end:right_start]
                replaced = _replace_first_code_token(op_slice, old_op.encode("utf-8"), new_op.encode("utf-8"))
                if replaced is not None:
                    _add(lineno, "compare", old_op, new_op, left_end, right_start, replaced)

        elif isinstance(node, ast.BoolOp):
            swap = BOOLOP_SWAPS.get(type(node.op))
            if swap and len(node.values) >= 2:
                old_op, new_op = swap
                v0_end = _span_to_slice(
                    offsets,
                    node.values[0].lineno,
                    node.values[0].col_offset,
                    node.values[0].end_lineno or node.values[0].lineno,
                    node.values[0].end_col_offset or node.values[0].col_offset,
                )[1]
                v1_start = _span_to_slice(
                    offsets,
                    node.values[1].lineno,
                    node.values[1].col_offset,
                    node.values[1].end_lineno or node.values[1].lineno,
                    node.values[1].end_col_offset or node.values[1].col_offset,
                )[0]
                op_slice = src_bytes[v0_end:v1_start]
                replaced = _replace_first_code_token(
                    op_slice, old_op.encode("utf-8"), new_op.encode("utf-8"), word_boundary=True
                )
                if replaced is not None:
                    _add(lineno, "boolop", old_op, new_op, v0_end, v1_start, replaced)

        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            old_val = "True" if node.value else "False"
            new_val = "False" if node.value else "True"
            if segment == old_val.encode("utf-8"):
                _add(lineno, "boolean", old_val, new_val, start, end, new_val.encode("utf-8"))

        elif isinstance(node, ast.BinOp):
            swap = BINOP_SWAPS.get(type(node.op))
            if swap:
                old_op, new_op = swap
                left_end = _span_to_slice(
                    offsets,
                    node.left.lineno,
                    node.left.col_offset,
                    node.left.end_lineno or node.left.lineno,
                    node.left.end_col_offset or node.left.col_offset,
                )[1]
                right_start = _span_to_slice(
                    offsets,
                    node.right.lineno,
                    node.right.col_offset,
                    node.right.end_lineno or node.right.lineno,
                    node.right.end_col_offset or node.right.col_offset,
                )[0]
                op_slice = src_bytes[left_end:right_start]
                replaced = _replace_first_code_token(op_slice, old_op.encode("utf-8"), new_op.encode("utf-8"))
                if replaced is not None:
                    _add(lineno, "binop", old_op, new_op, left_end, right_start, replaced)

    mutants.sort(key=lambda m: (m["line"], m["id"]))
    return mutants


def run_diff_mutation(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    test_cmd: str | None,
    mutation_cfg: dict | None = None,
) -> dict:
    """Run diff-scoped mutation testing on changed Python source lines."""
    cfg = {**DEFAULT_MUTATION, **(mutation_cfg or {})}
    enabled = bool(cfg.get("enabled", False))
    min_score = cfg.get("minDiffMutationScore")
    max_mutants = int(cfg.get("maxMutants") or 20)
    timeout_per = int(cfg.get("timeoutPerMutant") or 30)
    effective_cmd = cfg.get("command") or test_cmd

    if not enabled:
        return {
            "enabled": False,
            "checked": False,
            "passed": True,
            "command": effective_cmd,
            "totalMutants": 0,
            "killed": 0,
            "survived": 0,
            "timedOut": 0,
            "score": None,
            "minScore": min_score,
            "survivors": [],
            "reason": "Mutation testing disabled in config.",
        }

    if not effective_cmd:
        return {
            "enabled": True,
            "checked": False,
            "passed": False,
            "command": None,
            "totalMutants": 0,
            "killed": 0,
            "survived": 0,
            "timedOut": 0,
            "score": None,
            "minScore": min_score,
            "survivors": [],
            "reason": "Mutation testing enabled but no test command configured (set mutation.command or checks.test).",
        }

    added_lines = _extract_added_line_numbers(repo_dir, base_branch, branch_ref)
    candidate_mutants: list[tuple[str, Path, dict]] = []

    for rel_path in sorted(added_lines.keys()):
        if len(candidate_mutants) >= max_mutants:
            break
        if _is_ignored_path(rel_path) or _is_test_path(rel_path):
            continue
        if not rel_path.endswith(".py"):
            continue
        full_path = repo_dir / rel_path
        if not full_path.is_file():
            continue
        try:
            source = full_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        remaining = max_mutants - len(candidate_mutants)
        for m in generate_python_mutants(source, added_lines[rel_path], max_mutants=remaining):
            candidate_mutants.append((rel_path, full_path, m))

    if not candidate_mutants:
        return {
            "enabled": True,
            "checked": True,
            "passed": True,
            "command": effective_cmd,
            "totalMutants": 0,
            "killed": 0,
            "survived": 0,
            "timedOut": 0,
            "score": None,
            "minScore": min_score,
            "survivors": [],
            "reason": "No mutable Python source lines in diff.",
        }

    killed = 0
    survived = 0
    timed_out = 0
    survivors: list[dict] = []

    mut_env = dict(os.environ)
    mut_env["PYTHONDONTWRITEBYTECODE"] = "1"

    # Verify baseline test command passes on unmutated code before mutating
    try:
        baseline = subprocess.run(
            effective_cmd,
            cwd=str(repo_dir),
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_per,
            env=mut_env,
            check=False,
        )
        if baseline.returncode != 0:
            return {
                "enabled": True,
                "checked": False,
                "passed": False,
                "command": effective_cmd,
                "totalMutants": 0,
                "killed": 0,
                "survived": 0,
                "timedOut": 0,
                "score": None,
                "minScore": min_score,
                "survivors": [],
                "reason": f"Baseline test command failed (exit {baseline.returncode}) before mutation testing; aborting.",
            }
    except subprocess.TimeoutExpired:
        return {
            "enabled": True,
            "checked": False,
            "passed": False,
            "command": effective_cmd,
            "totalMutants": 0,
            "killed": 0,
            "survived": 0,
            "timedOut": 0,
            "score": None,
            "minScore": min_score,
            "survivors": [],
            "reason": f"Baseline test command timed out after {timeout_per}s before mutation testing; aborting.",
        }

    for rel_path, full_path, mutant in candidate_mutants:
        pycache_dir = full_path.parent / "__pycache__"
        if pycache_dir.is_dir():
            for pyc in pycache_dir.glob(f"{full_path.stem}.*.pyc"):
                try:
                    pyc.unlink()
                except OSError:
                    pass
        original_bytes = full_path.read_bytes()
        try:
            full_path.write_text(mutant["source"], encoding="utf-8")
            try:
                proc = subprocess.run(
                    effective_cmd,
                    cwd=str(repo_dir),
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout_per,
                    env=mut_env,
                    check=False,
                )
                if proc.returncode != 0:
                    killed += 1
                else:
                    survived += 1
                    survivors.append(
                        {
                            "file": rel_path,
                            "line": mutant["line"],
                            "operator": mutant["operator"],
                            "original": mutant["original"],
                            "mutated": mutant["mutated"],
                        }
                    )
            except subprocess.TimeoutExpired:
                timed_out += 1
        finally:
            full_path.write_bytes(original_bytes)

    total = len(candidate_mutants)
    effective_killed = killed + timed_out
    score = round(100.0 * effective_killed / total, 1) if total > 0 else None
    passed = True
    reason = f"Diff mutation score {score}% ({effective_killed}/{total} caught; {survived} survived)"
    if min_score is not None and score is not None and score < float(min_score):
        passed = False
        reason = f"Diff mutation score {score}% is below threshold {min_score}% ({survived} surviving mutant(s))"

    return {
        "enabled": True,
        "checked": True,
        "passed": passed,
        "command": effective_cmd,
        "totalMutants": total,
        "killed": killed,
        "survived": survived,
        "timedOut": timed_out,
        "score": score,
        "minScore": min_score,
        "survivors": survivors,
        "reason": reason,
    }


def render_mutation_markdown(report: dict) -> list[str]:
    if not report or not report.get("enabled"):
        return []
    lines = ["", "## Diff-Scoped Mutation Testing", ""]
    status = "PASS" if report.get("passed") else "FAIL"
    lines.append(f"- **Status**: **{status}** — {report.get('reason', '')}")
    if report.get("totalMutants", 0) > 0:
        lines.append(
            f"- **Mutants**: `{report['killed']}` killed, `{report['timedOut']}` timed out, "
            f"`{report['survived']}` survived (total: `{report['totalMutants']}`)"
        )
    survivors = report.get("survivors") or []
    if survivors:
        lines.append("")
        lines.append("| File | Line | Operator | Original | Mutated |")
        lines.append("|---|---:|---|---|---|")
        for s in survivors[:15]:
            lines.append(
                f"| `{s['file']}` | `{s['line']}` | `{s['operator']}` | `{s['original']}` | `{s['mutated']}` |"
            )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Run zero-dependency diff-scoped mutation testing.")
    parser.add_argument("--target", default=".", help="Repository root.")
    parser.add_argument("--base-branch", help="Base branch ref (default: detected default branch).")
    parser.add_argument("--branch", default="HEAD", help="Target branch ref (default: HEAD).")
    parser.add_argument("--cmd", help="Test command to run against each mutant.")
    parser.add_argument("--max-mutants", type=int, help="Maximum mutants to evaluate.")
    parser.add_argument("--min-score", type=float, help="Minimum mutation score percentage (0-100).")
    parser.add_argument("--timeout", type=int, help="Per-mutant timeout in seconds.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown summary instead of JSON.")
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    cfg = load_factory_config(target)
    git_info = detect_git_info(target)
    base_branch = args.base_branch or git_info.get("defaultBranch") or "main"

    mut_cfg = dict(cfg.get("mutation", {}))
    mut_cfg["enabled"] = True
    if args.cmd:
        mut_cfg["command"] = args.cmd
    if args.max_mutants is not None:
        mut_cfg["maxMutants"] = args.max_mutants
    if args.min_score is not None:
        mut_cfg["minDiffMutationScore"] = args.min_score
    if args.timeout is not None:
        mut_cfg["timeoutPerMutant"] = args.timeout

    fallback_test = cfg.get("checks", {}).get("test")
    report = run_diff_mutation(target, base_branch, args.branch, fallback_test, mut_cfg)
    if args.markdown:
        print("\n".join(render_mutation_markdown(report)))
    else:
        print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
