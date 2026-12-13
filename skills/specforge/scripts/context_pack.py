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
    DEFAULT_SUPERPOWERS,
    detect_git_info,
    detect_superpowers_info,
    load_factory_config,
    resolve_model_for_role,
    resolve_superpowers_for_role,
    resolve_superpowers_skill_files,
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

NON_REVIEWER_CORE_ROLES: tuple[str, ...] = (
    "orchestrator",
    "prompt-refiner",
    "spec-coordinator",
    "bug-investigator",
    "builder",
    "approver",
)
_NON_REVIEWER_CORE_SET = set(NON_REVIEWER_CORE_ROLES)
_PRE_DIFF_ROLES = {"orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator"}

SUPERPOWERS_BOUNDARY_ADAPTER = (
    "> **SpecForge Boundary Adapter**: Apply these Superpowers thinking, scoping, debugging, TDD, review, and "
    "verification disciplines strictly inside your assigned SpecForge role. SpecForge invariants always take "
    "precedence on artifacts and Git lifecycle: keep specs/plans in `specs/<job-id>/` (never create competing "
    "`docs/superpowers/` plans during a job), write only to your assigned `factory/jobs/<job-id>/` output file, "
    "never mutate `factory/board.json`, and never bypass `WAIT FOR ALL` reviews, `approver`, or `board.py` merge/PR gates."
)
SUPERPOWERS_BOUNDARY_ADAPTER_COMPACT = (
    "> **SpecForge Boundary**: Apply Superpowers inside this role only; keep specs in `specs/<job-id>/`, "
    "never edit `factory/board.json`, and never bypass `WAIT FOR ALL`, `approver`, or `board.py` gates."
)

SUPERPOWERS_FALLBACK_DIRECTIVES: dict[str, str] = {
    "using-superpowers": (
        "Check and apply relevant thinking skills before acting, exploring, or proposing changes. "
        "Never rationalize skipping disciplined process steps because a task looks simple."
    ),
    "brainstorming": (
        "Inspect the codebase first; clarify intent, edge cases, non-goals, and constraints before planning. "
        "Present concrete approaches with trade-offs and require explicit user alignment before Spec Kit starts."
    ),
    "writing-plans": (
        "Produce unambiguous, bite-sized tasks with exact file paths, interfaces, verification commands, "
        "and observable acceptance criteria so an engineer can execute without guessing."
    ),
    "executing-plans": (
        "Execute planned tasks sequentially in RED-GREEN order; compare real command output against expected "
        "outcomes at every step and stop to diagnose rather than patching over unexpected failures."
    ),
    "subagent-driven-development": (
        "Keep every delegated unit self-contained with explicit inputs, write boundaries, and verification evidence; "
        "never trust claims of completion without inspecting actual artifacts and test outputs."
    ),
    "dispatching-parallel-agents": (
        "Launch independent roles/investigations concurrently only when write scopes are disjoint, "
        "and wait for every dispatched pass to finish before synthesizing decisions."
    ),
    "systematic-debugging": (
        "Iron Law: NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST. Reproduce reliably, trace backward to the "
        "originating fault, form a single testable hypothesis, and verify a failing regression test before patching."
    ),
    "test-driven-development": (
        "Iron Law: NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST. Write the minimal failing test (RED), "
        "watch it fail for the expected reason, implement the smallest passing change (GREEN), then refactor."
    ),
    "requesting-code-review": (
        "Audit the actual diff against spec, constitution, and adjacent callers. Cite concrete file:line evidence "
        "and reachable failure scenarios; never approve solely on narrative or green check summaries."
    ),
    "receiving-code-review": (
        "Evaluate every review finding with technical rigor rather than performative agreement. Verify each issue "
        "against the codebase and spec, fix confirmed defects with regression tests, and justify any rejected finding with evidence."
    ),
    "verification-before-completion": (
        "Iron Law: NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE. Run the full verification command, "
        "read complete output and exit codes, and report observed results—never extrapolate from stale runs."
    ),
    "using-git-worktrees": (
        "Isolate concurrent or risky work on dedicated branches/worktrees, verify clean baseline before edits, "
        "and never overwrite or discard uncommitted user files."
    ),
    "finishing-a-development-branch": (
        "Verify all tests, checks, and approval gates are freshly green before delivery, then execute the "
        "configured SpecForge local `--no-ff` merge or PR delivery workflow cleanly via `board.py`."
    ),
}


