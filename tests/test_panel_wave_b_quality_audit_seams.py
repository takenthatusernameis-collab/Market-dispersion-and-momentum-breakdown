#!/usr/bin/env python3
"""Hermetic seam/branch tests for scripts/panel_wave_b_quality_audit.py.

Tests load the module by file path and redirect module-level path constants
(ROOT, EXP_DIR, QA_DIR, PREREG, H53_DIR, H53_AUDIT, PANEL_DIR,
CANONICAL_FORWARD_BLOCK, H10_FRESH_BLOCK, UNIVERSE_FRONTIER, GRID_V3_CONFIG)
to a temp tree. No real artifact is read or written; no network I/O.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock


def _load_module():
    """Load panel_wave_b_quality_audit.py by file path, returning the module."""
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "panel_wave_b_quality_audit.py"
    spec = importlib.util.spec_from_file_location("panel_wave_b_quality_audit", script_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["panel_wave_b_quality_audit"] = module
    spec.loader.exec_module(module)
    return module


class PanelWaveBQualityAuditSeamTests(unittest.TestCase):
    """Hermetic seam tests for the panel Wave-B quality audit script."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        self.module = _load_module()

        # Redirect all module-level path constants to the temp tree
        self.module.ROOT = self.tmp
        self.module.EXP_DIR = self.tmp / "artifacts" / self.module.EXP
        self.module.QA_DIR = self.module.EXP_DIR / "qa"
        self.module.PREREG = self.module.EXP_DIR / "preregistrations" / "PANELQA_WAVEB_001_v1.md"
        self.module.H53_DIR = self.tmp / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PANELNORM-WAVEB-001"
        self.module.H53_AUDIT = self.module.H53_DIR / "integrity_audit" / "panel_wave_b_normalization_2026-11-19T054929Z.json"
        self.module.PANEL_DIR = self.module.H53_DIR / "panels"
        self.module.CANONICAL_FORWARD_BLOCK = self.tmp / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "forward_block" / "forward_block_evaluation.json"
        self.module.H10_FRESH_BLOCK = self.tmp / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "forward_block_h10_fresh" / "forward_block_evaluation.json"
        self.module.UNIVERSE_FRONTIER = self.tmp / "research_state" / "universe_frontier.json"
        self.module.GRID_V3_CONFIG = self.tmp / "configs" / "dispersion_momentum_grid_v3.json"

        # Create minimal frozen hash files
        dummy_content = json.dumps({"dummy": "data"})
        dummy_hash = "4dff4ea340f0a823f15d3f4f01ab62eae0e5da579ccb851f8db9dfe84c58b2b3"  # sha256 of dummy_content
        for p in [
            self.module.CANONICAL_FORWARD_BLOCK,
            self.module.H10_FRESH_BLOCK,
            self.module.UNIVERSE_FRONTIER,
            self.module.GRID_V3_CONFIG,
        ]:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(dummy_content)

        # Override expected hashes to match our dummy content
        self.module.EXPECTED_FROZEN_SHA256 = {
            "canonical_forward_block": dummy_hash,
            "h10_fresh_block": dummy_hash,
            "universe_frontier": dummy_hash,
            "grid_v3_config": dummy_hash,
        }

        # Create a minimal H53 audit file
        self.module.H53_AUDIT.parent.mkdir(parents=True, exist_ok=True)
        self._write_h53_audit()

        # Create minimal panel CSV files
        self.module.PANEL_DIR.mkdir(parents=True, exist_ok=True)
        self._write_panel_csvs()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _write_h53_audit(self):
        """Write a minimal valid H53 audit JSON."""
        h53_audit = {
            "panels": [
                {"asset": "ark", "symbol": "ark", "kind": "klines", "path": "binance_klines_ark.csv", "sha256": "a" * 64, "n_rows": 10},
                {"asset": "ark", "symbol": "ark", "kind": "funding", "path": "binance_funding_ark.csv", "sha256": "b" * 64, "n_rows": 10},
                {"asset": "astr", "symbol": "astr", "kind": "klines", "path": "binance_klines_astr.csv", "sha256": "c" * 64, "n_rows": 10},
                {"asset": "astr", "symbol": "astr", "kind": "funding", "path": "binance_funding_astr.csv", "sha256": "d" * 64, "n_rows": 10},
            ]
        }
        self.module.H53_AUDIT.write_text(json.dumps(h53_audit))

    def _write_panel_csvs(self):
        """Write minimal valid panel CSV files matching the H53 audit."""
        # klines CSV header: open_time,open,high,low,close,volume
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        for i in range(10):
            ts = base_ts + i * 86400000
            for sym, sha in [("ark", "a" * 64), ("astr", "c" * 64)]:
                path = self.module.PANEL_DIR / f"binance_klines_{sym}.csv"
                if i == 0:
                    path.write_text("open_time,open,high,low,close,volume\n")
                with path.open("a") as f:
                    f.write(f"{ts},100.0,105.0,95.0,102.0,1000.0\n")

        # funding CSV header: calc_time,funding_interval_hours,last_funding_rate
        for i in range(10):
            ts = base_ts + i * 28800000  # 8-hour intervals
            for sym, sha in [("ark", "b" * 64), ("astr", "d" * 64)]:
                path = self.module.PANEL_DIR / f"binance_funding_{sym}.csv"
                if i == 0:
                    path.write_text("calc_time,funding_interval_hours,last_funding_rate\n")
                with path.open("a") as f:
                    f.write(f"{ts},8.0,0.0001\n")

    # ---- Pure helper tests ----

    def test_file_sha256(self):
        test_file = self.tmp / "test.txt"
        test_file.write_text("hello")
        self.assertEqual(self.module._file_sha256(test_file), "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824")

    def test_load_json(self):
        test_file = self.tmp / "test.json"
        test_file.write_text('{"key": "value"}')
        self.assertEqual(self.module._load_json(test_file), {"key": "value"})

    def test_utc_now_format(self):
        # Just verify it returns a string in the expected format
        now_str = self.module._utc_now()
        self.assertRegex(now_str, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_display_path_relative(self):
        # Inside the checkout (tmp is our ROOT)
        test_path = self.tmp / "subdir" / "file.txt"
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text("x")
        self.assertEqual(self.module._display_path(test_path), "subdir/file.txt")

    def test_display_path_absolute_outside(self):
        # Outside the checkout - use a path that can't be relative to tmp
        # Need to patch ROOT before the function uses it
        original_root = self.module.ROOT
        self.module.ROOT = Path("/different/root")
        try:
            test_path = Path("/different/root/subdir/file.txt")
            self.assertEqual(self.module._display_path(test_path), "/different/root/subdir/file.txt")
        finally:
            self.module.ROOT = original_root

    def test_utc_date(self):
        ms = int(datetime(2026, 5, 15, 12, 30, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(self.module._utc_date(ms), date(2026, 5, 15))

    def test_panel_filename(self):
        self.assertEqual(self.module.panel_filename("ark", "klines"), "binance_klines_ark.csv")
        self.assertEqual(self.module.panel_filename("astr", "funding"), "binance_funding_astr.csv")

    def test_expected_panels_ordering(self):
        h53_audit = {
            "panels": [
                {"asset": "astr", "symbol": "astr", "kind": "funding", "path": "binance_funding_astr.csv", "sha256": "x", "n_rows": 5},
                {"asset": "ark", "symbol": "ark", "kind": "klines", "path": "binance_klines_ark.csv", "sha256": "x", "n_rows": 5},
                {"asset": "astr", "symbol": "astr", "kind": "klines", "path": "binance_klines_astr.csv", "sha256": "x", "n_rows": 5},
                {"asset": "ark", "symbol": "ark", "kind": "funding", "path": "binance_funding_ark.csv", "sha256": "x", "n_rows": 5},
            ]
        }
        panels = self.module.expected_panels(h53_audit)
        self.assertEqual(len(panels), 4)
        # Order: ark klines, ark funding, astr klines, astr funding
        self.assertEqual([(p[0], p[2]) for p in panels], [("ark", "klines"), ("ark", "funding"), ("astr", "klines"), ("astr", "funding")])

    def test_read_csv_rows(self):
        csv_path = self.tmp / "test.csv"
        csv_path.write_text("a,b,c\n1,2,3\n4,5,6\n")
        rows, header = self.module.read_csv_rows(csv_path)
        self.assertEqual(header, ["a", "b", "c"])
        self.assertEqual(rows, [{"a": "1", "b": "2", "c": "3"}, {"a": "4", "b": "5", "c": "6"}])

    def test_expected_days(self):
        first = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        last = int(datetime(2026, 1, 10, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(self.module.expected_days(first, last), 10)

    def test_gap_profile_no_gaps(self):
        dates = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]
        missing, max_run = self.module.gap_profile(dates)
        self.assertEqual(missing, [])
        self.assertEqual(max_run, 0)

    def test_gap_profile_with_gaps(self):
        dates = [date(2026, 1, 1), date(2026, 1, 3), date(2026, 1, 4)]
        missing, max_run = self.module.gap_profile(dates)
        self.assertEqual(missing, [date(2026, 1, 2)])
        self.assertEqual(max_run, 1)

    def test_gap_profile_long_run(self):
        dates = [date(2026, 1, 1), date(2026, 1, 5), date(2026, 1, 6)]
        missing, max_run = self.module.gap_profile(dates)
        self.assertEqual(max_run, 3)  # Jan 2, 3, 4 missing = 3-day run

    def test_gap_profile_empty(self):
        missing, max_run = self.module.gap_profile([])
        self.assertEqual(missing, [])
        self.assertEqual(max_run, 0)

    def test_klines_metrics_clean(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = []
        for i in range(5):
            rows.append({
                "open_time": str(base_ts + i * 86400000),
                "open": "100.0",
                "high": "105.0",
                "low": "95.0",
                "close": "102.0",
                "volume": "1000.0",
            })
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_rows"], 5)
        self.assertEqual(metrics["n_duplicate_timestamps"], 0)
        self.assertTrue(metrics["timestamps_monotone"])
        self.assertEqual(metrics["n_observed_days"], 5)
        self.assertEqual(metrics["expected_days"], 5)
        self.assertEqual(metrics["completeness_ratio"], 1.0)
        self.assertEqual(metrics["n_missing_days"], 0)
        self.assertEqual(metrics["max_gap_run_days"], 0)
        self.assertEqual(metrics["n_nonpositive_price"], 0)
        self.assertEqual(metrics["n_ohlc_inconsistent"], 0)
        self.assertEqual(metrics["n_negative_volume"], 0)
        self.assertEqual(metrics["n_zero_volume_days"], 0)

    def test_klines_metrics_nonpositive_price(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "open_time": str(base_ts),
            "open": "0.0",  # nonpositive
            "high": "105.0",
            "low": "95.0",
            "close": "102.0",
            "volume": "1000.0",
        }]
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_nonpositive_price"], 1)

    def test_klines_metrics_ohlc_inconsistent(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "open_time": str(base_ts),
            "open": "100.0",
            "high": "90.0",  # high < open
            "low": "95.0",
            "close": "102.0",
            "volume": "1000.0",
        }]
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_ohlc_inconsistent"], 1)

    def test_klines_metrics_negative_volume(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "open_time": str(base_ts),
            "open": "100.0",
            "high": "105.0",
            "low": "95.0",
            "close": "102.0",
            "volume": "-100.0",  # negative
        }]
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_negative_volume"], 1)

    def test_klines_metrics_zero_volume(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "open_time": str(base_ts),
            "open": "100.0",
            "high": "105.0",
            "low": "95.0",
            "close": "102.0",
            "volume": "0.0",
        }]
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_zero_volume_days"], 1)

    def test_klines_metrics_duplicates_and_nonmonotone(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [
            {"open_time": str(base_ts), "open": "100.0", "high": "105.0", "low": "95.0", "close": "102.0", "volume": "1000.0"},
            {"open_time": str(base_ts), "open": "100.0", "high": "105.0", "low": "95.0", "close": "102.0", "volume": "1000.0"},  # duplicate
            {"open_time": str(base_ts - 86400000), "open": "100.0", "high": "105.0", "low": "95.0", "close": "102.0", "volume": "1000.0"},  # non-monotone
        ]
        metrics = self.module.klines_metrics(rows)
        self.assertEqual(metrics["n_duplicate_timestamps"], 1)
        self.assertFalse(metrics["timestamps_monotone"])

    def test_funding_metrics_clean(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = []
        for i in range(10):
            rows.append({
                "calc_time": str(base_ts + i * 28800000),
                "funding_interval_hours": "8.0",
                "last_funding_rate": "0.0001",
            })
        metrics = self.module.funding_metrics(rows)
        self.assertEqual(metrics["n_rows"], 10)
        self.assertEqual(metrics["n_duplicate_calc_time"], 0)
        self.assertTrue(metrics["calc_time_monotone"])
        self.assertEqual(metrics["funding_interval_hours_histogram"], {"8.0": 10})
        self.assertTrue(metrics["interval_values_allowed"])
        self.assertEqual(metrics["n_nonfinite_rate"], 0)
        self.assertEqual(metrics["n_zero_rate"], 0)
        self.assertEqual(metrics["n_abs_rate_gt_0_1"], 0)

    def test_funding_metrics_nonfinite(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "calc_time": str(base_ts),
            "funding_interval_hours": "8.0",
            "last_funding_rate": "inf",
        }]
        metrics = self.module.funding_metrics(rows)
        self.assertEqual(metrics["n_nonfinite_rate"], 1)

    def test_funding_metrics_zero_rate(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "calc_time": str(base_ts),
            "funding_interval_hours": "8.0",
            "last_funding_rate": "0.0",
        }]
        metrics = self.module.funding_metrics(rows)
        self.assertEqual(metrics["n_zero_rate"], 1)

    def test_funding_metrics_extreme_rate(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "calc_time": str(base_ts),
            "funding_interval_hours": "8.0",
            "last_funding_rate": "0.5",  # > 0.1
        }]
        metrics = self.module.funding_metrics(rows)
        self.assertEqual(metrics["n_abs_rate_gt_0_1"], 1)

    def test_funding_metrics_unexpected_interval(self):
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{
            "calc_time": str(base_ts),
            "funding_interval_hours": "12.0",  # not in ALLOWED_FUNDING_INTERVALS
            "last_funding_rate": "0.0001",
        }]
        metrics = self.module.funding_metrics(rows)
        self.assertFalse(metrics["interval_values_allowed"])

    def test_panel_issues_klines_clean(self):
        metrics = {
            "days_stale": 1,
            "n_duplicate_timestamps": 0,
            "timestamps_monotone": True,
            "completeness_ratio": 1.0,
            "n_nonpositive_price": 0,
            "n_ohlc_inconsistent": 0,
            "n_negative_volume": 0,
        }
        self.assertEqual(self.module.panel_issues("klines", metrics), [])

    def test_panel_issues_klines_stale(self):
        metrics = {
            "days_stale": 5,  # > MAX_ALLOWED_STALENESS_DAYS (3)
            "n_duplicate_timestamps": 0,
            "timestamps_monotone": True,
            "completeness_ratio": 1.0,
            "n_nonpositive_price": 0,
            "n_ohlc_inconsistent": 0,
            "n_negative_volume": 0,
        }
        issues = self.module.panel_issues("klines", metrics)
        self.assertIn("stale_5_days", issues)

    def test_panel_issues_klines_completeness(self):
        metrics = {
            "days_stale": 1,
            "n_duplicate_timestamps": 0,
            "timestamps_monotone": True,
            "completeness_ratio": 0.95,  # < MIN_KLINES_COMPLETENESS (0.98)
            "n_nonpositive_price": 0,
            "n_ohlc_inconsistent": 0,
            "n_negative_volume": 0,
        }
        issues = self.module.panel_issues("klines", metrics)
        self.assertIn("calendar_completeness_below_0_98", issues)

    def test_panel_issues_funding_clean(self):
        metrics = {
            "days_stale": 1,
            "n_duplicate_calc_time": 0,
            "calc_time_monotone": True,
            "interval_values_allowed": True,
            "n_nonfinite_rate": 0,
        }
        self.assertEqual(self.module.panel_issues("funding", metrics), [])

    def test_panel_issues_funding_issues(self):
        metrics = {
            "days_stale": 1,
            "n_duplicate_calc_time": 1,
            "calc_time_monotone": False,
            "interval_values_allowed": False,
            "n_nonfinite_rate": 1,
        }
        issues = self.module.panel_issues("funding", metrics)
        self.assertIn("duplicate_calc_time", issues)
        self.assertIn("non_monotone_calc_time", issues)
        self.assertIn("unexpected_funding_interval", issues)
        self.assertIn("nonfinite_funding_rate", issues)

    def test_frozen_hashes(self):
        # All four files have matching hashes
        detail = self.module.frozen_hashes()
        self.assertEqual(len(detail), 4)
        for key in ["canonical_forward_block", "h10_fresh_block", "universe_frontier", "grid_v3_config"]:
            self.assertIn(key, detail)
            self.assertTrue(detail[key]["match"])

    def test_frozen_hashes_mismatch(self):
        # Corrupt one file
        self.module.CANONICAL_FORWARD_BLOCK.write_text(json.dumps({"different": "data"}))
        detail = self.module.frozen_hashes()
        self.assertFalse(detail["canonical_forward_block"]["match"])

    # ---- run_audit orchestration tests ----

    def test_run_audit_clean(self):
        audit = self.module.run_audit()
        self.assertEqual(audit["audit_id"], self.module.AUDIT_ID)
        self.assertEqual(audit["experiment_id"], self.module.EXPERIMENT_ID)
        self.assertEqual(audit["hypothesis"], self.module.HYPOTHESIS)
        self.assertEqual(audit["status"], "EXPLORATORY_ONLY")
        self.assertFalse(audit["confirmatory_claim_allowed"])
        self.assertFalse(audit["promotion_allowed"])
        self.assertEqual(audit["verdict"], self.module.COMPLETE)
        self.assertEqual(len(audit["panels"]), 4)
        self.assertTrue(audit["frozen_hashes_verified"]["all_match"])
        self.assertEqual(audit["network_io"], "none")
        self.assertEqual(len(audit["non_claims"]), 7)

    def test_run_audit_missing_panel(self):
        # Remove one panel file
        (self.module.PANEL_DIR / "binance_klines_ark.csv").unlink()
        audit = self.module.run_audit()
        self.assertEqual(audit["verdict"], self.module.SCOPE_MISMATCH)
        self.assertTrue(any("missing_panel" in p for p in audit["scope_problems"]))

    def test_run_audit_sha256_mismatch(self):
        # Corrupt a panel file so sha256 doesn't match
        (self.module.PANEL_DIR / "binance_klines_ark.csv").write_text("corrupted")
        audit = self.module.run_audit()
        self.assertEqual(audit["verdict"], self.module.SCOPE_MISMATCH)
        self.assertTrue(any("sha256_mismatch" in p for p in audit["scope_problems"]))

    def test_run_audit_row_count_mismatch(self):
        # Add extra row to a panel
        with (self.module.PANEL_DIR / "binance_klines_ark.csv").open("a") as f:
            f.write("1234567890000,100.0,105.0,95.0,102.0,1000.0\n")
        audit = self.module.run_audit()
        self.assertEqual(audit["verdict"], self.module.SCOPE_MISMATCH)
        self.assertTrue(any("row_count_mismatch" in p for p in audit["scope_problems"]))

    def test_run_audit_issues_found(self):
        # Make a panel have issues (staleness > 3 days)
        # We need to modify the klines to end earlier
        base_ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        # Rewrite ark klines to end at 2026-01-05 (26 days before PANEL_END_UTC = 2026-10-31)
        path = self.module.PANEL_DIR / "binance_klines_ark.csv"
        path.write_text("open_time,open,high,low,close,volume\n")
        for i in range(5):
            ts = base_ts + i * 86400000
            with path.open("a") as f:
                f.write(f"{ts},100.0,105.0,95.0,102.0,1000.0\n")
        audit = self.module.run_audit()
        self.assertEqual(audit["verdict"], self.module.ISSUES_FOUND)
        # Check that the ark klines panel has the stale issue
        ark_klines = next(p for p in audit["panels"] if p["symbol"] == "ark" and p["kind"] == "klines")
        self.assertTrue(any("stale" in issue for issue in ark_klines["issues"]))

    # ---- main() CLI tests ----

    def test_main_plan_only(self):
        # Without --execute, should print plan and return 0
        with patch("sys.argv", ["panel_wave_b_quality_audit.py"]):
            with patch("builtins.print") as mock_print:
                result = self.module.main()
        self.assertEqual(result, 0)
        # Verify plan output was printed
        printed = " ".join(str(c) for call in mock_print.call_args_list for c in call[0])
        self.assertIn("verdict=", printed)
        self.assertIn("panels=", printed)

    def test_main_execute_writes_file(self):
        with patch("sys.argv", ["panel_wave_b_quality_audit.py", "--execute"]):
            with patch("builtins.print") as mock_print:
                result = self.module.main()
        self.assertEqual(result, 0)
        # Verify audit file was written
        qa_files = list(self.module.QA_DIR.glob("panel_wave_b_quality_audit_*.json"))
        self.assertEqual(len(qa_files), 1)
        audit_data = json.loads(qa_files[0].read_text())
        self.assertEqual(audit_data["audit_id"], self.module.AUDIT_ID)

    def test_main_execute_idempotent(self):
        # Running twice should produce two different timestamped files
        with patch("sys.argv", ["panel_wave_b_quality_audit.py", "--execute"]):
            self.module.main()
            self.module.main()
        qa_files = list(self.module.QA_DIR.glob("panel_wave_b_quality_audit_*.json"))
        self.assertEqual(len(qa_files), 2)


