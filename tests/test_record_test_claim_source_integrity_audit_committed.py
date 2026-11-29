r"""Committed-disk verdict pin for scripts/record_test_claim_source_integrity_audit.py (H5).

The hermetic seam suite (test_record_test_claim_source_integrity_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the
audit's PASS verdict against the REAL committed sources on disk, so the
source-integrity finding cannot silently drift:

  - scripts/record_test_claim.py on disk is byte-identical to its committed
    git blob (sha256 b845a6de...); no silent edit to the verified-test-claim
    writer is present;
  - SNAPSHOT_PATH pins research_state/verified_test_claim_claim_snapshot.json;
  - MANIFEST_PATH pins research_state/run_manifest.json;
  - CLAIM_FORMAT pins ^(\d+)/(\d+)/(\d+)$;
  - the suite command is python3 -m unittest discover -s tests;
  - INPUT_DIRS is ("tests", "scripts") with discovery prefix "test";
  - the snapshot is written only on a passing suite;
  - the source carries no credential-bearing header token;
  - all 14 predeclared checks pass;
  - no frozen artifact is modified.

The pin is a real constraint: tampering the quoted expected blob sha256 or the
git-blob resolver must flip the verdict to FAIL.

Read-only: no network, no writes. stdlib-only. Path constants are re-anchored
to the repository root in setUpClass so the test is CWD-independent.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "record_test_claim_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location(
    "record_test_claim_source_integrity_committed", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test).
EXPECTED_SRC_SHA256 = "b845a6deda30bf3d5ea825e2f9887f23e879bd23b3d76ef7bf423b07e7fc6f55"
EXPECTED_SNAPSHOT_FILE = "verified_test_claim_claim_snapshot.json"
EXPECTED_MANIFEST_FILE = "run_manifest.json"
EXPECTED_STATE_DIR = "research_state"
EXPECTED_CLAIM_FORMAT = r"^(\d+)/(\d+)/(\d+)$"
EXPECTED_SUITE_COMMAND = "python3 -m unittest discover -s tests"
EXPECTED_INPUT_DIRS = ("tests", "scripts")
EXPECTED_DISCOVERY_PREFIX = "test"


def _reanchor_paths() -> None:
    mod.SRC_PATH = ROOT / "scripts" / "record_test_claim.py"
    mod.SRC_REL = "scripts/record_test_claim.py"
    mod.OUT_DIR = (
        ROOT / "research_state" / "record_test_claim_source_integrity_20261129"
    )


class CommittedSourceIntegrityAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.SRC_PATH]
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise unittest.SkipTest(
                "committed source absent in this checkout: " + ", ".join(missing)
            )
        cls.result = mod.audit_source_integrity()

    def test_verdict_is_pass_with_no_failed_checks(self):
        res = self.result
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["checks_total"], 14)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_RECORD_TEST_CLAIM_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_source_integrity_disk_matches_committed_blob(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("script_file_exists",
                     "disk_sha256_matches_expected_blob",
                     "disk_sha256_matches_git_blob"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["disk_sha256_matches_expected_blob"]["actual"],
                         EXPECTED_SRC_SHA256)
        self.assertEqual(mod.sha256_file(mod.SRC_PATH), EXPECTED_SRC_SHA256)
        self.assertEqual(res["source_sha256"], EXPECTED_SRC_SHA256)

    def test_snapshot_path_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["snapshot_path_is_verified_test_claim_claim_snapshot_json"]["passed"])
        self.assertEqual(res["snapshot_file"], EXPECTED_SNAPSHOT_FILE)

    def test_manifest_path_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["manifest_path_is_run_manifest_json"]["passed"])
        self.assertEqual(res["manifest_file"], EXPECTED_MANIFEST_FILE)

    def test_claim_format_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["claim_format_is_run_run_failures"]["passed"])
        self.assertEqual(res["claim_format"], EXPECTED_CLAIM_FORMAT)

    def test_suite_command_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["suite_command_is_unittest_discover"]["passed"])
        self.assertEqual(res["suite_command"], EXPECTED_SUITE_COMMAND)

    def test_input_dirs_and_discovery_prefix_are_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["input_dirs_are_tests_and_scripts"]["passed"])
        self.assertTrue(checks["discovery_prefix_is_test"]["passed"])
        self.assertEqual(res["input_dirs"], EXPECTED_INPUT_DIRS)
        self.assertEqual(res["discovery_prefix"], EXPECTED_DISCOVERY_PREFIX)

    def test_snapshot_only_written_on_passing_suite(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["snapshot_only_written_on_passing_suite"]["passed"])
        self.assertTrue(res["snapshot_only_written_on_pass"][
            "snapshot_not_written_on_fail"])
        self.assertTrue(res["snapshot_only_written_on_pass"]["pass_gate"])

    def test_no_credential_header_tokens(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["no_credential_header_tokens"]["passed"])
        self.assertFalse(any(res["forbidden_header_tokens_present"].values()))

    def test_stdlib_only_no_network(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["stdlib_only_no_numpy_pandas_import"]["passed"])
        self.assertTrue(checks["no_network_imports"]["passed"])

    def test_audit_writes_outside_integrity_audit(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["audit_writes_outside_integrity_audit"]["passed"])
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))

    def test_pin_is_a_real_constraint_wrong_git_hash_fails(self):
        with patch.object(mod, "git_blob_sha256", lambda rel: "0" * 64):
            res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_git_blob", failed)

    def test_pin_is_a_real_constraint_wrong_expected_sha_fails(self):
        with patch.object(mod, "EXPECTED_SRC_SHA256", "0" * 64):
            res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_expected_blob", failed)


if __name__ == "__main__":
    unittest.main()
