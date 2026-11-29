"""Committed-disk verdict pin for scripts/eval_forward_block_source_integrity_audit.py (H5).

The hermetic seam suite (test_eval_forward_block_source_integrity_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the
audit's PASS verdict against the REAL committed sources on disk, so the
source-integrity finding cannot silently drift:

  - scripts/eval_forward_block.py on disk is byte-identical to its committed
    git blob (sha256 aa25b3ae...); no silent edit to the load-bearing
    evaluator is present;
  - the cost model is the flat constant COST_1X = BASE_COST_TURN * 2 = 0.001
    with no turnover/exposure/benchmark/fee/slippage token;
  - ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05 and MIN_ASSETS_DECILES = 20 are
    present in source;
  - dispersion_state_rule is trailing_window_outer_deciles;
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
SPEC_PATH = ROOT / "scripts" / "eval_forward_block_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location("eval_forward_block_source_integrity_committed", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test).
EXPECTED_SRC_SHA256 = "aa25b3aebd4ed9519c38c6d9aab2d4058a46309746f908644a49bfa485506bff"
EXPECTED_COST_1X = 0.001
EXPECTED_ECONOMIC_THRESHOLD = 0.05
EXPECTED_MIN_ASSETS = 20
EXPECTED_STATE_RULE = "trailing_window_outer_deciles"


def _reanchor_paths() -> None:
    mod.EVAL_SRC_PATH = ROOT / "scripts" / "eval_forward_block.py"
    mod.EVAL_SRC_REL = "scripts/eval_forward_block.py"
    mod.OUT_DIR = ROOT / "research_state" / "eval_forward_block_source_integrity_20261129"


class CommittedSourceIntegrityAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.EVAL_SRC_PATH]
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
        self.assertEqual(res["audit_id"], "H004V106_EVAL_FORWARD_BLOCK_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_source_integrity_disk_matches_committed_blob(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("evaluator_file_exists",
                     "disk_sha256_matches_expected_blob",
                     "disk_sha256_matches_git_blob"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["disk_sha256_matches_expected_blob"]["actual"],
                         EXPECTED_SRC_SHA256)
        self.assertEqual(mod.sha256_file(mod.EVAL_SRC_PATH), EXPECTED_SRC_SHA256)
        self.assertEqual(res["source_sha256"], EXPECTED_SRC_SHA256)

    def test_cost_model_is_flat_constant(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("cost_base_cost_turn", "cost_multiplier", "cost_1x",
                     "net_assignment_present", "cost_not_turnover_scaled"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertAlmostEqual(res["cost_model"]["cost_1x"], EXPECTED_COST_1X)
        self.assertFalse(any(res["cost_model"]["forbidden_tokens_present"].values()))

    def test_gate_constants_are_pinned(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["economic_significance_threshold"]["passed"])
        self.assertTrue(checks["min_assets_deciles"]["passed"])
        self.assertAlmostEqual(res["gate_constants"]["economic_significance_threshold"],
                               EXPECTED_ECONOMIC_THRESHOLD)
        self.assertEqual(res["gate_constants"]["min_assets_deciles"], EXPECTED_MIN_ASSETS)

    def test_state_rule_is_trailing_outer_deciles(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["state_rule_is_trailing_outer_deciles"]["passed"])
        self.assertEqual(res["gate_constants"]["dispersion_state_rule"],
                         EXPECTED_STATE_RULE)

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

    def test_no_frozen_artifacts_modified(self):
        self.assertEqual(self.result["frozen_artifacts_modified"], [])
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()
