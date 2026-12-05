"""Tests for zero-dependency role-scoped context packer (context_pack.py)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from context_pack import build_context_pack, extract_file_symbols, match_lessons  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}")


def _init_repo(root: Path) -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@specforge.local")
    _git(root, "config", "user.name", "SpecForge Test")
    (root / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "init")


class TestContextPacker(unittest.TestCase):
    def test_extract_file_symbols_python_ts_and_resilience(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py_file = root / "auth.py"
            py_file.write_text(
                "class TokenService:\n"
                "    def verify(self, token: str) -> bool:\n"
                "        return bool(token)\n"
                "\n"
                "def issue_token(user_id: int) -> str:\n"
                "    return str(user_id)\n",
                encoding="utf-8",
            )
            syms = extract_file_symbols(py_file)
            self.assertTrue(any("class TokenService" in s for s in syms))
            self.assertTrue(any("def verify(self, token" in s for s in syms))
            self.assertTrue(any("def issue_token(user_id" in s for s in syms))

            ts_file = root / "api.ts"
            ts_file.write_text(
                "export interface UserPayload { id: string }\n"
                "export async function fetchUser(id: string) { return id }\n",
                encoding="utf-8",
            )
            ts_syms = extract_file_symbols(ts_file)
            self.assertTrue(any("UserPayload" in s for s in ts_syms))
            self.assertTrue(any("fetchUser" in s for s in ts_syms))

            broken_py = root / "broken.py"
            broken_py.write_text("def oops(:\n", encoding="utf-8")
            self.assertEqual(extract_file_symbols(broken_py), [])

            bin_file = root / "blob.py"
            bin_file.write_bytes(b"\xff\xfe\x00\x01")
            self.assertEqual(extract_file_symbols(bin_file), [])

    def test_match_lessons_filters_by_path_and_role(self) -> None:
        lessons_md = (
            "# Lessons\n\n"
            "- **[2026-12-04 | 001-auth | security]** auth/jwt.py: Always validate exp and aud claims.\n"
            "- **[2026-12-04 | 002-ui | ui]** src/components/Button.tsx: Keep contrast >= 4.5:1.\n"
            "- **[general]**: Keep commits atomic.\n"
        )
        matched = match_lessons(lessons_md, ["src/auth/jwt.py"], role="security")
        self.assertTrue(any("validate exp" in m for m in matched))
        self.assertFalse(any("Button.tsx" in m for m in matched))

        # Role-only match on canonical [YYYY-MM-DD | job | role] format with unrelated path
        role_only = match_lessons(lessons_md, ["unrelated/foo.py"], role="security")
        self.assertTrue(any("validate exp" in m for m in role_only))

    def test_build_context_pack_excludes_holdouts_and_enforces_blind_review_and_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "src").mkdir()
            (root / "src" / "core.py").write_text("def compute(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
            (root / "src" / "caller.py").write_text("from src.core import compute\ndef run():\n    return compute(1)\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "base code")

            _git(root, "checkout", "-b", "factory/001-ctx")
            (root / "src" / "core.py").write_text(
                "def compute(x: int) -> int:\n    return x * 2\n",
                encoding="utf-8",
            )
            # In-repo holdout file that MUST NEVER leak into builder context
            (root / "factory" / "holdouts").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "holdouts" / "secret_holdout.py").write_text(
                "def secret_oracle():\n    return 42\n",
                encoding="utf-8",
            )
            # Spec + build narrative + lessons
            (root / "specs" / "001-ctx").mkdir(parents=True, exist_ok=True)
            (root / "specs" / "001-ctx" / "spec.md").write_text("# Spec\nAC-1: Double input.\n", encoding="utf-8")
            (root / "factory" / "jobs" / "001-ctx").mkdir(parents=True, exist_ok=True)
            (root / "factory" / "jobs" / "001-ctx" / "build.md").write_text(
                "# Build Narrative\nTRUST_ME_PERSUASIVE_BUILDER_STORY\n",
                encoding="utf-8",
            )
            (root / "factory" / "lessons.md").write_text(
                "# Lessons\n- **[code] src/core.py**: Avoid overflow in compute().\n",
                encoding="utf-8",
            )
            (root / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "holdouts": {"enabled": True, "path": "factory/holdouts"},
                        "context": {"enabled": True, "budgetChars": 2500, "maxCallersPerFile": 5},
                        "reviewPolicy": {"blindToBuildNarrative": True},
                    }
                ),
                encoding="utf-8",
            )
            _git(root, "add", ".")
            _git(root, "commit", "-m", "feat: double compute")

            pack = build_context_pack(
                root,
                job_id="001-ctx",
                base_branch="main",
                branch_ref="HEAD",
                roles=["security", "code"],
            )
            self.assertTrue(pack["ok"])
            self.assertIn("src/core.py", pack["repoMap"])
            self.assertNotIn("factory/holdouts/secret_holdout.py", pack["repoMap"])

            ctx_dir = root / "factory" / "jobs" / "001-ctx" / "context"
            self.assertTrue((ctx_dir / "context-pack.json").is_file())

            builder_md = (ctx_dir / "builder.md").read_text(encoding="utf-8")
            self.assertIn("def compute", builder_md)
            self.assertNotIn("secret_oracle", builder_md)
            self.assertNotIn("secret_holdout", builder_md)
            self.assertLessEqual(len(builder_md), 2500)

            sec_md = (ctx_dir / "security.md").read_text(encoding="utf-8")
            self.assertIn("BLIND REVIEW", sec_md.upper())
            self.assertNotIn("TRUST_ME_PERSUASIVE_BUILDER_STORY", sec_md)
            self.assertLessEqual(len(sec_md), 2500)

    def test_worktree_holdout_exclusion_disabled_mode_max_callers_zero_and_role_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            wt = base / "wt-002"
            repo.mkdir()
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "a.py").write_text("def a(): return 1\n", encoding="utf-8")
            (repo / "src" / "b.py").write_text("from src.a import a\ndef b(): return a()\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "base")

            _git(repo, "worktree", "add", "-b", "factory/002-wt", str(wt))
            (wt / "src" / "a.py").write_text("def a(): return 2\n", encoding="utf-8")
            (wt / "holdouts").mkdir(parents=True, exist_ok=True)
            (wt / "holdouts" / "hidden.py").write_text("def hidden_oracle(): return 99\n", encoding="utf-8")
            _git(wt, "add", ".")
            _git(wt, "commit", "-m", "feat: update a and holdout")

            (repo / "factory").mkdir(parents=True, exist_ok=True)
            (repo / "factory" / "config.json").write_text(
                json.dumps(
                    {
                        "holdouts": {"enabled": True, "path": "holdouts"},
                        "context": {"enabled": True, "maxCallersPerFile": 0},
                    }
                ),
                encoding="utf-8",
            )

            pack = build_context_pack(
                repo,
                job_id="002-wt",
                base_branch="main",
                branch_ref="HEAD",
                roles=["code", "../../escaped"],
                worktree_path=str(wt),
            )
            self.assertNotIn("holdouts/hidden.py", pack["changedFiles"])
            self.assertNotIn("holdouts/hidden.py", pack["repoMap"])
            self.assertEqual(pack["callersByFile"], {})
            self.assertNotIn("../../escaped", pack["writtenFiles"])
            self.assertFalse((wt / "factory" / "jobs" / "002-wt" / "escaped.md").exists())

            # Disabled mode returns early without writing
            (repo / "factory" / "config.json").write_text(
                json.dumps({"context": {"enabled": False}}),
                encoding="utf-8",
            )
            disabled = build_context_pack(repo, job_id="003-off", base_branch="main", branch_ref="HEAD")
            self.assertFalse(disabled["enabled"])
            self.assertFalse((repo / "factory" / "jobs" / "003-off" / "context").exists())


if __name__ == "__main__":
    unittest.main()
