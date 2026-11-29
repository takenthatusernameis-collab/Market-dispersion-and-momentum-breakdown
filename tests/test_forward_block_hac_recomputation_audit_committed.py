"""Committed-disk verdict pin for scripts/forward_block_hac_recomputation_audit.py (H5).

The hermetic seam suite (test_forward_block_hac_recomputation_audit_seams.py)
exercises the audit only against synthetic fixtures. This module pins the audit's
PASS verdict against the REAL committed artifacts on disk, so the inference
claims that the H10 decision and the protocol's autocorrelation-aware inference
requirement rest on cannot silently drift:

  - the canonical H004V106 forward block (608 formations, cutoff 2026-09-30) is
    internally consistent under independent HAC recomputation from its formations
    array (point estimate reproduces exactly; the recorded nw_variance is within
    the standard-method envelope);
  - all 17 predeclared checks pass;
  - the recorded addendum's derived fields are internally consistent
    (nw_se = sqrt(nw_variance), t = diff/nw_se, ci95 = diff +/- 1.96*nw_se);
  - the method-dependence finding is present and correctly structured
    (pooled-contrast variants -> CI includes 0; OLS-contrast variant -> CI
    excludes 0);
  - the frozen artifact hashes still match the values the audit quotes.

Read-only: no network, no writes. stdlib-only (the audit module imports no
numpy/pandas), so it runs in the dep-light environment too. Path constants are
re-anchored to the repository root in setUpClass so the test is CWD-independent.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "forward_block_hac_recomputation_audit.py"

spec = importlib.util.spec_from_file_location("forward_block_hac_recompute_audit_committed", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Frozen hash literal the audit is expected to quote (kept here as an independent
# copy so a change to the module constant alone cannot satisfy this test).
EXPECTED_CANONICAL = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"

# Independent literals for the load-bearing point-estimate fields.
EXPECTED_N_FORMATIONS = 608
EXPECTED_N_HIGH = 61
EXPECTED_N_LOW = 90
EXPECTED_MEAN_HIGH = 0.5399613009588848
EXPECTED_MEAN_LOW = -0.07656109443410872
EXPECTED_DIFF = 0.6165223953929936
EXPECTED_RECORDED_VARIANCE = 0.15857787217962968


def _reanchor_paths() -> None:
    art = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    mod.ARTIFACT_DIR = art
    mod.CANONICAL_BLOCK_PATH = art / "forward_block" / "forward_block_evaluation.json"
    mod.ADDENDUM_PATH = art / "integrity_audit" / "forward_block_hac_addendum_20261024.json"
    mod.OUT_DIR = art / "integrity_audit"


class CommittedHacRecomputationAuditVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        required = [mod.CANONICAL_BLOCK_PATH, mod.ADDENDUM_PATH]
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise unittest.SkipTest(
                "committed artifacts absent in this checkout: " + ", ".join(missing)
            )
        cls.result = mod.audit_forward_block_hac_recomputation()

    def test_verdict_is_pass_with_no_failed_checks(self):
        res = self.result
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["checks_total"], 17)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_FORWARD_BLOCK_HAC_RECOMPUTATION_AUDIT")

    def test_canonical_block_identity_checks(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        for name in ("canonical_block_sha256", "anchor_id", "block_sealed",
                     "data_cutoff_utc", "date_last"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")

    def test_point_estimate_reproduces_exactly(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        for name in ("n_formations_exact", "n_high_exact", "n_low_exact",
                     "mean_high_net", "mean_low_net", "diff_high_low_net",
                     "all_spread_net_finite"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")
        pe = res["recomputed"]["point_estimate"]
        self.assertEqual(res["recomputed"]["n_formations"], EXPECTED_N_FORMATIONS)
        self.assertEqual(res["recomputed"]["state_counts"]["high"], EXPECTED_N_HIGH)
        self.assertEqual(res["recomputed"]["state_counts"]["low"], EXPECTED_N_LOW)
        self.assertAlmostEqual(pe["mean_high_net"], EXPECTED_MEAN_HIGH, places=12)
        self.assertAlmostEqual(pe["mean_low_net"], EXPECTED_MEAN_LOW, places=12)
        self.assertAlmostEqual(pe["diff_high_low_net"], EXPECTED_DIFF, places=12)

    def test_addendum_internal_consistency_checks(self):
        checks = {c["check"]: c for c in self.result["checks"]}
        for name in ("recorded_nw_se_equals_sqrt_variance",
                     "recorded_t_stat_equals_diff_over_se",
                     "recorded_ci95_lower", "recorded_ci95_upper"):
            self.assertTrue(checks[name]["passed"], f"{name} failed: {checks[name]}")

    def test_recorded_variance_within_standard_envelope(self):
        res = self.result
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["recorded_variance_within_standard_envelope"]["passed"])
        self.assertEqual(res["recorded_addendum"]["nw_variance"], EXPECTED_RECORDED_VARIANCE)
        env = res["recomputed"]["variance_envelope"]
        self.assertLessEqual(env["min"], EXPECTED_RECORDED_VARIANCE)
        self.assertLessEqual(EXPECTED_RECORDED_VARIANCE, env["max"])
        self.assertEqual(env["lag"], 29)

    def test_method_dependence_finding_is_present_and_correct(self):
        res = self.result
        findings = {f["id"]: f for f in res["findings"]}
        self.assertEqual(set(findings), {
            "exact_closed_form_not_identified",
            "significance_is_method_dependent",
            "exploratory_only_no_promotion",
        })
        md = findings["significance_is_method_dependent"]
        # Pooled-contrast variants: CI includes 0 (not significant).
        for v in md["pooled_variants"]:
            self.assertTrue(v["ci_95_includes_zero"])
            self.assertLess(abs(v["t_stat"]), 1.96)
        # OLS-contrast variants: CI excludes 0 (significant).
        for v in md["ols_variants"]:
            self.assertFalse(v["ci_95_includes_zero"])
            self.assertGreater(abs(v["t_stat"]), 1.96)
        # The recorded addendum is in the not-significant camp.
        self.assertLess(abs(md["recorded_t_stat"]), 1.96)
        # The exact-closed-form finding quotes the recorded variance and envelope.
        ecf = findings["exact_closed_form_not_identified"]
        self.assertEqual(ecf["recorded_nw_variance"], EXPECTED_RECORDED_VARIANCE)
        self.assertIn("pooled_with_0th", ecf["recomputed_variants"])
        self.assertIn("ols_contrast", ecf["recomputed_variants"])

    def test_frozen_hash_matches_committed_artifact(self):
        self.assertEqual(mod.sha256_file(mod.CANONICAL_BLOCK_PATH), EXPECTED_CANONICAL)
        self.assertEqual(mod.CANONICAL_SHA256, EXPECTED_CANONICAL)
        self.assertEqual(self.result["canonical_sha256"], EXPECTED_CANONICAL)

    def test_pin_is_a_real_constraint_wrong_hash_fails(self):
        # Synthetic-drift self-test: if the module's frozen-hash constant is
        # tampered, the canonical_block_sha256 check must FAIL. This proves the
        # pin above is a real constraint, not a tautology.
        with patch.object(mod, "CANONICAL_SHA256", "0" * 64):
            res = mod.audit_forward_block_hac_recomputation()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("canonical_block_sha256", failed)

    def test_pin_is_a_real_constraint_wrong_point_estimate_fails(self):
        # Synthetic-drift self-test: if recompute returns a perturbed point
        # estimate, the diff_high_low_net check must FAIL.
        real_recompute = mod.recompute_hac

        def _perturbed(formations):
            out = real_recompute(formations)
            out["point_estimate"]["diff_high_low_net"] += 0.5
            return out

        with patch.object(mod, "recompute_hac", side_effect=_perturbed):
            res = mod.audit_forward_block_hac_recomputation()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("diff_high_low_net", failed)


if __name__ == "__main__":
    unittest.main()