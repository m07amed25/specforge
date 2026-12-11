"""Unit tests for Phase 3 supply-chain, migration safety, and contract compatibility gates."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "specforge" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from supply_chain import (  # noqa: E402
    check_contracts,
    check_migrations,
    check_supply_chain,
    render_phase3_markdown,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


def _setup_repo(root: Path, initial_files: dict[str, str], branch_files: dict[str, str]) -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test User")
    for rel, content in initial_files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "base")
    _git(root, "checkout", "-b", "factory/001-test")
    for rel, content in branch_files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "feature")


class TestSupplyChainGate(unittest.TestCase):
    def test_lockfile_drift_detected_and_cleared_when_updated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_repo(
                root,
                {
                    "package.json": json.dumps({"name": "demo", "dependencies": {"lodash": "^4.17.20"}}),
                    "package-lock.json": '{"lockfileVersion": 3}\n',
                },
                {
                    "package.json": json.dumps({"name": "demo", "dependencies": {"lodash": "^4.17.21"}}),
                },
            )
            res = check_supply_chain(root, "main", "HEAD")
            self.assertFalse(res["passed"])
            self.assertEqual(len(res["lockfileIssues"]), 1)
            self.assertEqual(res["lockfileIssues"][0]["manifest"], "package.json")

            # Now update lockfile -> should pass
            (root / "package-lock.json").write_text('{"lockfileVersion": 3, "updated": true}\n', encoding="utf-8")
            _git(root, "add", "package-lock.json")
            _git(root, "commit", "-m", "update lockfile")
            res2 = check_supply_chain(root, "main", "HEAD")
            self.assertTrue(res2["passed"])
            self.assertEqual(res2["lockfileIssues"], [])

    def test_vulnerability_audit_severity_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_repo(root, {"README.md": "hi\n"}, {"README.md": "hello\n"})
            py = f'"{sys.executable}"'
            cmd = (
                f'{py} -c "import json; print(json.dumps('
                "{'metadata': {'vulnerabilities': {'critical': 0, 'high': 1, 'moderate': 2, 'low': 0}}}))\""
            )
            res_high = check_supply_chain(
                root,
                "main",
                "HEAD",
                {"enabled": True, "auditCommand": cmd, "failOnSeverity": "high"},
            )
            self.assertFalse(res_high["passed"])
            self.assertEqual(res_high["audit"]["vulnerabilities"]["high"], 1)

            res_crit = check_supply_chain(
                root,
                "main",
                "HEAD",
                {"enabled": True, "auditCommand": cmd, "failOnSeverity": "critical"},
            )
            self.assertTrue(res_crit["passed"])


class TestMigrationsGate(unittest.TestCase):
    def test_destructive_ddl_and_suppression_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_repo(
                root,
                {"README.md": "init\n"},
                {
                    "migrations/001_bad.up.sql": (
                        "ALTER TABLE users ADD COLUMN age INT NOT NULL;\n"
                        "DROP TABLE legacy_sessions;\n"
                        "CREATE INDEX idx_users_age ON users(age);\n"
                    ),
                },
            )
            res = check_migrations(root, "main", "HEAD", {"requireRollback": True})
            self.assertFalse(res["passed"])
            rules = {h["rule"] for h in res["hazards"]}
            self.assertIn("not-null-without-default", rules)
            self.assertIn("drop-table", rules)
            self.assertIn("index-without-concurrently", rules)
            self.assertEqual(len(res["missingRollbacks"]), 1)

            # Suppress hazards & add matching .down.sql -> passes
            (root / "migrations" / "001_bad.up.sql").write_text(
                "-- specforge:allow-migration-hazard\nDROP TABLE legacy_sessions;\n",
                encoding="utf-8",
            )
            (root / "migrations" / "001_bad.down.sql").write_text("CREATE TABLE legacy_sessions (id INT);\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "suppress and add rollback")
            res2 = check_migrations(root, "main", "HEAD", {"requireRollback": True})
            self.assertTrue(res2["passed"])
            self.assertEqual(res2["hazards"], [])
            self.assertEqual(res2["missingRollbacks"], [])


class TestContractsGate(unittest.TestCase):
    def test_openapi_json_and_yaml_breaking_changes(self) -> None:
        base_openapi = {
            "openapi": "3.0.0",
            "paths": {
                "/users": {
                    "get": {"responses": {"200": {"description": "ok"}}},
                    "delete": {"responses": {"204": {"description": "deleted"}}},
                }
            },
            "components": {"schemas": {"User": {"type": "object", "required": ["id"]}}},
        }
        head_openapi = {
            "openapi": "3.0.0",
            "paths": {
                "/users": {
                    "get": {
                        "parameters": [{"name": "tenant", "in": "header", "required": True}],
                        "responses": {"201": {"description": "changed"}},
                    }
                }
            },
            "components": {"schemas": {"User": {"type": "object", "required": ["id", "email"]}}},
        }
        base_yaml = "openapi: 3.0.0\npaths:\n  /orders:\n    get:\n      summary: list\n    post:\n      summary: create\n"
        head_yaml = "openapi: 3.0.0\npaths:\n  /orders:\n    get:\n      summary: list\n"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_repo(
                root,
                {"api/openapi.json": json.dumps(base_openapi), "api/openapi.yaml": base_yaml},
                {"api/openapi.json": json.dumps(head_openapi), "api/openapi.yaml": head_yaml},
            )
            res = check_contracts(root, "main", "HEAD")
            self.assertFalse(res["passed"])
            rules = {b["rule"] for b in res["breakingChanges"]}
            self.assertIn("removed-method", rules)
            self.assertIn("new-required-param", rules)
            self.assertIn("removed-2xx-response", rules)
            self.assertIn("new-required-property", rules)

            # allowBreaking=True overrides failure while still reporting findings
            res_allowed = check_contracts(root, "main", "HEAD", {"allowBreaking": True})
            self.assertTrue(res_allowed["passed"])
            self.assertTrue(len(res_allowed["breakingChanges"]) > 0)

    def test_graphql_and_protobuf_breaking_changes_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_repo(
                root,
                {
                    "schema.graphql": "type User {\n  id: ID!\n  email: String!\n}\n",
                    "user.proto": "message User {\n  string id = 1;\n  string email = 2;\n}\nservice UserSvc {\n  rpc GetUser(User) returns (User);\n}\n",
                },
                {
                    "schema.graphql": "type User {\n  id: ID!\n}\n",
                    "user.proto": "message User {\n  string id = 1;\n  string email = 5;\n}\nservice UserSvc {\n}\n",
                },
            )
            res = check_contracts(root, "main", "HEAD")
            self.assertFalse(res["passed"])
            rules = {(b["kind"], b["rule"]) for b in res["breakingChanges"]}
            self.assertIn(("graphql", "removed-field"), rules)
            self.assertIn(("protobuf", "changed-field-tag"), rules)
            self.assertIn(("protobuf", "removed-rpc"), rules)

            md = "\n".join(render_phase3_markdown({"contracts": res}))
            self.assertIn("API & Schema Contract Compatibility (`FAIL`)", md)
            self.assertIn("changed-field-tag", md)


if __name__ == "__main__":
    unittest.main()
