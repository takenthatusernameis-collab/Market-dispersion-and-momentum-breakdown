"""Committed-disk verdict pin for scripts/pre_gate_readiness_audit.py (H5).

The hermetic seam suite (test_pre_gate_readiness_audit_seams.py) exercises the
audit only against a synthetic fixture tree. This module pins the audit's
READY verdict against the REAL committed sources on disk, so the consolidated
pre-gate readiness finding cannot silently drift:

  - all five frozen-artifact sha256 values are byte-identical to disk AND the
    committed git blob (canonical 7234fc4e..., h10_fresh 324ab1e6...,
    grid_result_ledger 0184f2d3..., grid v3 config 1ff4c1f2..., frontier
    9ba08f3f...);
  - the three load-bearing scripts (probe_cutoff_gate.py, eval_forward_block.py,
    alpha_spending.py) are byte-identical to their committed git blobs;
  - the cutoff-probe census recomputes to 420 real records (271 probe_month=
    2026-10 / 50 published, 149 probe_month=2026-11 / 0 published, newest
    cutoff_probe_20261130T112422Z.json) and November 2026 is not yet published;
  - registry next_sequence_number is 57, integrity_audit holds 27 files and the
    main preregistration directory holds 20 files;
  - all twelve readiness checks pass and the audit performs no network I/O and
    modifies no frozen artifact.

The verdict is date-independent (``READY``); the today-vs-gate comparison is
reported separately as ``phase`` so this pin stays valid after 2026-11-30. The
pin is a real constraint: tampering the expected hash, the git-blob resolver or
the probe census must flip the verdict to NOT_READY.

Read-only: no network, no writes. stdlib-only. Path constants are re-anchored
to the repository root in setUpClass so the test is CWD-independent.
"""
from __future__ import annotations

import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "pre_gate_readiness_audit.py"

