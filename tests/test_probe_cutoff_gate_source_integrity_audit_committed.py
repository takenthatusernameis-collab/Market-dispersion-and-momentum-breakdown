"""Committed-disk verdict pin for scripts/probe_cutoff_gate_source_integrity_audit.py (H5).

The hermetic seam suite (test_probe_cutoff_gate_source_integrity_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the
audit's PASS verdict against the REAL committed sources on disk, so the
source-integrity finding cannot silently drift:

  - scripts/probe_cutoff_gate.py on disk is byte-identical to its committed
    git blob (sha256 cd671aed...); no silent edit to the load-bearing cutoff
    gate is present;
  - GATE_DATE = "2026-10-29" and CONTROL_MONTH = "2026-09" are present in
    source (the hard date floor is not lowered);
  - monthly_published requires both monthly klines and monthly fundingRate
    endpoints to be HTTP 200;
  - the final gate is UNBLOCKED only when target_published and archive_alive
    and gate_met_by_month_end (target >= "2026-10");
  - exit code is 0 only when UNBLOCKED, 1 otherwise;
  - the request sends only the Accept header and carries no
    authorization/bearer/api-key/apikey/x-api/secret/password/token header
    token;
  - all 12 predeclared checks pass;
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
SPEC_PATH = ROOT / "scripts" / "probe_cutoff_gate_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location(
    "probe_cutoff_gate_source_integrity_committed", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test).
EXPECTED_SRC_SHA256 = "cd671aedaed4578520cc39ac5d926a923b5dd2b46aafde7b389db9384a6709e1"
EXPECTED_GATE_DATE = "2026-10-29"
EXPECTED_CONTROL_MONTH = "2026-09"
EXPECTED_GATE_MONTH_MIN = "2026-10"


def _reanchor_paths() -> None:
    mod.GATE_SRC_PATH = ROOT / "scripts" / "probe_cutoff_gate.py"
    mod.GATE_SRC_REL = "scripts/probe_cutoff_gate.py"
    mod.OUT_DIR = ROOT / "research_state" / "probe_cutoff_gate_source_integrity_20261129"


class CommittedSourceIntegrityAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.GATE_SRC_PATH]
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
        self.assertEqual(res["checks_total"], 12)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_CUTOFF_GATE_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_source_integrity_disk_matches_committed_blob(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("gate_file_exists",
                     "disk_sha256_matches_expected_blob",
                     "disk_sha256_matches_git_blob"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["disk_sha256_matches_expected_blob"]["actual"],
                         EXPECTED_SRC_SHA256)
        self.assertEqual(mod.sha256_file(mod.GATE_SRC_PATH), EXPECTED_SRC_SHA256)
        self.assertEqual(res["source_sha256"], EXPECTED_SRC_SHA256)

    def test_gate_constants_are_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["gate_date_is_2026_10_29"]["passed"])
        self.assertTrue(checks["control_month_is_2026_09"]["passed"])
        self.assertTrue(checks["gate_met_requires_month_on_or_after_2026_10"]["passed"])
        self.assertEqual(res["gate_constants"]["gate_date"], EXPECTED_GATE_DATE)
        self.assertEqual(res["gate_constants"]["control_month"], EXPECTED_CONTROL_MONTH)
        self.assertEqual(res["gate_constants"]["gate_month_min"], EXPECTED_GATE_MONTH_MIN)

    def test_monthly_publication_requires_both_endpoints(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["monthly_published_requires_both_monthly_endpoints"]["passed"])

    def test_final_gate_and_exit_contract(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("final_gate_requires_all_three_conditions",
                     "exit_code_zero_only_when_unblocked"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")

    def test_request_header_is_accept_only_no_credential_tokens(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["request_header_is_accept_only"]["passed"])
        self.assertTrue(checks["no_credential_header_tokens"]["passed"])
        self.assertFalse(any(res["forbidden_header_tokens_present"].values()))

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
