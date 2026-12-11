"""Static audit that every SpecForge script has meaningful test coverage."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Keep this mapping explicit: each script must have a dedicated test module with
# at least one test that exercises behavior beyond importing the script.
SCRIPT_TEST_COVERAGE = {
    "board.py": ["test_board.py"],
    "blast_radius.py": ["test_blast_radius.py"],
    "check_integrity.py": ["test_integrity.py"],
    "context_pack.py": ["test_context_pack.py"],
    "init_factory.py": ["test_init_factory.py"],
    "mutate.py": ["test_mutate.py"],
    "pr_loop.py": ["test_pr_loop.py"],
    "run_checks.py": ["test_run_checks.py"],
    "serve_dashboard.py": ["test_serve_dashboard.py"],
    "supply_chain.py": ["test_supply_chain.py"],
    "validate_round.py": ["test_validate_round.py"],
    "verify_rules.py": ["test_verify_rules.py"],
}

# These named test methods are representative behavioral tests, rather than
# import or discovery smoke tests. Keep each entry tied to its dedicated file.
NONTRIVIAL_TESTS = {
    "board.py": ("test_board.py", "test_create_job_and_enforce_state_machine_guards"),
    "blast_radius.py": ("test_blast_radius.py", "test_low_risk_small_change_with_tests"),
    "check_integrity.py": ("test_integrity.py", "test_repository_passes_all_integrity_checks"),
    "context_pack.py": ("test_context_pack.py", "test_build_context_pack_excludes_holdouts_and_enforces_blind_review_and_budget"),
    "init_factory.py": ("test_init_factory.py", "test_scaffolds_factory_and_detects_clean_git_and_speckit"),
    "mutate.py": ("test_mutate.py", "test_run_diff_mutation_kills_and_reports_survivors"),
    "pr_loop.py": ("test_pr_loop.py", "test_sync_branch_clean_merge_and_conflict_abort"),
    "run_checks.py": ("test_run_checks.py", "test_runs_configured_checks_and_writes_json_and_markdown_reports"),
    "serve_dashboard.py": ("test_serve_dashboard.py", "test_serves_dashboard_worktree_artifacts_diff_api_and_blocks_traversal"),
    "supply_chain.py": ("test_supply_chain.py", "test_openapi_json_and_yaml_breaking_changes"),
    "validate_round.py": ("test_validate_round.py", "test_accepts_four_complete_pass_reviews_including_na_and_leading_blank_lines"),
    "verify_rules.py": ("test_verify_rules.py", "test_diff_coverage_lcov_pass_and_fail"),
}


class TestCoverageMatrix(unittest.TestCase):
    def test_matrix_covers_all_scripts(self) -> None:
        scripts_dir = REPO_ROOT / "skills" / "specforge" / "scripts"
        actual_scripts = {path.name for path in scripts_dir.glob("*.py")}

        self.assertEqual(set(SCRIPT_TEST_COVERAGE), actual_scripts)

    def test_every_script_has_a_dedicated_test_file(self) -> None:
        tests_dir = REPO_ROOT / "tests"

        for script, test_files in SCRIPT_TEST_COVERAGE.items():
            with self.subTest(script=script):
                self.assertTrue(test_files, f"{script} has no mapped test files")
                for test_file in test_files:
                    self.assertTrue(
                        (tests_dir / test_file).is_file(),
                        f"{script} maps to missing test file {test_file}",
                    )

    def test_every_script_has_a_nontrivial_behavior_test(self) -> None:
        tests_dir = REPO_ROOT / "tests"

        self.assertEqual(set(NONTRIVIAL_TESTS), set(SCRIPT_TEST_COVERAGE))
        for script, (test_file, method_name) in NONTRIVIAL_TESTS.items():
            with self.subTest(script=script):
                self.assertIn(
                    test_file,
                    SCRIPT_TEST_COVERAGE[script],
                    f"{test_file} is not mapped as a dedicated test for {script}",
                )
                test_source = (tests_dir / test_file).read_text(encoding="utf-8")
                self.assertIn(
                    f"def {method_name}(",
                    test_source,
                    f"{script} is missing its declared non-trivial test {method_name}",
                )


if __name__ == "__main__":
    unittest.main()
