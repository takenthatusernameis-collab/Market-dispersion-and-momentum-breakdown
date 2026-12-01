"""Hermetic seam tests for scripts/fetch_coinmetrics_marketcap.py.

No network: urllib.request.urlopen and time.sleep are monkeypatched.

The module is a free-data-only Coin Metrics Community API fetcher. It had no
direct test references before this file. Covers the deterministic pure seams
(``sha256_bytes``, ``asset_metrics_url``), the ``fetch_json`` retry/error
branches (success, 400/403 free-tier no-retry, retryable 429/5xx exhaustion,
other non-retryable 4xx, URLError/TimeoutError/OSError exhaustion), the
``fetch_asset_metric`` pagination/combined-hash/403-to-None logic and the full
``main()`` panel-building path (panel CSV, raw-page archiving, manifest,
free-tier blocking, date/asset ordering and determinism) end to end.
"""
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "fetch_coinmetrics_marketcap.py"
spec = importlib.util.spec_from_file_location("fetch_coinmetrics_marketcap", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class _JsonResp:
    def __init__(self, data: bytes):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code, body=b""):
    def boom(req, timeout=None):
        raise HTTPError(req.full_url, code, "err", hdrs=None, fp=io.BytesIO(body))

    return boom


class Sha256BytesTests(unittest.TestCase):
    def test_sha256_bytes_known_value(self):
        data = b"hello world"
        expected = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
        self.assertEqual(mod.sha256_bytes(data), expected)

    def test_sha256_bytes_empty(self):
        expected = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        self.assertEqual(mod.sha256_bytes(b""), expected)

    def test_sha256_bytes_different_inputs_different_hashes(self):
        self.assertNotEqual(mod.sha256_bytes(b"a"), mod.sha256_bytes(b"b"))


class AssetMetricsUrlTests(unittest.TestCase):
    def test_url_shape_without_start_time(self):
        url = mod.asset_metrics_url("btc", "CapMrktCurUSD")
        self.assertTrue(url.startswith(mod.BASE + "?"))
        self.assertIn("assets=btc", url)
        self.assertIn("metrics=CapMrktCurUSD", url)
        self.assertIn("frequency=1d", url)
        self.assertIn(f"end_time={mod.END}", url)
        self.assertNotIn("start_time=", url)

    def test_url_shape_with_start_time(self):
        url = mod.asset_metrics_url("eth", "CapMrktEstUSD", "2023-01-01")
        self.assertIn("assets=eth", url)
        self.assertIn("metrics=CapMrktEstUSD", url)
        self.assertIn("start_time=2023-01-01", url)

    def test_url_differs_by_asset_and_metric(self):
        u1 = mod.asset_metrics_url("btc", "CapMrktCurUSD")
        u2 = mod.asset_metrics_url("btc", "CapMrktEstUSD")
        u3 = mod.asset_metrics_url("eth", "CapMrktCurUSD")
        self.assertNotEqual(u1, u2)
        self.assertNotEqual(u1, u3)


