"""Committed-disk verdict pin for scripts/cost_accounting_audit.py (H5).

The hermetic seam suite (test_cost_accounting_audit_seams.py) exercises the
audit only against synthetic fixtures. This module pins the audit's PASS verdict
against the REAL committed artifacts on disk, so the cost-accounting finding
cannot silently drift:

  - the canonical H004V106 forward block (608 formations, cutoff 2026-09-30) is
    byte-identical to the frozen hash;
  - the evaluator applies a flat constant ``COST_1X = BASE_COST_TURN * 2`` and
    subtracts it from every formation's gross spread, so the net high-low
    difference equals the gross difference exactly;
  - all 15 predeclared checks pass;
  - the block reports gross and net means but none of the section-5 separate
    accounting fields (fees / slippage / turnover / exposure / benchmark /
    funding_pnl);
  - the frozen artifact hash still matches the value the audit quotes.

Read-only: no network, no writes. stdlib-only. Path constants are re-anchored to
the repository root in setUpClass so the test is CWD-independent.
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "cost_accounting_audit.py"

spec = importlib.util.spec_from_file_location("cost_accounting_audit_committed", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literal for the frozen canonical hash (kept here so a change to the
# module constant alone cannot satisfy this test).
EXPECTED_CANONICAL = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
EXPECTED_N_FORMATIONS = 608
EXPECTED_COST_1X = 0.001
EXPECTED_DIFF_GROSS = 0.6165223953929935
EXPECTED_DIFF_NET = 0.6165223953929935


def _reanchor_paths() -> None:
    art = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    mod.ART = art
    mod.CANONICAL_BLOCK_PATH = art / "forward_block" / "forward_block_evaluation.json"
    mod.EVALUATOR_PATH = ROOT / "scripts" / "eval_forward_block.py"
    mod.OUT_DIR = ROOT / "research_state" / "cost_accounting_audit_20261129"


class CommittedCostAccountingAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.CANONICAL_BLOCK_PATH, mod.EVALUATOR_PATH]
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise unittest.SkipTest(
                "committed artifacts absent in this checkout: " + ", ".join(missing)
            )
        cls.result = mod.audit_cost_accounting()

    def test_verdict_is_pass_with_no_failed_checks(self):
        res = self.result
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["checks_total"], 15)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_COST_ACCOUNTING_AUDIT")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_canonical_block_identity_checks(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        for name in ("canonical_block_sha256", "anchor_id", "block_sealed",
                     "data_cutoff_utc", "n_formations_exact"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["n_formations_exact"]["actual"], EXPECTED_N_FORMATIONS)

    def test_cost_model_is_flat_constant(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        for name in ("cost_base_cost_turn", "cost_multiplier", "cost_1x",
                     "cost_not_turnover_scaled"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertAlmostEqual(self.result["cost_model"]["cost_1x"], EXPECTED_COST_1X)
        self.assertFalse(any(self.result["cost_model"]["forbidden_tokens_present"].values()))

    def test_net_high_low_diff_equals_gross(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        self.assertTrue(checks["high_low_diff_net_equals_gross"]["passed"])
        self.assertTrue(checks["high_net_equals_gross_minus_cost"]["passed"])
        self.assertTrue(checks["low_net_equals_gross_minus_cost"]["passed"])
        means = self.result["block_means"]
        self.assertAlmostEqual(means["high_low_diff_gross"], EXPECTED_DIFF_GROSS)
        self.assertAlmostEqual(means["high_low_diff_net_1x"], EXPECTED_DIFF_NET)
        findings = {f["id"]: f for f in self.result["findings"]}
        self.assertAlmostEqual(findings["cost_invariant_spread"]["cost_1x"],
                               EXPECTED_COST_1X)

    def test_separate_fields_absent_and_gate_uses_net(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        self.assertTrue(checks["required_separate_fields_absent"]["passed"])
        self.assertTrue(checks["gross_and_net_fields_present"]["passed"])
        self.assertTrue(checks["economic_significance_gate_uses_net"]["passed"])
        findings = {f["id"]: f for f in self.result["findings"]}
        self.assertEqual(findings["separate_fields_not_reported"]["present_in_block"], [])

    def test_frozen_hash_matches_committed_artifact(self):
        self.assertEqual(mod.sha256_file(mod.CANONICAL_BLOCK_PATH), EXPECTED_CANONICAL)
        self.assertEqual(mod.CANONICAL_SHA256, EXPECTED_CANONICAL)
        self.assertEqual(self.result["canonical_sha256"], EXPECTED_CANONICAL)
        self.assertEqual(self.result["audited_artifact"],
                         "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/"
                         "forward_block/forward_block_evaluation.json")

    def test_pin_is_a_real_constraint_wrong_hash_fails(self):
        with patch.object(mod, "CANONICAL_SHA256", "0" * 64):
            res = mod.audit_cost_accounting()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("canonical_block_sha256", failed)

    def test_pin_is_a_real_constraint_wrong_n_formations_fails(self):
        with tempfile.TemporaryDirectory() as td:
            block = json.loads(mod.CANONICAL_BLOCK_PATH.read_text())
            block["n_formations"] = 1
            block_path = Path(td) / "canonical.json"
            block_path.write_text(json.dumps(block))
            with patch.object(mod, "CANONICAL_BLOCK_PATH", block_path), \
                 patch.object(mod, "CANONICAL_SHA256", mod.sha256_file(block_path)):
                res = mod.audit_cost_accounting()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("n_formations_exact", failed)


if __name__ == "__main__":
    unittest.main()