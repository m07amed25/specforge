#!/usr/bin/env python3
"""Zero-dependency role-scoped Context Packer for SpecForge.

Generates compact, budget-capped context bundles (`factory/jobs/<job-id>/context/`)
tailored to `builder` and each reviewer role:
  - AST/symbol repo-map for changed files + 1-hop reverse-import callers
  - Path/role-matched institutional lessons from `factory/lessons.md`
  - Spec summary (`specs/<job-id>/spec.md`) and optional `checks.md`
  - Strict holdout isolation (`holdouts.path` is never included in `builder` packs)
  - Blind-review enforcement (`reviewPolicy.blindToBuildNarrative` omits `build.md`)
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blast_radius import _collect_diff_stats, compute_reverse_fan_in  # noqa: E402
from init_factory import (  # noqa: E402
    DEFAULT_CONTEXT,
    detect_git_info,
    load_factory_config,
    resolve_model_for_role,
)

JS_TS_SYMBOL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)"),
    re.compile(r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*="),
    re.compile(r"^\s*export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*="),
]

GO_SYMBOL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\(([^)]*)\)"),
    re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b"),
]

RUST_SYMBOL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*\(([^)]*)\)"),
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+([A-Za-z_]\w*)"),
]

MAX_SYMBOLS_PER_FILE = 40
MAX_FILE_READ_BYTES = 256 * 1024
SAFE_ROLE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _format_py_args(args: ast.arguments) -> str:
    names: list[str] = []
    for a in args.posonlyargs:
        names.append(a.arg)
    for a in args.args:
        names.append(a.arg)
    if args.vararg:
        names.append(f"*{args.vararg.arg}")
    for a in args.kwonlyargs:
        names.append(a.arg)
    if args.kwarg:
        names.append(f"**{args.kwarg.arg}")
    return ", ".join(names)


def extract_file_symbols(file_path: Path) -> list[str]:
    """Extract compact class/function/interface signatures from a source file."""
    if not file_path.is_file():
        return []
    try:
        if file_path.stat().st_size > MAX_FILE_READ_BYTES:
            return []
        raw = file_path.read_bytes()
        if b"\x00" in raw:
            return []
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []

    ext = file_path.suffix.lower()
    symbols: list[str] = []

    if ext == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                symbols.append(f"L{node.lineno}: class {node.name}")
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        prefix = "async def" if isinstance(item, ast.AsyncFunctionDef) else "def"
                        symbols.append(f"  L{item.lineno}: {prefix} {item.name}({_format_py_args(item.args)})")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                symbols.append(f"L{node.lineno}: {prefix} {node.name}({_format_py_args(node.args)})")
        return symbols[:MAX_SYMBOLS_PER_FILE]

    patterns: list[re.Pattern[str]] = []
    if ext in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"):
        patterns = JS_TS_SYMBOL_PATTERNS
    elif ext == ".go":
        patterns = GO_SYMBOL_PATTERNS
    elif ext == ".rs":
        patterns = RUST_SYMBOL_PATTERNS

    if not patterns:
        return []

    for lineno, line in enumerate(text.splitlines(), start=1):
        for pat in patterns:
            m = pat.match(line)
            if m:
                snippet = line.strip()
                if len(snippet) > 100:
                    snippet = snippet[:97] + "..."
                symbols.append(f"L{lineno}: {snippet}")
                break
        if len(symbols) >= MAX_SYMBOLS_PER_FILE:
            break
    return symbols


GENERIC_PATH_TOKENS = {
    "src", "app", "lib", "pkg", "internal", "cmd", "bin", "test", "tests",
    "spec", "specs", "docs", "scripts", "assets", "factory", "config", "index", "main",
}


def match_lessons(lessons_md: str, changed_files: list[str], role: str) -> list[str]:
    """Filter bulleted lessons in factory/lessons.md relevant to changed files or role."""
    if not lessons_md.strip():
        return []
    role_norm = role.strip().lower()
    if role_norm.startswith("reviewer-"):
        role_norm = role_norm[len("reviewer-") :]

    path_tokens: set[str] = set()
    for p in changed_files:
        norm = p.replace("\\", "/").lower()
        path_tokens.add(norm)
        parts = [seg for seg in norm.split("/") if seg and len(seg) >= 3 and seg not in GENERIC_PATH_TOKENS]
        path_tokens.update(parts)
        stem = Path(norm).stem
        if len(stem) >= 3 and stem not in GENERIC_PATH_TOKENS:
            path_tokens.add(stem)

    matched: list[str] = []
    role_tag_re = (
        re.compile(rf"\[[^\]]*\b(?:reviewer-)?{re.escape(role_norm)}\b[^\]]*\]", re.IGNORECASE)
        if role_norm
        else None
    )
    for raw_line in lessons_md.splitlines():
        line = raw_line.strip()
        if not line.startswith(("-", "*")):
            continue
        low = line.lower()
        role_hit = bool(role_tag_re and role_tag_re.search(low))
        path_hit = any(tok in low for tok in path_tokens)
        if role_hit or path_hit:
            matched.append(line)
    return matched[:15]


def _is_under_holdout(
    rel_path: str,
    job_root: Path,
    holdout_roots: list[Path],
    holdout_rel_prefix: str | None,
) -> bool:
    rel_norm = rel_path.strip().replace("\\", "/").lstrip("./")
    if holdout_rel_prefix:
        cmp_rel = rel_norm.lower() if os.name == "nt" else rel_norm
        cmp_pref = holdout_rel_prefix.lower() if os.name == "nt" else holdout_rel_prefix
        if cmp_rel == cmp_pref or cmp_rel.startswith(cmp_pref + "/"):
            return True
    if not holdout_roots:
        return False
    try:
        full = (job_root / rel_norm).resolve()
        for hr in holdout_roots:
            if full == hr or full.is_relative_to(hr):
                return True
    except (OSError, ValueError):
        return False
    return False


def _enforce_budget(text: str, budget_chars: int) -> str:
    if len(text) <= budget_chars:
        return text
    notice = "\n\n... [truncated to context.budgetChars] ...\n"
    keep = max(0, budget_chars - len(notice))
    return text[:keep] + notice


def _read_optional_excerpt(path: Path, max_chars: int) -> str:
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [excerpt truncated]"
    return text


def build_context_pack(
    target: Path,
    job_id: str,
    base_branch: str,
    branch_ref: str,
    roles: list[str] | None = None,
    worktree_path: str | None = None,
) -> dict:
    """Build role-scoped context packs for builder and reviewer roles."""
    config = load_factory_config(target)
    ctx_cfg = {**DEFAULT_CONTEXT, **config.get("context", {})}
    review_policy = config.get("reviewPolicy", {})
    holdouts_cfg = config.get("holdouts", {})

    if not bool(ctx_cfg.get("enabled", True)):
        return {
            "ok": True,
            "enabled": False,
            "jobId": job_id,
            "branch": branch_ref,
            "baseBranch": base_branch,
            "changedFiles": [],
            "callersByFile": {},
            "repoMap": {},
            "writtenFiles": {},
        }

    budget_chars = int(ctx_cfg.get("budgetChars") or 24000)
    raw_max_callers = ctx_cfg.get("maxCallersPerFile")
    max_callers = int(raw_max_callers) if raw_max_callers is not None else 5
    include_lessons = bool(ctx_cfg.get("includeLessons", True))
    blind_review = bool(review_policy.get("blindToBuildNarrative", False))

    job_root = target
    if worktree_path:
        wt = Path(worktree_path)
        if not wt.is_absolute():
            wt = (target / wt).resolve()
        if wt.is_dir():
            job_root = wt

    holdout_roots: list[Path] = []
    holdout_rel_prefix: str | None = None
    raw_holdout_path = holdouts_cfg.get("path")
    if isinstance(raw_holdout_path, str) and raw_holdout_path.strip():
        hp_str = raw_holdout_path.strip().replace("\\", "/")
        hp = Path(hp_str)
        if hp.is_absolute():
            holdout_roots.append(hp.resolve())
        else:
            holdout_roots.append((target / hp).resolve())
            if job_root != target:
                holdout_roots.append((job_root / hp).resolve())
            norm_pref = hp_str.lstrip("./").rstrip("/")
            if norm_pref and not norm_pref.startswith(".."):
                holdout_rel_prefix = norm_pref

    diff_files = _collect_diff_stats(job_root, base_branch, branch_ref)
    safe_diff_files = [
        f
        for f in diff_files
        if not _is_under_holdout(f["path"], job_root, holdout_roots, holdout_rel_prefix)
    ]
    changed_paths = [f["path"] for f in safe_diff_files]

    fan_in = compute_reverse_fan_in(job_root, safe_diff_files) if max_callers > 0 else {"hotspots": []}
    callers_by_file: dict[str, list[str]] = {}
    all_caller_paths: list[str] = []
    for hs in fan_in.get("hotspots", []):
        filtered = [
            c
            for c in hs.get("sampleCallers", [])
            if not _is_under_holdout(c, job_root, holdout_roots, holdout_rel_prefix)
        ]
        sample = filtered[:max_callers]
        if sample:
            callers_by_file[hs["file"]] = sample
            for c in sample:
                if c not in changed_paths and c not in all_caller_paths:
                    all_caller_paths.append(c)

    repo_map: dict[str, list[str]] = {}
    for rel in changed_paths + all_caller_paths:
        syms = extract_file_symbols(job_root / rel)
        if syms:
            repo_map[rel] = syms

    lessons_text = ""
    if include_lessons:
        lessons_path = target / "factory" / "lessons.md"
        if lessons_path.is_file():
            try:
                lessons_text = lessons_path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                lessons_text = ""

    spec_excerpt = _read_optional_excerpt(job_root / "specs" / job_id / "spec.md", max_chars=budget_chars // 3)
    checks_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "checks.md", max_chars=budget_chars // 4
    )
    build_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "build.md", max_chars=budget_chars // 4
    )

    reviewer_roles = list(roles) if roles else list(config.get("roles", []))
    target_roles = ["builder"] + [
        r for r in reviewer_roles if r != "builder" and SAFE_ROLE_RE.fullmatch(r)
    ]

    ctx_dir = job_root / "factory" / "jobs" / job_id / "context"
    written_files: dict[str, str] = {}

    for role in target_roles:
        is_reviewer = role != "builder"
        lines: list[str] = [
            f"# Context Pack: `{role}` (Job `{job_id}`)",
            "",
            f"- **Branch**: `{branch_ref}` vs `{base_branch}`",
        ]
        model_hint = resolve_model_for_role(config, role)
        if model_hint:
            lines.append(f"- **Configured Model Policy**: `{model_hint}`")
        if is_reviewer and blind_review:
            lines.append(
                "- **Mode**: **BLIND REVIEW** (`build.md` narrative intentionally omitted to prevent confirmation bias; verify directly from spec, diff, and checks)."
            )
        if role == "builder" and holdouts_cfg.get("enabled"):
            lines.append(
                "- **Isolation**: Holdout scenarios are strictly excluded from Builder context."
            )

        lines.extend(["", "## Changed Files", ""])
        if safe_diff_files:
            for f in safe_diff_files:
                lines.append(f"- `{f['path']}` (`{f['status']}`, +{f['added']}/-{f['deleted']})")
        else:
            lines.append("_No product files changed yet._")

        if callers_by_file:
            lines.extend(["", "## 1-Hop Reverse Callers", ""])
            for mod, callers in callers_by_file.items():
                lines.append(f"- `{mod}` <- " + ", ".join(f"`{c}`" for c in callers))

        if repo_map:
            lines.extend(["", "## Symbol Repo-Map", ""])
            for rel, syms in repo_map.items():
                lines.append(f"### `{rel}`")
                for s in syms:
                    lines.append(f"- `{s}`")

        matched_lessons = match_lessons(lessons_text, changed_paths, role)
        if matched_lessons:
            lines.extend(["", "## Relevant Institutional Lessons", ""])
            lines.extend(matched_lessons)

        if spec_excerpt:
            lines.extend(["", "## Spec Excerpt (`spec.md`)", "", spec_excerpt])

        if checks_excerpt and is_reviewer:
            lines.extend(["", "## Programmatic Checks (`checks.md`)", "", checks_excerpt])

        if build_excerpt and is_reviewer and not blind_review:
            lines.extend(["", "## Build Summary (`build.md`)", "", build_excerpt])

        rendered = _enforce_budget("\n".join(lines) + "\n", budget_chars)
        role_file = ctx_dir / f"{role}.md"
        _write_atomic(role_file, rendered)
        written_files[role] = role_file.relative_to(job_root).as_posix()

    manifest = {
        "ok": True,
        "enabled": True,
        "jobId": job_id,
        "branch": branch_ref,
        "baseBranch": base_branch,
        "budgetChars": budget_chars,
        "blindToBuildNarrative": blind_review,
        "changedFiles": changed_paths,
        "callersByFile": callers_by_file,
        "repoMap": repo_map,
        "writtenFiles": written_files,
    }
    _write_atomic(ctx_dir / "context-pack.json", json.dumps(manifest, indent=2) + "\n")
    return manifest


def _resolve_job_meta_from_board(target: Path, job_id: str) -> tuple[str | None, str | None]:
    board_path = target / "factory" / "board.json"
    if not board_path.is_file():
        return None, None
    try:
        board = json.loads(board_path.read_text(encoding="utf-8-sig"))
        for job in board.get("jobs", []):
            if job.get("id") == job_id:
                return job.get("worktreePath"), job.get("branch")
    except (OSError, json.JSONDecodeError):
        pass
    return None, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate role-scoped context packs for a SpecForge job.")
    parser.add_argument("--target", default=".", help="Primary repository root.")
    parser.add_argument("--job", required=True, help="Factory job ID.")
    parser.add_argument("--worktree-path", help="Optional active worktree path.")
    parser.add_argument("--base-branch", help="Base branch ref (default: detected default branch).")
    parser.add_argument("--branch", help="Target branch ref (default: board branch or HEAD).")
    parser.add_argument("--roles", help="Optional comma-separated reviewer roles overriding config.json.")
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    board_wt, board_branch = _resolve_job_meta_from_board(target, args.job)
    git_info = detect_git_info(target)
    base_branch = args.base_branch or git_info.get("defaultBranch") or "main"
    branch_ref = args.branch or board_branch or "HEAD"
    roles_override = [r.strip().lower() for r in args.roles.split(",") if r.strip()] if args.roles else None

    manifest = build_context_pack(
        target,
        job_id=args.job,
        base_branch=base_branch,
        branch_ref=branch_ref,
        roles=roles_override,
        worktree_path=args.worktree_path or board_wt,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
