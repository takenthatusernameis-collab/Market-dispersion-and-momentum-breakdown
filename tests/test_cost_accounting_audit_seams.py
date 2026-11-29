"""Hermetic seam tests for scripts/cost_accounting_audit.py.

Exercises every pure seam (sha256_file, check_equal, check_true, check_close,
parse_cost_model, forbidden_cost_tokens, gate_uses_net) and the full audit
function against synthetic fixtures, with no network access and no reads of
committed artifacts beyond the module import. The default-output isolation test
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
SPEC_PATH = ROOT / "scripts" / "cost_accounting_audit.py"

spec = importlib.util.spec_from_file_location("cost_accounting_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COST_1X = 0.001


def _compliant_block():
    return {
        "anchor_id": "H004V106",
        "block_sealed": True,
        "data_cutoff_utc": "2026-09-30T00:00:00Z",
        "n_formations": 608,
        "high_gross_mean": 0.54,
        "high_net_1x_mean": 0.54 - COST_1X,
        "low_gross_mean": -0.08,
        "low_net_1x_mean": -0.08 - COST_1X,
        "spread_gross_mean": 0.10,
        "spread_net_1x_mean": 0.10 - COST_1X,
        "high_low_diff_gross": 0.62,
        "high_low_diff_net_1x": 0.62,
    }


def _compliant_evaluator_source(flat_cost: bool = True,
                                turnover_scaled: bool = False) -> str:
    src = (
        "BASE_COST_TURN = 0.0005\n"
        "COST_1X = BASE_COST_TURN * 2.0\n"
        "ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05\n"
    )
    if turnover_scaled:
        # A turnover-scaled cost would reference a turnover variable.
        src += "turnover = 1.0\n"
    src += "spread_net_1x = spread_gross - COST_1X\n"
    src += 'diff = freeze_record["high_low_diff_net_1x"]\n'
    src += "econ_ok = abs(diff) >= ECONOMIC_SIGNIFICANCE_THRESHOLD\n"
    return src


def _write_fixture(td: Path, **block_overrides):
    block = _compliant_block()
    block.update(block_overrides)
    block_path = td / "canonical.json"
    block_path.write_text(json.dumps(block))
    eval_path = td / "eval_forward_block.py"
    eval_path.write_text(_compliant_evaluator_source())
    return {
        "CANONICAL_BLOCK_PATH": block_path,
        "EVALUATOR_PATH": eval_path,
        "CANONICAL_SHA256": mod.sha256_file(block_path),
    }


class HelperSeamTests(unittest.TestCase):
    def test_check_equal_pass_and_fail(self):
        results = []
        mod.check_equal("a", 1, 1, results)
        mod.check_equal("b", 1, 2, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_check_true_pass_and_fail(self):
        results = []
        mod.check_true("a", True, True, results)
        mod.check_true("b", True, False, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_check_close_pass_and_fail(self):
        results = []
        mod.check_close("a", 0.62, 0.62 + 1e-12, results)
        mod.check_close("b", 0.62, 0.63, results)
        self.assertTrue(results[0]["passed"])
        self.assertFalse(results[1]["passed"])

    def test_check_close_rejects_non_numeric(self):
        results = []
        mod.check_close("a", 0.62, None, results)
        self.assertFalse(results[0]["passed"])

    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            payload = b"cost-accounting-audit"
            p.write_bytes(payload)
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(payload).hexdigest())


class CostModelSeamTests(unittest.TestCase):
    def test_parse_cost_model(self):
        out = mod.parse_cost_model(_compliant_evaluator_source())
        self.assertAlmostEqual(out["base_cost_turn"], 0.0005)
        self.assertAlmostEqual(out["cost_multiplier"], 2.0)
        self.assertAlmostEqual(out["cost_1x"], 0.001)
        self.assertTrue(out["assignment_present"])

    def test_parse_cost_model_missing(self):
        out = mod.parse_cost_model("x = 1\n")
        self.assertIsNone(out["base_cost_turn"])
        self.assertIsNone(out["cost_1x"])
        self.assertFalse(out["assignment_present"])

    def test_forbidden_cost_tokens(self):
        out = mod.forbidden_cost_tokens(_compliant_evaluator_source())
        self.assertFalse(any(out.values()))
        out2 = mod.forbidden_cost_tokens("turnover = 1.0\n")
        self.assertTrue(out2["turnover"])

    def test_gate_uses_net(self):
        out = mod.gate_uses_net(_compliant_evaluator_source())
        self.assertTrue(out["reads_net_diff"])
        self.assertTrue(out["compares_abs_to_threshold"])


class AuditFunctionSeamTests(unittest.TestCase):
    def test_audit_passes_on_compliant_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(Path(td))):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["checks_failed"], 0)
            self.assertEqual(res["checks_total"], 15)
            self.assertEqual(res["status"], "EXPLORATORY_ONLY")
            self.assertEqual(res["hypothesis_id"], "H5")
            self.assertEqual(res["audit_id"], "H004V106_COST_ACCOUNTING_AUDIT")
            self.assertEqual(res["frozen_artifacts_modified"], [])
            ids = {f["id"] for f in res["findings"]}
            self.assertEqual(ids, {"cost_invariant_spread",
                                   "separate_fields_not_reported"})

    def test_audit_fails_on_wrong_hash(self):
        with tempfile.TemporaryDirectory() as td:
            patches = _write_fixture(Path(td))
            patches["CANONICAL_SHA256"] = "0" * 64
            with patch.multiple(mod, **patches):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("canonical_block_sha256", failed)

    def test_audit_fails_on_wrong_n_formations(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(Path(td), n_formations=1)):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("n_formations_exact", failed)

    def test_audit_fails_when_net_differs_from_gross(self):
        # Synthetic drift: if the net spread were cost-adjusted (not flat), the
        # high_low_diff_net_equals_gross check must FAIL.
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(
                    Path(td), high_low_diff_net_1x=0.60)):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("high_low_diff_net_equals_gross", failed)

    def test_audit_fails_when_cost_is_turnover_scaled(self):
        with tempfile.TemporaryDirectory() as td:
            patches = _write_fixture(Path(td))
            patches["EVALUATOR_PATH"].write_text(
                _compliant_evaluator_source(turnover_scaled=True))
            with patch.multiple(mod, **patches):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("cost_not_turnover_scaled", failed)

    def test_audit_fails_when_separate_fields_present(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.multiple(mod, **_write_fixture(Path(td), turnover=1.2)):
                res = mod.audit_cost_accounting()
            self.assertEqual(res["verdict"], "FAIL")
            failed = {c["check"] for c in res["checks"] if not c["passed"]}
            self.assertIn("required_separate_fields_absent", failed)


class DefaultOutputIsolationTests(unittest.TestCase):
    """The CLI must never write into the committed integrity_audit/ directory
    (its file count is pinned at 27 by frozen-reference guards), and the default
    output location must be the research_state audit dir, not integrity_audit/."""

    def test_main_default_writes_to_research_state_not_integrity_audit(self):
        committed = (ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
                     / "integrity_audit")
        before = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            patches = _write_fixture(Path(td))
            patches["OUT_DIR"] = out_dir
            with patch.multiple(mod, **patches):
                rc = mod.main([])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
        after = set(p.name for p in committed.glob("*.json")) if committed.exists() else set()
        self.assertEqual(before, after,
                         "default run must not write into the committed integrity_audit/ dir")

    def test_default_out_dir_is_research_state_not_integrity_audit(self):
        self.assertEqual(mod.OUT_DIR,
                         ROOT / "research_state" / "cost_accounting_audit_20261129")
        self.assertNotIn("integrity_audit", str(mod.OUT_DIR))

    def test_explicit_output_dir_writes_there(self):
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            with patch.multiple(mod, **_write_fixture(Path(td))):
                rc = mod.main(["--output-dir", str(out_dir)])
            self.assertEqual(rc, 0)
            written = list(out_dir.glob("*.json"))
            self.assertEqual(len(written), 1)
            data = json.loads(written[0].read_text())
            self.assertEqual(data["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()