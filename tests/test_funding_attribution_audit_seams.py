"""Hermetic seam tests for scripts/funding_attribution_audit.py.

Exercises every pure seam (sha256_file, check_equal, check_true, _ms_to_date,
load_funding_panel, funding_envelope, check_funding_usage_in_evaluator) and the
full audit function against synthetic fixtures, with no network access and no
reads of committed artifacts beyond the module import. The default-output
isolation test proves ``main`` never writes into the pinned integrity_audit/
directory.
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
SPEC_PATH = ROOT / "scripts" / "funding_attribution_audit.py"

spec = importlib.util.spec_from_file_location("funding_attribution_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# 2025-01-01T00:00:00Z and 2026-09-30T00:00:00Z in milliseconds.
MS_2025_01_01 = 1735689600000
MS_2026_09_30 = 1790726400000
MS_2023_06_01 = 1685577600000


def _funding_csv(path: Path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("symbol,calc_time,funding_interval_hours,last_funding_rate\n")
        for ms, rate in rows:
            fh.write(f"SYM,{ms},8,{rate}\n")


def _write_funding_panels(panel_dir: Path, n_with_rows: int, n_zero: int,
                          rate: float = 0.0001):
    """Create ``n_with_rows`` panels with in-window rows and ``n_zero`` panels
    with only out-of-window rows. Returns the panel directory."""
    panel_dir.mkdir(parents=True, exist_ok=True)
    for i in range(n_with_rows + n_zero):
        sym = f"SYM{i}USDT"
        if i < n_with_rows:
            rows = [(MS_2025_01_01, rate), (MS_2026_09_30, rate)]
        else:
            rows = [(MS_2023_06_01, rate)]
        _funding_csv(panel_dir / f"binance_funding_{sym}.csv", rows)
    return panel_dir


def _compliant_block():
    return {
        "anchor_id": "H004V106",
        "block_sealed": True,
        "data_cutoff_utc": "2026-09-30T00:00:00Z",
        "date_first": "2025-01-01",
        "date_last": "2026-08-31",
        "n_formations": 608,
    }


def _compliant_evaluator_source(uses_funding: bool = False) -> str:
    src = 'fd = load_binance_panel("funding")\n'
    if uses_funding:
        src += "x = fd['BTCUSDT']\n"
    return src


def _write_fixture(td: Path, uses_funding: bool = False):
    block_path = td / "canonical.json"
    block_path.write_text(json.dumps(_compliant_block()))
    eval_path = td / "eval_forward_block.py"
    eval_path.write_text(_compliant_evaluator_source(uses_funding))
    panel_dir = _write_funding_panels(td / "panels", n_with_rows=28, n_zero=4)
    return {
        "CANONICAL_BLOCK_PATH": block_path,
        "EVALUATOR_PATH": eval_path,
        "PANEL_DIR": panel_dir,
        "CANONICAL_SHA256": mod.sha256_file(block_path),
    }


class HelperSeamTests(unittest.TestCase):
    def test_check_equal_pass_and_fail(self):
        results = []
        mod.check_equal("a", 1, 1, results)
        mod.check_equal("b", 1, 2, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_check_true_pass_and_fail(self):
        results = []
        mod.check_true("a", True, True, results)
        mod.check_true("b", True, False, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"funding-attribution-audit"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())

    def test_ms_to_date(self):
        self.assertEqual(mod._ms_to_date(MS_2025_01_01), "2025-01-01")
        self.assertEqual(mod._ms_to_date(MS_2026_09_30), "2026-09-30")
        self.assertEqual(mod._ms_to_date(MS_2023_06_01), "2023-06-01")

    def test_load_funding_panel(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "binance_funding_X.csv"
            _funding_csv(p, [(MS_2025_01_01, 0.0002), (MS_2026_09_30, -0.0001)])
            rows = mod.load_funding_panel(p)
            self.assertEqual(rows, [(MS_2025_01_01, 0.0002), (MS_2026_09_30, -0.0001)])


class FundingEnvelopeSeamTests(unittest.TestCase):
    def test_per_symbol_and_cross_sectional(self):
        with tempfile.TemporaryDirectory() as td:
            panel_dir = _write_funding_panels(Path(td), n_with_rows=3, n_zero=0,
                                              rate=0.001)
            env = mod.funding_envelope("2025-01-01", "2026-09-30", panel_dir)
            self.assertEqual(env["n_symbols"], 3)
            for v in env["per_symbol"].values():
                self.assertEqual(v["n_rows"], 2)
                self.assertAlmostEqual(v["cumulative_rate"], 0.002)
            cs = env["cross_sectional"]
            self.assertEqual(cs["n_symbols_with_rows"], 3)
            self.assertEqual(cs["symbols_with_zero_rows"], [])
            self.assertAlmostEqual(cs["cumulative_rate_mean"], 0.002)
            self.assertTrue(cs["all_rates_finite"])

    def test_zero_row_symbols_are_recorded_not_fatal(self):
        with tempfile.TemporaryDirectory() as td:
            panel_dir = _write_funding_panels(Path(td), n_with_rows=2, n_zero=2,
                                              rate=0.0005)
            env = mod.funding_envelope("2025-01-01", "2026-09-30", panel_dir)
            self.assertEqual(env["n_symbols"], 4)
            cs = env["cross_sectional"]
            self.assertEqual(cs["n_symbols_with_rows"], 2)
            self.assertEqual(cs["symbols_with_zero_rows"],
                             ["SYM2USDT", "SYM3USDT"])
            # envelope is computed over the symbols with rows only
            self.assertAlmostEqual(cs["cumulative_rate_mean"], 0.001)


class FundingUsageSeamTests(unittest.TestCase):
    def test_loaded_and_unused(self):
        out = mod.check_funding_usage_in_evaluator(_compliant_evaluator_source())
        self.assertTrue(out["loaded"])
        self.assertEqual(out["fd_token_count"], 1)

    def test_loaded_and_used(self):
        out = mod.check_funding_usage_in_evaluator(
            _compliant_evaluator_source(uses_funding=True))
        self.assertTrue(out["loaded"])
        self.assertEqual(out["fd_token_count"], 2)

    def test_not_loaded(self):
        out = mod.check_funding_usage_in_evaluator("x = 1\n")
        self.assertFalse(out["loaded"])
        self.assertEqual(out["fd_token_count"], 0)

    def test_fd_token_not_substring_of_other_words(self):
        # 'funding' contains no standalone 'fd' token; only the load line counts.
        out = mod.check_funding_usage_in_evaluator(
            'fd = load_binance_panel("funding")\n# funding funding\n')
        self.assertEqual(out["fd_token_count"], 1)


class AuditFunctionSeamTests(unittest.TestCase):
    def test_audit_passes_on_compliant_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(Path(td))):
                res = mod.audit_funding_attribution()
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["checks_failed"], 0)
            self.assertEqual(res["checks_total"], 12)
            self.assertEqual(res["status"], "EXPLORATORY_ONLY")
            self.assertEqual(res["hypothesis_id"], "H5")
            self.assertEqual(res["audit_id"], "H004V106_FUNDING_ATTRIBUTION_AUDIT")
            self.assertEqual(res["frozen_artifacts_modified"], [])
            ids = {f["id"] for f in res["findings"]}
            self.assertEqual(ids, {"funding_not_modeled", "funding_magnitude",
                                   "exploratory_only_no_promotion"})

    def test_audit_fails_on_wrong_hash(self):
        with tempfile.TemporaryDirectory() as td:
            patches = _write_fixture(Path(td))
            patches["CANONICAL_SHA256"] = "0" * 64
            with patch.multiple(mod, **patches):
                res = mod.audit_funding_attribution()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("canonical_block_sha256", failed)

    def test_audit_fails_when_funding_is_used(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(Path(td), uses_funding=True)):
                res = mod.audit_funding_attribution()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("funding_unused_in_evaluator", failed)

    def test_audit_fails_on_wrong_n_formations(self):
        with tempfile.TemporaryDirectory() as td:
            patches = _write_fixture(Path(td))
            block = json.loads(patches["CANONICAL_BLOCK_PATH"].read_text())
            block["n_formations"] = 1
            patches["CANONICAL_BLOCK_PATH"].write_text(json.dumps(block))
            patches["CANONICAL_SHA256"] = mod.sha256_file(patches["CANONICAL_BLOCK_PATH"])
            with patch.multiple(mod, **patches):
                res = mod.audit_funding_attribution()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("n_formations_exact", failed)

    def test_audit_fails_on_insufficient_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            patches = _write_fixture(Path(td))
            # Replace panels with only 10 in-window symbols (< 20).
            import shutil
            shutil.rmtree(patches["PANEL_DIR"])
            _write_funding_panels(patches["PANEL_DIR"], n_with_rows=10, n_zero=0)
            with patch.multiple(mod, **patches):
                res = mod.audit_funding_attribution()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("funding_coverage_sufficient", failed)


class DefaultOutputIsolationTests(unittest.TestCase):
    """The CLI must never write into the committed integrity_audit/ directory
    (its file count is pinned at 27 by frozen-reference guards), and the default
    output location must be the research_state audit dir, not integrity_audit/."""

    def test_main_default_writes_to_research_state_not_integrity_audit(self):
        committed = (ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
                     / "integrity_audit")
        before = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            patches = _write_fixture(Path(td))
            patches["OUT_DIR"] = out_dir
            with patch.multiple(mod, **patches):
                rc = mod.main([])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
        after = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        self.assertEqual(before, after,
                         "default run must not write into the committed integrity_audit/ dir")

    def test_default_out_dir_is_research_state_not_integrity_audit(self):
        # The module's own default OUT_DIR must be the research_state audit dir.
        self.assertEqual(mod.OUT_DIR,
                         ROOT / "research_state" / "funding_attribution_audit_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))

    def test_explicit_output_dir_writes_there(self):
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            with patch.multiple(mod, **_write_fixture(Path(td))):
                rc = mod.main(["--output-dir", str(out_dir)])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
            data = json.loads(written[0].read_text())
            self.assertEqual(data["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()