class RealArtifactUnchangedTests(unittest.TestCase):
    """Assert the real frozen artifacts are byte-for-byte unchanged after a test run."""

    def test_real_h53_audit_unchanged(self):
        real_path = Path(__file__).resolve().parents[1] / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PANELNORM-WAVEB-001" / "integrity_audit" / "panel_wave_b_normalization_2026-11-19T054929Z.json"
        if real_path.exists():
            before = real_path.read_bytes()
            # Run a test that touches the module
            module = _load_module()
            module.run_audit()
            after = real_path.read_bytes()
            self.assertEqual(before, after, "Real H53 audit file was modified")

    def test_real_panel_files_unchanged(self):
        panel_dir = Path(__file__).resolve().parents[1] / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PANELNORM-WAVEB-001" / "panels"
        if panel_dir.exists():
            before_hashes = {p.name: p.read_bytes() for p in panel_dir.glob("*.csv")}
            module = _load_module()
            module.run_audit()
            after_hashes = {p.name: p.read_bytes() for p in panel_dir.glob("*.csv")}
            for name, before in before_hashes.items():
                self.assertEqual(before, after_hashes.get(name), f"Real panel {name} was modified")

    def test_real_frozen_hashes_unchanged(self):
        """Verify the five canonical frozen hashes match their pinned literals."""
        real_root = Path(__file__).resolve().parents[1]
        expected = {
            "canonical_forward_block": "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390",
            "h10_fresh_block": "324ab1e6dbcf8069b1f747c3e289bc60737df36cefdc806f3779a1c73e5df18f",
            "universe_frontier": "6c3d44513db4f5e38fff141abb9db506275cd512990ffa27e0cb6dc8cbbbec09",
            "grid_v3_config": "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176",
        }
        import hashlib
        for name, expected_hash in expected.items():
            if name == "canonical_forward_block":
                path = real_root / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "forward_block" / "forward_block_evaluation.json"
            elif name == "h10_fresh_block":
                path = real_root / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "forward_block_h10_fresh" / "forward_block_evaluation.json"
            elif name == "universe_frontier":
                path = real_root / "research_state" / "universe_frontier.json"
            elif name == "grid_v3_config":
                path = real_root / "configs" / "dispersion_momentum_grid_v3.json"
            else:
                continue
            if path.exists():
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(actual, expected_hash, f"Frozen hash mismatch for {name}")


if __name__ == "__main__":
    unittest.main()