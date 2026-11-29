"""Hermetic seam tests for scripts/eval_forward_block_source_integrity_audit.py.

Exercises the pure seams (sha256_file, parse_cost_model, forbidden_cost_tokens,
parse_gate_constants) and the full audit function against synthetic fixtures,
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
SPEC_PATH = ROOT / "scripts" / "eval_forward_block_source_integrity_audit.py"

spec = importlib.util.spec_from_file_location("eval_forward_block_source_integrity_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COMPLIANT_SRC = (
    "BASE_COST_TURN = 0.0005\n"
    "COST_1X = BASE_COST_TURN * 2.0\n"
    "ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05\n"
    "MIN_ASSETS_DECILES = 20\n"
    'ANCHOR_PARAMS = {"dispersion_state_rule": "trailing_window_outer_deciles"}\n'
    "spread_net_1x = spread_gross - COST_1X\n"
)


def _write_fixture(td: Path, source: str = COMPLIANT_SRC) -> dict:
    src_path = Path(td) / "eval_forward_block.py"
    src_path.write_text(source, encoding="utf-8")
    return {
        "EVAL_SRC_PATH": src_path,
        "EVAL_SRC_REL": "scripts/eval_forward_block.py",
        "EXPECTED_SRC_SHA256": mod.sha256_file(src_path),
    }


class HelperSeamTests(unittest.TestCase):
    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"eval-forward-block-source-integrity"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())

    def test_parse_cost_model(self):
        out = mod.parse_cost_model(COMPLIANT_SRC)
        self.assertAlmostEqual(out["base_cost_turn"], 0.0005)
        self.assertAlmostEqual(out["cost_multiplier"], 2.0)
        self.assertAlmostEqual(out["cost_1x"], 0.001)
        self.assertTrue(out["net_assignment_present"])

    def test_parse_cost_model_missing(self):
        out = mod.parse_cost_model("x = 1\n")
        self.assertIsNone(out["base_cost_turn"])
        self.assertIsNone(out["cost_1x"])
        self.assertFalse(out["net_assignment_present"])

    def test_forbidden_cost_tokens(self):
        out = mod.forbidden_cost_tokens(COMPLIANT_SRC)
        self.assertFalse(any(out.values()))
        out2 = mod.forbidden_cost_tokens("turnover = 1.0\nfee = 2.0\n")
        self.assertTrue(out2["turnover"])
        self.assertTrue(out2["fee"])
        self.assertFalse(out2["benchmark"])

    def test_parse_gate_constants(self):
        out = mod.parse_gate_constants(COMPLIANT_SRC)
        self.assertAlmostEqual(out["economic_significance_threshold"], 0.05)
        self.assertEqual(out["min_assets_deciles"], 20)
        self.assertEqual(out["dispersion_state_rule"], "trailing_window_outer_deciles")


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
        self.assertEqual(res["audit_id"], "H004V106_EVAL_FORWARD_BLOCK_SOURCE_INTEGRITY")
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_audit_fails_on_wrong_git_blob_hash(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td)
            with patch.multiple(
                mod,
                EVAL_SRC_PATH=fixture["EVAL_SRC_PATH"],
                EVAL_SRC_REL=fixture["EVAL_SRC_REL"],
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
                EVAL_SRC_PATH=fixture["EVAL_SRC_PATH"],
                EVAL_SRC_REL=fixture["EVAL_SRC_REL"],
                EXPECTED_SRC_SHA256="0" * 64,
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("disk_sha256_matches_expected_blob", failed)

    def test_audit_fails_when_source_is_turnover_scaled(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=COMPLIANT_SRC + "turnover = 1.0\n")
            with patch.multiple(
                mod,
                EVAL_SRC_PATH=fixture["EVAL_SRC_PATH"],
                EVAL_SRC_REL=fixture["EVAL_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("cost_not_turnover_scaled", failed)

    def test_audit_fails_when_threshold_drifted(self):
        src = COMPLIANT_SRC.replace("ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05",
                                    "ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.10")
        with tempfile.TemporaryDirectory() as td:
            fixture = _write_fixture(td, source=src)
            with patch.multiple(
                mod,
                EVAL_SRC_PATH=fixture["EVAL_SRC_PATH"],
                EVAL_SRC_REL=fixture["EVAL_SRC_REL"],
                EXPECTED_SRC_SHA256=fixture["EXPECTED_SRC_SHA256"],
                git_blob_sha256=lambda rel: fixture["EXPECTED_SRC_SHA256"],
                OUT_DIR=Path(tempfile.mkdtemp()),
            ):
                res = mod.audit_source_integrity()
        self.assertEqual(res["verdict"], "FAIL")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("economic_significance_threshold", failed)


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
                         ROOT / "research_state" / "eval_forward_block_source_integrity_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))


if __name__ == "__main__":
    unittest.main()
