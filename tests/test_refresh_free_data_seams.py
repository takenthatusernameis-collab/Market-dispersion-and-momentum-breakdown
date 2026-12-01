"""Hermetic seam tests for scripts/refresh_free_data.py.

Covers the G5a gap identified by the test coverage audit
(research_state/test_coverage_audit_20261201T035532Z.md): no test exercised the
--binance-assets path (default only btc,eth; the gate-day refresh must pass all
32 assets) or the --price-end/--cap-end overrides. These tests are pure /
monkeypatched: no network, no data refresh, no frozen artifacts touched.
"""
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "refresh_free_data.py"
spec = importlib.util.spec_from_file_location("refresh_free_data", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class ConstantsTests(unittest.TestCase):
    def test_assets_count_32(self):
        self.assertEqual(len(mod.ASSETS), 32, "ASSETS must list 32 assets")

    def test_symbol_map_count_32(self):
        self.assertEqual(len(mod.SYMBOL_MAP), 32, "SYMBOL_MAP must map 32 assets")
        for asset in mod.ASSETS:
            self.assertIn(asset, mod.SYMBOL_MAP)
            self.assertTrue(mod.SYMBOL_MAP[asset].endswith("USDT"))

    def test_cm_metrics_and_constants(self):
        self.assertEqual(mod.CM_METRICS, ["CapMrktEstUSD", "CapMrktCurUSD"])
        self.assertEqual(mod.CM_FREQUENCY, "1d")
        self.assertEqual(mod.CM_START, "2023-01-01")
        self.assertEqual(mod.REQUEST_TIMEOUT, 30)
        self.assertEqual(mod.MAX_RETRIES, 6)
        self.assertEqual(mod.BACKOFF_BASE, 2.0)
        self.assertEqual(mod.BINANCE_MAX_WORKERS, 2)
        self.assertEqual(mod.BINANCE_MAX_RETRIES, 4)


class ArgParserTests(unittest.TestCase):
    def test_defaults_match_gate_day_runbook(self):
        p = mod.build_arg_parser()
        ns = p.parse_args([])
        self.assertEqual(ns.experiment, mod.DEFAULT_EXP)
        self.assertEqual(ns.assets, "legacy28")
        # G5a: the default is only btc,eth; all 32 must be passed explicitly.
        self.assertEqual(ns.binance_assets, "btc,eth")
        # G5: --cap-end default is stale (2026-10-23); must be overridden with the
        # latest CoinMetrics cap date on a gate-day refresh.
        self.assertEqual(ns.cap_end, "2026-10-23")
        # G2/G5: --price-end default is the 2026-09 gate month; must be overridden
        # with the gate-day cutoff YYYY-MM-DD.
        self.assertEqual(ns.price_end, "2026-09-30")
        self.assertEqual(ns.cap_start, "2023-01-01")

    def test_registers_refresh_flags(self):
        p = mod.build_arg_parser()
        flag_dests = {a.dest for a in p._actions if a.option_strings}
        for flag in ("experiment", "assets", "binance_assets",
                     "cap_start", "cap_end", "price_end"):
            self.assertIn(flag, flag_dests, f"missing flag {flag}")

    def test_thirty_two_assets_accepted(self):
        p = mod.build_arg_parser()
        all32 = ",".join(mod.ASSETS)
        ns = p.parse_args(["--binance-assets", all32])
        parsed = [a.strip() for a in ns.binance_assets.split(",") if a.strip()]
        self.assertEqual(len(parsed), 32)
        self.assertEqual(set(parsed), set(mod.ASSETS))

    def test_price_end_and_cap_end_overrides_accepted(self):
        p = mod.build_arg_parser()
        ns = p.parse_args(["--cap-end", "2026-10-31",
                           "--price-end", "2026-10-31"])
        self.assertEqual(ns.cap_end, "2026-10-31")
        self.assertEqual(ns.price_end, "2026-10-31")


class UrlConstructionTests(unittest.TestCase):
    def test_cm_asset_url_shape(self):
        url = mod.cm_asset_url("btc", "CapMrktEstUSD", "2023-01-01", "2026-10-31")
        self.assertIn("community-api.coinmetrics.io", url)
        self.assertIn("assets=btc", url)
        self.assertIn("metrics=CapMrktEstUSD", url)
        self.assertIn("frequency=1d", url)
        self.assertIn("start_time=2023-01-01", url)
        self.assertIn("end_time=2026-10-31", url)

    def test_cm_asset_url_different_metrics_differ(self):
        u1 = mod.cm_asset_url("btc", "CapMrktEstUSD", "2023-01-01", "2026-10-31")
        u2 = mod.cm_asset_url("btc", "CapMrktCurUSD", "2023-01-01", "2026-10-31")
        self.assertNotEqual(u1, u2)

    def test_binance_kline_url_shape(self):
        url = mod.binance_kline_url("BTCUSDT", "2023-01")
        self.assertIn("data.binance.vision", url)
        self.assertIn("monthly/klines/BTCUSDT/1d", url)
        self.assertTrue(url.endswith("BTCUSDT-1d-2023-01.zip"))

    def test_binance_funding_url_shape(self):
        url = mod.binance_funding_url("BTCUSDT", "2023-01")
        self.assertIn("data.binance.vision", url)
        self.assertIn("monthly/fundingRate/BTCUSDT", url)
        self.assertTrue(url.endswith("BTCUSDT-fundingRate-2023-01.zip"))


class MonthIterTests(unittest.TestCase):
    def test_month_iter_single_month(self):
        self.assertEqual(list(mod.month_iter("2023-01", "2023-01")),
                         ["2023-01"])

    def test_month_iter_multiple_months(self):
        self.assertEqual(list(mod.month_iter("2023-01", "2023-03")),
                         ["2023-01", "2023-02", "2023-03"])

    def test_month_iter_year_boundary(self):
        self.assertEqual(list(mod.month_iter("2023-11", "2024-01")),
                         ["2023-11", "2023-12", "2024-01"])


class Sha256BytesTests(unittest.TestCase):
    def test_sha256_bytes_known_value(self):
        data = b"hello world"
        expected = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
        self.assertEqual(mod.sha256_bytes(data), expected)

    def test_sha256_bytes_empty(self):
        expected = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        self.assertEqual(mod.sha256_bytes(b""), expected)


class ExtractCsvTests(unittest.TestCase):
    def test_extract_csv_valid_zip(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("data.csv", "header\nrow1\nrow2\n")
        result = mod.extract_csv(buf.getvalue())
        self.assertIsNotNone(result)
        self.assertIn("row1", result)
        self.assertIn("row2", result)

    def test_extract_csv_bad_zip(self):
        self.assertIsNone(mod.extract_csv(b"not a zip file"))

    def test_extract_csv_no_csv_in_zip(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("data.txt", "not a csv")
        self.assertIsNone(mod.extract_csv(buf.getvalue()))


class PreserveFetchUtcTests(unittest.TestCase):
    def test_unchanged_data_keeps_existing_fetch_utc(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "manifest.json"
            existing = {"fetch_utc": "2026-11-01T00:00:00Z",
                        "series": [{"asset": "btc", "kind": "klines"}]}
            path.write_text(json.dumps(existing, sort_keys=True) + "\n")
            new_dict = {"fetch_utc": "2026-12-01T00:00:00Z",
                        "series": [{"asset": "btc", "kind": "klines"}]}
            self.assertTrue(mod.preserve_fetch_utc_if_unchanged(
                path, new_dict, mod._series_sig))
            written = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(written["fetch_utc"], "2026-11-01T00:00:00Z")

    def test_changed_data_returns_false(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "manifest.json"
            existing = {"fetch_utc": "2026-11-01T00:00:00Z",
                        "series": [{"asset": "btc", "kind": "klines"}]}
            path.write_text(json.dumps(existing, sort_keys=True) + "\n")
            new_dict = {"fetch_utc": "2026-12-01T00:00:00Z",
                        "series": [{"asset": "eth", "kind": "klines"}]}
            self.assertFalse(mod.preserve_fetch_utc_if_unchanged(
                path, new_dict, mod._series_sig))

    def test_missing_file_returns_false(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "does_not_exist.json"
            self.assertFalse(mod.preserve_fetch_utc_if_unchanged(
                path, {"fetch_utc": "x", "series": []}, mod._series_sig))


if __name__ == "__main__":
    unittest.main()
