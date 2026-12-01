"""Hermetic seam tests for scripts/normalize_binance_panels.py.

No network: builds synthetic raw-zip trees under a temp dir and monkeypatches
the module ROOT (no real artifact, no network, no frozen file).
Pins the canonical klines/funding headers, chronological (year, month) ordering
(not naive month-suffix), funding symbol-prefixing, source-header stripping,
multi-symbol fan-out, no-csv skip, and byte-for-byte idempotency.
"""
import importlib.util
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "normalize_binance_panels.py"
spec = importlib.util.spec_from_file_location("normalize_binance_panels", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _zip_bytes(member_name: str, csv_text: str) -> bytes:
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member_name, csv_text)
    return buf.getvalue()


KLINES_CSV = (
    "open_time,open,high,low,close,volume,close_time,quote_volume,count,"
    "taker_buy_volume,taker_buy_quote_volume,ignore\n"
    "1672531200000,1.0,1.1,0.9,1.05,10.0,1672617599999,10.0,2,5.0,5.0,0\n"
    "1672617600000,1.0,1.1,0.9,1.05,10.0,1672703999999,10.0,2,5.0,5.0,0\n"
)

FUNDING_CSV = (
    "calc_time,funding_interval_hours,last_funding_rate\n"
    "1672531200000,8,0.0001\n"
    "1672617600000,8,0.0001\n"
)

KLINES_HEADER_ROW = (
    "open_time,open,high,low,close,volume,close_time,quote_volume,count,"
    "taker_buy_volume,taker_buy_quote_volume,ignore"
)


def _klines_csv_at(open_time_ms: int) -> str:
    """A one-row klines CSV whose open_time is ``open_time_ms`` (UTC)."""
    close_time_ms = open_time_ms + 86400000 - 1
    return (
        KLINES_HEADER_ROW + "\n"
        f"{open_time_ms},1.0,1.1,0.9,1.05,10.0,{close_time_ms},10.0,2,5.0,5.0,0\n"
    )


