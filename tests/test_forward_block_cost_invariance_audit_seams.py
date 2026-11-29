"""Hermetic seam tests for scripts/forward_block_cost_invariance_audit.py.

Exercises every pure seam (sha256_file, _mean, _group_by_state, analyse,
build_audit) and the full audit against synthetic fixtures, with no network
access and no reads of committed artifacts beyond the module import. The
synthetic block builder fixes a single symmetric per-leg cost c = 0.001 so the
algebraic invariance under test is exact.
"""
from __future__ import annotations

import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "forward_block_cost_invariance_audit.py"

spec = importlib.util.spec_from_file_location(
    "forward_block_cost_invariance_audit", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

C = 0.001  # symmetric per-leg cost used by the synthetic builder


def _formation(state, gross, formation_date="2025-01-01"):
    return {
        "dispersion": 0.1,
        "formation_date": formation_date,
        "n_assets": 27,
        "spread_gross": gross,
        "spread_net_1x": gross - C,
        "state": state,
    }


def _block(formations):
    """Build a block dict whose recorded aggregates are the true row means."""
    groups = mod._group_by_state(formations)
    high = [r["spread_net_1x"] for r in groups.get("high", [])]
    low = [r["spread_net_1x"] for r in groups.get("low", [])]
    mid = [r["spread_net_1x"] for r in groups.get("mid", [])]
    high_g = [r["spread_gross"] for r in groups.get("high", [])]
    low_g = [r["spread_gross"] for r in groups.get("low", [])]
    all_net = [r["spread_net_1x"] for r in formations]
    all_gross = [r["spread_gross"] for r in formations]
    hi_net = mod._mean(high)
    lo_net = mod._mean(low)
    return {
        "anchor_id": "H004V106",
        "formations": formations,
        "high_net_1x_mean": hi_net,
        "low_net_1x_mean": lo_net,
        "high_gross_mean": mod._mean(high_g),
        "low_gross_mean": mod._mean(low_g),
        "high_low_diff_net_1x": hi_net - lo_net,
        "high_low_diff_gross": mod._mean(high_g) - mod._mean(low_g),
        "spread_net_1x_mean": mod._mean(all_net),
        "spread_gross_mean": mod._mean(all_gross),
        "n_high": len(high),
        "n_low": len(low),
        "n_mid": len(mid),
    }


def _sample_formations():
    # 3 high, 2 low, 4 mid; distinct gross levels so means are non-trivial.
    return (
        [_formation("high", g) for g in (0.50, 0.60, 0.70)]
        + [_formation("low", g) for g in (-0.10, 0.00)]
        + [_formation("mid", g) for g in (0.02, 0.04, 0.06, 0.08)]
    )


class CostInvarianceSeamTests(unittest.TestCase):
    def test_mean_of_empty_is_nan(self):
        self.assertTrue(math.isnan(mod._mean([])))

    def test_group_by_state_partitions_rows(self):
        groups = mod._group_by_state(_sample_formations())
        self.assertEqual(len(groups["high"]), 3)
        self.assertEqual(len(groups["low"]), 2)
        self.assertEqual(len(groups["mid"]), 4)

    def test_sha256_file_matches_hashlib(self):
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.bin"
            p.write_bytes(b"hello")
            self.assertEqual(
                mod.sha256_file(p), hashlib.sha256(b"hello").hexdigest()
            )

    def test_per_formation_cost_is_constant_symmetric(self):
        res = mod.analyse(_block(_sample_formations()))
        cost = res["per_formation_cost"]
        self.assertTrue(cost["is_constant_symmetric"])
        self.assertAlmostEqual(cost["mean"], C, places=15)
        self.assertAlmostEqual(cost["max"] - cost["min"], 0.0, places=15)

    def test_reproduces_recorded_headline_from_rows(self):
        block = _block(_sample_formations())
        res = mod.analyse(block)
        self.assertTrue(res["checks"]["reproduces_recorded_headline_from_rows"])
        self.assertAlmostEqual(
            res["recomputed"]["high_low_diff_net_1x"],
            block["high_low_diff_net_1x"],
            places=15,
        )
        self.assertLessEqual(res["reproduce_gap"]["high_low_diff_net_1x"], 1e-12)

    def test_difference_is_cost_invariant(self):
        res = mod.analyse(_block(_sample_formations()))
        self.assertTrue(res["checks"]["difference_is_cost_invariant"])
        self.assertLessEqual(res["difference_cost_invariance_gap"], 1e-12)
        self.assertEqual(
            res["recorded"]["high_low_diff_net_1x"],
            res["recorded"]["high_low_diff_gross"],
        )

    def test_symmetric_stress_leaves_difference_unchanged(self):
        res = mod.analyse(_block(_sample_formations()))
        diff = res["recorded"]["high_low_diff_net_1x"]
        self.assertAlmostEqual(
            res["symmetric_stress"]["2x"]["high_low_diff_net_1x"], diff, places=15
        )
        self.assertAlmostEqual(
            res["symmetric_stress"]["3x"]["high_low_diff_net_1x"], diff, places=15
        )
        # ... but the level moves down by c and 2c respectively.
        self.assertAlmostEqual(
            res["symmetric_stress"]["2x"]["spread_net_1x_mean"],
            res["recorded"]["spread_net_1x_mean"] - C,
            places=15,
        )
        self.assertAlmostEqual(
            res["symmetric_stress"]["3x"]["spread_net_1x_mean"],
            res["recorded"]["spread_net_1x_mean"] - 2 * C,
            places=15,
        )

    def test_breakeven_multiple_is_gross_over_cost(self):
        res = mod.analyse(_block(_sample_formations()))
        be = res["breakeven_cost_multiple"]["spread_net_1x_mean"]
        expected = res["recorded"]["spread_gross_mean"] / C
        self.assertAlmostEqual(be, expected, places=9)
        self.assertTrue(res["checks"]["level_breakeven_is_finite"])

    def test_non_constant_cost_fails_invariance_check(self):
        formations = _sample_formations()
        # Perturb one row's net so the cost series is no longer a constant.
        formations[0]["spread_net_1x"] -= 0.01
        res = mod.analyse(_block(formations))
        self.assertFalse(
            res["checks"]["per_formation_cost_is_single_symmetric_constant"]
        )

    def test_build_audit_pass_with_correct_hash(self):
        block = _block(_sample_formations())
        audit = mod.build_audit(block, mod.EXPECTED_BLOCK_SHA256)
        self.assertEqual(audit["conclusion"], "PASS")
        self.assertEqual(audit["checks_passed"], audit["checks_total"])
        self.assertEqual(audit["status"], "EXPLORATORY_ONLY")
        self.assertFalse(audit["confirmatory_claim_allowed"])
        self.assertEqual(audit["frozen_artifacts_modified"], [])
        self.assertIn("audited_artifact", audit)
        self.assertIn("conclusion", audit)
        # JSON-serialisable.
        json.dumps(audit)

    def test_build_audit_fails_on_hash_mismatch(self):
        block = _block(_sample_formations())
        audit = mod.build_audit(block, "0" * 64)
        self.assertEqual(audit["conclusion"], "FAIL")
        self.assertFalse(audit["checks"]["block_hash_matches_frozen"])


if __name__ == "__main__":
    unittest.main()