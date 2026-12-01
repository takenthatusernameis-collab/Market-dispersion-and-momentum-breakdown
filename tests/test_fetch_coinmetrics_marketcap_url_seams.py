import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scripts.fetch_coinmetrics_marketcap as cm


class TestCoinMetricsUrlSeams(unittest.TestCase):
    def test_asset_metrics_url_contains_base_and_params(self):
        url = cm.asset_metrics_url("btc", "CapMrktCurUSD")
        self.assertTrue(url.startswith(cm.BASE + "?"))
        self.assertIn("assets=btc", url)
        self.assertIn("metrics=CapMrktCurUSD", url)
        self.assertIn("frequency=1d", url)
        self.assertIn(f"end_time={cm.END}", url)

    def test_asset_metrics_url_optional_start_time(self):
        url = cm.asset_metrics_url("eth", "CapMrktEstUSD", start_time="2023-01-01")
        self.assertIn("start_time=2023-01-01", url)

    def test_asset_metrics_url_no_start_time(self):
        url = cm.asset_metrics_url("eth", "CapMrktEstUSD")
        self.assertNotIn("start_time=", url)

    def test_sha256_bytes(self):
        self.assertEqual(cm.sha256_bytes(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_assets_list_28_and_no_duplicates(self):
        self.assertEqual(len(cm.ASSETS), 28)
        self.assertEqual(len(set(cm.ASSETS)), 28)

    def test_metrics_list(self):
        self.assertEqual(cm.METRICS, ["CapMrktCurUSD", "CapMrktEstUSD"])


if __name__ == "__main__":
    unittest.main()