class MainEndToEndTests(unittest.TestCase):
    def _run_main(self, tmp_root: Path):
        # The module derives RAW_DIR/PANEL_DIR from ROOT at import time, so
        # patching ROOT alone leaves main() reading/writing the real artifacts
        # tree (and PANEL_DIR.relative_to(ROOT) then raises). Redirect all three
        # module globals to the temp tree so the test is fully hermetic.
        raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
        panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
        with unittest.mock.patch.object(mod, "ROOT", tmp_root), \
             unittest.mock.patch.object(mod, "RAW_DIR", raw_dir), \
             unittest.mock.patch.object(mod, "PANEL_DIR", panel_dir), \
             unittest.mock.patch("sys.stdout", new_callable=import_io.StringIO):
            mod.main()

    def test_chronological_ordering_by_year_month(self):
        """Panels must be ordered by (year, month), not month suffix.

        Each month's zip carries a distinct open_time so the concatenated panel
        is only chronological if main() sorts by (year, month); identical
        content would make the assertion vacuous.
        """
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            for sym in ("BTCUSDT", "ETHUSDT"):
                for kind in ("klines", "funding"):
                    out_dir = raw_dir / kind / sym
                    out_dir.mkdir(parents=True, exist_ok=True)
            # Distinct open_time per month (UTC midnight): 2023-01 < 2024-01 <
            # 2025-01 < 2026-10. Written out of naive suffix order on purpose.
            month_open = {
                "2023-01": 1672531200000,
                "2024-01": 1704067200000,
                "2025-01": 1735689600000,
                "2026-10": 1790812800000,
            }
            for ym, open_ms in month_open.items():
                (raw_dir / "klines" / "BTCUSDT" / f"BTCUSDT-klines-{ym}.zip").write_bytes(
                    _zip_bytes(f"BTCUSDT-klines-{ym}.csv", _klines_csv_at(open_ms))
                )
            # ETHUSDT funding: 2025-06, 2023-02
            (raw_dir / "funding" / "ETHUSDT" / "ETHUSDT-fundingRate-2025-06.zip").write_bytes(
                _zip_bytes("ETHUSDT-fundingRate-2025-06.csv", FUNDING_CSV)
            )
            (raw_dir / "funding" / "ETHUSDT" / "ETHUSDT-fundingRate-2023-02.zip").write_bytes(
                _zip_bytes("ETHUSDT-fundingRate-2023-02.csv", FUNDING_CSV)
            )

            self._run_main(tmp_root)

            # Verify panel ordering by reading the klines panel for BTCUSDT
            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            btc_klines = panel_dir / "binance_klines_BTCUSDT.csv"
            self.assertTrue(btc_klines.exists())
            lines = btc_klines.read_text(encoding="utf-8").strip().splitlines()
            # Header + 4 months * 1 row = 5 lines
            self.assertEqual(len(lines), 5)
            self.assertEqual(lines[0], mod.KLINES_HEADER)
            # First data row is the earliest month (2023-01), last is 2026-10.
            self.assertTrue(lines[1].startswith("1672531200000,"))
            self.assertTrue(lines[-1].startswith("1790812800000,"))

    def test_funding_symbol_prefixing(self):
        """Funding panel must have symbol column prepended."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            out_dir = raw_dir / "funding" / "BTCUSDT"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "BTCUSDT-fundingRate-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-fundingRate-2023-01.csv", FUNDING_CSV)
            )

            self._run_main(tmp_root)

            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            btc_funding = panel_dir / "binance_funding_BTCUSDT.csv"
            self.assertTrue(btc_funding.exists())
            lines = btc_funding.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(lines[0], mod.FUNDING_HEADER)
            self.assertTrue(lines[1].startswith("BTCUSDT,"))
            self.assertEqual(lines[1].count(","), 3)  # symbol, calc_time, interval, rate

    def test_source_header_stripping(self):
        """Source CSV headers must be stripped; not duplicated in panel."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            for kind in ("klines", "funding"):
                out_dir = raw_dir / kind / "BTCUSDT"
                out_dir.mkdir(parents=True, exist_ok=True)
            (raw_dir / "klines" / "BTCUSDT" / "BTCUSDT-klines-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-klines-2023-01.csv", KLINES_CSV)
            )
            (raw_dir / "funding" / "BTCUSDT" / "BTCUSDT-fundingRate-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-fundingRate-2023-01.csv", FUNDING_CSV)
            )

            self._run_main(tmp_root)

            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            for kind, header in (("klines", mod.KLINES_HEADER), ("funding", mod.FUNDING_HEADER)):
                panel = panel_dir / f"binance_{kind}_BTCUSDT.csv"
                lines = panel.read_text(encoding="utf-8").strip().splitlines()
                self.assertEqual(lines[0], header)
                # Only ONE header row, then data rows
                header_count = sum(1 for l in lines if l == header)
                self.assertEqual(header_count, 1)

    def test_multi_symbol_fanout(self):
        """Each symbol gets its own panel file."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
                for kind in ("klines", "funding"):
                    out_dir = raw_dir / kind / sym
                    out_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / "klines" / sym / f"{sym}-klines-2023-01.zip").write_bytes(
                    _zip_bytes(f"{sym}-klines-2023-01.csv", KLINES_CSV)
                )
                (raw_dir / "funding" / sym / f"{sym}-fundingRate-2023-01.zip").write_bytes(
                    _zip_bytes(f"{sym}-fundingRate-2023-01.csv", FUNDING_CSV)
                )

            self._run_main(tmp_root)

            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
                for kind in ("klines", "funding"):
                    panel = panel_dir / f"binance_{kind}_{sym}.csv"
                    self.assertTrue(panel.exists(), f"missing panel {panel}")
                    lines = panel.read_text(encoding="utf-8").strip().splitlines()
                    self.assertEqual(len(lines), 3)  # header + 2 data rows

    def test_no_csv_skip(self):
        """Zips with no CSV member are skipped silently."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            out_dir = raw_dir / "klines" / "BTCUSDT"
            out_dir.mkdir(parents=True, exist_ok=True)
            # Valid zip
            (out_dir / "BTCUSDT-klines-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-klines-2023-01.csv", KLINES_CSV)
            )
            # Zip with no CSV member (empty zip)
            import io
            empty_zip = io.BytesIO()
            with zipfile.ZipFile(empty_zip, "w") as zf:
                pass  # no members
            (out_dir / "BTCUSDT-klines-2023-02.zip").write_bytes(empty_zip.getvalue())

            self._run_main(tmp_root)

            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            panel = panel_dir / "binance_klines_BTCUSDT.csv"
            lines = panel.read_text(encoding="utf-8").strip().splitlines()
            # Only the valid zip contributes rows (header + 2 data rows)
            self.assertEqual(len(lines), 3)

    def test_idempotent_write(self):
        """Running main twice produces byte-identical panels."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            raw_dir = tmp_root / "artifacts" / mod.EXP / "data" / "raw" / "binance"
            for kind in ("klines", "funding"):
                out_dir = raw_dir / kind / "BTCUSDT"
                out_dir.mkdir(parents=True, exist_ok=True)
            (raw_dir / "klines" / "BTCUSDT" / "BTCUSDT-klines-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-klines-2023-01.csv", KLINES_CSV)
            )
            (raw_dir / "funding" / "BTCUSDT" / "BTCUSDT-fundingRate-2023-01.zip").write_bytes(
                _zip_bytes("BTCUSDT-fundingRate-2023-01.csv", FUNDING_CSV)
            )

            self._run_main(tmp_root)
            panel_dir = tmp_root / "artifacts" / mod.EXP / "data" / "panels"
            first_klines = (panel_dir / "binance_klines_BTCUSDT.csv").read_bytes()
            first_funding = (panel_dir / "binance_funding_BTCUSDT.csv").read_bytes()

            self._run_main(tmp_root)
            second_klines = (panel_dir / "binance_klines_BTCUSDT.csv").read_bytes()
            second_funding = (panel_dir / "binance_funding_BTCUSDT.csv").read_bytes()

            self.assertEqual(first_klines, second_klines)
            self.assertEqual(first_funding, second_funding)


import io as import_io


if __name__ == "__main__":
    unittest.main()