def _strip_yaml_frontmatter(text: str) -> str:
    """Strip leading YAML frontmatter (`--- ... ---`) from a SKILL.md document."""
    cleaned = text.lstrip("\ufeff")
    if cleaned.startswith("---"):
        lines = cleaned.splitlines()
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return "\n".join(lines[idx + 1 :]).strip()
    return cleaned.strip()


def _enforce_section_budget(text: str, budget_chars: int, label: str = "superpowers.maxSkillChars") -> str:
    if len(text) <= budget_chars:
        return text
    notice = f"\n\n... [truncated to {label}] ...\n"
    keep = max(0, budget_chars - len(notice))
    return text[:keep].rstrip() + notice


def _trim_snippet(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    suffix = "\n... [skill excerpt capped]"
    if max_chars <= len(suffix) + 12:
        return text[: max(0, max_chars - 3)].rstrip() + "..."
    keep = max_chars - len(suffix)
    return text[:keep].rstrip() + suffix


def _read_skill_excerpt(path: Path, max_chars: int) -> str:
    if not path.is_file() or max_chars <= 0:
        return ""
    try:
        if path.stat().st_size > MAX_FILE_READ_BYTES:
            return ""
        raw = path.read_bytes()
        if b"\x00" in raw:
            return ""
        text = _strip_yaml_frontmatter(raw.decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError):
        return ""
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return _trim_snippet(text, max_chars)


def render_superpowers_protocol(
    target: Path,
    config: dict,
    role: str,
    max_chars: int,
    home_dir: Path | None = None,
    sp_info: dict | None = None,
    skill_files: dict[str, Path] | None = None,
) -> tuple[str, dict[str, str]]:
    """Render the role-scoped `## Superpowers Thinking Protocol` block and source map."""
    sp_cfg = {**DEFAULT_SUPERPOWERS, **(config.get("superpowers") or {})}
    if not bool(sp_cfg.get("enabled", True)):
        return "", {}
    inject_mode = str(sp_cfg.get("injectMode") or "auto").strip().lower()
    if inject_mode == "off":
        return "", {}

    skills = resolve_superpowers_for_role(config, role)
    if not skills:
        return "", {}

    if sp_info is None:
        sp_info = detect_superpowers_info(target, config, home_dir=home_dir)
    if skill_files is None:
        skill_files = resolve_superpowers_skill_files(target, config, home_dir=home_dir)

    display_paths = sp_info.get("skillPaths") or {}
    adapter = SUPERPOWERS_BOUNDARY_ADAPTER if max_chars > 900 else SUPERPOWERS_BOUNDARY_ADAPTER_COMPACT
    header_lines = [
        "## Superpowers Thinking Protocol",
        "",
        adapter,
        "",
        f"- **Mapped Skills (`{role}`)**: " + ", ".join(f"`{s}`" for s in skills),
        f"- **Injection Mode**: `{inject_mode}`",
    ]
    header_text = "\n".join(header_lines)
    sources: dict[str, str] = {}

    if inject_mode == "reference":
        ref_lines: list[str] = [header_text, ""]
        used = len(header_text) + 1
        for slug in skills:
            loc = display_paths.get(slug)
            line = (
                f"- `{slug}`: `{loc}`"
                if loc
                else f"- `{slug}`: _(not installed locally — install via `npx skills add obra/superpowers`)_"
            )
            if used + len(line) + 1 <= max_chars:
                ref_lines.append(line)
                used += len(line) + 1
                sources[slug] = "reference"
        rendered = "\n".join(ref_lines)
        return (_enforce_section_budget(rendered, max_chars, "superpowers.maxSkillChars"), sources)

    # Pre-check which skills have readable installed SKILL.md files and calculate exact heading overhead
    skill_meta: list[tuple[str, Path | None, str, str]] = []
    for slug in skills:
        skill_path = skill_files.get(slug)
        readable = False
        if skill_path and skill_path.is_file():
            try:
                readable = skill_path.stat().st_size <= MAX_FILE_READ_BYTES
            except OSError:
                readable = False
        if readable and skill_path is not None:
            loc = display_paths.get(slug, str(skill_path))
            heading = f"### Skill: `{slug}` (`{loc}`)"
            skill_meta.append((slug, skill_path, "installed", heading))
        else:
            heading = f"### Skill: `{slug}` (built-in directive)"
            skill_meta.append((slug, None, "fallback", heading))

    # Each full block adds "\n\n" + heading + "\n\n" + body
    full_overhead = len(header_text) + sum(len(h) + 4 for _, _, _, h in skill_meta)
    available_for_bodies = max_chars - full_overhead

    if available_for_bodies >= len(skills) * 140:
        per_skill_budget = available_for_bodies // len(skills)
        body_blocks: list[str] = [header_text]
        for slug, skill_path, kind, heading in skill_meta:
            excerpt = _read_skill_excerpt(skill_path, per_skill_budget) if (kind == "installed" and skill_path) else ""
            if excerpt:
                sources[slug] = "installed"
                body_blocks.append(f"{heading}\n\n{excerpt}")
            else:
                sources[slug] = "fallback"
                fallback = SUPERPOWERS_FALLBACK_DIRECTIVES.get(
                    slug,
                    f"Apply the `{slug}` Superpowers discipline with concrete codebase evidence and strict verification.",
                )
                body_blocks.append(f"### Skill: `{slug}` (built-in directive)\n\n{_trim_snippet(fallback, per_skill_budget)}")
        rendered = "\n\n".join(body_blocks)
        return (_enforce_section_budget(rendered, max_chars, "superpowers.maxSkillChars"), sources)

    # Tight-budget compact mode: fit all mapped skills cleanly without clipping mid-heading
    compact_lines: list[str] = [header_text, ""]
    remaining = max(0, max_chars - len(header_text) - 2)
    per_line_budget = remaining // len(skills) if skills else 0
    for slug, _, _, _ in skill_meta:
        prefix = f"- `{slug}`: "
        fallback = SUPERPOWERS_FALLBACK_DIRECTIVES.get(
            slug,
            f"Apply `{slug}` discipline with fresh evidence.",
        )
        body_room = per_line_budget - len(prefix) - 1
        if body_room >= 20:
            compact_lines.append(prefix + _trim_snippet(fallback, body_room))
            sources[slug] = "fallback"
        elif remaining >= len(f"- `{slug}`") + 1:
            compact_lines.append(f"- `{slug}`")
            sources[slug] = "reference"
    rendered = "\n".join(compact_lines)
    return (_enforce_section_budget(rendered, max_chars, "superpowers.maxSkillChars"), sources)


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
    all_roles: bool = False,
    home_dir: Path | None = None,
) -> dict:
    """Build role-scoped context packs for planning, builder, reviewer, and approver roles."""
    config = load_factory_config(target)
    ctx_cfg = {**DEFAULT_CONTEXT, **config.get("context", {})}
    review_policy = config.get("reviewPolicy", {})
    holdouts_cfg = config.get("holdouts", {})
    sp_cfg = {**DEFAULT_SUPERPOWERS, **(config.get("superpowers") or {})}
    sp_enabled = bool(sp_cfg.get("enabled", True))
    sp_mode = str(sp_cfg.get("injectMode") or "auto").strip().lower()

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
            "superpowers": {
                "enabled": sp_enabled,
                "injectMode": sp_mode,
                "roleSkills": {},
                "sources": {},
            },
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
    request_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "request.md", max_chars=budget_chars // 4
    )
    refined_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "refined-request.md", max_chars=budget_chars // 4
    )
    checks_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "checks.md", max_chars=budget_chars // 4
    )
    build_excerpt = _read_optional_excerpt(
        job_root / "factory" / "jobs" / job_id / "build.md", max_chars=budget_chars // 4
    )

    if all_roles:
        raw_reviewers = list(roles) if roles else list(config.get("roles", []))
        valid_reviewers = [
            r
            for r in raw_reviewers
            if r not in _NON_REVIEWER_CORE_SET and SAFE_ROLE_RE.fullmatch(r)
        ]
        target_roles = [
            "orchestrator",
            "prompt-refiner",
            "spec-coordinator",
            "bug-investigator",
            "builder",
            *valid_reviewers,
            "approver",
        ]
    elif roles is not None:
        valid_req = [r for r in roles if SAFE_ROLE_RE.fullmatch(r)]
        if any(r in _NON_REVIEWER_CORE_SET for r in valid_req):
            target_roles = list(dict.fromkeys(valid_req))
        else:
            target_roles = ["builder"] + [r for r in valid_req if r != "builder"]
    else:
        reviewer_roles = list(config.get("roles", []))
        target_roles = ["builder"] + [
            r for r in reviewer_roles if r != "builder" and SAFE_ROLE_RE.fullmatch(r)
        ]

    sp_max_chars = min(int(sp_cfg.get("maxSkillChars") or 4000), max(500, budget_chars // 2))
    sp_info = detect_superpowers_info(target, config, home_dir=home_dir) if sp_enabled and sp_mode != "off" else None
    sp_files = resolve_superpowers_skill_files(target, config, home_dir=home_dir) if sp_enabled and sp_mode != "off" else {}

    ctx_dir = job_root / "factory" / "jobs" / job_id / "context"
    written_files: dict[str, str] = {}
    role_skills_manifest: dict[str, list[str]] = {}
    sources_manifest: dict[str, str] = {}

    for role in target_roles:
        is_reviewer = role not in _NON_REVIEWER_CORE_SET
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

        role_skills = resolve_superpowers_for_role(config, role)
        role_skills_manifest[role] = role_skills
        sp_section, sp_sources = render_superpowers_protocol(
            target,
            config,
            role,
            max_chars=sp_max_chars,
            home_dir=home_dir,
            sp_info=sp_info,
            skill_files=sp_files,
        )
        if sp_section:
            lines.extend(["", sp_section])
            sources_manifest.update(sp_sources)

        if request_excerpt and role in _PRE_DIFF_ROLES:
            lines.extend(["", "## Request Excerpt (`request.md`)", "", request_excerpt])

        if refined_excerpt and role in _PRE_DIFF_ROLES:
            lines.extend(["", "## Refined Request Excerpt (`refined-request.md`)", "", refined_excerpt])

        if spec_excerpt:
            lines.extend(["", "## Spec Excerpt (`spec.md`)", "", spec_excerpt])

        if checks_excerpt and (is_reviewer or role == "approver"):
            lines.extend(["", "## Programmatic Checks (`checks.md`)", "", checks_excerpt])

        if build_excerpt and ((is_reviewer and not blind_review) or role == "approver"):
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
        "superpowers": {
            "enabled": sp_enabled,
            "injectMode": sp_mode,
            "roleSkills": role_skills_manifest,
            "sources": sources_manifest,
        },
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
    parser.add_argument("--roles", help="Optional comma-separated roles (e.g. prompt-refiner,spec-coordinator,security,code,approver) overriding config.json.")
    parser.add_argument("--all-roles", action="store_true", help="Generate context packs for all lifecycle roles (orchestrator, prompt-refiner, spec-coordinator, bug-investigator, builder, configured reviewers, approver).")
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
        all_roles=bool(args.all_roles),
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
