#!/usr/bin/env python3
"""Deterministic Blast-Radius Risk Scoring & Auto-Role Routing analyzer.

Zero external dependencies (Python 3 standard library only).
Inspects `base_branch...branch_ref` git diffs and the repository's tracked files to compute:
  - Churn & scope metrics (files, LOC, directory spread, test-to-source coverage signal)
  - Reverse-import / caller fan-in per modified module (true blast radius across the repo)
  - Public API / exported symbol signature changes (breaking-change signals)
  - Domain surface triggers (data/migrations, devops/CI, security/auth/deps, ui/ux, perf, qa)
  - Composite 0-100 risk score, tier (LOW / MEDIUM / HIGH / CRITICAL), and auto-routed roles
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_factory import detect_git_info, load_factory_config, run_git  # noqa: E402

DEFAULT_BLAST_RADIUS_CONFIG: dict = {
    "enabled": True,
    "autoRouteRoles": True,
    "escalateOnCritical": True,
    "mediumThreshold": 25,
    "highThreshold": 50,
    "criticalThreshold": 75,
    "customRoleTriggers": {},
}

# Built-in specialist roles that can be auto-routed
KNOWN_ROLES = ("security", "ux", "ui", "code", "qa", "perf", "data", "devops")

# Ignored paths that represent factory/spec metadata rather than product code
IGNORED_PATH_PREFIXES = (
    "factory/",
    "specs/",
    ".specify/",
)

# Max files / bytes scanned when computing reverse-import fan-in (keeps analysis fast on huge repos)
MAX_SCAN_FILES = 2500
MAX_FILE_BYTES = 256 * 1024

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php",
    ".vue", ".svelte", ".c", ".cc", ".cpp", ".h", ".hpp",
    ".sql", ".graphql", ".gql", ".proto",
}

UI_EXTENSIONS = {".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".sass", ".less", ".html"}

TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|specs|e2e|cypress|playwright)/"
    r"|(?:^|/)test_[^/]+\.[^/]+$"
    r"|\.(?:test|spec)\.[^/]+$"
    r"|_test\.go$",
    re.IGNORECASE,
)

DEPENDENCY_MANIFESTS = {
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    "poetry.lock",
    "pipfile",
    "pipfile.lock",
    "go.mod",
    "go.sum",
    "cargo.toml",
    "cargo.lock",
    "gemfile",
    "gemfile.lock",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "composer.json",
    "composer.lock",
}

DATA_PATH_RE = re.compile(
    r"(?:^|/)(?:migrations?|prisma|alembic|drizzle|db|database|schemas?|models?)/"
    r"|\.sql$|\.prisma$|schema\.rb$|models\.py$",
    re.IGNORECASE,
)

DEVOPS_PATH_RE = re.compile(
    r"(?:^|/)(?:\.github/workflows|\.gitlab-ci\.yml|docker-compose[^/]*|dockerfile[^/]*|"
    r"k8s|helm|terraform|infra|deploy|ci|cd)/"
    r"|(?:^|/)dockerfile(?:\.[^/]+)?$"
    r"|(?:^|/)docker-compose(?:\.[^/]+)?\.ya?ml$"
    r"|\.(?:tf|tfvars|hcl)$"
    r"|(?:^|/)(?:vercel\.json|netlify\.toml|firebase\.json|apphosting\.yaml|procfile|makefile|jenkinsfile)$",
    re.IGNORECASE,
)

SECURITY_PATH_RE = re.compile(
    r"(?:^|/)(?:auth|oauth|jwt|session|security|crypto|rbac|acl|permissions?|middleware|firewall|csp|secrets?)/"
    r"|(?:auth|oauth|jwt|token|crypto|password|permission|rbac|security)[^/]*\.[^/]+$"
    r"|(?:firestore|storage)\.rules$",
    re.IGNORECASE,
)

UX_PATH_RE = re.compile(
    r"(?:^|/)(?:pages|routes|views|screens|forms|layouts|navigation|nav|onboarding|checkout|settings)/",
    re.IGNORECASE,
)

PERF_PATH_RE = re.compile(
    r"(?:^|/)(?:cache|caching|queue|queues|worker|workers|pool|scheduler|index|search|stream|batch)/"
    r"|(?:vite|webpack|next|rollup|esbuild)\.config\.[^/]+$",
    re.IGNORECASE,
)

DESTRUCTIVE_SQL_RE = re.compile(
    r"\b(?:DROP\s+(?:TABLE|COLUMN|INDEX|DATABASE|SCHEMA)|TRUNCATE\s+TABLE|ALTER\s+TABLE\s+\S+\s+DROP|DELETE\s+FROM)\b",
    re.IGNORECASE,
)

SECURITY_DIFF_RE = re.compile(
    r"\b(?:eval\(|exec\(|dangerouslySetInnerHTML|innerHTML|subprocess\.|os\.system|shell\s*=\s*True|"
    r"jwt\.decode|verify\s*=\s*False|CORS|Access-Control-Allow-Origin|Content-Security-Policy|"
    r"bcrypt|argon2|hmac|sha256|decrypt|encrypt)\b",
    re.IGNORECASE,
)

PERF_DIFF_RE = re.compile(
    r"\b(?:ThreadPoolExecutor|ProcessPoolExecutor|asyncio\.gather|Promise\.all|setInterval|"
    r"SELECT\s+\*|CREATE\s+INDEX|EXPLAIN\s+ANALYZE|redis|memcached|lru_cache)\b",
    re.IGNORECASE,
)

# Public/exported signature patterns across major languages
PUBLIC_SIGNATURE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z][A-Za-z0-9_]*)\s*\("),
    re.compile(r"^\s*class\s+([A-Za-z][A-Za-z0-9_]*)\b"),
    re.compile(r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|interface|type|const|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s+)?([A-Z][A-Za-z0-9_]*)\s*\("),
    re.compile(r"^\s*pub\s+(?:async\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"^\s*public\s+(?:static\s+)?(?:[\w<>\[\]]+\s+)+([A-Za-z_][A-Za-z0-9_]*)\s*\("),
    re.compile(r"""@(?:app|router)\.(?:get|post|put|patch|delete|route)\(\s*["']([^"']+)["']"""),
    re.compile(r"""\b(?:app|router)\.(?:get|post|put|patch|delete)\(\s*["']([^"']+)["']"""),
]


def _is_ignored_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    for prefix in IGNORED_PATH_PREFIXES:
        if prefix.endswith("/"):
            if norm.startswith(prefix):
                return True
        elif norm == prefix:
            return True
    return False


def _is_test_path(rel_path: str) -> bool:
    return bool(TEST_PATH_RE.search(rel_path.replace("\\", "/")))


def _matches_any_pattern(rel_path: str, patterns: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    for pat in patterns:
        p = pat.strip().replace("\\", "/")
        if not p:
            continue
        if (p.endswith("/") and norm.startswith(p)) or norm == p or fnmatch.fnmatch(norm, p):
            return True
    return False


def _collect_diff_stats(repo_dir: Path, base_branch: str, branch_ref: str) -> list[dict]:
    """Return list of changed files with status, added, and deleted line counts."""
    rc_stat, status_out = run_git(repo_dir, "diff", "--name-status", f"{base_branch}...{branch_ref}")
    rc_num, num_out = run_git(repo_dir, "diff", "--numstat", f"{base_branch}...{branch_ref}")

    status_map: dict[str, str] = {}
    if rc_stat == 0 and status_out:
        for line in status_out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                code = parts[0].strip()
                path = parts[-1].strip().replace("\\", "/")
                status_map[path] = code[0] if code else "M"

    files: list[dict] = []
    seen: set[str] = set()
    if rc_num == 0 and num_out:
        for line in num_out.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            add_s, del_s, raw_path = parts[0], parts[1], parts[-1]
            # Handle rename format like "old => new" in numstat
            if " => " in raw_path:
                raw_path = re.sub(r"\{[^{}]*=>\s*([^{}]*)\}", r"\1", raw_path)
                if " => " in raw_path:
                    raw_path = raw_path.split(" => ", 1)[1]
            path = raw_path.strip().replace("\\", "/")
            if not path or _is_ignored_path(path):
                continue
            added = int(add_s) if add_s.isdigit() else 0
            deleted = int(del_s) if del_s.isdigit() else 0
            seen.add(path)
            files.append(
                {
                    "path": path,
                    "status": status_map.get(path, "M"),
                    "added": added,
                    "deleted": deleted,
                    "isTest": _is_test_path(path),
                }
            )

    for path, st in status_map.items():
        if path not in seen and not _is_ignored_path(path):
            files.append(
                {
                    "path": path,
                    "status": st,
                    "added": 0,
                    "deleted": 0,
                    "isTest": _is_test_path(path),
                }
            )

    return files


def _analyze_diff_content(repo_dir: Path, base_branch: str, branch_ref: str) -> dict:
    """Inspect unified diff lines for signature changes, destructive SQL, security & perf signals."""
    proc = subprocess.run(
        ["git", "diff", "-U0", "--no-color", f"{base_branch}...{branch_ref}", "--", ".", ":(exclude)factory", ":(exclude)specs", ":(exclude).specify"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "publicSymbolsAdded": [],
            "publicSymbolsRemoved": [],
            "destructiveSqlHits": [],
            "securitySignalFiles": [],
            "perfSignalFiles": [],
        }

    added_syms: dict[str, set[str]] = {}
    removed_syms: dict[str, set[str]] = {}
    destructive_sql: list[dict] = []
    security_files: set[str] = set()
    perf_files: set[str] = set()

    current_file = ""
    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip().replace("\\", "/")
            continue
        if not current_file or _is_ignored_path(current_file):
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue

        is_add = line.startswith("+")
        is_del = line.startswith("-")
        if not (is_add or is_del):
            continue

        content = line[1:]
        is_test = _is_test_path(current_file)

        if not is_test:
            for pat in PUBLIC_SIGNATURE_PATTERNS:
                m = pat.search(content)
                if m:
                    sym = m.group(1)
                    if sym.startswith("_") and not sym.startswith("__"):
                        continue
                    bucket = added_syms if is_add else removed_syms
                    bucket.setdefault(current_file, set()).add(sym)
                    break

        if is_add:
            if DESTRUCTIVE_SQL_RE.search(content):
                destructive_sql.append({"file": current_file, "snippet": content.strip()[:120]})
            if not is_test and SECURITY_DIFF_RE.search(content):
                security_files.add(current_file)
            if not is_test and PERF_DIFF_RE.search(content):
                perf_files.add(current_file)

    sym_added_list = [
        f"{f}:{s}"
        for f, syms in sorted(added_syms.items())
        for s in sorted(syms - removed_syms.get(f, set()))
    ][:30]
    sym_removed_or_changed = [
        f"{f}:{s}"
        for f, syms in sorted(removed_syms.items())
        for s in sorted(syms)
    ][:30]

    return {
        "publicSymbolsAdded": sym_added_list,
        "publicSymbolsRemoved": sym_removed_or_changed,
        "destructiveSqlHits": destructive_sql[:15],
        "securitySignalFiles": sorted(security_files),
        "perfSignalFiles": sorted(perf_files),
    }


def _module_search_tokens(rel_path: str) -> list[re.Pattern[str]]:
    """Build import/reference regexes for a modified source file."""
    p = Path(rel_path)
    stem = p.stem
    ext = p.suffix.lower()
    if stem in ("__init__", "index", "mod", "main") and p.parent.name:
        stem = p.parent.name
    if len(stem) < 3:
        return []

    escaped_stem = re.escape(stem)
    patterns: list[re.Pattern[str]] = []

    if ext == ".py":
        # Match `import foo`, `from pkg.foo import ...`, `from . import foo`
        patterns.append(
            re.compile(rf"(?:^|\s)(?:from\s+[\w.]*\b{escaped_stem}\b\s+import|import\s+[\w.,\s]*\b{escaped_stem}\b)")
        )
    elif ext in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"):
        # Match `from './foo'`, `from '../bar/foo'`, `require('./foo')`
        patterns.append(
            re.compile(rf"""(?:from\s+|require\s*\(\s*|import\s*\(\s*)["'][^"']*(?:/|\./){escaped_stem}(?:\.[a-z]+)?["']""")
        )
    elif ext == ".go":
        parent = p.parent.as_posix()
        if parent and parent != ".":
            patterns.append(re.compile(rf'"{re.escape(parent)}"'))
    elif ext == ".rs":
        patterns.append(re.compile(rf"\b(?:use|mod)\s+(?:crate::|super::|self::)?[\w:]*\b{escaped_stem}\b"))
    else:
        patterns.append(re.compile(rf"""["'][^"']*(?:/|\./){escaped_stem}(?:\.[a-z]+)?["']"""))

    return patterns


def compute_reverse_fan_in(repo_dir: Path, modified_files: list[dict]) -> dict:
    """Estimate how many tracked repository files import or reference each modified source module."""
    targets = [
        f["path"]
        for f in modified_files
        if not f["isTest"] and Path(f["path"]).suffix.lower() in CODE_EXTENSIONS
    ]
    if not targets:
        return {"hotspots": [], "totalImpactedFiles": 0, "maxFanIn": 0}

    target_patterns: dict[str, list[re.Pattern[str]]] = {}
    for t in targets:
        pats = _module_search_tokens(t)
        if pats:
            target_patterns[t] = pats

    if not target_patterns:
        return {"hotspots": [], "totalImpactedFiles": 0, "maxFanIn": 0}

    rc, ls_out = run_git(repo_dir, "ls-files")
    if rc != 0 or not ls_out:
        return {"hotspots": [], "totalImpactedFiles": 0, "maxFanIn": 0}

    tracked = [
        ln.strip().replace("\\", "/")
        for ln in ls_out.splitlines()
        if ln.strip() and not _is_ignored_path(ln.strip())
    ]

    callers_by_target: dict[str, list[str]] = {t: [] for t in target_patterns}
    all_impacted: set[str] = set()
    modified_set = {f["path"] for f in modified_files}

    scanned = 0
    for rel in tracked:
        if scanned >= MAX_SCAN_FILES:
            break
        ext = Path(rel).suffix.lower()
        if ext not in CODE_EXTENSIONS and ext not in UI_EXTENSIONS:
            continue
        full = repo_dir / rel
        try:
            if not full.is_file() or full.stat().st_size > MAX_FILE_BYTES:
                continue
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1

        for target_path, pats in target_patterns.items():
            if rel == target_path:
                continue
            if any(pat.search(text) for pat in pats):
                callers_by_target[target_path].append(rel)
                if rel not in modified_set:
                    all_impacted.add(rel)

    hotspots = []
    for target_path, callers in callers_by_target.items():
        if callers:
            hotspots.append(
                {
                    "file": target_path,
                    "fanIn": len(callers),
                    "sampleCallers": sorted(callers)[:8],
                }
            )
    hotspots.sort(key=lambda h: (-h["fanIn"], h["file"]))

    return {
        "hotspots": hotspots[:10],
        "totalImpactedFiles": len(all_impacted),
        "maxFanIn": hotspots[0]["fanIn"] if hotspots else 0,
    }


def _resolve_blast_config(config: dict | None) -> dict:
    raw = (config or {}).get("blastRadius")
    merged = dict(DEFAULT_BLAST_RADIUS_CONFIG)
    if isinstance(raw, dict):
        for bool_key in ("enabled", "autoRouteRoles", "escalateOnCritical"):
            if isinstance(raw.get(bool_key), bool):
                merged[bool_key] = raw[bool_key]
        for int_key in ("mediumThreshold", "highThreshold", "criticalThreshold"):
            val = raw.get(int_key)
            if isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 100:
                merged[int_key] = val
        if isinstance(raw.get("customRoleTriggers"), dict):
            custom: dict[str, list[str]] = {}
            for role, pats in raw["customRoleTriggers"].items():
                if isinstance(role, str) and role.strip() and isinstance(pats, list):
                    clean = [str(p).strip() for p in pats if isinstance(p, str) and p.strip()]
                    if clean:
                        custom[role.strip().lower()] = clean
            merged["customRoleTriggers"] = custom
    return merged


def analyze_blast_radius(
    repo_dir: Path,
    base_branch: str,
    branch_ref: str,
    config: dict | None = None,
    protected_hits: list[str] | None = None,
) -> dict:
    """Compute full blast-radius risk report and auto-routed specialist roles."""
    br_cfg = _resolve_blast_config(config)
    if not br_cfg["enabled"]:
        return {
            "enabled": False,
            "score": 0,
            "tier": "LOW",
            "requiresHumanApproval": False,
            "summary": {
                "filesChanged": 0,
                "sourceFilesChanged": 0,
                "testFilesChanged": 0,
                "linesAdded": 0,
                "linesDeleted": 0,
                "totalChurn": 0,
                "directoriesTouched": 0,
                "impactedDependents": 0,
                "maxFanIn": 0,
            },
            "factors": [],
            "hotspots": [],
            "publicSymbolsRemoved": [],
            "publicSymbolsAdded": [],
            "autoRoutedRoles": [],
            "roleReasons": {},
        }

    files = _collect_diff_stats(repo_dir, base_branch, branch_ref)
    diff_info = _analyze_diff_content(repo_dir, base_branch, branch_ref)
    fan_in_info = compute_reverse_fan_in(repo_dir, files)

    source_files = [f for f in files if not f["isTest"]]
    test_files = [f for f in files if f["isTest"]]
    lines_added = sum(f["added"] for f in files)
    lines_deleted = sum(f["deleted"] for f in files)
    total_churn = lines_added + lines_deleted
    source_churn = sum(f["added"] + f["deleted"] for f in source_files)
    dirs = {str(Path(f["path"]).parent) for f in source_files}

    factors: list[dict] = []
    role_reasons: dict[str, list[str]] = {}

    def add_factor(fid: str, label: str, points: int, detail: str) -> None:
        if points > 0:
            factors.append({"id": fid, "label": label, "points": points, "detail": detail})

    def route_role(role: str, reason: str) -> None:
        r = role.strip().lower()
        if not r:
            return
        reasons = role_reasons.setdefault(r, [])
        if reason not in reasons:
            reasons.append(reason)

    # 1. Diff size & cross-cutting churn
    if total_churn >= 800 or len(source_files) >= 15:
        add_factor("large-diff", "Large diff / wide footprint", 20, f"{len(source_files)} source file(s), {total_churn} LOC churn")
    elif total_churn >= 300 or len(source_files) >= 8:
        add_factor("medium-diff", "Moderate diff footprint", 12, f"{len(source_files)} source file(s), {total_churn} LOC churn")
    elif total_churn >= 100 or len(source_files) >= 4:
        add_factor("small-spread", "Multi-file change", 5, f"{len(source_files)} source file(s), {total_churn} LOC churn")

    if len(dirs) >= 5:
        add_factor("cross-cutting", "Cross-cutting directory spread", 10, f"Touches {len(dirs)} distinct directories")

    # 2. Reverse-import fan-in (true blast radius)
    max_fan_in = fan_in_info["maxFanIn"]
    impacted_count = fan_in_info["totalImpactedFiles"]
    if max_fan_in >= 10 or impacted_count >= 15:
        top = fan_in_info["hotspots"][0]
        add_factor(
            "high-fan-in",
            "High reverse-import fan-in (core hub modified)",
            22,
            f"`{top['file']}` imported by {top['fanIn']} file(s) ({impacted_count} total dependents)",
        )
        route_role("perf", f"Core hub `{top['file']}` has {top['fanIn']} dependents")
    elif max_fan_in >= 4 or impacted_count >= 6:
        top = fan_in_info["hotspots"][0]
        add_factor(
            "moderate-fan-in",
            "Moderate reverse-import fan-in",
            12,
            f"`{top['file']}` imported by {top['fanIn']} file(s) ({impacted_count} total dependents)",
        )

    # 3. Public API / exported signature changes
    removed_syms = diff_info["publicSymbolsRemoved"]
    if len(removed_syms) >= 5:
        add_factor(
            "breaking-api-large",
            "Multiple public/exported signatures changed or removed",
            18,
            f"{len(removed_syms)} public symbol(s) modified/removed (e.g. {', '.join(removed_syms[:3])})",
        )
        route_role("qa", f"{len(removed_syms)} public symbol(s) modified/removed")
    elif len(removed_syms) >= 1:
        add_factor(
            "breaking-api",
            "Public/exported signature changed or removed",
            10,
            f"{len(removed_syms)} public symbol(s) modified/removed (e.g. {', '.join(removed_syms[:3])})",
        )

    # 4. Domain surfaces & auto-role triggers
    data_files = [f["path"] for f in source_files if DATA_PATH_RE.search(f["path"])]
    devops_files = [f["path"] for f in source_files if DEVOPS_PATH_RE.search(f["path"])]
    security_path_files = [f["path"] for f in source_files if SECURITY_PATH_RE.search(f["path"])]
    dep_files = [f["path"] for f in source_files if Path(f["path"]).name.lower() in DEPENDENCY_MANIFESTS]
    ui_files = [f["path"] for f in source_files if Path(f["path"]).suffix.lower() in UI_EXTENSIONS]
    ux_files = [f["path"] for f in source_files if UX_PATH_RE.search(f["path"])]
    perf_path_files = [f["path"] for f in source_files if PERF_PATH_RE.search(f["path"])]

    if data_files:
        add_factor("data-schema", "Database / schema / migration changes", 18, f"Touched: {', '.join(data_files[:4])}")
        route_role("data", f"Schema/migration files changed ({', '.join(data_files[:3])})")

    if diff_info["destructiveSqlHits"]:
        add_factor(
            "destructive-sql",
            "Destructive SQL statement detected in diff",
            22,
            f"{len(diff_info['destructiveSqlHits'])} destructive SQL statement(s) (DROP/TRUNCATE/DELETE)",
        )
        route_role("data", "Destructive SQL detected in diff")

    if devops_files:
        add_factor("devops-infra", "CI/CD, container, or infrastructure changes", 15, f"Touched: {', '.join(devops_files[:4])}")
        route_role("devops", f"Infra/CI files changed ({', '.join(devops_files[:3])})")

    if security_path_files or diff_info["securitySignalFiles"]:
        sec_all = sorted(set(security_path_files) | set(diff_info["securitySignalFiles"]))
        add_factor("security-surface", "Auth, crypto, or security-sensitive surface touched", 18, f"Touched: {', '.join(sec_all[:4])}")
        route_role("security", f"Security-sensitive surface changed ({', '.join(sec_all[:3])})")

    if dep_files:
        add_factor("dependency-manifest", "Dependency manifest or lockfile changed", 12, f"Touched: {', '.join(dep_files[:4])}")
        route_role("security", f"Dependency manifest changed ({', '.join(dep_files[:3])})")

    if ui_files:
        route_role("ui", f"UI/frontend files changed ({', '.join(ui_files[:3])})")
    if ux_files:
        route_role("ux", f"User-facing flow/page files changed ({', '.join(ux_files[:3])})")

    if perf_path_files or diff_info["perfSignalFiles"]:
        perf_all = sorted(set(perf_path_files) | set(diff_info["perfSignalFiles"]))
        add_factor("perf-surface", "Performance, caching, concurrency, or build-config surface", 10, f"Touched: {', '.join(perf_all[:4])}")
        route_role("perf", f"Performance/concurrency surface changed ({', '.join(perf_all[:3])})")

    # 5. Test gap signal (source code modified without accompanying test changes)
    deleted_tests = [f["path"] for f in test_files if f["status"] == "D"]
    if deleted_tests:
        add_factor("deleted-tests", "Existing test file(s) deleted", 15, f"Deleted: {', '.join(deleted_tests[:4])}")
        route_role("qa", f"Test file(s) deleted ({', '.join(deleted_tests[:3])})")
    elif source_churn >= 40 and len(test_files) == 0:
        add_factor(
            "no-test-changes",
            "Source code modified without test updates",
            12,
            f"{source_churn} source LOC changed with 0 test files touched",
        )
        route_role("qa", f"{source_churn} source LOC changed with 0 test files modified")

    # 6. Protected paths amplify blast radius
    if protected_hits:
        add_factor("protected-paths", "Protected repository path(s) modified", 20, f"Protected: {', '.join(protected_hits[:4])}")

    # 7. Custom user-configured role triggers from factory/config.json
    for role, patterns in br_cfg["customRoleTriggers"].items():
        matched = [f["path"] for f in source_files if _matches_any_pattern(f["path"], patterns)]
        if matched:
            route_role(role, f"Matched custom trigger ({', '.join(matched[:3])})")

    score = min(100, sum(f["points"] for f in factors))
    if score >= br_cfg["criticalThreshold"]:
        tier = "CRITICAL"
    elif score >= br_cfg["highThreshold"]:
        tier = "HIGH"
    elif score >= br_cfg["mediumThreshold"]:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    auto_routed_roles = sorted(
        role_reasons.keys(),
        key=lambda r: (KNOWN_ROLES.index(r) if r in KNOWN_ROLES else 999, r),
    )

    requires_human = bool(tier == "CRITICAL" and br_cfg["escalateOnCritical"])

    return {
        "enabled": True,
        "autoRouteRolesEnabled": br_cfg["autoRouteRoles"],
        "escalateOnCritical": br_cfg["escalateOnCritical"],
        "score": score,
        "tier": tier,
        "requiresHumanApproval": requires_human,
        "summary": {
            "filesChanged": len(files),
            "sourceFilesChanged": len(source_files),
            "testFilesChanged": len(test_files),
            "linesAdded": lines_added,
            "linesDeleted": lines_deleted,
            "totalChurn": total_churn,
            "directoriesTouched": len(dirs),
            "impactedDependents": impacted_count,
            "maxFanIn": max_fan_in,
        },
        "factors": factors,
        "hotspots": fan_in_info["hotspots"],
        "publicSymbolsRemoved": removed_syms,
        "publicSymbolsAdded": diff_info["publicSymbolsAdded"],
        "autoRoutedRoles": auto_routed_roles,
        "roleReasons": role_reasons,
    }


def render_blast_radius_markdown(blast: dict) -> list[str]:
    """Render blast-radius risk analysis as Markdown lines for checks.md or pr-body.md."""
    if not blast or not blast.get("enabled", True):
        return ["", "## Blast-Radius Impact & Auto-Role Routing", "", "_Blast-radius analysis disabled in `factory/config.json`._"]

    s = blast.get("summary", {})
    tier = blast.get("tier", "LOW")
    score = blast.get("score", 0)
    gate_note = " — **Requires explicit human approval before merge/PR**" if blast.get("requiresHumanApproval") else ""

    lines = [
        "",
        "## Blast-Radius Impact & Auto-Role Routing",
        "",
        f"- **Risk Tier**: **`{tier}`** (`{score}/100`){gate_note}",
        f"- **Diff Footprint**: `{s.get('sourceFilesChanged', 0)}` source file(s), `{s.get('testFilesChanged', 0)}` test file(s), `+{s.get('linesAdded', 0)} / -{s.get('linesDeleted', 0)}` LOC across `{s.get('directoriesTouched', 0)}` director(y/ies)",
        f"- **Reverse-Import Impact**: `{s.get('impactedDependents', 0)}` dependent file(s) outside diff (max fan-in: `{s.get('maxFanIn', 0)}`)",
    ]

    routed = blast.get("autoRoutedRoles", [])
    reasons = blast.get("roleReasons", {})
    if routed:
        enforced_tag = "enforced in WAIT FOR ALL" if blast.get("autoRouteRolesEnabled", True) else "advisory"
        lines.append(f"- **Auto-Routed Specialist Roles** (*{enforced_tag}*): " + ", ".join(f"`{r}`" for r in routed))
        for r in routed:
            rs = reasons.get(r, [])
            if rs:
                lines.append(f"  - `{r}`: {'; '.join(rs)}")
    else:
        lines.append("- **Auto-Routed Specialist Roles**: _None (base profile roles sufficient)_")

    factors = blast.get("factors", [])
    if factors:
        lines.extend(["", "### Risk Factors", "", "| Factor | Points | Detail |", "|---|---:|---|"])
        for f in factors:
            lines.append(f"| {f['label']} | `+{f['points']}` | {f['detail']} |")

    hotspots = blast.get("hotspots", [])
    if hotspots:
        lines.extend(["", "### High-Fan-In Hotspots (Files Importing Modified Modules)", "", "| Modified File | Fan-In | Sample Dependents |", "|---|---:|---|"])
        for h in hotspots[:6]:
            callers = ", ".join(f"`{c}`" for c in h.get("sampleCallers", [])[:4])
            lines.append(f"| `{h['file']}` | `{h['fanIn']}` | {callers} |")

    removed_syms = blast.get("publicSymbolsRemoved", [])
    if removed_syms:
        lines.extend(["", "### Modified / Removed Public Signatures", ""])
        for sym in removed_syms[:10]:
            lines.append(f"- `{sym}`")

    return lines


# --- Spec-to-Code Traceability Matrix ---

SPEC_REQ_RE = re.compile(
    r"^\s*(?:[-*]|\d+\.)?\s*\*{0,2}\[?((?:FR|NFR|AC|REQ|US|SC)[-_]?\d{1,4})\]?\*{0,2}\s*[:\-–—]\s*(.+)$",
    re.IGNORECASE,
)

TASK_LINE_RE = re.compile(
    r"^\s*[-*]\s+\[([ xX])\]\s+\*{0,2}(T\d{2,4})\*{0,2}\b\s*(.*)$"
)

TEST_NAME_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\("),
    re.compile(r"""^\s*(?:it|test)\s*\(\s*["'`]([^"'`]{3,80})["'`]"""),
    re.compile(r"^\s*func\s+(Test[A-Za-z0-9_]+)\s*\("),
    re.compile(r"^\s*(?:async\s+)?fn\s+(test_[A-Za-z0-9_]+)\s*\("),
]

INLINE_PATH_RE = re.compile(r"`([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+)`")


def _extract_diff_test_names(repo_dir: Path, base_branch: str, branch_ref: str, test_files: list[str]) -> dict[str, list[str]]:
    """Extract test names defined in modified/added test files."""
    by_file: dict[str, list[str]] = {}
    for rel in test_files:
        full = repo_dir / rel
        if not full.is_file():
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        names: list[str] = []
        for line in text.splitlines():
            for pat in TEST_NAME_PATTERNS:
                m = pat.search(line)
                if m:
                    name = m.group(1).strip()
                    if name not in names:
                        names.append(name)
                    break
        if names:
            by_file[rel] = names[:20]
    return by_file


def _parse_builder_traceability_table(build_md_path: Path) -> dict[str, dict]:
    """Parse an optional `## Spec-to-Code Traceability Matrix` markdown table from build.md."""
    if not build_md_path.is_file():
        return {}
    try:
        text = build_md_path.read_text(encoding="utf-8-sig")
    except OSError:
        return {}

    lines = text.splitlines()
    in_section = False
    headers: list[str] = []
    rows: dict[str, dict] = {}

    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,3}\s+.*traceability", stripped, re.IGNORECASE):
            in_section = True
            headers = []
            continue
        if in_section and re.match(r"^#{1,3}\s+", stripped):
            break
        if not in_section or "|" not in stripped:
            continue

        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not cells:
            continue
        if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
            continue
        if not headers:
            headers = [c.lower() for c in cells]
            continue

        if len(cells) < 2:
            continue
        raw_id = re.sub(r"[`*_\[\]]", "", cells[0]).strip().upper()
        if not raw_id:
            continue

        row_map = {headers[i]: cells[i] for i in range(min(len(headers), len(cells)))}
        files_cell = ""
        tests_cell = ""
        desc_cell = ""
        for k, v in row_map.items():
            if "file" in k or "code" in k or "impl" in k:
                files_cell = v
            elif "test" in k or "proof" in k or "verif" in k:
                tests_cell = v
            elif "desc" in k or "req" in k or "crit" in k or "task" in k:
                if k != headers[0]:
                    desc_cell = v

        files = [re.sub(r"[`*]", "", f).strip().replace("\\", "/") for f in re.split(r"[,;]+", files_cell) if f.strip() and f.strip() not in ("-", "—", "N/A")]
        tests = [re.sub(r"[`*]", "", t).strip() for t in re.split(r"[,;]+", tests_cell) if t.strip() and t.strip() not in ("-", "—", "N/A")]
        rows[raw_id] = {
            "files": files,
            "tests": tests,
            "description": re.sub(r"\s+", " ", desc_cell).strip(),
        }

    return rows


def build_traceability_matrix(
    repo_dir: Path,
    job_id: str,
    base_branch: str,
    branch_ref: str,
    spec_dir_rel: str | None = None,
) -> dict:
    """Build a deterministic Spec-to-Code Traceability Matrix from spec.md, tasks.md, build.md, and git diff."""
    spec_dir = repo_dir / (spec_dir_rel or f"specs/{job_id}")
    build_md = repo_dir / "factory" / "jobs" / job_id / "build.md"

    diff_files = _collect_diff_stats(repo_dir, base_branch, branch_ref)
    changed_paths = [f["path"] for f in diff_files]
    changed_set = set(changed_paths)
    source_paths = [f["path"] for f in diff_files if not f["isTest"]]
    test_paths = [f["path"] for f in diff_files if f["isTest"]]
    diff_test_map = _extract_diff_test_names(repo_dir, base_branch, branch_ref, test_paths)
    all_test_names = [name for names in diff_test_map.values() for name in names]

    builder_rows = _parse_builder_traceability_table(build_md)

    items: list[dict] = []
    seen_ids: set[str] = set()

    # 1. Requirements from specs/<job-id>/spec.md
    spec_file = spec_dir / "spec.md"
    if spec_file.is_file():
        try:
            for line in spec_file.read_text(encoding="utf-8-sig").splitlines():
                m = SPEC_REQ_RE.match(line)
                if not m:
                    continue
                req_id = m.group(1).upper()
                if req_id in seen_ids:
                    continue
                seen_ids.add(req_id)
                desc = re.sub(r"\s+", " ", m.group(2)).strip()[:120]
                b = builder_rows.get(req_id, {})
                claimed_files = b.get("files", [])
                claimed_tests = b.get("tests", [])
                verified_files = [f for f in claimed_files if f in changed_set] or claimed_files
                items.append(
                    {
                        "id": req_id,
                        "kind": "requirement",
                        "status": "mapped" if (verified_files or claimed_tests) else "unmapped",
                        "description": desc,
                        "files": verified_files,
                        "tests": claimed_tests,
                        "verified": bool(any(f in changed_set for f in claimed_files) or claimed_tests),
                    }
                )
        except OSError:
            pass

    # 2. Tasks from specs/<job-id>/tasks.md
    tasks_file = spec_dir / "tasks.md"
    if tasks_file.is_file():
        try:
            for line in tasks_file.read_text(encoding="utf-8-sig").splitlines():
                m = TASK_LINE_RE.match(line)
                if not m:
                    continue
                done = m.group(1).lower() == "x"
                task_id = m.group(2).upper()
                if task_id in seen_ids:
                    continue
                seen_ids.add(task_id)
                desc = re.sub(r"\s+", " ", m.group(3)).strip()[:120]
                b = builder_rows.get(task_id, {})
                inline_files = [p.replace("\\", "/") for p in INLINE_PATH_RE.findall(m.group(3))]
                claimed_files = b.get("files") or [p for p in inline_files if p in changed_set]
                claimed_tests = b.get("tests", [])
                if not claimed_tests:
                    # Match test files mentioned inline in the task
                    claimed_tests = [p for p in inline_files if _is_test_path(p) and p in changed_set]
                items.append(
                    {
                        "id": task_id,
                        "kind": "task",
                        "status": "done" if done else "open",
                        "description": desc,
                        "files": claimed_files,
                        "tests": claimed_tests,
                        "verified": bool(claimed_files or claimed_tests),
                    }
                )
        except OSError:
            pass

    # 3. Any additional IDs mapped only in build.md's traceability table (e.g., bugfix/refactor/quick tracks)
    for row_id, b in builder_rows.items():
        if row_id in seen_ids:
            continue
        seen_ids.add(row_id)
        items.append(
            {
                "id": row_id,
                "kind": "requirement" if not row_id.startswith("T") else "task",
                "status": "mapped",
                "description": b.get("description", ""),
                "files": b.get("files", []),
                "tests": b.get("tests", []),
                "verified": bool(any(f in changed_set for f in b.get("files", [])) or b.get("tests")),
            }
        )

    total = len(items)
    mapped = sum(1 for it in items if it["files"] or it["tests"])
    unmapped_ids = [it["id"] for it in items if not (it["files"] or it["tests"])]
    coverage_pct = round((mapped / total) * 100) if total > 0 else (100 if (source_paths and test_paths) else 0)

    return {
        "hasArtifacts": total > 0 or bool(builder_rows),
        "builderTableFound": bool(builder_rows),
        "items": items[:40],
        "summary": {
            "totalItems": total,
            "mappedItems": mapped,
            "unmappedIds": unmapped_ids[:20],
            "coveragePct": coverage_pct,
            "sourceFilesInDiff": len(source_paths),
            "testFilesInDiff": len(test_paths),
            "testNamesInDiff": all_test_names[:25],
        },
    }


def render_traceability_markdown(trace: dict) -> list[str]:
    """Render the Spec-to-Code Traceability Matrix as Markdown lines."""
    if not trace:
        return []
    items = trace.get("items", [])
    s = trace.get("summary", {})

    lines = ["", "## Spec-to-Code Traceability Matrix", ""]
    if not items:
        if s.get("testNamesInDiff"):
            tests_str = ", ".join(f"`{t}`" for t in s["testNamesInDiff"][:8])
            lines.append(
                f"_No `specs/<job-id>/spec.md` requirements or `tasks.md` items found; "
                f"diff includes `{s.get('sourceFilesInDiff', 0)}` source file(s) and tests: {tests_str}._"
            )
        else:
            lines.append("_No spec requirements, task IDs, or builder traceability table found._")
        return lines

    lines.append(
        f"- **Traceability Coverage**: **`{s.get('coveragePct', 0)}%`** "
        f"(`{s.get('mappedItems', 0)}/{s.get('totalItems', 0)}` items mapped to code/tests)"
    )
    unmapped = s.get("unmappedIds", [])
    if unmapped:
        lines.append("- **Unmapped IDs**: " + ", ".join(f"`{u}`" for u in unmapped))

    lines.extend(
        [
            "",
            "| ID | Status | Description | Modified Files | Proving Tests |",
            "|---|---|---|---|---|",
        ]
    )
    for it in items:
        st = it.get("status", "open")
        badge = "Done" if st == "done" else ("Mapped" if st == "mapped" else ("Unmapped" if st == "unmapped" else "Open"))
        files_col = ", ".join(f"`{f}`" for f in it.get("files", [])[:4]) or "—"
        tests_col = ", ".join(f"`{t}`" for t in it.get("tests", [])[:4]) or "—"
        desc = str(it.get("description", "")).replace("|", "\\|")
        lines.append(f"| `{it['id']}` | {badge} | {desc} | {files_col} | {tests_col} |")

    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze git diff blast-radius risk and auto-routed reviewer roles.")
    parser.add_argument("--target", default=".", help="Repository root.")
    parser.add_argument("--base-branch", help="Base branch ref (default: detected default branch).")
    parser.add_argument("--branch", default="HEAD", help="Target branch ref (default: HEAD).")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown summary instead of JSON.")
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    config = load_factory_config(target)
    git_info = detect_git_info(target)
    base = args.base_branch or git_info.get("defaultBranch") or "main"

    report = analyze_blast_radius(target, base, args.branch, config=config)
    if args.markdown:
        print("\n".join(render_blast_radius_markdown(report)).lstrip())
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
