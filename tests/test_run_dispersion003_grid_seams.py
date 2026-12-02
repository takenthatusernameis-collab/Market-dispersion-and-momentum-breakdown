"""Hermetic seam tests for scripts/run_dispersion003_grid.py.

No frozen artifact is touched: every module-level path constant (``ART``,
``PANEL_DIR``, ``MANIFEST_PATH``, ``CHECKPOINT_DIR``, ``RESULT_PATH``,
``SUMMARY_PATH``) is redirected to a temporary tree for the ``main()`` tests, and
one test asserts the real frozen ``grid_result_ledger.json`` is byte-for-byte
unchanged after a run.

The script is the DISPERSION-003 confirmatory grid runner. Before this file the
only direct coverage was ``test_holm_pvalue.py`` (``holm_step_down`` /
``bootstrap_diff_pvalue``); the per-cell evaluation pipeline (momentum ->
dispersion -> decile/median portfolio -> forward spread -> cost-adjusted net),
the point-in-time eligibility map, the price-wide builder and the resumable
``main()`` ledger/checkpoint/summary writer were untested. These tests close that
gap with synthetic temp-dir fixtures only (no network, no real panel read).
"""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "run_dispersion003_grid.py"
spec = importlib.util.spec_from_file_location("run_dispersion003_grid", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

REAL_LEDGER = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "grid_result_ledger.json"
)

ASSETS = ["btc", "eth", "sol", "bnb"]
SYMBOLS = [a.upper() + "USDT" for a in ASSETS]
N_DATES = 12
START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _dates(n: int = N_DATES) -> list[str]:
    return [(START + pd.Timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n)]


