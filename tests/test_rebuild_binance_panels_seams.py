"""Hermetic seam tests for scripts/rebuild_binance_panels.py.

Closes the top gap from the extended test coverage audit
(research_state/test_coverage_audit_extended_20261201T130000Z.md): the canonical
Binance panel-reconstruction path had zero test coverage. These tests build
synthetic raw-zip trees under a temporary directory and monkeypatch the module
``ROOT`` so they touch no real artifact, no network and no frozen file.

``rebuild_binance_panels.rebuild`` reads ``ROOT/artifacts/<exp>/data/raw/binance``
and writes ``ROOT/artifacts/<exp>/data/panels``; redirecting ``ROOT`` to a temp
dir makes the whole reconstruction path exercisable hermetically.
"""
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "rebuild_binance_panels.py"
spec = importlib.util.spec_from_file_location("rebuild_binance_panels", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

KLINES_HEADER_ROW = (
    "open_time,open,high,low,close,volume,close_time,quote_volume,count,"
    "taker_buy_volume,taker_buy_quote_volume,ignore"
)
FUNDING_HEADER_ROW = "symbol,calc_time,funding_interval_hours,last_funding_rate"


def _write_zip(path: Path, name: str, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(name, text)


class ConstantsTests(unittest.TestCase):
    def test_klines_header_constant(self):
        self.assertEqual(mod.KLINES_HEADER, KLINES_HEADER_ROW)

    def test_funding_header_constant(self):
        self.assertEqual(mod.FUNDING_HEADER, FUNDING_HEADER_ROW)

    def test_root_is_repo_root(self):
        self.assertEqual(mod.ROOT, ROOT)


class RebuildEmptyTests(unittest.TestCase):
    def test_no_zips_returns_zero_and_writes_no_panels(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch.object(mod, "ROOT", root):
                rc = mod.rebuild("EXP")
            self.assertEqual(rc, 0)
            panels = list(
                (root / "artifacts" / "EXP" / "data" / "panels").glob("*.csv")
            )
            self.assertEqual(panels, [])


class RebuildKlinesTests(unittest.TestCase):
    def test_klines_panel_uses_canonical_header_and_strips_source_header(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_zip(
                root
                / "artifacts/EXP/data/raw/binance/klines/BTCUSDT/BTCUSDT-klines-2023-01.zip",
                "BTCUSDT-1d-2023-01.csv",
                KLINES_HEADER_ROW + "\n" + "1,2,3,4,5,6,7,8,9,10,11\n",
            )
            with mock.patch.object(mod, "ROOT", root):
                rc = mod.rebuild("EXP")
            self.assertEqual(rc, 0)
            out = (
                root / "artifacts/EXP/data/panels/binance_klines_BTCUSDT.csv"
            ).read_text()
            lines = out.splitlines()
            self.assertEqual(lines[0], mod.KLINES_HEADER)
            # The source header row must not be duplicated into the panel.
            self.assertEqual(lines[1], "1,2,3,4,5,6,7,8,9,10,11")
            self.assertEqual(len(lines), 2)

    def test_klines_rows_are_in_chronological_year_month_order(self):
        # Zips are created newest-first; the year-aware key must still order
        # 2023-01 before 2024-01 before 2025-01 before 2026-10 (a naive
        # month-suffix sort would interleave every year's January).
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for month, row in (
                ("2026-10", "2026100,1"),
                ("2025-01", "2025010,2"),
                ("2024-01", "2024010,3"),
                ("2023-01", "2023010,4"),
            ):
                _write_zip(
                    root
                    / f"artifacts/EXP/data/raw/binance/klines/MATICUSDT/MATICUSDT-klines-{month}.zip",
                    f"MATICUSDT-1d-{month}.csv",
                    KLINES_HEADER_ROW + "\n" + row + "\n",
                )
            with mock.patch.object(mod, "ROOT", root):
                mod.rebuild("EXP")
            out = (
                root / "artifacts/EXP/data/panels/binance_klines_MATICUSDT.csv"
            ).read_text()
            data_rows = out.splitlines()[1:]
            self.assertEqual(
                data_rows, ["2023010,4", "2024010,3", "2025010,2", "2026100,1"]
            )

    def test_multiple_symbols_each_get_their_own_panel(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for symbol in ("BTCUSDT", "ETHUSDT"):
                _write_zip(
                    root
                    / f"artifacts/EXP/data/raw/binance/klines/{symbol}/{symbol}-klines-2023-01.zip",
                    f"{symbol}-1d-2023-01.csv",
                    KLINES_HEADER_ROW + "\n" + f"{symbol}-row\n",
                )
            with mock.patch.object(mod, "ROOT", root):
                rc = mod.rebuild("EXP")
            self.assertEqual(rc, 0)
            panels = sorted(
                p.name
                for p in (root / "artifacts/EXP/data/panels").glob("binance_klines_*.csv")
            )
            self.assertEqual(
                panels, ["binance_klines_BTCUSDT.csv", "binance_klines_ETHUSDT.csv"]
            )

    def test_zip_without_csv_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_zip(
                root
                / "artifacts/EXP/data/raw/binance/klines/BTCUSDT/BTCUSDT-klines-2023-01.zip",
                "notes.txt",
                "not a csv",
            )
            with mock.patch.object(mod, "ROOT", root):
                rc = mod.rebuild("EXP")
            self.assertEqual(rc, 0)
            panels = list(
                (root / "artifacts/EXP/data/panels").glob("binance_klines_*.csv")
            )
            self.assertEqual(panels, [])


class RebuildFundingTests(unittest.TestCase):
    def test_funding_rows_are_symbol_prefixed_with_canonical_header(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_zip(
                root
                / "artifacts/EXP/data/raw/binance/funding/BTCUSDT/BTCUSDT-fundingRate-2023-01.zip",
                "BTCUSDT-fundingRate-2023-01.csv",
                FUNDING_HEADER_ROW + "\n" + "1,2,3,4\n",
            )
            with mock.patch.object(mod, "ROOT", root):
                rc = mod.rebuild("EXP")
            self.assertEqual(rc, 0)
            out = (
                root / "artifacts/EXP/data/panels/binance_funding_BTCUSDT.csv"
            ).read_text()
            lines = out.splitlines()
            self.assertEqual(lines[0], mod.FUNDING_HEADER)
            self.assertEqual(lines[1], "BTCUSDT,1,2,3,4")

    def test_funding_rows_are_in_chronological_order(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for month, row in (("2023-02", "2"), ("2023-01", "1")):
                _write_zip(
                    root
                    / f"artifacts/EXP/data/raw/binance/funding/ETHUSDT/ETHUSDT-fundingRate-{month}.zip",
                    f"ETHUSDT-fundingRate-{month}.csv",
                    FUNDING_HEADER_ROW + "\n" + f"{row},x,y,z\n",
                )
            with mock.patch.object(mod, "ROOT", root):
                mod.rebuild("EXP")
            out = (
                root / "artifacts/EXP/data/panels/binance_funding_ETHUSDT.csv"
            ).read_text()
            data_rows = out.splitlines()[1:]
            self.assertEqual(data_rows, ["ETHUSDT,1,x,y,z", "ETHUSDT,2,x,y,z"])


class RebuildDeterminismTests(unittest.TestCase):
    def test_rerun_reproduces_identical_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_zip(
                root
                / "artifacts/EXP/data/raw/binance/klines/BTCUSDT/BTCUSDT-klines-2023-01.zip",
                "BTCUSDT-1d-2023-01.csv",
                KLINES_HEADER_ROW + "\n" + "1,2,3,4,5,6,7,8,9,10,11\n",
            )
            with mock.patch.object(mod, "ROOT", root):
                mod.rebuild("EXP")
                first = (
                    root / "artifacts/EXP/data/panels/binance_klines_BTCUSDT.csv"
                ).read_bytes()
                mod.rebuild("EXP")
                second = (
                    root / "artifacts/EXP/data/panels/binance_klines_BTCUSDT.csv"
                ).read_bytes()
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()