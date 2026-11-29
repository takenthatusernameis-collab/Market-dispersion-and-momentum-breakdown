"""Hermetic seam tests for scripts/record_test_claim_source_integrity_audit.py.

Exercises the pure seams (sha256_file, parse_quoted_state_path,
parse_claim_format, parse_suite_command, parse_input_dirs,
parse_discovery_prefix, snapshot_only_written_on_pass,
forbidden_header_tokens) and the full audit function against synthetic
fixtures, with no network access and no reads of committed artifacts beyond
the module import. The git-blob comparison is patched out so the suite never
depends on a live git checkout in the seam layer; the committed-disk test
covers the real git resolution against HEAD:.

Read-only, stdlib-only: no numpy/pandas import (the source is parsed as
text), no writes outside temporary directories, and the default-output
isolation test proves ``main`` never writes into the pinned integrity_audit/
directory.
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
SPEC_PATH = ROOT / "scripts" / "record_test_claim_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location(
    "record_test_claim_source_integrity_audit", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COMPLIANT_SRC = (
    'SNAPSHOT_PATH = STATE / "verified_test_claim_claim_snapshot.json"\n'
    'MANIFEST_PATH = STATE / "run_manifest.json"\n'
    'CLAIM_FORMAT = re.compile(r"^(\\d+)/(\\d+)/(\\d+)$")\n'
    'suite = "python3 -m unittest discover -s tests"\n'
    'INPUT_DIRS = ("tests", "scripts")\n'
    'TEST_DISCOVERY_PREFIX = "test"\n'
    'print("[record_test_claim] snapshot NOT written.")\n'
    'if proc.returncode != 0 or not ok or failures:\n'
    'headers = {"Accept": "application/json"}\n'
)


def _write_fixture(td: Path, source: str = COMPLIANT_SRC) -> dict:
    src_path = Path(td) / "record_test_claim.py"
    src_path.write_text(source, encoding="utf-8")
    return {
        "SRC_PATH": src_path,
        "SRC_REL": "scripts/record_test_claim.py",
        "EXPECTED_SRC_SHA256": mod.sha256_file(src_path),
    }


class HelperSeamTests(unittest.TestCase):
    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"record-test-claim-source-integrity"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())

    def test_parse_quoted_state_path(self):
        self.assertEqual(
            mod.parse_quoted_state_path(COMPLIANT_SRC, "SNAPSHOT_PATH"),
            "verified_test_claim_claim_snapshot.json",
        )
        self.assertEqual(
            mod.parse_quoted_state_path(COMPLIANT_SRC, "MANIFEST_PATH"),
            "run_manifest.json",
        )

    def test_parse_quoted_state_path_missing(self):
        self.assertIsNone(mod.parse_quoted_state_path("x = 1\n", "SNAPSHOT_PATH"))

    def test_parse_claim_format(self):
        self.assertEqual(
            mod.parse_claim_format(COMPLIANT_SRC), r"^(\d+)/(\d+)/(\d+)$"
        )

    def test_parse_claim_format_missing(self):
        self.assertIsNone(mod.parse_claim_format("x = 1\n"))

    def test_parse_suite_command(self):
        self.assertEqual(
            mod.parse_suite_command(COMPLIANT_SRC),
            "python3 -m unittest discover -s tests",
        )

    def test_parse_suite_command_missing(self):
        self.assertIsNone(mod.parse_suite_command("x = 1\n"))

    def test_parse_input_dirs(self):
        self.assertEqual(
            mod.parse_input_dirs(COMPLIANT_SRC), ("tests", "scripts")
        )

    def test_parse_input_dirs_missing(self):
        self.assertIsNone(mod.parse_input_dirs("x = 1\n"))

    def test_parse_discovery_prefix(self):
        self.assertEqual(mod.parse_discovery_prefix(COMPLIANT_SRC), "test")

    def test_parse_discovery_prefix_missing(self):
        self.assertIsNone(mod.parse_discovery_prefix("x = 1\n"))

    def test_snapshot_only_written_on_pass(self):
        out = mod.snapshot_only_written_on_pass(COMPLIANT_SRC)
        self.assertTrue(out["snapshot_not_written_on_fail"])
        self.assertTrue(out["pass_gate"])

    def test_forbidden_header_tokens(self):
        out = mod.forbidden_header_tokens(COMPLIANT_SRC)
        self.assertFalse(any(out.values()))
        out2 = mod.forbidden_header_tokens(
            'headers = {"Authorization": "Bearer x"}\n'
        )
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
        self.assertEqual(res["audit_id"], "H004V106_RECORD_TEST_CLAIM_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_audit_fails_on_wrong_git_blob_hash(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td)
            with patch.multiple(
                mod,
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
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
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
                EXPECTED_SRC_SHA256="0" * 64,
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_expected_blob", failed)

    def test_audit_fails_when_snapshot_path_drifted(self):
        src = COMPLIANT_SRC.replace(
            'SNAPSHOT_PATH = STATE / "verified_test_claim_claim_snapshot.json"',
            'SNAPSHOT_PATH = STATE / "other_snapshot.json"',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("snapshot_path_is_verified_test_claim_claim_snapshot_json", failed)

    def test_audit_fails_when_claim_format_drifted(self):
        src = COMPLIANT_SRC.replace(
            'CLAIM_FORMAT = re.compile(r"^(\\d+)/(\\d+)/(\\d+)$")',
            'CLAIM_FORMAT = re.compile(r"^(\\d+)/(\\d+)$")',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("claim_format_is_run_run_failures", failed)

    def test_audit_fails_when_suite_command_drifted(self):
        src = COMPLIANT_SRC.replace(
            'suite = "python3 -m unittest discover -s tests"',
            'suite = "python3 -m pytest"',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("suite_command_is_unittest_discover", failed)

    def test_audit_fails_when_credential_header_present(self):
        src = COMPLIANT_SRC.replace(
            'headers = {"Accept": "application/json"}',
            'headers = {"Authorization": "Bearer x", "Accept": "application/json"}',
        )
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                SRC_PATH=fixture["SRC_PATH"],
                SRC_REL=fixture["SRC_REL"],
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
                         ROOT / "research_state" / "record_test_claim_source_integrity_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()