class FetchJsonTests(unittest.TestCase):
    def test_success_returns_payload_and_sha(self):
        raw = b'{"data": [{"time": "2024-01-01"}], "next_page_url": null}'
        with mock.patch.object(mod.urllib.request, "urlopen", return_value=_JsonResp(raw)):
            with mock.patch.object(mod.time, "sleep"):
                payload, sha = mod.fetch_json("https://example/x")
        self.assertEqual(payload["data"], [{"time": "2024-01-01"}])
        self.assertEqual(sha, mod.sha256_bytes(raw))

    def test_400_raises_free_tier_without_retry(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise HTTPError(req.full_url, 400, "bad", hdrs=None, fp=io.BytesIO(b"nope"))

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep") as sl:
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("free_tier_unavailable", str(ctx.exception))
        self.assertEqual(len(calls), 1)
        sl.assert_not_called()

    def test_403_raises_free_tier_without_retry(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise HTTPError(req.full_url, 403, "forbidden", hdrs=None, fp=io.BytesIO(b"no"))

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep") as sl:
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("free_tier_unavailable", str(ctx.exception))
        self.assertEqual(len(calls), 1)
        sl.assert_not_called()

    def test_non_retryable_4xx_raises_immediately(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise HTTPError(req.full_url, 404, "nf", hdrs=None, fp=io.BytesIO(b""))

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep") as sl:
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("non-retryable", str(ctx.exception))
        self.assertEqual(len(calls), 1)
        sl.assert_not_called()

    def test_retryable_5xx_retries_then_exhausts(self):
        for code in (429, 502, 503, 504):
            with self.subTest(code=code):
                calls = []

                def boom(req, timeout=None, _c=code):
                    calls.append(1)
                    raise HTTPError(req.full_url, _c, "busy", hdrs=None, fp=io.BytesIO(b""))

                with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
                    with mock.patch.object(mod.time, "sleep") as sl:
                        with self.assertRaises(RuntimeError) as ctx:
                            mod.fetch_json("https://example/x")
                self.assertIn("exhausted retries", str(ctx.exception))
                self.assertEqual(len(calls), mod.MAX_RETRIES)
                self.assertEqual(sl.call_count, mod.MAX_RETRIES)

    def test_url_error_retries_then_exhausts(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise URLError("down")

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep") as sl:
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("exhausted retries", str(ctx.exception))
        self.assertEqual(len(calls), mod.MAX_RETRIES)
        self.assertEqual(sl.call_count, mod.MAX_RETRIES)

    def test_timeout_error_retries_then_exhausts(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise TimeoutError("slow")

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep"):
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("exhausted retries", str(ctx.exception))
        self.assertEqual(len(calls), mod.MAX_RETRIES)

    def test_os_error_retries_then_exhausts(self):
        calls = []

        def boom(req, timeout=None):
            calls.append(1)
            raise OSError("io")

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=boom):
            with mock.patch.object(mod.time, "sleep"):
                with self.assertRaises(RuntimeError) as ctx:
                    mod.fetch_json("https://example/x")
        self.assertIn("exhausted retries", str(ctx.exception))
        self.assertEqual(len(calls), mod.MAX_RETRIES)


class FetchAssetMetricTests(unittest.TestCase):
    def test_single_page_returns_rows_and_sha(self):
        sha = "a" * 64
        payload = {"data": [{"time": "2024-01-01", "CapMrktCurUSD": "1"}]}
        with mock.patch.object(mod, "fetch_json", return_value=(payload, sha)) as fj:
            rows, combined = mod.fetch_asset_metric("btc", "CapMrktCurUSD")
        self.assertEqual(rows, payload["data"])
        self.assertEqual(combined, mod.sha256_bytes(sha.encode()))
        fj.assert_called_once()

    def test_multi_page_follows_next_page_url_and_combines_sha(self):
        sha1, sha2 = "a" * 64, "b" * 64
        page1 = {"data": [{"time": "2024-01-02"}], "next_page_url": "https://example/p2"}
        page2 = {"data": [{"time": "2024-01-01"}]}
        with mock.patch.object(
            mod, "fetch_json", side_effect=[(page1, sha1), (page2, sha2)]
        ) as fj:
            rows, combined = mod.fetch_asset_metric("btc", "CapMrktCurUSD")
        self.assertEqual(rows, [{"time": "2024-01-02"}, {"time": "2024-01-01"}])
        self.assertEqual(combined, mod.sha256_bytes((sha1 + sha2).encode()))
        self.assertEqual(fj.call_count, 2)
        # second call must use the next_page_url, not the original URL
        second_url = fj.call_args_list[1].args[0]
        self.assertEqual(second_url, "https://example/p2")

    def test_403_returns_none(self):
        with mock.patch.object(
            mod, "fetch_json", side_effect=RuntimeError("free_tier_unavailable HTTP 403: x")
        ):
            self.assertIsNone(mod.fetch_asset_metric("btc", "CapMrktCurUSD"))

    def test_http_403_message_returns_none(self):
        with mock.patch.object(mod, "fetch_json", side_effect=RuntimeError("HTTP 403 forbidden")):
            self.assertIsNone(mod.fetch_asset_metric("btc", "CapMrktCurUSD"))

    def test_other_runtime_error_propagates(self):
        with mock.patch.object(
            mod, "fetch_json", side_effect=RuntimeError("exhausted retries: down")
        ):
            with self.assertRaises(RuntimeError):
                mod.fetch_asset_metric("btc", "CapMrktCurUSD")


class ConstantsTests(unittest.TestCase):
    def test_constants_present(self):
        self.assertEqual(mod.EXP, "HARMONY-CRYPTO-EDGE-004-DISPERSION-001")
        self.assertEqual(mod.START, "2023-01-01")
        self.assertEqual(mod.END, "2024-12-31")
        self.assertEqual(mod.METRICS, ["CapMrktCurUSD", "CapMrktEstUSD"])
        self.assertEqual(mod.FREQUENCY, "1d")
        self.assertEqual(mod.REQUEST_TIMEOUT, 30)
        self.assertEqual(mod.MAX_RETRIES, 6)
        self.assertEqual(mod.BACKOFF_BASE, 2.0)

    def test_assets_list_non_empty_and_lowercase(self):
        self.assertGreater(len(mod.ASSETS), 0)
        self.assertEqual(mod.ASSETS[0], "btc")
        for a in mod.ASSETS:
            self.assertEqual(a, a.lower())

    def test_base_url_is_https(self):
        self.assertTrue(mod.BASE.startswith("https://"))
        self.assertIn("community-api.coinmetrics.io", mod.BASE)


class MainTests(unittest.TestCase):
    def test_main_guarded(self):
        import inspect
        self.assertTrue(hasattr(mod, "main"))
        self.assertTrue(inspect.isfunction(mod.main))


class MainEndToEndTests(unittest.TestCase):
    """End-to-end hermetic tests for ``main()`` (the panel-building path).

    ``main()`` previously had only an existence check. These exercise the full
    path with ``fetch_asset_metric`` and ``time.sleep`` mocked and the module
    ``ROOT``/``RAW_DIR``/``PANEL_DIR`` redirected to a temp dir, so they touch
    no real artifact, no network and no frozen file.
    """

    def _run_main(self, root, side_effect):
        raw_dir = root / "artifacts" / mod.EXP / "data" / "raw" / "coinmetrics"
        panel_dir = root / "artifacts" / mod.EXP / "data" / "panels"
        with mock.patch.object(mod, "ROOT", root), mock.patch.object(
            mod, "RAW_DIR", raw_dir
        ), mock.patch.object(mod, "PANEL_DIR", panel_dir), mock.patch.object(
            mod, "fetch_asset_metric", side_effect=side_effect
        ), mock.patch.object(mod.time, "sleep"):
            mod.main()
        return raw_dir, panel_dir

    def test_main_writes_panel_and_manifest_for_available_metric(self):
        rows = [
            {"time": "2024-01-02", "CapMrktCurUSD": "200"},
            {"time": "2024-01-01", "CapMrktCurUSD": "100"},
        ]

        def side(asset, metric):
            if asset == "btc" and metric == "CapMrktCurUSD":
                return rows, "a" * 64
            return None

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw_dir, panel_dir = self._run_main(root, side)
            panel = (panel_dir / "marketcap_panel.csv").read_text()
            lines = panel.splitlines()
            self.assertEqual(lines[0], "date,asset,CapMrktCurUSD,CapMrktEstUSD")
            self.assertEqual(
                lines[1:], ["2024-01-01,btc,100,", "2024-01-02,btc,200,"]
            )
            # Raw page is archived verbatim (API order, not sorted).
            raw = json.loads((raw_dir / "btc_CapMrktCurUSD.json").read_text())
            self.assertEqual(raw, rows)
            manifest = json.loads(
                (panel_dir / "marketcap_panel_manifest.json").read_text()
            )
            self.assertEqual(manifest["assets_with_data"], ["btc"])
            self.assertEqual(manifest["panel_rows"], 2)
            entry = manifest["asset_results"]["btc"]["metrics"]["CapMrktCurUSD"]
            self.assertEqual(entry["status"], "ok")
            # Boundaries are computed after sorting ascending, so time_first is
            # the earliest date even though the API returned descending rows.
            self.assertEqual(entry["time_first"], "2024-01-01")
            self.assertEqual(entry["time_last"], "2024-01-02")
            panel_bytes = (panel_dir / "marketcap_panel.csv").read_bytes()
            self.assertEqual(manifest["panel_sha256"], mod.sha256_bytes(panel_bytes))

    def test_main_marks_all_blocked_when_no_metrics_available(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _raw, panel_dir = self._run_main(root, lambda a, m: None)
            lines = (panel_dir / "marketcap_panel.csv").read_text().splitlines()
            self.assertEqual(lines, ["date,asset,CapMrktCurUSD,CapMrktEstUSD"])
            manifest = json.loads(
                (panel_dir / "marketcap_panel_manifest.json").read_text()
            )
            self.assertEqual(manifest["assets_with_data"], [])
            self.assertEqual(manifest["panel_rows"], 0)
            for entry in manifest["asset_results"].values():
                for metric_result in entry["metrics"].values():
                    self.assertEqual(metric_result["status"], "blocked_free_tier")

    def test_main_panel_rows_sorted_by_asset_then_date(self):
        def side(asset, metric):
            if metric != "CapMrktCurUSD":
                return None
            if asset == "eth":
                return (
                    [
                        {"time": "2024-02-01", "CapMrktCurUSD": "4"},
                        {"time": "2024-01-01", "CapMrktCurUSD": "3"},
                    ],
                    "e" * 64,
                )
            if asset == "btc":
                return (
                    [
                        {"time": "2024-02-01", "CapMrktCurUSD": "2"},
                        {"time": "2024-01-01", "CapMrktCurUSD": "1"},
                    ],
                    "b" * 64,
                )
            return None

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _raw, panel_dir = self._run_main(root, side)
            lines = (panel_dir / "marketcap_panel.csv").read_text().splitlines()[1:]
            self.assertEqual(
                lines,
                [
                    "2024-01-01,btc,1,",
                    "2024-02-01,btc,2,",
                    "2024-01-01,eth,3,",
                    "2024-02-01,eth,4,",
                ],
            )

    def test_main_rerun_reproduces_identical_panel_bytes(self):
        rows = [{"time": "2024-01-01", "CapMrktCurUSD": "1"}]

        def side(asset, metric):
            if asset == "btc" and metric == "CapMrktCurUSD":
                return rows, "a" * 64
            return None

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _r1, panel_dir = self._run_main(root, side)
            first = (panel_dir / "marketcap_panel.csv").read_bytes()
            _r2, panel_dir = self._run_main(root, side)
            second = (panel_dir / "marketcap_panel.csv").read_bytes()
            self.assertEqual(first, second)

    def test_main_raw_file_keeps_api_descending_order(self):
        rows = [
            {"time": "2024-01-03", "CapMrktCurUSD": "3"},
            {"time": "2024-01-02", "CapMrktCurUSD": "2"},
            {"time": "2024-01-01", "CapMrktCurUSD": "1"},
        ]

        def side(asset, metric):
            if asset == "btc" and metric == "CapMrktCurUSD":
                return rows, "a" * 64
            return None

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw_dir, panel_dir = self._run_main(root, side)
            raw_text = (raw_dir / "btc_CapMrktCurUSD.json").read_text()
            self.assertEqual(
                raw_text, json.dumps(rows, indent=2, sort_keys=True) + "\n"
            )
            # The normalized panel, by contrast, is sorted ascending by date.
            panel = (panel_dir / "marketcap_panel.csv").read_text().splitlines()[1:]
            self.assertEqual(
                panel,
                [
                    "2024-01-01,btc,1,",
                    "2024-01-02,btc,2,",
                    "2024-01-03,btc,3,",
                ],
            )


if __name__ == "__main__":
    unittest.main()