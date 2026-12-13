#!/usr/bin/env python3
"""Bootstrap and inspect a Spec Kit-Powered Visual Software Factory in any repository.

Zero external dependencies (Python 3 standard library only).
Never overwrites existing repository files unless --force is explicitly passed.
Outputs a machine-readable JSON summary to stdout for any coding agent.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

MIN_PYTHON = (3, 9)
DEFAULT_ROLES = ["security", "ux", "ui", "code"]
DEFAULT_MAX_ROUNDS = 2
DEFAULT_WORKTREE_MODE = "auto"
DEFAULT_DELIVERY_MODE = "local"
DEFAULT_CONFLICT_PRECEDENCE = ["constitution", "security", "spec", "code", "ux", "ui"]

DEFAULT_PROFILES: dict[str, dict] = {
    "feature": {"roles": None, "maxRounds": None},
    "bugfix": {"roles": ["security", "code"], "maxRounds": 2},
    "refactor": {"roles": ["code", "security"], "maxRounds": 2},
    "quick": {"roles": ["code", "security"], "maxRounds": 1},
}

DEFAULT_BLAST_RADIUS: dict = {
    "enabled": True,
    "autoRouteRoles": True,
    "escalateOnCritical": True,
    "mediumThreshold": 25,
    "highThreshold": 50,
    "criticalThreshold": 75,
    "customRoleTriggers": {},
}

DEFAULT_VERIFICATION: dict = {
    "minDiffCoverage": None,
    "coverageReportPath": None,
    "requireCoverageReport": False,
    "requireBugfixTddEvidence": True,
    "requireAcSatisfaction": False,
}

DEFAULT_HOLDOUTS: dict = {
    "enabled": False,
    "path": "factory/holdouts",
    "command": None,
    "failOnMissing": False,
    "timeout": 120,
}

DEFAULT_MUTATION: dict = {
    "enabled": False,
    "command": None,
    "minDiffMutationScore": None,
    "maxMutants": 20,
    "timeoutPerMutant": 30,
}

DEFAULT_CONTEXT: dict = {
    "enabled": True,
    "budgetChars": 24000,
    "maxCallersPerFile": 5,
    "includeLessons": True,
}

DEFAULT_REVIEW_POLICY: dict = {
    "blindToBuildNarrative": False,
    "requireFalsificationHypotheses": False,
    "requireFalsificationOnHighRisk": True,
    "minFalsificationHypotheses": 2,
    "councilOnCritical": False,
}

DEFAULT_MODEL_POLICY: dict = {}

DEFAULT_ARCHITECTURE_RULES: dict = {
    "forbiddenImports": [],
    "forbiddenDependencies": [],
    "maxNewDependencies": None,
}

DEFAULT_GATES: dict = {
    "afterPlan": False,
    "afterTasks": False,
    "beforeMerge": False,
}

DEFAULT_PROMPT_REFINER: dict = {
    "enabled": True,
    "tracks": ["feature"],
    "requireUserConfirmation": True,
}

DEFAULT_BUDGETS: dict = {
    "maxTokensPerJob": None,
    "maxCostUsdPerJob": None,
    "warnAtPct": 80,
    "haltOnExceed": True,
}

DEFAULT_IMPECCABLE: dict = {
    "enabled": True,
    "autoScaffold": True,
    "contextFile": ".impeccable.md",
    "requireForUi": False,
    "onlyForFrontend": True,
}

DEFAULT_SUPERPOWERS: dict = {
    "enabled": True,
    "injectMode": "auto",
    "maxSkillChars": 4000,
    "requireInstalled": False,
    "roleSkills": {},
}

ALLOWED_SUPERPOWERS_INJECT_MODES = {"auto", "inline", "reference", "off"}

SUPERPOWERS_CORE_SKILLS: tuple[str, ...] = (
    "using-superpowers",
    "brainstorming",
    "writing-plans",
    "executing-plans",
    "subagent-driven-development",
    "dispatching-parallel-agents",
    "systematic-debugging",
    "test-driven-development",
    "requesting-code-review",
    "receiving-code-review",
    "verification-before-completion",
    "using-git-worktrees",
    "finishing-a-development-branch",
    "writing-skills",
    "diagnosing-superpowers",
)

DEFAULT_SUPERPOWERS_ROLE_SKILLS: dict[str, list[str]] = {
    "orchestrator": [
        "using-superpowers",
        "dispatching-parallel-agents",
        "using-git-worktrees",
        "finishing-a-development-branch",
    ],
    "prompt-refiner": ["brainstorming"],
    "spec-coordinator": ["writing-plans"],
    "bug-investigator": ["systematic-debugging"],
    "builder": [
        "test-driven-development",
        "executing-plans",
        "subagent-driven-development",
        "receiving-code-review",
        "verification-before-completion",
    ],
    "reviewer": [
        "requesting-code-review",
        "verification-before-completion",
    ],
    "approver": ["verification-before-completion"],
}

_NON_REVIEWER_CORE_ROLES = {
    "orchestrator",
    "prompt-refiner",
    "spec-coordinator",
    "bug-investigator",
    "builder",
    "approver",
}
_SAFE_SKILL_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SAFE_ROLE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

DEFAULT_PR_LOOP: dict = {
    "enabled": True,
    "maxCiFixRounds": 2,
    "autoSyncOnBehind": False,
    "fetchFailedLogs": True,
    "maxLogChars": 6000,
    "cli": "auto",
}

DEFAULT_SUPPLY_CHAIN: dict = {
    "enabled": False,
    "checkLockfileSync": True,
    "auditCommand": None,
    "failOnSeverity": "high",
    "failOnMissingTool": False,
    "timeout": 120,
}

DEFAULT_MIGRATIONS: dict = {
    "enabled": False,
    "paths": [],
    "strictLockChecks": False,
    "requireRollback": False,
    "dryRunCommand": None,
    "timeout": 120,
}

DEFAULT_CONTRACTS: dict = {
    "enabled": False,
    "paths": [],
    "allowBreaking": False,
    "command": None,
    "timeout": 120,
}

DEFAULT_DASHBOARD: dict = {
    "autoOpen": True,
    "host": "127.0.0.1",
    "port": 8000,
}

ALLOWED_DASHBOARD_HOSTS = {"127.0.0.1", "localhost", "::1"}

IMPECCABLE_INSTALL_CMD = "npx skills add pbakaus/impeccable"
IMPECCABLE_INIT_CMD = "/impeccable init"
SUPERPOWERS_INSTALL_CMD = "npx skills add obra/superpowers"

FACTORY_STATE_PREFIXES = (
    "factory/",
    ".specify/feature.json",
    ".impeccable.md",
)


def run_git(target: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(target),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.returncode, proc.stdout.strip()
    except FileNotFoundError:
        return 127, ""


def _parse_porcelain_path(line: str) -> str:
    """Extract normalized forward-slash path from a `git status --porcelain` line."""
    raw = line[3:].strip()
    if " -> " in raw:
        raw = raw.split(" -> ", 1)[1].strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    return raw.replace("\\", "/")


def _sanitize_repo_relative_file(target: Path, raw_path: str) -> str | None:
    """Validate and normalize a repo-relative file path, blocking traversal and absolute paths."""
    cleaned = raw_path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    if not cleaned or cleaned in (".", "..") or cleaned.endswith("/") or cleaned.startswith("/"):
        return None
    if re.match(r"^[A-Za-z]:", cleaned):
        return None
    parts = [p for p in cleaned.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None
    norm = "/".join(parts)
    try:
        resolved_target = target.resolve()
        resolved_path = (resolved_target / norm).resolve()
        if resolved_path == resolved_target or not resolved_path.is_relative_to(resolved_target):
            return None
    except (OSError, ValueError):
        return None
    return norm


def is_factory_state_path(rel_path: str, extra_paths: tuple[str, ...] | list[str] = ()) -> bool:
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    all_prefixes = (*FACTORY_STATE_PREFIXES, *(str(p).replace("\\", "/") for p in extra_paths if p))
    for prefix in all_prefixes:
        if prefix.endswith("/"):
            if norm.startswith(prefix):
                return True
        elif norm == prefix:
            return True
    return False


def resolve_job_profile(config: dict, job_type: str | None = "feature") -> dict:
    """Resolve effective reviewer roles and maxRounds for a job profile."""
    jtype = (job_type or "feature").strip().lower()
    profiles = config.get("profiles") or {}
    prof = profiles.get(jtype) if isinstance(profiles, dict) else None

    roles = list(config.get("roles") or DEFAULT_ROLES)
    max_rounds = int(config.get("maxRounds") or DEFAULT_MAX_ROUNDS)

    if isinstance(prof, dict):
        if isinstance(prof.get("roles"), list) and prof["roles"]:
            roles = [str(r).strip().lower() for r in prof["roles"] if str(r).strip()]
        if isinstance(prof.get("maxRounds"), int) and prof["maxRounds"] >= 1:
            max_rounds = prof["maxRounds"]

    return {"jobType": jtype, "roles": roles, "maxRounds": max_rounds}


def resolve_model_for_role(config: dict, role: str) -> str | None:
    """Resolve optional model hint for a role (supports both 'security' and 'reviewer-security')."""
    policy = config.get("modelPolicy")
    if not isinstance(policy, dict) or not role:
        return None
    norm = role.strip().lower()
    if norm in policy:
        return policy[norm]
    if norm.startswith("reviewer-"):
        short = norm[len("reviewer-") :]
        if short in policy:
            return policy[short]
    else:
        prefixed = f"reviewer-{norm}"
        if prefixed in policy:
            return policy[prefixed]
    return None


def resolve_superpowers_for_role(config: dict, role: str) -> list[str]:
    """Resolve effective Superpowers skill slugs for any SpecForge role."""
    sp_cfg = config.get("superpowers") if isinstance(config.get("superpowers"), dict) else DEFAULT_SUPERPOWERS
    if not bool(sp_cfg.get("enabled", True)) or not role:
        return []
    norm = role.strip().lower()
    if not norm:
        return []

    overrides = sp_cfg.get("roleSkills") if isinstance(sp_cfg.get("roleSkills"), dict) else {}
    is_reviewer = norm.startswith("reviewer-") or norm not in _NON_REVIEWER_CORE_ROLES

    # 1. Exact override key
    if norm in overrides and isinstance(overrides[norm], list):
        return list(overrides[norm])
    # 2. Reviewer short / prefixed alias
    if norm.startswith("reviewer-"):
        short = norm[len("reviewer-") :]
        if short in overrides and isinstance(overrides[short], list):
            return list(overrides[short])
    elif is_reviewer:
        prefixed = f"reviewer-{norm}"
        if prefixed in overrides and isinstance(overrides[prefixed], list):
            return list(overrides[prefixed])
    # 3. Generic reviewer override
    if is_reviewer and "reviewer" in overrides and isinstance(overrides["reviewer"], list):
        return list(overrides["reviewer"])

    # 4. Canonical defaults
    if norm in DEFAULT_SUPERPOWERS_ROLE_SKILLS:
        return list(DEFAULT_SUPERPOWERS_ROLE_SKILLS[norm])
    if is_reviewer:
        return list(DEFAULT_SUPERPOWERS_ROLE_SKILLS["reviewer"])
    return []


def load_factory_config(target: Path) -> dict:
    """Load optional factory/config.json with safe defaults and explicit error reporting."""
    config_path = target / "factory" / "config.json"
    roles = list(DEFAULT_ROLES)
    max_rounds = DEFAULT_MAX_ROUNDS
    worktree_mode = DEFAULT_WORKTREE_MODE
    delivery_mode = DEFAULT_DELIVERY_MODE
    precedence = list(DEFAULT_CONFLICT_PRECEDENCE)
    checks: dict[str, str] = {}
    protected_paths: list[str] = []
    profiles: dict[str, dict] = {
        k: {"roles": list(v["roles"]) if v["roles"] is not None else None, "maxRounds": v["maxRounds"]}
        for k, v in DEFAULT_PROFILES.items()
    }
    blast_radius: dict = {
        **DEFAULT_BLAST_RADIUS,
        "customRoleTriggers": {},
    }
    verification: dict = dict(DEFAULT_VERIFICATION)
    architecture_rules: dict = {
        "forbiddenImports": [],
        "forbiddenDependencies": [],
        "maxNewDependencies": None,
    }
    runtime_checks: dict = {}
    gates: dict = dict(DEFAULT_GATES)
    prompt_refiner: dict = {
        "enabled": DEFAULT_PROMPT_REFINER["enabled"],
        "tracks": list(DEFAULT_PROMPT_REFINER["tracks"]),
        "requireUserConfirmation": DEFAULT_PROMPT_REFINER["requireUserConfirmation"],
    }
    budgets: dict = dict(DEFAULT_BUDGETS)
    impeccable: dict = dict(DEFAULT_IMPECCABLE)
    superpowers: dict = {
        "enabled": DEFAULT_SUPERPOWERS["enabled"],
        "injectMode": DEFAULT_SUPERPOWERS["injectMode"],
        "maxSkillChars": DEFAULT_SUPERPOWERS["maxSkillChars"],
        "requireInstalled": DEFAULT_SUPERPOWERS["requireInstalled"],
        "roleSkills": {},
    }
    holdouts: dict = dict(DEFAULT_HOLDOUTS)
    mutation: dict = dict(DEFAULT_MUTATION)
    context_cfg: dict = dict(DEFAULT_CONTEXT)
    review_policy: dict = dict(DEFAULT_REVIEW_POLICY)
    model_policy: dict[str, str] = dict(DEFAULT_MODEL_POLICY)
    pr_loop: dict = dict(DEFAULT_PR_LOOP)
    supply_chain: dict = dict(DEFAULT_SUPPLY_CHAIN)
    migrations: dict = {**DEFAULT_MIGRATIONS, "paths": []}
    contracts: dict = {**DEFAULT_CONTRACTS, "paths": []}
    dashboard: dict = dict(DEFAULT_DASHBOARD)
    source = "defaults"
    warning: str | None = None

    if config_path.is_file():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                warning = f"Invalid config in {config_path}: expected a JSON object; using defaults."
            else:
                source = str(config_path)
                raw_roles = raw.get("roles")
                if isinstance(raw_roles, list) and raw_roles and all(
                    isinstance(r, str) and r.strip() for r in raw_roles
                ):
                    roles = [r.strip().lower() for r in raw_roles]
                raw_max = raw.get("maxRounds")
                if isinstance(raw_max, int) and not isinstance(raw_max, bool) and raw_max >= 1:
                    max_rounds = raw_max
                raw_wt = raw.get("worktreeMode")
                if raw_wt in ("auto", "always", "never"):
                    worktree_mode = raw_wt
                raw_dm = raw.get("deliveryMode")
                if raw_dm in ("local", "pr"):
                    delivery_mode = raw_dm
                raw_prec = raw.get("conflictPrecedence")
                if isinstance(raw_prec, list) and raw_prec and all(isinstance(p, str) for p in raw_prec):
                    precedence = [p.strip().lower() for p in raw_prec]
                raw_checks = raw.get("checks")
                if isinstance(raw_checks, dict):
                    for k, v in raw_checks.items():
                        if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip():
                            checks[k.strip().lower()] = v.strip()
                raw_prot = raw.get("protectedPaths")
                if isinstance(raw_prot, list):
                    protected_paths = [
                        p.strip().replace("\\", "/")
                        for p in raw_prot
                        if isinstance(p, str) and p.strip()
                    ]
                raw_profiles = raw.get("profiles")
                if isinstance(raw_profiles, dict):
                    for p_name, p_val in raw_profiles.items():
                        if not isinstance(p_name, str) or not isinstance(p_val, dict):
                            continue
                        key = p_name.strip().lower()
                        entry = dict(profiles.get(key, {"roles": None, "maxRounds": None}))
                        if isinstance(p_val.get("roles"), list) and p_val["roles"] and all(
                            isinstance(r, str) and r.strip() for r in p_val["roles"]
                        ):
                            entry["roles"] = [r.strip().lower() for r in p_val["roles"]]
                        if (
                            isinstance(p_val.get("maxRounds"), int)
                            and not isinstance(p_val.get("maxRounds"), bool)
                            and p_val["maxRounds"] >= 1
                        ):
                            entry["maxRounds"] = p_val["maxRounds"]
                        profiles[key] = entry
                raw_br = raw.get("blastRadius")
                if isinstance(raw_br, dict):
                    for bool_key in ("enabled", "autoRouteRoles", "escalateOnCritical"):
                        if isinstance(raw_br.get(bool_key), bool):
                            blast_radius[bool_key] = raw_br[bool_key]
                    for int_key in ("mediumThreshold", "highThreshold", "criticalThreshold"):
                        val = raw_br.get(int_key)
                        if isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 100:
                            blast_radius[int_key] = val
                    raw_triggers = raw_br.get("customRoleTriggers")
                    if isinstance(raw_triggers, dict):
                        custom_triggers: dict[str, list[str]] = {}
                        for role_name, pats in raw_triggers.items():
                            if isinstance(role_name, str) and role_name.strip() and isinstance(pats, list):
                                clean_pats = [
                                    p.strip().replace("\\", "/")
                                    for p in pats
                                    if isinstance(p, str) and p.strip()
                                ]
                                if clean_pats:
                                    custom_triggers[role_name.strip().lower()] = clean_pats
                        blast_radius["customRoleTriggers"] = custom_triggers
                raw_ver = raw.get("verification")
                if isinstance(raw_ver, dict):
                    mc = raw_ver.get("minDiffCoverage")
                    if isinstance(mc, (int, float)) and not isinstance(mc, bool) and 0 <= mc <= 100:
                        verification["minDiffCoverage"] = mc
                    cp = raw_ver.get("coverageReportPath")
                    if isinstance(cp, str) and cp.strip():
                        verification["coverageReportPath"] = cp.strip().replace("\\", "/")
                    for bkey in ("requireCoverageReport", "requireBugfixTddEvidence", "requireAcSatisfaction"):
                        if isinstance(raw_ver.get(bkey), bool):
                            verification[bkey] = raw_ver[bkey]
                raw_arch = raw.get("architectureRules")
                if isinstance(raw_arch, dict):
                    raw_fi = raw_arch.get("forbiddenImports")
                    if isinstance(raw_fi, list):
                        clean_fi = []
                        for item in raw_fi:
                            if isinstance(item, dict) and isinstance(item.get("from"), str) and isinstance(item.get("disallow"), list):
                                dis = [str(d).strip() for d in item["disallow"] if isinstance(d, str) and d.strip()]
                                if item["from"].strip() and dis:
                                    entry = {"from": item["from"].strip().replace("\\", "/"), "disallow": dis}
                                    if isinstance(item.get("reason"), str) and item["reason"].strip():
                                        entry["reason"] = item["reason"].strip()
                                    clean_fi.append(entry)
                        architecture_rules["forbiddenImports"] = clean_fi
                    raw_fd = raw_arch.get("forbiddenDependencies")
                    if isinstance(raw_fd, list):
                        architecture_rules["forbiddenDependencies"] = [
                            d.strip() for d in raw_fd if isinstance(d, str) and d.strip()
                        ]
                    mnd = raw_arch.get("maxNewDependencies")
                    if isinstance(mnd, int) and not isinstance(mnd, bool) and mnd >= 0:
                        architecture_rules["maxNewDependencies"] = mnd
                raw_rt = raw.get("runtimeChecks")
                if isinstance(raw_rt, dict):
                    for k, v in raw_rt.items():
                        if isinstance(k, str) and k.strip():
                            if isinstance(v, str) and v.strip():
                                runtime_checks[k.strip().lower()] = v.strip()
                            elif isinstance(v, dict) and (v.get("command") or v.get("url")):
                                runtime_checks[k.strip().lower()] = dict(v)
                raw_gates = raw.get("gates")
                if isinstance(raw_gates, dict):
                    for gkey in ("afterPlan", "afterTasks", "beforeMerge"):
                        if isinstance(raw_gates.get(gkey), bool):
                            gates[gkey] = raw_gates[gkey]
                raw_pref = raw.get("promptRefiner")
                if isinstance(raw_pref, dict):
                    for bkey in ("enabled", "requireUserConfirmation"):
                        if isinstance(raw_pref.get(bkey), bool):
                            prompt_refiner[bkey] = raw_pref[bkey]
                    raw_tracks = raw_pref.get("tracks")
                    if isinstance(raw_tracks, list):
                        valid_tracks = {"feature", "bugfix", "refactor", "quick"}
                        clean_tracks = [
                            t.strip().lower()
                            for t in raw_tracks
                            if isinstance(t, str) and t.strip().lower() in valid_tracks
                        ]
                        if clean_tracks:
                            prompt_refiner["tracks"] = list(dict.fromkeys(clean_tracks))
                raw_budgets = raw.get("budgets")
                if isinstance(raw_budgets, dict):
                    mt = raw_budgets.get("maxTokensPerJob")
                    if isinstance(mt, int) and not isinstance(mt, bool) and mt > 0:
                        budgets["maxTokensPerJob"] = mt
                    mc = raw_budgets.get("maxCostUsdPerJob")
                    if isinstance(mc, (int, float)) and not isinstance(mc, bool) and mc > 0:
                        budgets["maxCostUsdPerJob"] = round(float(mc), 4)
                    wp = raw_budgets.get("warnAtPct")
                    if isinstance(wp, int) and not isinstance(wp, bool) and 1 <= wp <= 100:
                        budgets["warnAtPct"] = wp
                    if isinstance(raw_budgets.get("haltOnExceed"), bool):
                        budgets["haltOnExceed"] = raw_budgets["haltOnExceed"]
                raw_imp = raw.get("impeccable")
                if isinstance(raw_imp, dict):
                    for bkey in ("enabled", "autoScaffold", "requireForUi", "onlyForFrontend"):
                        if isinstance(raw_imp.get(bkey), bool):
                            impeccable[bkey] = raw_imp[bkey]
                    cf = raw_imp.get("contextFile")
                    if isinstance(cf, str) and cf.strip():
                        safe_cf = _sanitize_repo_relative_file(target, cf)
                        if safe_cf is not None:
                            impeccable["contextFile"] = safe_cf
                        else:
                            warning = (
                                f"Invalid impeccable.contextFile {cf!r} in {config_path}: "
                                "must be a repo-relative file path; falling back to '.impeccable.md'."
                            )
                raw_sp = raw.get("superpowers")
                if isinstance(raw_sp, dict):
                    for bkey in ("enabled", "requireInstalled"):
                        if isinstance(raw_sp.get(bkey), bool):
                            superpowers[bkey] = raw_sp[bkey]
                    imode = raw_sp.get("injectMode")
                    if isinstance(imode, str) and imode.strip().lower() in ALLOWED_SUPERPOWERS_INJECT_MODES:
                        superpowers["injectMode"] = imode.strip().lower()
                    msc = raw_sp.get("maxSkillChars")
                    if isinstance(msc, int) and not isinstance(msc, bool) and 500 <= msc <= 20000:
                        superpowers["maxSkillChars"] = msc
                    raw_rs = raw_sp.get("roleSkills")
                    if isinstance(raw_rs, dict):
                        clean_rs: dict[str, list[str]] = {}
                        for r_key, r_vals in raw_rs.items():
                            if not isinstance(r_key, str) or not isinstance(r_vals, list):
                                continue
                            rk = r_key.strip().lower()
                            if not _SAFE_ROLE_KEY_RE.fullmatch(rk):
                                continue
                            clean_slugs: list[str] = []
                            for slug in r_vals:
                                if not isinstance(slug, str):
                                    continue
                                s = slug.strip().lower()
                                if _SAFE_SKILL_SLUG_RE.fullmatch(s) and s not in clean_slugs:
                                    clean_slugs.append(s)
                            clean_rs[rk] = clean_slugs
                        superpowers["roleSkills"] = clean_rs
                raw_holdouts = raw.get("holdouts")
                if isinstance(raw_holdouts, dict):
                    for bkey in ("enabled", "failOnMissing"):
                        if isinstance(raw_holdouts.get(bkey), bool):
                            holdouts[bkey] = raw_holdouts[bkey]
                    hp = raw_holdouts.get("path")
                    if isinstance(hp, str) and hp.strip():
                        holdouts["path"] = hp.strip().replace("\\", "/")
                    hc = raw_holdouts.get("command")
                    if isinstance(hc, str) and hc.strip():
                        holdouts["command"] = hc.strip()
                    ht = raw_holdouts.get("timeout")
                    if isinstance(ht, int) and not isinstance(ht, bool) and ht >= 1:
                        holdouts["timeout"] = ht
                raw_mut = raw.get("mutation")
                if isinstance(raw_mut, dict):
                    if isinstance(raw_mut.get("enabled"), bool):
                        mutation["enabled"] = raw_mut["enabled"]
                    mc_cmd = raw_mut.get("command")
                    if isinstance(mc_cmd, str) and mc_cmd.strip():
                        mutation["command"] = mc_cmd.strip()
                    ms = raw_mut.get("minDiffMutationScore")
                    if isinstance(ms, (int, float)) and not isinstance(ms, bool) and 0 <= ms <= 100:
                        mutation["minDiffMutationScore"] = float(ms)
                    mm = raw_mut.get("maxMutants")
                    if isinstance(mm, int) and not isinstance(mm, bool) and mm >= 1:
                        mutation["maxMutants"] = mm
                    mt = raw_mut.get("timeoutPerMutant")
                    if isinstance(mt, int) and not isinstance(mt, bool) and mt >= 1:
                        mutation["timeoutPerMutant"] = mt
                raw_ctx = raw.get("context")
                if isinstance(raw_ctx, dict):
                    for bkey in ("enabled", "includeLessons"):
                        if isinstance(raw_ctx.get(bkey), bool):
                            context_cfg[bkey] = raw_ctx[bkey]
                    bc = raw_ctx.get("budgetChars")
                    if isinstance(bc, int) and not isinstance(bc, bool) and bc >= 1000:
                        context_cfg["budgetChars"] = bc
                    mcf = raw_ctx.get("maxCallersPerFile")
                    if isinstance(mcf, int) and not isinstance(mcf, bool) and mcf >= 0:
                        context_cfg["maxCallersPerFile"] = mcf
                raw_rp = raw.get("reviewPolicy")
                if isinstance(raw_rp, dict):
                    for bkey in (
                        "blindToBuildNarrative",
                        "requireFalsificationHypotheses",
                        "requireFalsificationOnHighRisk",
                        "councilOnCritical",
                    ):
                        if isinstance(raw_rp.get(bkey), bool):
                            review_policy[bkey] = raw_rp[bkey]
                    mfh = raw_rp.get("minFalsificationHypotheses")
                    if isinstance(mfh, int) and not isinstance(mfh, bool) and mfh >= 1:
                        review_policy["minFalsificationHypotheses"] = mfh
                raw_mp = raw.get("modelPolicy")
                if isinstance(raw_mp, dict):
                    for k, v in raw_mp.items():
                        if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip():
                            model_policy[k.strip().lower()] = v.strip()
                raw_pr = raw.get("prLoop")
                if isinstance(raw_pr, dict):
                    for bkey in ("enabled", "autoSyncOnBehind", "fetchFailedLogs"):
                        if isinstance(raw_pr.get(bkey), bool):
                            pr_loop[bkey] = raw_pr[bkey]
                    mcf_pr = raw_pr.get("maxCiFixRounds")
                    if isinstance(mcf_pr, int) and not isinstance(mcf_pr, bool) and mcf_pr >= 0:
                        pr_loop["maxCiFixRounds"] = mcf_pr
                    mlc = raw_pr.get("maxLogChars")
                    if isinstance(mlc, int) and not isinstance(mlc, bool) and mlc >= 500:
                        pr_loop["maxLogChars"] = mlc
                    cli_pref = raw_pr.get("cli")
                    if isinstance(cli_pref, str) and cli_pref.strip().lower() in ("auto", "gh", "glab"):
                        pr_loop["cli"] = cli_pref.strip().lower()
                raw_sc = raw.get("supplyChain")
                if isinstance(raw_sc, dict):
                    for bkey in ("enabled", "checkLockfileSync", "failOnMissingTool"):
                        if isinstance(raw_sc.get(bkey), bool):
                            supply_chain[bkey] = raw_sc[bkey]
                    ac = raw_sc.get("auditCommand")
                    if isinstance(ac, str) and ac.strip():
                        supply_chain["auditCommand"] = ac.strip()
                    sev = raw_sc.get("failOnSeverity")
                    if isinstance(sev, str) and sev.strip().lower() in ("low", "moderate", "medium", "high", "critical"):
                        supply_chain["failOnSeverity"] = sev.strip().lower()
                    sct = raw_sc.get("timeout")
                    if isinstance(sct, int) and not isinstance(sct, bool) and sct >= 1:
                        supply_chain["timeout"] = sct
                raw_mig = raw.get("migrations")
                if isinstance(raw_mig, dict):
                    for bkey in ("enabled", "strictLockChecks", "requireRollback"):
                        if isinstance(raw_mig.get(bkey), bool):
                            migrations[bkey] = raw_mig[bkey]
                    mp = raw_mig.get("paths")
                    if isinstance(mp, list):
                        migrations["paths"] = [p.strip().replace("\\", "/") for p in mp if isinstance(p, str) and p.strip()]
                    drc = raw_mig.get("dryRunCommand")
                    if isinstance(drc, str) and drc.strip():
                        migrations["dryRunCommand"] = drc.strip()
                    mt_mig = raw_mig.get("timeout")
                    if isinstance(mt_mig, int) and not isinstance(mt_mig, bool) and mt_mig >= 1:
                        migrations["timeout"] = mt_mig
                raw_con = raw.get("contracts")
                if isinstance(raw_con, dict):
                    for bkey in ("enabled", "allowBreaking"):
                        if isinstance(raw_con.get(bkey), bool):
                            contracts[bkey] = raw_con[bkey]
                    cp = raw_con.get("paths")
                    if isinstance(cp, list):
                        contracts["paths"] = [p.strip().replace("\\", "/") for p in cp if isinstance(p, str) and p.strip()]
                    cc = raw_con.get("command")
                    if isinstance(cc, str) and cc.strip():
                        contracts["command"] = cc.strip()
                    ct = raw_con.get("timeout")
                    if isinstance(ct, int) and not isinstance(ct, bool) and ct >= 1:
                        contracts["timeout"] = ct
                raw_dash = raw.get("dashboard")
                if isinstance(raw_dash, dict):
                    if isinstance(raw_dash.get("autoOpen"), bool):
                        dashboard["autoOpen"] = raw_dash["autoOpen"]
                    dh = raw_dash.get("host")
                    if isinstance(dh, str) and dh.strip() in ALLOWED_DASHBOARD_HOSTS:
                        dashboard["host"] = dh.strip()
                    dp = raw_dash.get("port")
                    if isinstance(dp, int) and not isinstance(dp, bool) and (dp == 0 or 1024 <= dp <= 65535):
                        dashboard["port"] = dp
        except json.JSONDecodeError as exc:
            warning = f"Invalid JSON in {config_path}: {exc}; falling back to defaults."
        except OSError as exc:
            warning = f"Could not read {config_path}: {exc}; falling back to defaults."

    return {
        "source": source,
        "warning": warning,
        "roles": roles,
        "maxRounds": max_rounds,
        "worktreeMode": worktree_mode,
        "deliveryMode": delivery_mode,
        "conflictPrecedence": precedence,
        "checks": checks,
        "protectedPaths": protected_paths,
        "profiles": profiles,
        "blastRadius": blast_radius,
        "verification": verification,
        "architectureRules": architecture_rules,
        "runtimeChecks": runtime_checks,
        "gates": gates,
        "promptRefiner": prompt_refiner,
        "budgets": budgets,
        "impeccable": impeccable,
        "superpowers": superpowers,
        "holdouts": holdouts,
        "mutation": mutation,
        "context": context_cfg,
        "reviewPolicy": review_policy,
        "modelPolicy": model_policy,
        "prLoop": pr_loop,
        "supplyChain": supply_chain,
        "migrations": migrations,
        "contracts": contracts,
        "dashboard": dashboard,
    }


def detect_git_info(target: Path, extra_factory_paths: tuple[str, ...] | list[str] = ()) -> dict:
    rc, inside = run_git(target, "rev-parse", "--is-inside-work-tree")
    if rc != 0 or inside.lower() != "true":
        return {
            "isRepo": False,
            "hasCommits": False,
            "defaultBranch": None,
            "defaultBranchWarning": "Target directory is not a Git repository.",
            "currentBranch": None,
            "dirty": False,
            "dirtyUserFiles": [],
            "dirtyFactoryFiles": [],
            "hasFactoryChanges": False,
        }

    has_commits = run_git(target, "rev-parse", "--verify", "HEAD")[0] == 0
    _, current_branch = run_git(target, "branch", "--show-current")

    proc = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=str(target),
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_user_files: list[str] = []
    dirty_factory_files: list[str] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        rel = _parse_porcelain_path(line)
        if is_factory_state_path(rel, extra_paths=extra_factory_paths):
            dirty_factory_files.append(rel)
        else:
            dirty_user_files.append(rel)

    default_branch = None
    rc_origin, origin_head = run_git(
        target, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"
    )
    if rc_origin == 0 and origin_head:
        default_branch = origin_head.split("/", 1)[-1]
    elif run_git(target, "show-ref", "--verify", "--quiet", "refs/heads/main")[0] == 0:
        default_branch = "main"
    elif run_git(target, "show-ref", "--verify", "--quiet", "refs/heads/master")[0] == 0:
        default_branch = "master"
    elif current_branch and not current_branch.startswith("factory/"):
        default_branch = current_branch

    warning = None
    if default_branch is None:
        warning = (
            "Could not determine default branch (detached HEAD or no main/master/origin HEAD). "
            "Checkout or create a base branch before starting a factory job."
        )

    return {
        "isRepo": True,
        "hasCommits": has_commits,
        "defaultBranch": default_branch,
        "defaultBranchWarning": warning,
        "currentBranch": current_branch or None,
        "dirty": bool(dirty_user_files),
        "dirtyUserFiles": dirty_user_files,
        "dirtyFactoryFiles": dirty_factory_files,
        "hasFactoryChanges": bool(dirty_factory_files),
    }


def detect_speckit_info(target: Path) -> dict:
    specify_dir = target / ".specify"
    if not specify_dir.is_dir():
        return {
            "installed": False,
            "version": None,
            "integration": None,
            "invokeSeparator": "-",
            "scriptType": None,
            "constitutionExists": False,
            "setupHint": "specify init --here --integration <agent>",
        }

    version = None
    integration = None
    invoke_sep = "-"
    script_type = None

    integ_path = specify_dir / "integration.json"
    if integ_path.is_file():
        try:
            data = json.loads(integ_path.read_text(encoding="utf-8-sig"))
            version = data.get("version")
            integration = data.get("default_integration") or data.get("integration")
            settings = (data.get("integration_settings") or {}).get(integration or "", {})
            invoke_sep = settings.get("invoke_separator", "-")
            script_type = settings.get("script")
        except (OSError, json.JSONDecodeError):
            pass

    if not script_type:
        scripts_dir = specify_dir / "scripts"
        if (scripts_dir / "powershell").is_dir():
            script_type = "ps"
        elif (scripts_dir / "bash").is_dir():
            script_type = "sh"
        elif (scripts_dir / "python").is_dir():
            script_type = "py"

    prefix = f"/speckit{invoke_sep}"
    return {
        "installed": True,
        "version": version,
        "integration": integration,
        "invokeSeparator": invoke_sep,
        "scriptType": script_type,
        "commands": {
            "specify": f"{prefix}specify",
            "clarify": f"{prefix}clarify",
            "plan": f"{prefix}plan",
            "checklist": f"{prefix}checklist",
            "tasks": f"{prefix}tasks",
            "analyze": f"{prefix}analyze",
            "implement": f"{prefix}implement",
        },
        "constitutionExists": (specify_dir / "memory" / "constitution.md").is_file(),
    }


def detect_project_checks(target: Path) -> dict:
    """Auto-discover repository technology stack and runnable lint/typecheck/test/build commands."""
    stacks: list[str] = []
    checks: dict[str, str] = {}

    pkg_path = target / "package.json"
    if pkg_path.is_file():
        stacks.append("node")
        if (target / "tsconfig.json").is_file():
            stacks.append("typescript")
        runner = "npm run"
        if (target / "pnpm-lock.yaml").is_file():
            runner = "pnpm"
        elif (target / "yarn.lock").is_file():
            runner = "yarn"
        elif (target / "bun.lockb").is_file() or (target / "bun.lock").is_file():
            runner = "bun run"
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8-sig"))
            scripts = pkg.get("scripts") if isinstance(pkg, dict) else None
            if isinstance(scripts, dict):
                if "lint" in scripts:
                    checks.setdefault("lint", f"{runner} lint")
                for tc_key in ("typecheck", "type-check", "check-types"):
                    if tc_key in scripts:
                        checks.setdefault("typecheck", f"{runner} {tc_key}")
                        break
                if "test" in scripts and "no test specified" not in str(scripts["test"]).lower():
                    checks.setdefault("test", f"{runner} test")
                if "build" in scripts:
                    checks.setdefault("build", f"{runner} build")
        except (OSError, json.JSONDecodeError):
            pass

    pyproject = target / "pyproject.toml"
    has_python = (
        pyproject.is_file()
        or (target / "requirements.txt").is_file()
        or (target / "setup.py").is_file()
        or any((target / "tests").glob("test_*.py")) if (target / "tests").is_dir() else False
    )
    if has_python:
        stacks.append("python")
        py_text = ""
        if pyproject.is_file():
            try:
                py_text = pyproject.read_text(encoding="utf-8-sig")
            except OSError:
                py_text = ""
        if "pytest" in py_text.lower() or (target / "pytest.ini").is_file() or (target / "conftest.py").is_file():
            checks.setdefault("test", "pytest")
        elif (target / "tests").is_dir():
            checks.setdefault("test", "python -m unittest discover -s tests -v")
        if "ruff" in py_text.lower() or (target / "ruff.toml").is_file():
            checks.setdefault("lint", "ruff check .")
        if "mypy" in py_text.lower() or (target / "mypy.ini").is_file():
            checks.setdefault("typecheck", "mypy .")

    if (target / "go.mod").is_file():
        stacks.append("go")
        checks.setdefault("test", "go test ./...")
        checks.setdefault("lint", "go vet ./...")
        checks.setdefault("build", "go build ./...")

    if (target / "Cargo.toml").is_file():
        stacks.append("rust")
        checks.setdefault("test", "cargo test")
        checks.setdefault("lint", "cargo clippy --all-targets")
        checks.setdefault("build", "cargo build")

    return {"detectedStacks": stacks, "detectedChecks": checks}


_FRONTEND_WEB_DEPS = {
    "react",
    "react-dom",
    "next",
    "vue",
    "nuxt",
    "svelte",
    "@sveltejs/kit",
    "@angular/core",
    "astro",
    "solid-js",
    "vite",
    "tailwindcss",
    "@remix-run/react",
    "gatsby",
    "preact",
    "lit",
    "htmx.org",
    "@builder.io/qwik",
}
_FRONTEND_MOBILE_DEPS = {
    "react-native",
    "expo",
    "@capacitor/core",
    "@ionic/react",
    "@ionic/vue",
    "@ionic/angular",
    "@nativescript/core",
}
_FRONTEND_DESKTOP_DEPS = {
    "electron",
    "@tauri-apps/api",
    "@tauri-apps/cli",
    "neutralinojs",
}
_FRONTEND_WEB_FILES = (
    "next.config.js",
    "next.config.mjs",
    "next.config.ts",
    "vite.config.ts",
    "vite.config.js",
    "vite.config.mjs",
    "nuxt.config.ts",
    "nuxt.config.js",
    "svelte.config.js",
    "angular.json",
    "astro.config.mjs",
    "astro.config.ts",
    "tailwind.config.js",
    "tailwind.config.ts",
    "index.html",
    "public/index.html",
    "src/App.tsx",
    "src/App.jsx",
    "src/App.vue",
    "src/App.svelte",
    "app/layout.tsx",
    "src/app/layout.tsx",
)
_FRONTEND_SKIP_DIRS = {
    ".git",
    "node_modules",
    "factory",
    ".specify",
    "dist",
    "build",
    ".next",
    "vendor",
    "__pycache__",
}


def detect_frontend_info(target: Path) -> dict:
    """Detect whether the repository contains a frontend/UI surface (web, mobile, or desktop)."""
    candidates: list[tuple[Path, str]] = [(target, "")]
    for sub in ("frontend", "web", "client", "mobile", "app", "ui", "desktop"):
        sub_dir = target / sub
        try:
            if sub_dir.is_dir():
                candidates.append((sub_dir, f"{sub}/"))
        except OSError:
            continue
    for container in ("apps", "packages", "clients"):
        container_dir = target / container
        try:
            if not container_dir.is_dir():
                continue
            for child in sorted(container_dir.iterdir()):
                if child.name in _FRONTEND_SKIP_DIRS or child.name.startswith("."):
                    continue
                if child.is_dir():
                    candidates.append((child, f"{container}/{child.name}/"))
        except OSError:
            continue

    kinds_order = ("web", "mobile", "desktop")
    found_kinds: set[str] = set()
    signals: list[str] = []

    def add_signal(kind: str, label: str) -> None:
        found_kinds.add(kind)
        if label not in signals and len(signals) < 20:
            signals.append(label)

    for base_dir, prefix in candidates:
        # 1. package.json dependencies
        pkg_path = base_dir / "package.json"
        if pkg_path.is_file():
            try:
                pkg = json.loads(pkg_path.read_text(encoding="utf-8-sig"))
                if isinstance(pkg, dict):
                    all_deps: set[str] = set()
                    for dep_key in ("dependencies", "devDependencies", "peerDependencies"):
                        section = pkg.get(dep_key)
                        if isinstance(section, dict):
                            all_deps.update(str(k) for k in section.keys())
                    for dep in sorted(all_deps & _FRONTEND_WEB_DEPS):
                        add_signal("web", f"{prefix}package.json:{dep}")
                    for dep in sorted(all_deps & _FRONTEND_MOBILE_DEPS):
                        add_signal("mobile", f"{prefix}package.json:{dep}")
                    for dep in sorted(all_deps & _FRONTEND_DESKTOP_DEPS):
                        add_signal("desktop", f"{prefix}package.json:{dep}")
            except (OSError, json.JSONDecodeError):
                pass

        # 2. Web config / entrypoint files
        for rel in _FRONTEND_WEB_FILES:
            try:
                if (base_dir / rel).is_file():
                    add_signal("web", f"{prefix}{rel}")
            except OSError:
                continue

        # 3. Mobile signals (Flutter, Expo, Android, iOS)
        pubspec = base_dir / "pubspec.yaml"
        if pubspec.is_file():
            try:
                if "flutter:" in pubspec.read_text(encoding="utf-8-sig", errors="replace"):
                    add_signal("mobile", f"{prefix}pubspec.yaml:flutter")
            except OSError:
                pass

        for manifest_rel in (
            "android/app/src/main/AndroidManifest.xml",
            "app/src/main/AndroidManifest.xml",
            "AndroidManifest.xml",
        ):
            try:
                if (base_dir / manifest_rel).is_file():
                    add_signal("mobile", f"{prefix}{manifest_rel}")
            except OSError:
                continue

        for ios_dir, ios_prefix in ((base_dir, prefix), (base_dir / "ios", f"{prefix}ios/")):
            try:
                if ios_dir.is_dir():
                    for item in sorted(ios_dir.iterdir()):
                        if item.name.endswith((".xcodeproj", ".xcworkspace")):
                            add_signal("mobile", f"{ios_prefix}{item.name}")
                            break
            except OSError:
                continue

        # 4. Desktop GUI signals (Tauri)
        for tauri_rel in ("src-tauri/tauri.conf.json", "tauri.conf.json"):
            try:
                if (base_dir / tauri_rel).is_file():
                    add_signal("desktop", f"{prefix}{tauri_rel}")
            except OSError:
                continue

    ordered_kinds = [k for k in kinds_order if k in found_kinds]
    return {
        "detected": bool(signals),
        "kinds": ordered_kinds,
        "signals": signals,
    }


def detect_impeccable_info(
    target: Path,
    config_info: dict,
    home_dir: Path | None = None,
    frontend_info: dict | None = None,
    force_impeccable: bool = False,
) -> dict:
    """Detect Impeccable UI/UX skill installation and project design context files."""
    imp_cfg = config_info.get("impeccable") or DEFAULT_IMPECCABLE
    enabled = bool(imp_cfg.get("enabled", True))
    only_for_frontend = bool(imp_cfg.get("onlyForFrontend", True))
    if frontend_info is None:
        frontend_info = detect_frontend_info(target)
    frontend_detected = bool(frontend_info.get("detected"))
    applicable = bool(enabled and (force_impeccable or not only_for_frontend or frontend_detected))
    context_file = str(imp_cfg.get("contextFile") or ".impeccable.md").strip().replace("\\", "/")

    repo_skill_candidates = (
        ".claude/skills/impeccable",
        ".agents/skills/impeccable",
        ".cursor/skills/impeccable",
        ".gemini/skills/impeccable",
        "skills/impeccable",
    )
    skill_locations: list[str] = []
    for rel in repo_skill_candidates:
        candidate = target / rel
        try:
            if candidate.is_dir() or (candidate / "SKILL.md").is_file():
                skill_locations.append(rel)
        except OSError:
            continue

    home: Path | None = home_dir
    if home is None:
        try:
            home = Path.home()
        except (OSError, RuntimeError):
            home = None
    home_skill_candidates = (
        ".claude/skills/impeccable",
        ".agents/skills/impeccable",
        ".cursor/skills/impeccable",
        ".gemini/skills/impeccable",
    )
    if home is not None:
        for rel in home_skill_candidates:
            candidate = home / rel
            try:
                if candidate.is_dir() or (candidate / "SKILL.md").is_file():
                    skill_locations.append(f"~/{rel}")
            except OSError:
                continue

    context_candidates: list[str] = []
    for rel in (context_file, ".impeccable.md", "PRODUCT.md", "DESIGN.md"):
        if rel not in context_candidates:
            context_candidates.append(rel)

    detected_context_files = [
        rel for rel in context_candidates if (target / rel).is_file()
    ]

    return {
        "enabled": enabled,
        "onlyForFrontend": only_for_frontend,
        "frontendDetected": frontend_detected,
        "applicable": applicable,
        "installed": bool(skill_locations),
        "skillLocations": skill_locations,
        "contextFile": context_file,
        "contextExists": bool(detected_context_files),
        "detectedContextFiles": detected_context_files,
        "installCommand": IMPECCABLE_INSTALL_CMD,
        "initCommand": IMPECCABLE_INIT_CMD,
    }


def install_impeccable(target: Path) -> dict:
    """Install pbakaus/impeccable via npx when explicitly requested."""
    npx_bin = shutil.which("npx")
    if not npx_bin:
        return {
            "attempted": True,
            "ok": False,
            "command": IMPECCABLE_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": (
                "npx not found on PATH. Install Node.js (https://nodejs.org/) "
                f"and run `{IMPECCABLE_INSTALL_CMD}`."
            ),
        }

    try:
        proc = subprocess.run(
            [npx_bin, "--yes", "skills", "add", "pbakaus/impeccable", "-y"],
            cwd=str(target),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        ok = proc.returncode == 0
        return {
            "attempted": True,
            "ok": ok,
            "command": IMPECCABLE_INSTALL_CMD,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "error": None if ok else (proc.stderr.strip() or f"Command exited with code {proc.returncode}"),
        }
    except subprocess.TimeoutExpired:
        return {
            "attempted": True,
            "ok": False,
            "command": IMPECCABLE_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": f"Command timed out after 120s while running `{IMPECCABLE_INSTALL_CMD}`.",
        }
    except OSError as exc:
        return {
            "attempted": True,
            "ok": False,
            "command": IMPECCABLE_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": str(exc),
        }


def _iter_superpowers_skill_roots(target: Path, home_dir: Path | None = None) -> list[tuple[Path, str]]:
    """Return ordered (root_dir, display_prefix) candidate skill roots (repo-local before user-global)."""
    roots: list[tuple[Path, str]] = []
    seen: set[Path] = set()

    def add_root(path: Path, label: str) -> None:
        try:
            resolved = path.resolve()
            if resolved in seen or not resolved.is_dir():
                return
            seen.add(resolved)
            roots.append((resolved, label))
        except OSError:
            return

    for rel in (
        ".agents/skills",
        ".claude/skills",
        ".cursor/skills",
        ".gemini/skills",
        "skills",
    ):
        add_root(target / rel, rel)

    home: Path | None = home_dir
    if home is None:
        try:
            home = Path.home()
        except (OSError, RuntimeError):
            home = None

    if home is not None:
        for rel in (
            ".agents/skills",
            ".claude/skills",
            ".cursor/skills",
            ".gemini/skills",
            ".gemini/config/plugins/superpowers/skills",
        ):
            add_root(home / rel, f"~/{rel}")

        # Bounded Claude Code plugin cache & marketplace scan (only paths containing 'superpowers')
        for base_rel, patterns in (
            (".claude/plugins/cache", ("*/*/skills", "*/*/*/skills")),
            (".claude/plugins/marketplaces", ("*/skills", "*/*/skills")),
        ):
            base_dir = home / base_rel
            try:
                if not base_dir.is_dir():
                    continue
                for pat in patterns:
                    for cand in sorted(base_dir.glob(pat)):
                        rel_from_home = cand.relative_to(home).as_posix()
                        if "superpowers" in rel_from_home.lower() and cand.is_dir():
                            add_root(cand, f"~/{rel_from_home}")
            except OSError:
                continue

    return roots


def _candidate_superpowers_slugs(config_info: dict) -> list[str]:
    slugs: list[str] = list(SUPERPOWERS_CORE_SKILLS)
    sp_cfg = config_info.get("superpowers") if isinstance(config_info.get("superpowers"), dict) else {}
    raw_rs = sp_cfg.get("roleSkills") if isinstance(sp_cfg.get("roleSkills"), dict) else {}
    for vals in raw_rs.values():
        if isinstance(vals, list):
            for s in vals:
                if isinstance(s, str) and _SAFE_SKILL_SLUG_RE.fullmatch(s) and s not in slugs:
                    slugs.append(s)
    return slugs


def resolve_superpowers_skill_files(
    target: Path,
    config_info: dict,
    home_dir: Path | None = None,
) -> dict[str, Path]:
    """Resolve installed Superpowers skill slugs to verified filesystem paths to SKILL.md."""
    roots = _iter_superpowers_skill_roots(target, home_dir=home_dir)
    slugs = _candidate_superpowers_slugs(config_info)
    found: dict[str, Path] = {}
    for slug in slugs:
        for root_dir, _ in roots:
            cand = root_dir / slug / "SKILL.md"
            try:
                resolved = cand.resolve()
                if resolved.is_file() and resolved.is_relative_to(root_dir):
                    found[slug] = resolved
                    break
            except (OSError, ValueError):
                continue
    return found


def detect_superpowers_info(
    target: Path,
    config_info: dict,
    home_dir: Path | None = None,
) -> dict:
    """Detect obra/superpowers skill installation across all major agent harnesses and plugins."""
    sp_cfg = config_info.get("superpowers") if isinstance(config_info.get("superpowers"), dict) else DEFAULT_SUPERPOWERS
    enabled = bool(sp_cfg.get("enabled", True))
    inject_mode = str(sp_cfg.get("injectMode") or "auto").strip().lower()
    if inject_mode not in ALLOWED_SUPERPOWERS_INJECT_MODES:
        inject_mode = "auto"

    roots = _iter_superpowers_skill_roots(target, home_dir=home_dir)
    slugs = _candidate_superpowers_slugs(config_info)
    skill_paths: dict[str, str] = {}
    skill_locations: list[str] = []

    for slug in slugs:
        for root_dir, label in roots:
            cand = root_dir / slug / "SKILL.md"
            try:
                resolved = cand.resolve()
                if resolved.is_file() and resolved.is_relative_to(root_dir):
                    skill_paths[slug] = f"{label}/{slug}/SKILL.md"
                    if label not in skill_locations:
                        skill_locations.append(label)
                    break
            except (OSError, ValueError):
                continue

    installed_skills = sorted(skill_paths.keys())
    mapped_core: list[str] = []
    for role_key in ("orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder", "reviewer", "approver"):
        for s in resolve_superpowers_for_role(config_info, role_key):
            if s not in mapped_core:
                mapped_core.append(s)
    missing_core = [s for s in mapped_core if s not in skill_paths]

    effective_role_skills: dict[str, list[str]] = {}
    for role_key in ("orchestrator", "prompt-refiner", "spec-coordinator", "bug-investigator", "builder", "reviewer", "approver"):
        effective_role_skills[role_key] = resolve_superpowers_for_role(config_info, role_key)
    for role_name in config_info.get("roles") or DEFAULT_ROLES:
        effective_role_skills[f"reviewer-{role_name}"] = resolve_superpowers_for_role(config_info, f"reviewer-{role_name}")

    return {
        "enabled": enabled,
        "injectMode": inject_mode,
        "installed": bool(installed_skills),
        "installedCount": len(installed_skills),
        "installedSkills": installed_skills,
        "missingCoreSkills": missing_core,
        "skillPaths": skill_paths,
        "skillLocations": skill_locations,
        "installCommand": SUPERPOWERS_INSTALL_CMD,
        "roleSkills": effective_role_skills,
    }


def install_superpowers(target: Path) -> dict:
    """Install obra/superpowers via npx when explicitly requested."""
    npx_bin = shutil.which("npx")
    if not npx_bin:
        return {
            "attempted": True,
            "ok": False,
            "command": SUPERPOWERS_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": (
                "npx not found on PATH. Install Node.js (https://nodejs.org/) "
                f"and run `{SUPERPOWERS_INSTALL_CMD}`."
            ),
        }

    try:
        proc = subprocess.run(
            [npx_bin, "--yes", "skills", "add", "obra/superpowers", "-y"],
            cwd=str(target),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        ok = proc.returncode == 0
        return {
            "attempted": True,
            "ok": ok,
            "command": SUPERPOWERS_INSTALL_CMD,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "error": None if ok else (proc.stderr.strip() or f"Command exited with code {proc.returncode}"),
        }
    except subprocess.TimeoutExpired:
        return {
            "attempted": True,
            "ok": False,
            "command": SUPERPOWERS_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": f"Command timed out after 120s while running `{SUPERPOWERS_INSTALL_CMD}`.",
        }
    except OSError as exc:
        return {
            "attempted": True,
            "ok": False,
            "command": SUPERPOWERS_INSTALL_CMD,
            "stdout": "",
            "stderr": "",
            "error": str(exc),
        }


def run_doctor(
    target: Path,
    git_info: dict,
    speckit_info: dict,
    config_info: dict,
    impeccable_info: dict | None = None,
    superpowers_info: dict | None = None,
) -> dict:
    """Assess repository agent-readiness and return actionable recommendations."""
    proj = detect_project_checks(target)
    if impeccable_info is None:
        impeccable_info = detect_impeccable_info(target, config_info)
    if superpowers_info is None:
        superpowers_info = detect_superpowers_info(target, config_info)
    detected_checks = proj["detectedChecks"]
    effective_checks = {**detected_checks, **config_info.get("checks", {})}

    workflows_dir = target / ".github" / "workflows"
    has_ci = (
        (workflows_dir.is_dir() and (any(workflows_dir.glob("*.yml")) or any(workflows_dir.glob("*.yaml"))))
        or (target / ".gitlab-ci.yml").is_file()
    )
    has_agents_doc = any(
        (target / rel).is_file()
        for rel in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md")
    )
    lessons_exists = (target / "factory" / "lessons.md").is_file()
    pr_cli = "gh" if shutil.which("gh") else ("glab" if shutil.which("glab") else None)

    checks_status = {
        "gitReady": bool(git_info["isRepo"] and git_info["hasCommits"] and git_info["defaultBranch"]),
        "speckitInstalled": bool(speckit_info["installed"]),
        "constitutionExists": bool(speckit_info["constitutionExists"]),
        "agentsDocExists": has_agents_doc,
        "lessonsExists": lessons_exists,
        "hasTests": "test" in effective_checks,
        "hasLintOrTypecheck": ("lint" in effective_checks) or ("typecheck" in effective_checks),
        "hasCI": has_ci,
        "configValid": config_info["warning"] is None,
        "impeccableConfigured": bool(
            impeccable_info.get("installed") and impeccable_info.get("contextExists")
        ),
        "superpowersConfigured": bool(superpowers_info.get("installed")),
    }

    weights = {
        "gitReady": 15,
        "speckitInstalled": 15,
        "constitutionExists": 10,
        "agentsDocExists": 10,
        "lessonsExists": 5,
        "hasTests": 20,
        "hasLintOrTypecheck": 10,
        "hasCI": 10,
        "configValid": 5,
    }
    score = sum(w for key, w in weights.items() if checks_status[key])

    recommendations: list[str] = []
    if not checks_status["gitReady"]:
        recommendations.append("Initialize Git with an initial commit and default branch.")
    if not checks_status["speckitInstalled"]:
        recommendations.append("Initialize GitHub Spec Kit: `specify init --here --integration <agent>`.")
    if not checks_status["constitutionExists"]:
        recommendations.append("Create `.specify/memory/constitution.md` (or pass `--init-constitution`).")
    if not checks_status["agentsDocExists"]:
        recommendations.append("Add `AGENTS.md` (or `CLAUDE.md`) documenting repo conventions and verification commands.")
    if not checks_status["hasTests"]:
        recommendations.append("Add an automated test suite or declare `checks.test` in `factory/config.json`.")
    if not checks_status["hasLintOrTypecheck"]:
        recommendations.append("Configure linting or type-checking (`checks.lint` / `checks.typecheck`) for faster feedback loops.")
    if not checks_status["hasCI"]:
        recommendations.append("Add CI workflows (`.github/workflows/ci.yml`) to verify branches and pull requests.")
    if not checks_status["configValid"]:
        recommendations.append(f"Fix `factory/config.json`: {config_info['warning']}")
    if config_info.get("deliveryMode") == "pr" and not pr_cli:
        recommendations.append("Install GitHub CLI (`gh`) or GitLab CLI (`glab`) to automate PR creation in `deliveryMode: pr`.")
    if impeccable_info.get("applicable", True) and not impeccable_info.get("installed"):
        recommendations.append(
            f"Install Impeccable UI/UX skill (`{IMPECCABLE_INSTALL_CMD}`) and run `{IMPECCABLE_INIT_CMD}` to tailor `{impeccable_info.get('contextFile', '.impeccable.md')}`."
        )
    if superpowers_info.get("enabled", True) and not superpowers_info.get("installed"):
        recommendations.append(
            f"Install Superpowers thinking skills (`{SUPERPOWERS_INSTALL_CMD}`) so planning and every role/model uses live upstream Superpowers playbooks."
        )

    return {
        "score": score,
        "maxScore": 100,
        "detectedStacks": proj["detectedStacks"],
        "detectedChecks": detected_checks,
        "configuredChecks": config_info.get("checks", {}),
        "hasCI": has_ci,
        "hasAgentsDoc": has_agents_doc,
        "lessonsExists": lessons_exists,
        "prCliAvailable": pr_cli,
        "impeccable": impeccable_info,
        "superpowers": superpowers_info,
        "readiness": checks_status,
        "recommendations": recommendations,
    }


def _parse_version_tuple(text: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not match:
        return None
    parts = [int(match.group(1)), int(match.group(2))]
    if match.group(3) is not None:
        parts.append(int(match.group(3)))
    return tuple(parts)


def detect_prerequisites(
    target: Path,
    git_info: dict,
    speckit_info: dict,
    config_info: dict,
    impeccable_info: dict | None = None,
    superpowers_info: dict | None = None,
) -> dict:
    """Check runtime and repository prerequisites and return actionable fix hints."""
    if impeccable_info is None:
        impeccable_info = detect_impeccable_info(target, config_info)
    if superpowers_info is None:
        superpowers_info = detect_superpowers_info(target, config_info)
    checks: list[dict] = []

    # 1. Python runtime
    py_ver = sys.version_info[:3]
    py_ok = py_ver >= MIN_PYTHON
    min_py_str = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}+"
    checks.append(
        {
            "id": "python",
            "label": f"Python {min_py_str}",
            "required": True,
            "requiredFor": "all",
            "ok": py_ok,
            "status": "pass" if py_ok else "fail",
            "detail": f"Python {py_ver[0]}.{py_ver[1]}.{py_ver[2]} ({sys.executable})",
            "fix": None if py_ok else f"Install Python {min_py_str} (https://www.python.org/downloads/).",
        }
    )

    # 2. Git CLI (+ optional merge-tree capability note)
    git_path = shutil.which("git")
    git_ver_rc, git_ver_out = run_git(target, "--version") if git_path else (127, "")
    git_cli_ok = bool(git_path) and git_ver_rc == 0
    git_ver_tuple = _parse_version_tuple(git_ver_out) if git_cli_ok else None
    git_detail = git_ver_out if git_cli_ok else "git not found on PATH"
    if git_cli_ok and git_ver_tuple and git_ver_tuple < (2, 38):
        git_detail += " (upgrade to Git 2.38+ for non-destructive merge-tree conflict dry-runs)"
    checks.append(
        {
            "id": "git",
            "label": "Git CLI",
            "required": True,
            "requiredFor": "all",
            "ok": git_cli_ok,
            "status": "pass" if git_cli_ok else "fail",
            "detail": git_detail,
            "fix": None if git_cli_ok else "Install Git (https://git-scm.com/downloads) and ensure `git` is on PATH.",
        }
    )

    # 3. Git repository initialized with >= 1 commit and a resolvable default branch
    repo_ok = bool(git_info.get("isRepo") and git_info.get("hasCommits") and git_info.get("defaultBranch"))
    if not git_info.get("isRepo"):
        repo_detail = "Target directory is not a Git repository"
        repo_fix = 'git init && git add -A && git commit -m "chore: initial commit"'
    elif not git_info.get("hasCommits"):
        repo_detail = "Git repository has no commits yet"
        repo_fix = 'git add -A && git commit -m "chore: initial commit"'
    elif not git_info.get("defaultBranch"):
        repo_detail = git_info.get("defaultBranchWarning") or "Could not determine default branch"
        repo_fix = "git checkout -b main"
    else:
        repo_detail = f"Repo ready (default branch: {git_info['defaultBranch']})"
        repo_fix = None
    checks.append(
        {
            "id": "gitRepo",
            "label": "Git repository & base branch",
            "required": True,
            "requiredFor": "all",
            "ok": repo_ok,
            "status": "pass" if repo_ok else "fail",
            "detail": repo_detail,
            "fix": repo_fix,
        }
    )

    # 4. GitHub Spec Kit (.specify/ initialized + specify CLI availability)
    specify_cli = shutil.which("specify")
    speckit_ok = bool(speckit_info.get("installed"))
    if speckit_ok:
        ver_tag = f" v{speckit_info['version']}" if speckit_info.get("version") else ""
        integ_tag = f" ({speckit_info['integration']})" if speckit_info.get("integration") else ""
        cli_note = "" if specify_cli else " [specify CLI not on PATH]"
        sk_detail = f".specify/ initialized{ver_tag}{integ_tag}{cli_note}"
        sk_fix = None
    else:
        if specify_cli:
            sk_detail = ".specify/ not initialized in this repo (required for full SDD feature jobs; bugfix/refactor/quick still work)"
            sk_fix = "specify init --here --integration <agent>"
        else:
            sk_detail = "GitHub Spec Kit not installed (.specify/ missing and `specify` CLI not found on PATH)"
            sk_fix = (
                "uv tool install specify-cli --from git+https://github.com/github/spec-kit.git "
                "&& specify init --here --integration <agent>"
            )
    checks.append(
        {
            "id": "speckit",
            "label": "GitHub Spec Kit (.specify/)",
            "required": False,
            "requiredFor": "feature",
            "ok": speckit_ok,
            "status": "pass" if speckit_ok else "warn",
            "detail": sk_detail,
            "fix": sk_fix,
        }
    )

    # 5. PR CLI (required only when deliveryMode == "pr", optional otherwise)
    pr_cli = "gh" if shutil.which("gh") else ("glab" if shutil.which("glab") else None)
    pr_required = config_info.get("deliveryMode") == "pr"
    pr_ok = bool(pr_cli)
    if pr_ok:
        pr_status = "pass"
        pr_detail = f"Found `{pr_cli}` on PATH"
        pr_fix = None
    elif pr_required:
        pr_status = "fail"
        pr_detail = "deliveryMode is 'pr' but neither `gh` nor `glab` was found on PATH"
        pr_fix = "Install GitHub CLI (`gh`: https://cli.github.com/) or GitLab CLI (`glab`) and authenticate."
    else:
        pr_status = "info"
        pr_detail = "Not installed (only needed if you switch factory/config.json deliveryMode to 'pr')"
        pr_fix = None
    checks.append(
        {
            "id": "prCli",
            "label": "PR CLI (gh / glab)",
            "required": pr_required,
            "requiredFor": "pr-delivery" if pr_required else "optional",
            "ok": pr_ok if pr_required else True,
            "status": pr_status,
            "detail": pr_detail,
            "fix": pr_fix,
        }
    )

    # 6. Impeccable UI/UX skill (pbakaus/impeccable)
    imp_cfg = config_info.get("impeccable") or DEFAULT_IMPECCABLE
    imp_enabled = bool(imp_cfg.get("enabled", True))
    imp_applicable = bool(impeccable_info.get("applicable", imp_enabled))
    imp_required = bool(imp_applicable and imp_cfg.get("requireForUi", False))
    imp_installed = bool(impeccable_info.get("installed"))
    if not imp_enabled:
        imp_status = "info"
        imp_ok = True
        imp_detail = "Disabled in factory/config.json (impeccable.enabled=false)"
        imp_fix = None
    elif not imp_applicable:
        imp_status = "info"
        imp_ok = True
        imp_detail = "Skipped (no frontend/UI detected; pass --force-impeccable or set impeccable.onlyForFrontend=false to enable)"
        imp_fix = None
    elif imp_installed:
        imp_status = "pass"
        imp_ok = True
        locs = ", ".join(impeccable_info.get("skillLocations") or [])
        ctx_note = (
            f"; context: {', '.join(impeccable_info['detectedContextFiles'])}"
            if impeccable_info.get("detectedContextFiles")
            else f"; run `{IMPECCABLE_INIT_CMD}` to tailor {impeccable_info.get('contextFile', '.impeccable.md')}"
        )
        imp_detail = f"Installed ({locs}){ctx_note}"
        imp_fix = None
    elif imp_required:
        imp_status = "fail"
        imp_ok = False
        imp_detail = "Impeccable UI/UX skill not installed (required because impeccable.requireForUi=true)"
        imp_fix = IMPECCABLE_INSTALL_CMD
    else:
        imp_status = "warn"
        imp_ok = False
        imp_detail = (
            "Impeccable UI/UX skill not installed (recommended for UI/UX jobs; "
            f"starter {impeccable_info.get('contextFile', '.impeccable.md')} scaffolded on init)"
        )
        imp_fix = IMPECCABLE_INSTALL_CMD
    checks.append(
        {
            "id": "impeccable",
            "label": "Impeccable UI/UX (pbakaus/impeccable)",
            "required": imp_required,
            "requiredFor": "ui-ux" if imp_required else "optional",
            "ok": imp_ok,
            "status": imp_status,
            "detail": imp_detail,
            "fix": imp_fix,
        }
    )

    # 7. Superpowers thinking skills (obra/superpowers — universal across all repos)
    sp_cfg = config_info.get("superpowers") or DEFAULT_SUPERPOWERS
    sp_enabled = bool(sp_cfg.get("enabled", True))
    sp_required = bool(sp_enabled and sp_cfg.get("requireInstalled", False))
    sp_installed = bool(superpowers_info.get("installed"))
    if not sp_enabled:
        sp_status = "info"
        sp_ok = True
        sp_detail = "Disabled in factory/config.json (superpowers.enabled=false)"
        sp_fix = None
    elif sp_installed:
        sp_status = "pass"
        sp_ok = True
        locs = ", ".join(superpowers_info.get("skillLocations") or [])
        count = int(superpowers_info.get("installedCount") or 0)
        missing_core = superpowers_info.get("missingCoreSkills") or []
        missing_note = f"; missing mapped core skills: {', '.join(missing_core)}" if missing_core else ""
        sp_detail = f"Installed ({count} skills in {locs}){missing_note}"
        sp_fix = None
    elif sp_required:
        sp_status = "fail"
        sp_ok = False
        sp_detail = "Superpowers skills not installed (required because superpowers.requireInstalled=true)"
        sp_fix = SUPERPOWERS_INSTALL_CMD
    else:
        sp_status = "warn"
        sp_ok = False
        sp_detail = (
            "Superpowers skills not installed (recommended for planning and all roles; "
            "built-in fallback directives remain active in context packs)"
        )
        sp_fix = SUPERPOWERS_INSTALL_CMD
    checks.append(
        {
            "id": "superpowers",
            "label": "Superpowers Skills (obra/superpowers)",
            "required": sp_required,
            "requiredFor": "all" if sp_required else "optional",
            "ok": sp_ok,
            "status": sp_status,
            "detail": sp_detail,
            "fix": sp_fix,
        }
    )

    missing_required = [c["id"] for c in checks if c["required"] and not c["ok"]]
    warnings = [c["id"] for c in checks if not c["required"] and c["status"] == "warn"]
    all_required_ok = len(missing_required) == 0

    return {
        "ok": all_required_ok,
        "featureReady": all_required_ok and speckit_ok,
        "missingRequired": missing_required,
        "warnings": warnings,
        "checks": checks,
    }


def format_prerequisites_report(target: Path, prereqs: dict) -> str:
    """Format a cross-platform human-readable prerequisites checklist."""
    tag_map = {"pass": "[PASS]", "fail": "[FAIL]", "warn": "[WARN]", "info": "[INFO]"}
    lines = [
        f"SpecForge Prerequisites Check -- {target}",
        "-" * 60,
    ]
    for check in prereqs["checks"]:
        tag = tag_map.get(check["status"], "[INFO]")
        lines.append(f"{tag} {check['label']}: {check['detail']}")
        if check.get("fix"):
            lines.append(f"       Fix: {check['fix']}")
    lines.append("-" * 60)
    if prereqs["ok"] and prereqs["featureReady"]:
        lines.append("Result: READY (all required prerequisites and Spec Kit detected).")
    elif prereqs["ok"]:
        lines.append(
            "Result: READY FOR NON-SDD TRACKS (fix/refactor/quick); "
            "initialize Spec Kit before running full feature jobs."
        )
    else:
        missing = ", ".join(prereqs["missingRequired"])
        lines.append(f"Result: NOT READY (missing required: {missing}).")
    return "\n".join(lines)


def copy_if_missing(src: Path, dst: Path, force: bool, created: list[str], skipped: list[str]) -> None:
    if dst.exists() and not force:
        skipped.append(str(dst))
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    created.append(str(dst))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold factory/ assets and inspect Git + Spec Kit readiness."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target repository root directory (default: current directory).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing factory/ files (never overwrites board.json unless --force-board).",
    )
    parser.add_argument(
        "--force-board",
        action="store_true",
        help="Allow overwriting an existing factory/board.json (use with caution).",
    )
    parser.add_argument(
        "--init-constitution",
        action="store_true",
        help="Copy portable constitution.md template into .specify/memory/constitution.md if missing.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Inspect environment without creating any files.",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Include stack/check auto-discovery and agent-readiness doctor report.",
    )
    parser.add_argument(
        "--prereqs",
        action="store_true",
        help="Print a human-readable prerequisites checklist (implies --check-only) and exit non-zero if any required prerequisite is missing.",
    )
    parser.add_argument(
        "--install-impeccable",
        action="store_true",
        help="Install pbakaus/impeccable via `npx skills add pbakaus/impeccable` during init (when applicable).",
    )
    parser.add_argument(
        "--force-impeccable",
        action="store_true",
        help="Treat the repository as a frontend/UI project for Impeccable scaffolding and installation even if no frontend files exist yet.",
    )
    parser.add_argument(
        "--install-superpowers",
        action="store_true",
        help="Install obra/superpowers via `npx skills add obra/superpowers` during init (when superpowers.enabled is true).",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(json.dumps({"ok": False, "error": f"Target directory not found: {target}"}), file=sys.stderr)
        return 1

    skill_dir = Path(__file__).resolve().parent.parent
    assets_dir = skill_dir / "assets"
    factory_dir = target / "factory"

    config_info = load_factory_config(target)
    frontend_info = detect_frontend_info(target)
    imp_cfg = config_info.get("impeccable") or DEFAULT_IMPECCABLE
    imp_applicable = bool(
        imp_cfg.get("enabled", True)
        and (args.force_impeccable or not imp_cfg.get("onlyForFrontend", True) or frontend_info["detected"])
    )
    created: list[str] = []
    skipped: list[str] = []
    impeccable_install: dict | None = None
    superpowers_install: dict | None = None
    sp_cfg = config_info.get("superpowers") or DEFAULT_SUPERPOWERS

    if not args.check_only and not args.prereqs:
        factory_dir.mkdir(parents=True, exist_ok=True)
        copy_if_missing(assets_dir / "board.json", factory_dir / "board.json", args.force_board, created, skipped)
        copy_if_missing(assets_dir / "dashboard.html", factory_dir / "dashboard.html", args.force, created, skipped)
        copy_if_missing(assets_dir / "backlog.md", factory_dir / "backlog.md", args.force, created, skipped)
        copy_if_missing(assets_dir / "README.md", factory_dir / "README.md", args.force, created, skipped)
        if (assets_dir / "lessons.md").is_file():
            copy_if_missing(assets_dir / "lessons.md", factory_dir / "lessons.md", args.force, created, skipped)
        if (
            imp_applicable
            and imp_cfg.get("autoScaffold", True)
            and (assets_dir / "impeccable.md").is_file()
        ):
            ctx_rel = str(imp_cfg.get("contextFile") or ".impeccable.md").strip().replace("\\", "/")
            copy_if_missing(assets_dir / "impeccable.md", target / ctx_rel, args.force, created, skipped)
        if args.init_constitution:
            copy_if_missing(
                assets_dir / "constitution.md",
                target / ".specify" / "memory" / "constitution.md",
                args.force,
                created,
                skipped,
            )
        if args.install_impeccable:
            if imp_applicable:
                impeccable_install = install_impeccable(target)
            else:
                impeccable_install = {
                    "attempted": False,
                    "skipped": True,
                    "ok": True,
                    "reason": "No frontend/UI detected (pass --force-impeccable to install anyway).",
                    "command": IMPECCABLE_INSTALL_CMD,
                    "stdout": "",
                    "stderr": "",
                    "error": None,
                }
        if args.install_superpowers:
            if bool(sp_cfg.get("enabled", True)):
                superpowers_install = install_superpowers(target)
            else:
                superpowers_install = {
                    "attempted": False,
                    "skipped": True,
                    "ok": True,
                    "reason": "Superpowers disabled in factory/config.json (superpowers.enabled=false).",
                    "command": SUPERPOWERS_INSTALL_CMD,
                    "stdout": "",
                    "stderr": "",
                    "error": None,
                }

    extra_factory_paths = (
        (str(imp_cfg.get("contextFile") or ".impeccable.md"),)
        if imp_applicable
        else ()
    )
    git_info = detect_git_info(target, extra_factory_paths=extra_factory_paths)
    speckit_info = detect_speckit_info(target)
    impeccable_info = detect_impeccable_info(
        target,
        config_info,
        frontend_info=frontend_info,
        force_impeccable=args.force_impeccable,
    )
    superpowers_info = detect_superpowers_info(target, config_info)
    prereqs_info = detect_prerequisites(
        target, git_info, speckit_info, config_info, impeccable_info, superpowers_info
    )

    if args.prereqs:
        print(format_prerequisites_report(target, prereqs_info))
        return 0 if prereqs_info["ok"] else 1

    # Validate board.json if present (support UTF-8 with or without BOM consistently with board.py)
    board_path = factory_dir / "board.json"
    board_valid = False
    board_jobs = 0
    if board_path.is_file():
        try:
            board = json.loads(board_path.read_text(encoding="utf-8-sig"))
            if isinstance(board, dict) and isinstance(board.get("jobs"), list):
                board_valid = True
                board_jobs = len(board["jobs"])
        except (OSError, json.JSONDecodeError):
            board_valid = False

    overall_ok = True
    if impeccable_install is not None and not impeccable_install.get("ok"):
        overall_ok = False
    if superpowers_install is not None and not superpowers_install.get("ok"):
        overall_ok = False

    result = {
        "ok": overall_ok,
        "target": str(target),
        "skillDir": str(skill_dir),
        "python": sys.executable,
        "created": created,
        "skipped": skipped,
        "config": config_info,
        "board": {
            "path": str(board_path),
            "valid": board_valid,
            "jobCount": board_jobs,
        },
        "git": git_info,
        "speckit": speckit_info,
        "frontend": frontend_info,
        "impeccable": impeccable_info,
        "superpowers": superpowers_info,
        "prerequisites": prereqs_info,
    }
    if impeccable_install is not None:
        result["impeccableInstall"] = impeccable_install
    if superpowers_install is not None:
        result["superpowersInstall"] = superpowers_install
    if args.doctor:
        result["doctor"] = run_doctor(
            target, git_info, speckit_info, config_info, impeccable_info, superpowers_info
        )

    print(json.dumps(result, indent=2))
    if not overall_ok and impeccable_install and impeccable_install.get("error"):
        print(f"Impeccable install failed: {impeccable_install['error']}", file=sys.stderr)
    if not overall_ok and superpowers_install and superpowers_install.get("error"):
        print(f"Superpowers install failed: {superpowers_install['error']}", file=sys.stderr)
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
