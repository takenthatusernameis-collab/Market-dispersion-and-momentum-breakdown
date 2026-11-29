"""Hermetic seam tests for scripts/probe_cutoff_gate_source_integrity_audit.py.

Exercises the pure seams (sha256_file, parse_gate_date, parse_control_month,
parse_gate_month_min, parse_final_gate, parse_exit_contract, parse_request_header,
forbidden_header_tokens) and the full audit function against synthetic fixtures,
with no network access and no reads of committed artifacts beyond the module
import. The git-blob comparison is patched out so the suite never depends on a
live git checkout in the seam layer; the committed-disk test covers the real
git resolution against HEAD:.

Read-only, stdlib-only: no numpy/pandas import (the source is parsed as text),
no writes outside temporary directories, and the default-output isolation test
proves ``main`` never writes into the pinned integrity_audit/ directory.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "probe_cutoff_gate_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location(
    "probe_cutoff_gate_source_integrity_audit", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COMPLIANT_SRC = (
    'GATE_DATE = "2026-10-29"\n'
    'CONTROL_MONTH = "2026-09"\n'
    "monthly_kline_url = \"klines\"\n"
    "monthly_funding_url = \"funding\"\n"
    'gate_met_by_month_end = target >= "2026-10"\n'
    'got = {"want_klines": 200, "want_funding": 200}\n'
    "both_ok = got.get(want_klines) == 200 and got.get(want_funding) == 200\n"
    'gate = "UNBLOCKED" if (target_published and archive_alive and gate_met_by_month_end) else "BLOCKED"\n'
    'headers = {"Accept": "application/zip"}\n'
    "return 0 if gate == \"UNBLOCKED\" else 1\n"
)


def _write_fixture(td: Path, source: str = COMPLIANT_SRC) -> dict:
    src_path = Path(td) / "probe_cutoff_gate.py"
    src_path.write_text(source, encoding="utf-8")
    return {
        "GATE_SRC_PATH": src_path,
        "GATE_SRC_REL": "scripts/probe_cutoff_gate.py",
        "EXPECTED_SRC_SHA256": mod.sha256_file(src_path),
    }


class HelperSeamTests(unittest.TestCase):
    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"probe-cutoff-gate-source-integrity"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())

    def test_parse_gate_date(self):
        self.assertEqual(mod.parse_gate_date(COMPLIANT_SRC), "2026-10-29")

    def test_parse_gate_date_missing(self):
        self.assertIsNone(mod.parse_gate_date("x = 1\n"))

    def test_parse_control_month(self):
        self.assertEqual(mod.parse_control_month(COMPLIANT_SRC), "2026-09")

    def test_parse_control_month_missing(self):
        self.assertIsNone(mod.parse_control_month("x = 1\n"))

    def test_parse_gate_month_min(self):
        self.assertEqual(mod.parse_gate_month_min(COMPLIANT_SRC), "2026-10")

    def test_parse_gate_month_min_missing(self):
        self.assertIsNone(mod.parse_gate_month_min("x = 1\n"))

    def test_parse_final_gate(self):
        self.assertTrue(mod.parse_final_gate(COMPLIANT_SRC))
        self.assertFalse(mod.parse_final_gate(
            'gate = "BLOCKED" if target_published else "UNBLOCKED"\n'))

    def test_parse_exit_contract(self):
        self.assertTrue(mod.parse_exit_contract(COMPLIANT_SRC))
        self.assertFalse(mod.parse_exit_contract("return 0\n"))

    def test_parse_request_header(self):
        out = mod.parse_request_header(COMPLIANT_SRC)
        self.assertTrue(out["accept_only_header_present"])
        out2 = mod.parse_request_header("headers = {\"Authorization\": \"x\"}\n")
        self.assertFalse(out2["accept_only_header_present"])

    def test_forbidden_header_tokens(self):
        out = mod.forbidden_header_tokens(COMPLIANT_SRC)
        self.assertFalse(any(out.values()))
        out2 = mod.forbidden_header_tokens('headers = {"Authorization": "Bearer x"}\n')
        self.assertTrue(out2["authorization"])
        self.assertTrue(out2["bearer"])
        self.assertFalse(out2["token"])


class AuditFunctionSeamTests(unittest.TestCase):
    def _compliant_audit(self, td: Path, **patches):
        fixture = _write_fixture(td)
        all_patches = dict(fixture)
        all_patches["git_blob_sha256"] = lambda rel: fixture["EXPECTED_SRC_SHA256"]
        all_patches.update(patches)
        with patch.multiple(mod, **all_patches):
            return mod.audit_source_integrity()

    def test_audit_passes_on_compliant_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            res = self._compliant_audit(td)
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["audit_id"], "H004V106_CUTOFF_GATE_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_audit_fails_on_wrong_git_blob_hash(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: "0" * 64,
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_git_blob", failed)

    def test_audit_fails_on_wrong_expected_blob_sha(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256="0" * 64,
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_expected_blob", failed)

    def test_audit_fails_when_gate_date_drifted(self):
        src = COMPLIANT_SRC.replace('"2026-10-29"', '"2026-11-01"', 1)
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("gate_date_is_2026_10_29", failed)

    def test_audit_fails_when_control_month_drifted(self):
        src = COMPLIANT_SRC.replace('"2026-09"', '"2026-08"', 1)
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("control_month_is_2026_09", failed)

    def test_audit_fails_when_monthly_rule_weakened(self):
        src = COMPLIANT_SRC.replace(
            'got.get(want_klines) == 200 and got.get(want_funding) == 200',
            'got.get(want_klines) == 200',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("monthly_published_requires_both_monthly_endpoints", failed)

    def test_audit_fails_when_exit_contract_weakened(self):
        src = COMPLIANT_SRC.replace(
            "return 0 if gate == \"UNBLOCKED\" else 1", "return 0\n"
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("exit_code_zero_only_when_unblocked", failed)

    def test_audit_fails_when_credential_header_present(self):
        src = COMPLIANT_SRC.replace(
            'headers = {"Accept": "application/zip"}',
            'headers = {"Authorization": "Bearer x", "Accept": "application/zip"}',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                GATE_SRC_PATH=fixture["GATE_SRC_PATH"],
                GATE_SRC_REL=fixture["GATE_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("no_credential_header_tokens", failed)


class DefaultOutputIsolationTests(unittest.TestCase):
    def test_main_default_writes_to_research_state_not_integrity_audit(self):
        committed = (ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
                     / "integrity_audit")
        before = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            fixture = _write_fixture(td)
            patches = dict(fixture)
            patches["git_blob_sha256"] = lambda rel: fixture["EXPECTED_SRC_SHA256"]
            patches["OUT_DIR"] = out_dir
            with patch.multiple(mod, **patches):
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
        self.assertEqual(mod.OUT_DIR,
                         ROOT / "research_state" / "probe_cutoff_gate_source_integrity_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()
