"""Committed-disk verdict pin for scripts/record_session_record_source_integrity_audit.py (H5).

The hermetic seam suite (test_record_session_record_source_integrity_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the
audit's PASS verdict against the REAL committed sources on disk, so the
source-integrity finding cannot silently drift:

  - scripts/record_session_record.py on disk is byte-identical to its committed
    git blob (sha256 739c157d...); no silent edit to the durable-state
    session-record writer is present;
  - REQUIRED pins ("session_id", "timestamp_utc", "action", "outcome",
    "verification");
  - session_id must start with "session_";
  - record_key produces a "session_record_<stem>" manifest key;
  - the manifest path is research_state/run_manifest.json;
  - the script idempotently appends to session_records, sorts the index,
    repoints session_record_latest and sets last_updated_utc;
  - the source carries no credential-bearing header token;
  - all 13 predeclared checks pass;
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
SPEC_PATH = ROOT / "scripts" / "record_session_record_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location(
    "record_session_record_source_integrity_committed", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test).
EXPECTED_SRC_SHA256 = "739c157de4d3075bf5a74139ecb4659662989273e9c9f1dd68397773b1181013"
EXPECTED_REQUIRED = (
    "session_id",
    "timestamp_utc",
    "action",
    "outcome",
    "verification",
)
EXPECTED_SESSION_ID_PREFIX = "session_"
EXPECTED_KEY_PREFIX = "session_record_"
EXPECTED_MANIFEST_DIR = "research_state"
EXPECTED_MANIFEST_FILE = "run_manifest.json"


def _reanchor_paths() -> None:
    mod.SRC_PATH = ROOT / "scripts" / "record_session_record.py"
    mod.SRC_REL = "scripts/record_session_record.py"
    mod.OUT_DIR = (
        ROOT / "research_state" / "record_session_record_source_integrity_20261129"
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
        self.assertEqual(res["checks_total"], 13)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_RECORD_SESSION_RECORD_SOURCE_INTEGRITY")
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

    def test_required_fields_are_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["required_fields_are_session_id_timestamp_action_outcome_verification"]["passed"])
        self.assertEqual(res["required_fields"], list(EXPECTED_REQUIRED))

    def test_session_id_prefix_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["session_id_prefix_enforced"]["passed"])
        self.assertEqual(res["session_id_prefix"], EXPECTED_SESSION_ID_PREFIX)

    def test_key_prefix_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["record_key_produces_session_record_stem_key"]["passed"])
        self.assertEqual(res["key_prefix"], EXPECTED_KEY_PREFIX)

    def test_manifest_path_is_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["manifest_path_is_research_state_run_manifest_json"]["passed"])
        self.assertEqual(res["manifest_dir"], EXPECTED_MANIFEST_DIR)
        self.assertEqual(res["manifest_file"], EXPECTED_MANIFEST_FILE)

    def test_session_records_idempotent_append_and_sort(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["session_records_idempotent_append_and_sort"]["passed"])
        self.assertTrue(res["session_records_append"]["session_records_setdefault"])
        self.assertTrue(res["session_records_append"]["idempotent_append"])
        self.assertTrue(res["session_records_append"]["sorted_index"])

    def test_latest_pointer_and_last_updated_utc_updated(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["session_record_latest_and_last_updated_utc_updated"]["passed"])
        self.assertTrue(res["latest_pointer"]["latest_repointed"])
        self.assertTrue(res["latest_pointer"]["last_updated_set"])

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
