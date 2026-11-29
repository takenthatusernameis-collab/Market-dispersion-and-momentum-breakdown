"""Hermetic seam tests for scripts/free_source_credential_hygiene_audit.py.

Exercises the pure seams (extract_hosts, credential_matches, header_dicts,
headers_are_accept_only, print_lines_with_credential) and the full audit
function against synthetic fixtures, with no network access and no reads of
committed artifacts beyond the module import. The git-blob comparison is
patched out so the suite never depends on a live git checkout in the seam
layer; the committed-disk test covers the real git resolution against HEAD:.

Read-only, stdlib-only: no numpy/pandas import (sources are parsed as text),
no writes outside temporary directories, and the default-output isolation test
proves ``main`` never writes into the pinned integrity_audit/ directory.
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "free_source_credential_hygiene_audit.py"

spec = importlib.util.spec_from_file_location("free_source_credential_hygiene_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# A synthetic compliant refresh-path source: only free hosts, Accept-only
# headers, keyless provenance literal, 403/missing recorded, no fill/trading.
COMPLIANT_SRC = (
    'BASE = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"\n'
    'ARCHIVE = "https://data.binance.vision/data/futures/um"\n'
    'req = Request(url, headers={"Accept": "application/json"})\n'
    'print("[coinmetrics] fetching", flush=True)\n'
    '"auth": "keyless free public sources; no API keys, payment, or subscription"\n'
    'raise RuntimeError(f"free_tier_unavailable {last_err}")\n'
    'asset_entry["metrics"][metric] = {"status": "blocked_free_tier", "rows": 0}\n'
    'return None, 404, "404_not_found"\n'
    'result["months"].append({"ym": ym, "status": "missing"})\n'
)


def _write_fixtures(td: Path, source: str = COMPLIANT_SRC) -> dict:
    """Write the four audited files under td/scripts and return patch kwargs."""
    scripts_dir = Path(td) / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    rels = list(mod.AUDITED_FILES)
    for rel in rels:
        p = Path(td) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source, encoding="utf-8")
    disk = {rel: mod.sha256_file(Path(td) / rel) for rel in rels}
    return {
        "ROOT": Path(td),
        "AUDITED_FILES": rels,
        "EXPECTED_BLOB_SHA256": dict(disk),
        "git_blob_sha256": lambda rel: disk[rel],
        "OUT_DIR": Path(td) / "research_state" / "free_source_credential_hygiene_20261129",
    }


class HelperSeamTests(unittest.TestCase):
    def test_extract_hosts(self):
        hosts = mod.extract_hosts(COMPLIANT_SRC)
        self.assertEqual(hosts, {"community-api.coinmetrics.io", "data.binance.vision"})

    def test_extract_hosts_ignores_path(self):
        self.assertEqual(
            mod.extract_hosts("u = 'https://a.example.com/x/y/z'"),
            {"a.example.com"},
        )

    def test_credential_matches_clean(self):
        self.assertEqual(mod.credential_matches(COMPLIANT_SRC), [])

    def test_credential_matches_dirty(self):
        m = mod.credential_matches('headers={"Authorization": "Bearer xyz"}')
        self.assertIn("authorization", m)
        self.assertIn("bearer", m)
        self.assertIn("token", mod.credential_matches("api_token = 1"))
        self.assertIn("api_key", mod.credential_matches("API_KEY = 'k'"))
        self.assertIn("secret", mod.credential_matches("client_secret = 's'"))

    def test_header_dicts_and_accept_only(self):
        dicts = mod.header_dicts(COMPLIANT_SRC)
        self.assertEqual(dicts, ['"Accept": "application/json"'])
        ok, offenders = mod.headers_are_accept_only(COMPLIANT_SRC)
        self.assertTrue(ok)
        self.assertEqual(offenders, [])

    def test_headers_reject_credential_dict(self):
        ok, offenders = mod.headers_are_accept_only(
            'Request(url, headers={"X-API-Key": "k"})')
        self.assertFalse(ok)
        self.assertEqual(len(offenders), 1)

    def test_print_lines_with_credential(self):
        self.assertEqual(mod.print_lines_with_credential(COMPLIANT_SRC), [])
        bad = mod.print_lines_with_credential('print("token", api_key)')
        self.assertEqual(len(bad), 1)


class AuditFunctionSeamTests(unittest.TestCase):
    def _audit(self, td: Path, source: str = COMPLIANT_SRC, **patches):
        fixture = _write_fixtures(td, source=source)
        fixture.update(patches)
        with patch.multiple(mod, **fixture):
            return mod.audit_free_source_hygiene()

    def test_audit_passes_on_compliant_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td)
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["audit_id"], "H004V106_FREE_SOURCE_CREDENTIAL_HYGIENE")
        self.assertEqual(res["frozen_artifacts_modified"], [])
        self.assertEqual(res["observed_hosts"],
                         ["community-api.coinmetrics.io", "data.binance.vision"])

    def test_audit_fails_on_paid_host(self):
        src = COMPLIANT_SRC + 'PAID = "https://paid-api.example.com/v1"\n'
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("only_documented_free_hosts", failed)

    def test_audit_fails_on_credential_literal(self):
        src = COMPLIANT_SRC + 'headers={"Authorization": "Bearer secret"}\n'
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("no_credential_literals", failed)
        self.assertIn("request_headers_are_accept_only", failed)

    def test_audit_fails_on_printed_secret(self):
        src = COMPLIANT_SRC + 'print("api_key", value)\n'
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("no_secret_printed", failed)

    def test_audit_fails_on_synthetic_fill(self):
        src = COMPLIANT_SRC + "df = df.fillna(0)\n"
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("missing_months_recorded_not_synthesized", failed)

    def test_audit_fails_on_trading_path(self):
        src = COMPLIANT_SRC + "ccxt.create_order(symbol, 'buy', 1)\n"
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("no_trading_or_order_execution", failed)

    def test_audit_fails_when_keyless_literal_missing(self):
        src = COMPLIANT_SRC.replace(
            '"auth": "keyless free public sources; no API keys, payment, or subscription"',
            '"auth": "internal"')
        with tempfile.TemporaryDirectory() as td:
            res = self._audit(td, source=src)
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("keyless_provenance_declared", failed)

    def test_audit_fails_on_wrong_git_blob(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixtures(td)
            fixture["git_blob_sha256"] = lambda rel: "0" * 64
            with patch.multiple(mod, **fixture):
                res = mod.audit_free_source_hygiene()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertTrue(any("disk_sha256_matches_git_blob" in f for f in failed))

    def test_audit_fails_on_wrong_expected_blob(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixtures(td)
            fixture["EXPECTED_BLOB_SHA256"] = {rel: "0" * 64 for rel in fixture["EXPECTED_BLOB_SHA256"]}
            with patch.multiple(mod, **fixture):
                res = mod.audit_free_source_hygiene()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertTrue(any("disk_sha256_matches_expected_blob" in f for f in failed))


class DefaultOutputIsolationTests(unittest.TestCase):
    def test_main_default_writes_to_research_state_not_integrity_audit(self):
        committed = (ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
                     / "integrity_audit")
        before = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            fixture = _write_fixtures(td)
            fixture["OUT_DIR"] = out_dir
            with patch.multiple(mod, **fixture):
                rc = mod.main([])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
            data = json.loads(written[0].read_text())
            self.assertEqual(data["verdict"], "PASS")
        after = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        self.assertEqual(before, after,
                         "default run must not write into the committed integrity_audit/ dir")

    def test_default_out_dir_is_research_state_not_integrity_audit(self):
        self.assertEqual(
            mod.OUT_DIR,
            ROOT / "research_state" / "free_source_credential_hygiene_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()