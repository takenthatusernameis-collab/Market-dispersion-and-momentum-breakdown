"""Committed-disk verdict pin for scripts/funding_attribution_audit.py (H5).

The hermetic seam suite (test_funding_attribution_audit_seams.py) exercises the
audit only against synthetic fixtures. This module pins the audit's PASS verdict
against the REAL committed artifacts on disk, so the funding-attribution finding
cannot silently drift:

  - the canonical H004V106 forward block (608 formations, cutoff 2026-09-30) is
    byte-identical to the frozen hash;
  - ``scripts/eval_forward_block.py`` loads the funding panel but never uses it
    (standalone ``fd`` token count == 1), i.e. the net spread excludes funding;
  - all 12 predeclared checks pass;
  - the descriptive funding envelope covers 28 of 32 symbols, with the four
    zero-row symbols recorded as a coverage limitation (not a failure);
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
SPEC_PATH = ROOT / "scripts" / "funding_attribution_audit.py"

spec = importlib.util.spec_from_file_location("funding_attribution_audit_committed", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literal for the frozen canonical hash (kept here so a change to the
# module constant alone cannot satisfy this test).
EXPECTED_CANONICAL = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
EXPECTED_N_FORMATIONS = 608
EXPECTED_N_SYMBOLS = 32
EXPECTED_SYMBOLS_WITH_ROWS = 28
EXPECTED_ZERO_ROW_SYMBOLS = ["1INCHUSDT", "AAVEUSDT", "ACHUSDT", "AGLDUSDT"]
EXPECTED_FD_TOKEN_COUNT = 1


def _reanchor_paths() -> None:
    art = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    mod.ART = art
    mod.PANEL_DIR = art / "data" / "panels"
    mod.CANONICAL_BLOCK_PATH = art / "forward_block" / "forward_block_evaluation.json"
    mod.EVALUATOR_PATH = ROOT / "scripts" / "eval_forward_block.py"
    mod.OUT_DIR = ROOT / "research_state" / "funding_attribution_audit_20261129"


class CommittedFundingAttributionAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.CANONICAL_BLOCK_PATH, mod.EVALUATOR_PATH, mod.PANEL_DIR]
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise unittest.SkipTest(
                "committed artifacts absent in this checkout: " + ", ".join(missing)
            )
        cls.result = mod.audit_funding_attribution()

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
        self.assertEqual(res["audit_id"], "H004V106_FUNDING_ATTRIBUTION_AUDIT")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_canonical_block_identity_checks(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        for name in ("canonical_block_sha256", "anchor_id", "block_sealed",
                     "data_cutoff_utc", "date_last", "n_formations_exact"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        self.assertEqual(checks["n_formations_exact"]["actual"], EXPECTED_N_FORMATIONS)

    def test_funding_loaded_but_unused(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        self.assertTrue(checks["funding_loaded_in_evaluator"]["passed"])
        self.assertTrue(checks["funding_unused_in_evaluator"]["passed"])
        self.assertEqual(self.result["evaluator_usage"]["fd_token_count"],
                         EXPECTED_FD_TOKEN_COUNT)
        findings = {f["id"]: f for f in self.result["findings"]}
        self.assertEqual(findings["funding_not_modeled"]["fd_token_count"],
                         EXPECTED_FD_TOKEN_COUNT)

    def test_funding_envelope_coverage(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("funding_panels_present", "funding_coverage_sufficient",
                     "funding_rates_all_finite", "funding_envelope_cross_sectional"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        env = res["funding_envelope"]
        cs = env["cross_sectional"]
        self.assertEqual(env["n_symbols"], EXPECTED_N_SYMBOLS)
        self.assertEqual(cs["n_symbols_with_rows"], EXPECTED_SYMBOLS_WITH_ROWS)
        self.assertEqual(cs["symbols_with_zero_rows"], EXPECTED_ZERO_ROW_SYMBOLS)
        # The envelope is a magnitude measure, not a funding-adjusted spread.
        self.assertIsNotNone(cs["cumulative_rate_mean"])
        self.assertIsNotNone(cs["cumulative_rate_stdev"])
        findings = {f["id"]: f for f in res["findings"]}
        self.assertIn("Coverage limitation", findings["funding_magnitude"]["detail"])

    def test_frozen_hash_matches_committed_artifact(self):
        self.assertEqual(mod.sha256_file(mod.CANONICAL_BLOCK_PATH), EXPECTED_CANONICAL)
        self.assertEqual(mod.CANONICAL_SHA256, EXPECTED_CANONICAL)
        self.assertEqual(self.result["canonical_sha256"], EXPECTED_CANONICAL)
        self.assertEqual(self.result["audited_artifact"],
                         "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/"
                         "forward_block/forward_block_evaluation.json")

    def test_pin_is_a_real_constraint_wrong_hash_fails(self):
        with patch.object(mod, "CANONICAL_SHA256", "0" * 64):
            res = mod.audit_funding_attribution()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("canonical_block_sha256", failed)

    def test_pin_is_a_real_constraint_funding_used_fails(self):
        # Synthetic-drift self-test: if the evaluator used funding (a second fd
        # token), the funding_unused_in_evaluator check must FAIL.
        with tempfile.TemporaryDirectory() as td:
            eval_path = Path(td) / "eval_forward_block.py"
            eval_path.write_text(
                'fd = load_binance_panel("funding")\nx = fd["BTCUSDT"]\n')
            with patch.object(mod, "EVALUATOR_PATH", eval_path):
                res = mod.audit_funding_attribution()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("funding_unused_in_evaluator", failed)

    def test_pin_is_a_real_constraint_wrong_n_formations_fails(self):
        with tempfile.TemporaryDirectory() as td:
            block = json.loads(mod.CANONICAL_BLOCK_PATH.read_text())
            block["n_formations"] = 1
            block_path = Path(td) / "canonical.json"
            block_path.write_text(json.dumps(block))
            with patch.object(mod, "CANONICAL_BLOCK_PATH", block_path), \
                 patch.object(mod, "CANONICAL_SHA256", mod.sha256_file(block_path)):
                res = mod.audit_funding_attribution()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("n_formations_exact", failed)


if __name__ == "__main__":
    unittest.main()