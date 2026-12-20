"""Regression tests for H62: H004V106 sealed-input vintage reconstruction.

Covers the committed artifact produced by scripts/sealed_vintage_reconstruction.py:
byte-level reconciliation of all 69 recorded input_file_hashes against current
panels, classification into RESTORED_EXACT / RESTORED_PREFIX / UNRESTORED, and
the predeclared conditional (no H004V106 recomputation unless every
computation-critical input is exactly restorable). EXPLORATORY_ONLY; no
confirmatory claim.
"""

import glob
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_OUT = ROOT / "research_state" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-SEALED-VINTAGE-RECONSTRUCTION-001"
PREREG = EXP_OUT / "preregistrations" / "H004V106_SEALED_VINTAGE_RECONSTRUCTION_001_v1.md"


def _latest_artifact():
    cands = sorted((EXP_OUT / "integrity_audit").glob("sealed_vintage_reconstruction_*.json"))
    return cands[-1] if cands else None


def _load_artifact():
    path = _latest_artifact()
    if path is None:
        raise AssertionError("no sealed_vintage_reconstruction artifact committed")
    return json.loads(path.read_text())


class SealedVintageReconstructionTests(unittest.TestCase):
    def test_preregistration_exists(self):
        self.assertTrue(PREREG.exists(), "H62 preregistration missing")

    def test_artifact_has_required_fields(self):
        d = _load_artifact()
        for k in ["experiment_id", "hypothesis_id", "status", "confirmatory_claim_allowed",
                  "estimate_as_winner", "verdict", "restoration_counts",
                  "critical_inputs_restored", "canonical_block_sha256_matches_pinned",
                  "sealed_input_count", "per_file"]:
            self.assertIn(k, d, f"missing field {k}")
        self.assertEqual(d["hypothesis_id"], "H62")
        self.assertEqual(d["status"], "EXPLORATORY_ONLY")
        self.assertFalse(d["confirmatory_claim_allowed"])
        self.assertFalse(d["estimate_as_winner"])
        self.assertTrue(d["canonical_block_sha256_matches_pinned"])
        self.assertEqual(d["sealed_input_count"], 69)
        self.assertIn(d["verdict"], {"RECONSTRUCTIBLE", "PARTIAL_RECONSTRUCTION", "NOT_RECONSTRUCTIBLE"})
        self.assertEqual(
            sum(d["restoration_counts"]["by_status"].values()),
            d["restoration_counts"]["total_inputs"])

    def test_critical_inputs_not_restored_so_no_recompute(self):
        d = _load_artifact()
        # The committed run found the sealed vintage not fully restorable, so no
        # recomputation of H004V106 may override the sealed ledger.
        self.assertFalse(d["critical_inputs_restored"])
        self.assertNotIn("recompute", d)

    def test_classification_matches_committed_artifact(self):
        """Re-run the byte classification against current panels and compare counts."""
        sys_path = str(ROOT / "scripts")
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        import sealed_vintage_reconstruction as svr  # noqa: import-not-at-top

        canonical = json.loads(svr.CANONICAL_BLOCK.read_text())
        sealed_inputs = canonical.get("input_file_hashes", {})
        counts = {}
        for key, sealed_hash in sealed_inputs.items():
            status = svr.classify(sealed_hash, svr.path_for_key(key))["status"]
            counts[status] = counts.get(status, 0) + 1
        committed = _load_artifact()["restoration_counts"]["by_status"]
        self.assertEqual(counts, committed)
        self.assertEqual(sum(counts.values()), 69)


if __name__ == "__main__":
    unittest.main()