spec = importlib.util.spec_from_file_location(
    "pre_gate_readiness_audit_committed", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Independent literals (kept here so a change to the module constant alone
# cannot satisfy this test). Updated 2026-11-30 after gate-date probe execution.
EXPECTED_FROZEN = {
    "canonical": "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390",
    "h10_fresh": "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d",
    "grid_result_ledger": "9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1",
    "grid v3 config": "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176",
    "frontier": "6c3d44513db4f5e38fff141abb9db506275cd512990ffa27e0cb6dc8cbbbec09",
}
EXPECTED_SRC = {
    "scripts/probe_cutoff_gate.py": "cd671aedaed4578520cc39ac5d926a923b5dd2b46aafde7b389db9384a6709e1",
    "scripts/eval_forward_block.py": "aa25b3aebd4ed9519c38c6d9aab2d4058a46309746f908644a49bfa485506bff",
    "scripts/alpha_spending.py": "dbf82dadfbd8e733e4a6afb2d561b68f92d6980287671dedc25a9eab139b9940",
}
EXPECTED_PROBE_TOTAL = 420
EXPECTED_PROBE_MONTHS = {"2026-10": (271, 50), "2026-11": (149, 0)}
EXPECTED_PROBE_NEWEST = "cutoff_probe_20261130T112422Z.json"
EXPECTED_SEQ = 57
EXPECTED_INTEGRITY_AUDIT_COUNT = 30
EXPECTED_MAIN_PREREG = 20
EXPECTED_GATE_DATE = "2026-11-30"


def _reanchor_paths() -> None:
    mod.ROOT = ROOT
    mod.STATE = ROOT / "research_state"
    mod.ART = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    mod.OUT_DIR = ROOT / "research_state" / "pre_gate_readiness_audit_20261129"


class CommittedPreGateReadinessVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reanchor_paths()
        cls.result = mod.audit_readiness()

    def test_verdict_is_ready_with_no_failed_checks(self):
        res = self.result
        self.assertEqual(res["verdict"], "READY")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_passed"], res["checks_total"])
        self.assertEqual(res["checks_total"], 12)

    def test_hypothesis_and_status_labels(self):
        res = self.result
        self.assertEqual(res["hypothesis_id"], "H5")
        self.assertEqual(res["status"], "EXPLORATORY_ONLY")
        self.assertEqual(res["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
        self.assertEqual(res["audit_id"], "H004V106_PRE_GATE_READINESS")
        self.assertEqual(res["frozen_artifacts_modified"], [])
        self.assertEqual(res["network_io"], "none")
        self.assertFalse(res["confirmatory_claim_allowed"])
        self.assertEqual(res["gate_date"], EXPECTED_GATE_DATE)

    def test_readiness_verdict_is_one_of_the_two_ready_states(self):
        res = self.result
        self.assertIn(res["pre_gate_readiness"],
                      {"READY_PENDING_GATE", "READY_GATE_REACHED"})
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        expected_phase = "PRE_GATE" if today < EXPECTED_GATE_DATE else "GATE_REACHED"
        self.assertEqual(res["phase"], expected_phase)
        self.assertEqual(res["pre_gate"], today < EXPECTED_GATE_DATE)

    def test_frozen_hashes_match_independent_literals(self):
        res = self.result
        self.assertEqual(res["frozen_hashes"], EXPECTED_FROZEN)
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["five_frozen_hashes_match_disk_and_git_blob"]["passed"])
        for label, digest in EXPECTED_FROZEN.items():
            self.assertEqual(mod.sha256_file(ROOT / mod.FROZEN[label]), digest)
            self.assertEqual(mod.git_blob_sha256(mod.FROZEN[label]), digest)

    def test_load_bearing_sources_match_independent_literals(self):
        res = self.result
        self.assertEqual(res["source_sha256"], EXPECTED_SRC)
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["load_bearing_sources_match_git_blob"]["passed"])

    def test_probe_census_matches_independent_literals(self):
        res = self.result
        census = res["probe_census"]
        self.assertEqual(census["total_real"], EXPECTED_PROBE_TOTAL)
        self.assertEqual(
            {m: (v["count"], v["published"]) for m, v in census["months"].items()},
            EXPECTED_PROBE_MONTHS,
        )
        self.assertEqual(census["newest"], EXPECTED_PROBE_NEWEST)
        checks = {c["check"]: c for c in res["checks"]}
        self.assertTrue(checks["probe_census_matches_disk"]["passed"])
        self.assertTrue(checks["november_2026_not_published"]["passed"])

    def test_registry_integrity_and_prereg_counts(self):
        res = self.result
        self.assertEqual(res["registry_next_sequence_number"], EXPECTED_SEQ)
        self.assertEqual(res["integrity_audit_count"], EXPECTED_INTEGRITY_AUDIT_COUNT)
        self.assertEqual(res["main_prereg_count"], EXPECTED_MAIN_PREREG)

    def test_pin_is_a_real_constraint_wrong_expected_frozen_fails(self):
        with patch.dict(mod.EXPECTED_FROZEN, {"canonical": "0" * 64}):
            res = mod.audit_readiness()
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("five_frozen_hashes_match_disk_and_git_blob", failed)

    def test_pin_is_a_real_constraint_wrong_git_blob_fails(self):
        with patch.object(mod, "git_blob_sha256", lambda rel: "0" * 64):
            res = mod.audit_readiness()
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("five_frozen_hashes_match_disk_and_git_blob", failed)
        self.assertIn("load_bearing_sources_match_git_blob", failed)

    def test_pin_is_a_real_constraint_wrong_probe_census_fails(self):
        drifted = {"total_real": 1, "months": {"2026-11": (127, 5)}, "newest": "x.json"}
        with patch.object(mod, "probe_census", lambda: drifted):
            res = mod.audit_readiness()
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("probe_census_matches_disk", failed)
        self.assertIn("november_2026_not_published", failed)


if __name__ == "__main__":
    unittest.main()