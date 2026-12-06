"""Hermetic seam tests for scripts/forward_block_hac_recomputation_audit.py.

Exercises every pure seam (sha256_file, load_json, check_equal, check_close,
_is_finite, _dot_lag, _nw_sum_variance, _ols_contrast_hac, _variant_stats,
recompute_hac) and the full audit function against synthetic fixtures, with no
network access and no reads of committed artifacts beyond the module import.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "forward_block_hac_recomputation_audit.py"

spec = importlib.util.spec_from_file_location("forward_block_hac_recompute_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _formation(state="mid", net=0.0, dispersion=0.1, n_assets=27,
               formation_date="2025-01-01"):
    return {
        "dispersion": dispersion,
        "formation_date": formation_date,
        "n_assets": n_assets,
        "spread_gross": net + 0.001,
        "spread_net_1x": net,
        "state": state,
    }


def _compliant_block(formations):
    return {
        "anchor_id": "H004V106",
        "block_sealed": True,
        "data_cutoff_utc": "2026-09-30T00:00:00Z",
        "date_last": "2026-08-31",
        "formations": formations,
    }


def _compliant_addendum(recomputed):
    """Build an addendum whose recorded fields are internally consistent and
    whose recorded nw_variance equals the pooled-with-0th variant (the envelope
    maximum), so the envelope check passes (min <= max <= max)."""
    pe = recomputed["point_estimate"]
    var = recomputed["standard_variants"]["pooled_with_0th"]["variance"]
    se = math.sqrt(var)
    diff = pe["diff_high_low_net"]
    return {
        "parent_audit": "forward_block_integrity_audit.json",
        "audited_artifact": "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json",
        "method": "Newey-West HAC on weighted contrast series",
        "details": {"horizon_days": 30, "lag": 29, "kernel": "Bartlett"},
        "results": {
            "n_formations": recomputed["n_formations"],
            "n_high": recomputed["state_counts"]["high"],
            "n_low": recomputed["state_counts"]["low"],
            "mean_high_net": pe["mean_high_net"],
            "mean_low_net": pe["mean_low_net"],
            "diff_high_low_net": diff,
            "nw_variance": var,
            "nw_se": se,
            "t_stat": diff / se,
            "ci_95": [diff - 1.96 * se, diff + 1.96 * se],
        },
    }


class HelperSeamTests(unittest.TestCase):
    def test_check_equal_pass_and_fail(self):
        results = []
        mod.check_equal("a", 1, 1, results)
        mod.check_equal("b", 1, 2, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_check_close_pass_and_fail(self):
        results = []
        mod.check_close("x", 1.0, 1.0 + 1e-10, 1e-9, results)
        mod.check_close("y", 1.0, 1.0 + 1e-8, 1e-9, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])
        self.assertLessEqual(results[0]["abs_diff"], results[0]["tolerance"])
        self.assertGreater(results[1]["abs_diff"], results[1]["tolerance"])

    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"hac-recompute-audit"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())

    def test_load_json(self):
        with tempfile.TemporaryDirectory() as td:
            jp = Path(td) / "d.json"
            jp.write_text(json.dumps({"k": [1, 2]}))
            self.assertEqual(mod.load_json(jp), {"k": [1, 2]})

    def test_is_finite(self):
        self.assertTrue(mod._is_finite(1.0))
        self.assertTrue(mod._is_finite(0.0))
        self.assertFalse(mod._is_finite(float("inf")))
        self.assertFalse(mod._is_finite(float("-inf")))
        self.assertFalse(mod._is_finite(float("nan")))

    def test_dot_lag(self):
        a = [1.0, 2.0, 3.0, 4.0]
        # lag 1: a[1]*a[0] + a[2]*a[1] + a[3]*a[2] = 2 + 6 + 12 = 20
        self.assertEqual(mod._dot_lag(a, a, 1), 20.0)
        # lag 0 is not used by _dot_lag callers but dot with itself at lag 2:
        # a[2]*a[0] + a[3]*a[1] = 3 + 8 = 11
        self.assertEqual(mod._dot_lag(a, a, 2), 11.0)
        # lag beyond length -> empty sum
        self.assertEqual(mod._dot_lag(a, a, 10), 0.0)

    def test_nw_sum_variance_zero_and_with0(self):
        series = [1.0, -1.0, 1.0, -1.0]
        # with only the 0th term (lag 0 not allowed; use include_zero and lag 0)
        v0 = mod._nw_sum_variance(series, 0, include_zero=True)
        self.assertAlmostEqual(v0, sum(x * x for x in series))
        # no 0th and lag 0 -> 0
        v1 = mod._nw_sum_variance(series, 0, include_zero=False)
        self.assertEqual(v1, 0.0)

    def test_variant_stats_relationships(self):
        diff = 0.6
        var = 0.16
        st = mod._variant_stats(diff, var)
        self.assertAlmostEqual(st["nw_se"], math.sqrt(var))
        self.assertAlmostEqual(st["t_stat"], diff / math.sqrt(var))
        self.assertAlmostEqual(st["ci_95"][0], diff - 1.96 * math.sqrt(var))
        self.assertAlmostEqual(st["ci_95"][1], diff + 1.96 * math.sqrt(var))
        # 0.6 / 0.4 = 1.5 -> CI = 0.6 +/- 0.784 -> includes 0
        self.assertTrue(st["ci_95_includes_zero"])

    def test_variant_stats_zero_variance_is_nan(self):
        st = mod._variant_stats(0.5, 0.0)
        self.assertTrue(math.isnan(st["nw_se"]))
        self.assertFalse(st["ci_95_includes_zero"])


class RecomputeHacTests(unittest.TestCase):
    def test_empty_formations(self):
        out = mod.recompute_hac([])
        self.assertEqual(out["n_formations"], 0)
        self.assertEqual(out["state_counts"], {"high": 0, "mid": 0, "low": 0})
        self.assertEqual(out["point_estimate"]["diff_high_low_net"], 0.0)

    def test_point_estimate_and_counts(self):
        formations = [
            _formation(state="high", net=0.5),
            _formation(state="high", net=0.7),
            _formation(state="low", net=-0.1),
            _formation(state="low", net=-0.3),
            _formation(state="mid", net=0.0),
        ]
        out = mod.recompute_hac(formations)
        self.assertEqual(out["n_formations"], 5)
        self.assertEqual(out["state_counts"], {"high": 2, "mid": 1, "low": 2})
        self.assertAlmostEqual(out["point_estimate"]["mean_high_net"], 0.6)
        self.assertAlmostEqual(out["point_estimate"]["mean_low_net"], -0.2)
        self.assertAlmostEqual(out["point_estimate"]["diff_high_low_net"], 0.8)
        self.assertFalse(out["finite_checks"]["any_non_finite"])

    def test_envelope_ordering(self):
        formations = [
            _formation(state="high", net=0.5),
            _formation(state="low", net=-0.1),
            _formation(state="mid", net=0.0),
        ]
        out = mod.recompute_hac(formations)
        env = out["variance_envelope"]
        self.assertLessEqual(env["min"], env["max"])
        self.assertEqual(env["lag"], 29)

    def test_non_finite_flag(self):
        formations = [_formation(state="high", net=float("inf"))]
        out = mod.recompute_hac(formations)
        self.assertTrue(out["finite_checks"]["any_non_finite"])


def _write_fixture(td, block=None, addendum=None):
    if block is None:
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="high", net=0.7),
            _formation(state="low", net=-0.1),
            _formation(state="low", net=-0.3),
            _formation(state="mid", net=0.0),
        ])
    if addendum is None:
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
    canonical = Path(td) / "canonical.json"
    addendum_path = Path(td) / "addendum.json"
    canonical.write_text(json.dumps(block))
    addendum_path.write_text(json.dumps(addendum))
    return {
        "CANONICAL_BLOCK_PATH": canonical,
        "ADDENDUM_PATH": addendum_path,
        "CANONICAL_SHA256": mod.sha256_file(canonical),
    }


class AuditFunctionSeamTests(unittest.TestCase):

    def test_audit_passes_on_compliant_fixture(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="high", net=0.7),
            _formation(state="low", net=-0.1),
            _formation(state="low", net=-0.3),
            _formation(state="mid", net=0.0),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                res = mod.audit_forward_block_hac_recomputation()
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["checks_failed"], 0)
            self.assertEqual(res["hypothesis_id"], "H5")
            self.assertEqual(res["status"], "EXPLORATORY_ONLY")
            self.assertEqual(len(res["findings"]), 3)

    def test_audit_fails_on_mean_mismatch(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="low", net=-0.1),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        addendum["results"]["mean_high_net"] = 999.0
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                res = mod.audit_forward_block_hac_recomputation()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("mean_high_net", failed)

    def test_audit_fails_on_state_count_mismatch(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="low", net=-0.1),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        addendum["results"]["n_high"] = 5
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                res = mod.audit_forward_block_hac_recomputation()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("n_high_exact", failed)

    def test_audit_fails_on_variance_outside_envelope(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="high", net=0.7),
            _formation(state="low", net=-0.1),
            _formation(state="low", net=-0.3),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        # Push the recorded variance far above the envelope max but keep the
        # derived fields internally consistent so ONLY the envelope check fails.
        big = addendum["results"]["nw_variance"] * 100.0
        se = math.sqrt(big)
        diff = addendum["results"]["diff_high_low_net"]
        addendum["results"]["nw_variance"] = big
        addendum["results"]["nw_se"] = se
        addendum["results"]["t_stat"] = diff / se
        addendum["results"]["ci_95"] = [diff - 1.96 * se, diff + 1.96 * se]
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                res = mod.audit_forward_block_hac_recomputation()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("recorded_variance_within_standard_envelope", failed)
            # The internal-consistency checks must still pass (only envelope fails).
            self.assertNotIn("recorded_nw_se_equals_sqrt_variance", failed)

    def test_audit_fails_on_internally_inconsistent_se(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="low", net=-0.1),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        addendum["results"]["nw_se"] = addendum["results"]["nw_se"] + 0.1
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                res = mod.audit_forward_block_hac_recomputation()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("recorded_nw_se_equals_sqrt_variance", failed)


class DefaultOutputIsolationTests(unittest.TestCase):
    """The CLI default must never write into the committed integrity_audit/
    directory (its file count is pinned at 29 by frozen-reference guards)."""

    def test_main_default_writes_to_tmp_not_committed_dir(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="high", net=0.7),
            _formation(state="low", net=-0.1),
            _formation(state="low", net=-0.3),
            _formation(state="mid", net=0.0),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        committed = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "integrity_audit"
        before = set(p.name for p in committed.glob("*.json"))
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                rc = mod.main([])
            self.assertEqual(rc, 0)
        after = set(p.name for p in committed.glob("*.json"))
        self.assertEqual(before, after,
                         "default run must not write into the committed integrity_audit/ dir")
        self.assertEqual(len(after), 41,
                         f"committed integrity_audit/ must stay pinned at 41 files, got {len(after)}")

    def test_explicit_output_dir_writes_there(self):
        block = _compliant_block([
            _formation(state="high", net=0.5),
            _formation(state="low", net=-0.1),
        ])
        addendum = _compliant_addendum(mod.recompute_hac(block["formations"]))
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            out_dir = td_path / "out"
            with patch.multiple(mod, **_write_fixture(td, block, addendum)):
                rc = mod.main(["--output-dir", str(out_dir)])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
            data = json.loads(written[0].read_text())
            self.assertEqual(data["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()