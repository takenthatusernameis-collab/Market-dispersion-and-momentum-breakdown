"""Committed-disk verdict pin for scripts/free_source_credential_hygiene_audit.py (H5).

The hermetic seam suite (test_free_source_credential_hygiene_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the
audit's PASS verdict against the REAL committed sources on disk, so the
free-source/credential-hygiene finding cannot silently drift:

  - the free-data refresh path (refresh_free_data.py + fetch_coinmetrics_marketcap.py
    + fetch_binance_data.py + fetch_missing_october_zips.py) references only the
    two documented free public hosts (community-api.coinmetrics.io,
    data.binance.vision);
  - no credential literal and no credential-bearing request header (only Accept);
  - no printed secret; the keyless provenance literal is present;
  - free-tier 403 and missing archive months are recorded as exclusions with no
    fill/forward-fill/interpolate/synthetic token;
  - no order/trading execution path;
  - each of the four scripts is byte-identical to its committed git blob;
  - all 21 predeclared checks pass;
  - no frozen artifact is modified.

The pin is a real constraint: tampering a quoted expected blob sha256 or the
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
SPEC_PATH = ROOT / "scripts" / "free_source_credential_hygiene_audit.py"

spec = importlib.util.spec_from_file_location("free_source_credential_hygiene_committed", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test).
EXPECTED_BLOB_SHA256 = {
    "scripts/refresh_free_data.py":
        "c83f2f0ac383b868fa5fef9abe2d914bbb1b2b6645f9572aeb850cf36811cce0",
    "scripts/fetch_coinmetrics_marketcap.py":
        "86c586f50f866ed93544b3d6601000da9e7a224b4e9635dc65850d61b8e030ac",
    "scripts/fetch_binance_data.py":
        "e8bb0a8bebbc566ede76dd099d6ca34aa969c2d93f50cd6a046f0df0328cc403",
    "scripts/fetch_missing_october_zips.py":
        "daf8a21707bd4a68a5007b3de5c8fe2c83a85cfea6fbb63862dee44b1671b93a",
}
EXPECTED_HOSTS = ["community-api.coinmetrics.io", "data.binance.vision"]


def _reanchor_paths() -> None:
    mod.ROOT = ROOT
    mod.OUT_DIR = ROOT / "research_state" / "free_source_credential_hygiene_20261129"


class CommittedFreeSourceHygieneAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [ROOT / rel for rel in mod.AUDITED_FILES]
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise unittest.SkipTest(
                "committed source absent in this checkout: " + ", ".join(missing)
            )
        cls.result = mod.audit_free_source_hygiene()

    def test_verdict_is_pass_with_no_failed_checks(self):
        res = self.result
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["checks_total"], 21)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_FREE_SOURCE_CREDENTIAL_HYGIENE")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_only_documented_free_hosts(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["only_documented_free_hosts"]["passed"])
        self.assertEqual(res["observed_hosts"], EXPECTED_HOSTS)

    def test_no_credential_or_header_or_printed_secret(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("no_credential_literals",
                     "request_headers_are_accept_only",
                     "no_secret_printed",
                     "keyless_provenance_declared"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["no_credential_literals"]["detail"]["credential_matches_by_file"],
                         {rel: [] for rel in mod.AUDITED_FILES})

    def test_exclusions_not_synthesized_and_no_trading(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("free_tier_403_is_recorded_exclusion",
                     "missing_months_recorded_not_synthesized",
                     "no_trading_or_order_execution"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")

    def test_each_script_matches_committed_blob(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for rel in mod.AUDITED_FILES:
            self.assertTrue(checks[f"disk_sha256_matches_expected_blob::{rel}"]["passed"],
                            f"expected-blob pin failed for {rel}")
            self.assertTrue(checks[f"disk_sha256_matches_git_blob::{rel}"]["passed"],
                            f"git-blob pin failed for {rel}")
            self.assertEqual(mod.sha256_file(ROOT / rel), EXPECTED_BLOB_SHA256[rel])
        self.assertEqual(res["disk_sha256"], EXPECTED_BLOB_SHA256)

    def test_pin_is_a_real_constraint_wrong_git_hash_fails(self):
        with patch.object(mod, "git_blob_sha256", lambda rel: "0" * 64):
            res = mod.audit_free_source_hygiene()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertTrue(any("disk_sha256_matches_git_blob" in f for f in failed))

    def test_pin_is_a_real_constraint_wrong_expected_sha_fails(self):
        bad = {rel: "0" * 64 for rel in mod.EXPECTED_BLOB_SHA256}
        with patch.object(mod, "EXPECTED_BLOB_SHA256", bad):
            res = mod.audit_free_source_hygiene()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertTrue(any("disk_sha256_matches_expected_blob" in f for f in failed))

    def test_no_frozen_artifacts_modified(self):
        self.assertEqual(self.result["frozen_artifacts_modified"], [])
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()