def _ms(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


def _marketcap_df() -> pd.DataFrame:
    rows = []
    for di, d in enumerate(_dates()):
        for ai, a in enumerate(ASSETS):
            cap = 1.0e9 * (ai + 1) * (1.0 + 0.01 * di)
            rows.append(
                {
                    "date": d,
                    "asset": a,
                    "CapMrktCurUSD": f"{cap:.2f}",
                    "CapMrktEstUSD": f"{cap:.2f}",
                }
            )
    return pd.DataFrame(rows)


def _px_frame(symbol: str) -> pd.DataFrame:
    ai = SYMBOLS.index(symbol)
    close = [100.0 + 10.0 * ai + (ai + 1) * di for di in range(N_DATES)]
    return pd.DataFrame({"date": _dates(), "close": close})


def _px_dict() -> dict:
    return {s: _px_frame(s) for s in SYMBOLS}


def _klines_df(symbol: str) -> pd.DataFrame:
    rows = [{"open_time": _ms(d), "close": c} for d, c in zip(_dates(), _px_frame(symbol)["close"])]
    return pd.DataFrame(rows)


def _funding_df(symbol: str) -> pd.DataFrame:
    rows = [{"calc_time": _ms(d), "last_funding_rate": 0.0001} for d in _dates()]
    return pd.DataFrame(rows)


def _write_panels(panel_dir: Path) -> None:
    panel_dir.mkdir(parents=True, exist_ok=True)
    _marketcap_df().to_csv(panel_dir / "marketcap_panel.csv", index=False)
    for s in SYMBOLS:
        _klines_df(s).to_csv(panel_dir / f"binance_klines_{s}.csv", index=False)
        _funding_df(s).to_csv(panel_dir / f"binance_funding_{s}.csv", index=False)


def _manifest(n_configs: int = 2) -> dict:
    configs = []
    for i in range(n_configs):
        configs.append(
            {
                "config_id": f"H004V{100 + i}",
                "parameters": {
                    "momentum_lookback_days": 3,
                    "forward_horizon_days": 2,
                    "dispersion_estimator": "cross_sectional_population_stddev",
                    "dispersion_window_days": 30,
                    "dispersion_state_rule": "trailing_window_median_split",
                    "universe_arm": "expanding_point_in_time",
                },
            }
        )
    return {"grid_id": "TEST_GRID", "combination_count": n_configs, "configurations": configs}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PureFunctionTests(unittest.TestCase):
    def test_compute_dispersion_population_stddev(self):
        s = pd.Series([1.0, 2.0, 3.0])
        self.assertAlmostEqual(
            mod.compute_dispersion(s, "cross_sectional_population_stddev"),
            float(s.std(ddof=0)),
        )

    def test_compute_dispersion_scaled_mad(self):
        s = pd.Series([1.0, 2.0, 3.0, 4.0])
        med = float(s.median())
        mad = float((s - med).abs().median())
        self.assertAlmostEqual(
            mod.compute_dispersion(s, "scaled_median_absolute_deviation_1_4826"),
            1.4826 * mad,
        )

    def test_compute_dispersion_unknown_estimator_raises(self):
        with self.assertRaises(ValueError):
            mod.compute_dispersion(pd.Series([1.0, 2.0]), "nope")

    def test_portfolio_spread_outer_deciles_needs_20_assets(self):
        mom = pd.Series({f"a{i}": float(i) for i in range(19)})
        self.assertEqual(mod.portfolio_spread(mom, "trailing_window_outer_deciles"), ([], []))
        mom20 = pd.Series({f"a{i}": float(i) for i in range(20)})
        top, bot = mod.portfolio_spread(mom20, "trailing_window_outer_deciles")
        self.assertEqual(len(top), 2)
        self.assertEqual(len(bot), 2)
        self.assertEqual(set(top) & set(bot), set())

    def test_portfolio_spread_median_split_and_tiebreak(self):
        mom = pd.Series({"btc": 1.0, "eth": 1.0, "sol": 0.0, "bnb": 0.0})
        top, bot = mod.portfolio_spread(mom, "trailing_window_median_split")
        # deterministic asset-id tie-break: top two by (-value, id)
        self.assertEqual(top, ["btc", "eth"])
        self.assertEqual(bot, ["bnb", "sol"])

    def test_portfolio_spread_unknown_rule_empty(self):
        mom = pd.Series({"btc": 1.0, "eth": 2.0})
        self.assertEqual(mod.portfolio_spread(mom, "unknown"), ([], []))

    def test_momentum_cache_end_date_missing_returns_empty(self):
        px = mod.build_price_wide_all(
            _px_dict()
        )
        cache = mod.MomentumCache(px)
        out = cache.get("1999-01-01", 3, tuple(ASSETS))
        self.assertTrue(out.empty)

    def test_momentum_cache_short_history_returns_empty(self):
        px = mod.build_price_wide_all(
            _px_dict()
        )
        cache = mod.MomentumCache(px)
        first_day = _dates(1)[0]
        out = cache.get(first_day, 3, tuple(ASSETS))
        self.assertTrue(out.empty)

    def test_momentum_cache_compounds_returns(self):
        px = mod.build_price_wide_all(
            _px_dict()
        )
        cache = mod.MomentumCache(px)
        d = _dates()[3]
        out = cache.get(d, 3, tuple(ASSETS))
        self.assertFalse(out.empty)
        self.assertEqual(set(out.index), set(ASSETS))

    def test_forward_returns_missing_T_and_window(self):
        px = mod.build_price_wide_all(
            _px_dict()
        )
        self.assertEqual(mod.forward_returns(px, "1999-01-01", 2, ASSETS), {})
        # T too close to the end -> empty forward window
        last = _dates()[-1]
        self.assertEqual(mod.forward_returns(px, last, 2, ASSETS), {})

    def test_forward_returns_first_to_last(self):
        px = mod.build_price_wide_all(
            _px_dict()
        )
        T = _dates()[0]
        out = mod.forward_returns(px, T, 2, ASSETS)
        self.assertEqual(set(out.keys()), set(ASSETS))
        # close path is linear; verify one asset's first/last ratio
        idx = px.index
        tl = idx.get_loc(pd.Timestamp(T, tz="UTC"))
        win = px.iloc[tl + 1 : tl + 3]["btc"].dropna()
        self.assertAlmostEqual(out["btc"], float(win.iloc[-1] / win.iloc[0] - 1.0))

    def test_build_eligibility_map_requires_cap_and_price(self):
        mc = _marketcap_df()
        px = _px_dict()
        fd = {s: _funding_df(s) for s in SYMBOLS}
        legacy = mod.build_eligibility_map(mc, px, fd, "legacy28_comparator")
        expanding = mod.build_eligibility_map(mc, px, fd, "expanding_point_in_time")
        self.assertTrue(legacy)
        self.assertEqual(set(expanding.keys()), set(legacy.keys()))
        some_date = sorted(expanding.keys())[0]
        self.assertEqual(set(expanding[some_date].keys()), set(ASSETS))

    def test_build_eligibility_map_excludes_nan_cap(self):
        mc = _marketcap_df()
        mc.loc[0, "CapMrktEstUSD"] = "nan"
        px = _px_dict()
        fd = {s: _funding_df(s) for s in SYMBOLS}
        em = mod.build_eligibility_map(mc, px, fd, "expanding_point_in_time")
        first_date = sorted(em.keys())[0]
        # the asset whose cap was NaN on the first date is excluded there
        nan_asset = mc.loc[0, "asset"]
        self.assertNotIn(nan_asset, em[first_date])

    def test_build_price_wide_all_empty(self):
        self.assertTrue(mod.build_price_wide_all({}).empty)

    def test_evaluate_cell_median_split_ok(self):
        mc = _marketcap_df()
        px = _px_dict()
        fd = {s: _funding_df(s) for s in SYMBOLS}
        elig = mod.build_eligibility_map(mc, px, fd, "expanding_point_in_time")
        px_wide = mod.build_price_wide_all(px)
        cache = mod.MomentumCache(px_wide)
        params = _manifest(1)["configurations"][0]["parameters"]
        res = mod.evaluate_cell("H004V100", params, elig, px_wide, cache, {})
        self.assertEqual(res["status"], "OK")
        self.assertGreater(res["n_formations"], 0)
        self.assertEqual(res["n_high"] + res["n_low"] + res["n_mid"], res["n_formations"])

    def test_evaluate_cell_outer_deciles_blocked_with_few_assets(self):
        mc = _marketcap_df()
        px = _px_dict()
        fd = {s: _funding_df(s) for s in SYMBOLS}
        elig = mod.build_eligibility_map(mc, px, fd, "expanding_point_in_time")
        px_wide = mod.build_price_wide_all(px)
        cache = mod.MomentumCache(px_wide)
        params = dict(_manifest(1)["configurations"][0]["parameters"])
        params["dispersion_state_rule"] = "trailing_window_outer_deciles"
        res = mod.evaluate_cell("H004V100", params, elig, px_wide, cache, {})
        self.assertEqual(res["status"], "BLOCKED")
        self.assertEqual(res["reason"], "no_formations_passed_data_gate")

    def test_evaluate_cell_short_circuits_on_checkpoint_ok(self):
        seed = {"status": "OK", "config_id": "H004V100", "sentinel": True}
        ckpt = {"H004V100": seed}
        params = _manifest(1)["configurations"][0]["parameters"]
        res = mod.evaluate_cell("H004V100", params, {}, pd.DataFrame(), None, ckpt)
        self.assertIs(res, seed)


class MainEndToEndTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.art = self.tmp / "artifacts" / "DISPERSION-003"
        self.panel_dir = self.art / "data" / "panels"
        _write_panels(self.panel_dir)
        self.manifest_path = self.art / "grid_config_manifest.json"
        self.manifest_path.write_text(json.dumps(_manifest(2)))
        self.ckpt_dir = self.art / "grid_checkpoints"
        self.result_path = self.art / "grid_result_ledger.json"
        self.summary_path = self.art / "grid_summary.json"
        self._patches = [
            mock.patch.object(mod, "ROOT", self.tmp),
            mock.patch.object(mod, "ART", self.art),
            mock.patch.object(mod, "PANEL_DIR", self.panel_dir),
            mock.patch.object(mod, "MANIFEST_PATH", self.manifest_path),
            mock.patch.object(mod, "CHECKPOINT_DIR", self.ckpt_dir),
            mock.patch.object(mod, "RESULT_PATH", self.result_path),
            mock.patch.object(mod, "SUMMARY_PATH", self.summary_path),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_main_writes_ledger_summary_checkpoint(self):
        rc = mod.main()
        self.assertEqual(rc, 0)
        self.assertTrue(self.result_path.is_file())
        self.assertTrue(self.summary_path.is_file())
        self.assertTrue((self.ckpt_dir / "cell_checkpoint.json").is_file())
        ledger = json.loads(self.result_path.read_text())
        self.assertEqual(ledger["expected_cells"], 2)
        self.assertEqual(ledger["cells_evaluated"], 2)
        self.assertEqual(ledger["cells_ok"], 2)
        self.assertIn("H004V100", ledger["cells"])
        self.assertIn("H004V101", ledger["cells"])

    def test_main_summary_has_anchor_fields(self):
        mod.main()
        summary = json.loads(self.summary_path.read_text())
        self.assertIn("primary_anchor_expanding_H004V106", summary)
        self.assertIn("primary_anchor_legacy_H004V105", summary)
        self.assertEqual(summary["holm_rejected_count"], 0)

    def test_main_rerun_is_resumable_no_duplicate_cells(self):
        mod.main()
        first = json.loads(self.result_path.read_text())
        mod.main()
        second = json.loads(self.result_path.read_text())
        self.assertEqual(first["cells_evaluated"], second["cells_evaluated"])
        self.assertEqual(set(first["cells"].keys()), set(second["cells"].keys()))

    def test_main_manifest_count_mismatch_raises(self):
        bad = _manifest(2)
        bad["combination_count"] = 3  # declares 3 but only 2 configurations present
        self.manifest_path.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            mod.main()

    def test_main_does_not_touch_real_frozen_ledger(self):
        self.assertTrue(REAL_LEDGER.is_file())
        before = _sha256(REAL_LEDGER)
        mod.main()
        after = _sha256(REAL_LEDGER)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()