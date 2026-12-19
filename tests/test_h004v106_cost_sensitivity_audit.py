"""Regression tests for the H60 H004V106 forward-block cost-sensitivity audit.

Covers the committed artifact and the pure helper seams of
``scripts/h004v106_cost_sensitivity_audit.py``.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "h004v106_cost_sensitivity_audit.py"
EXP_DIR = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001"
)
AUDIT_DIR = EXP_DIR / "integrity_audit"
CANONICAL = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "forward_block"
    / "forward_block_evaluation.json"
)

CANONICAL_SHA = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
CANONICAL_DIFF_NET = 0.6165223953929935
CANONICAL_HIGH_NET_MEAN = 0.5399613009588847
CANONICAL_LOW_NET_MEAN = -0.07656109443410873
COST_GRID = (0.0, 0.0005, 0.001, 0.002, 0.005)
MEAN_TOL = 1e-9
DIFF_TOL = 1e-12


def load_script():
    spec = importlib.util.spec_from_file_location("h60_audit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def latest_artifact() -> Path:
    files = sorted(AUDIT_DIR.glob("H004V106_cost_sensitivity_audit_*.json"))
    if not files:
        raise unittest.SkipTest(f"H60 audit artifact not found under {AUDIT_DIR}")
    return files[-1]


class H60CommittedArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact_path = latest_artifact()
        cls.artifact = json.loads(cls.artifact_path.read_text(encoding="utf-8"))

    def test_artifact_identity_and_status(self):
        self.assertEqual(
            self.artifact["audit_id"], "H004V106_COST_SENSITIVITY_AUDIT_20261219"
        )
        self.assertEqual(self.artifact["hypothesis_id"], "H60")
        self.assertEqual(self.artifact["status"], "EXPLORATORY_ONLY")
        self.assertEqual(
            self.artifact["experiment_id"],
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001",
        )
        self.assertTrue(Path(self.artifact["preregistration"]).is_file())

    def test_canonical_identity_pinned(self):
        canonical = self.artifact["canonical"]
        self.assertEqual(canonical["sha256"], CANONICAL_SHA)
        self.assertTrue(canonical["sha_matches_pinned"])
        self.assertEqual(canonical["anchor_id"], "H004V106")
        self.assertTrue(canonical["block_sealed"])
        self.assertEqual(canonical["data_cutoff_utc"], "2026-09-30T00:00:00Z")
        self.assertEqual(canonical["date_first"], "2025-01-01")
        self.assertEqual(canonical["date_last"], "2026-08-31")
        self.assertEqual(canonical["n_formations"], 608)
        self.assertEqual(canonical["state_counts"], {"high": 61, "mid": 457, "low": 90})
        self.assertAlmostEqual(
            canonical["high_low_diff_net_1x"], CANONICAL_DIFF_NET, places=15
        )
        self.assertAlmostEqual(
            canonical["high_net_1x_mean"], CANONICAL_HIGH_NET_MEAN, places=15
        )
        self.assertAlmostEqual(
            canonical["low_net_1x_mean"], CANONICAL_LOW_NET_MEAN, places=15
        )

    def test_cost_grid_and_table(self):
        table = self.artifact["cost_sensitivity_table"]
        self.assertEqual(len(table), len(COST_GRID))
        costs = [row["cost"] for row in table]
        self.assertEqual(costs, list(COST_GRID))
        for row in table:
            self.assertEqual(row["n_high"], 61)
            self.assertEqual(row["n_low"], 90)
            self.assertEqual(row["n_mid"], 457)
            # Cost cancellation: net diff equals gross diff at every cost.
            self.assertAlmostEqual(
                row["high_low_diff_net"],
                row["high_low_diff_gross"],
                places=12,
            )
            self.assertAlmostEqual(
                row["high_low_diff_net"], CANONICAL_DIFF_NET, places=12
            )

    def test_cost_cancellation_at_every_cost(self):
        checks = self.artifact["cost_sensitivity_checks"]
        cancellation = [
            c for c in checks["checks"] if "cost_cancellation" in c["check"]
        ]
        self.assertEqual(len(cancellation), len(COST_GRID))
        self.assertTrue(all(c["passed"] for c in cancellation))

    def test_linearity_at_every_cost(self):
        checks = self.artifact["cost_sensitivity_checks"]
        linearity = [
            c for c in checks["checks"] if "linearity" in c["check"]
        ]
        self.assertEqual(len(linearity), 2 * len(COST_GRID))
        self.assertTrue(all(c["passed"] for c in linearity))

    def test_linearity_shift_one_for_one(self):
        table = {row["cost"]: row for row in self.artifact["cost_sensitivity_table"]}
        hi_0 = table[0.0]["high_net_mean"]
        lo_0 = table[0.0]["low_net_mean"]
        for c in COST_GRID:
            row = table[c]
            self.assertAlmostEqual(row["high_net_mean"], hi_0 - c, places=9)
            self.assertAlmostEqual(row["low_net_mean"], lo_0 - c, places=9)

    def test_canonical_cost_reproduces_sealed_means(self):
        table = {row["cost"]: row for row in self.artifact["cost_sensitivity_table"]}
        canonical = table[0.001]
        self.assertAlmostEqual(
            canonical["high_net_mean"], CANONICAL_HIGH_NET_MEAN, places=9
        )
        self.assertAlmostEqual(
            canonical["low_net_mean"], CANONICAL_LOW_NET_MEAN, places=9
        )
        self.assertAlmostEqual(
            canonical["high_low_diff_net"], CANONICAL_DIFF_NET, places=12
        )

    def test_ledger_checks_all_pass(self):
        checks = self.artifact["cost_sensitivity_checks"]
        self.assertEqual(checks["checks_total"], 38)
        self.assertEqual(checks["checks_passed"], 38)
        self.assertEqual(checks["checks_failed"], 0)
        self.assertTrue(all(c["passed"] for c in checks["checks"]))
        self.assertTrue(checks["cost_cancellation_ok"])
        self.assertTrue(checks["linearity_ok"])

    def test_decision_and_frozen_artifacts(self):
        decision = self.artifact["decision"]
        self.assertEqual(decision["verdict"], "COST_CANCELLATION_CONFIRMED")
        self.assertTrue(decision["quality_pass"])
        self.assertTrue(decision["cost_cancellation_confirmed"])
        self.assertTrue(decision["linearity_confirmed"])
        self.assertFalse(decision["estimate_as_winner"])
        self.assertFalse(decision["confirmatory_claim_allowed"])
        self.assertEqual(decision["modified_frozen_artifacts"], [])
        self.assertTrue(decision["frozen_artifacts_unchanged_after_run"])
        self.assertTrue(decision["frozen_hashes_pinned"])
        before = self.artifact["frozen_hashes_before"]
        after = self.artifact["frozen_hashes_after"]
        for name, row in before.items():
            self.assertEqual(row["sha256"], after[name]["sha256"])
            self.assertTrue(row["matches"])


class H60PureFunctionSeamTests(unittest.TestCase):
    def setUp(self):
        self.script = load_script()

    def test_recompute_at_cost_synthetic(self):
        formations = [
            {"formation_date": "2025-01-01", "state": "high", "spread_gross": 0.10},
            {"formation_date": "2025-02-01", "state": "low", "spread_gross": -0.05},
            {"formation_date": "2025-03-01", "state": "mid", "spread_gross": 0.02},
        ]
        out = self.script.recompute_at_cost(formations, 0.001)
        self.assertEqual(out["cost"], 0.001)
        self.assertEqual(out["state_counts"], {"high": 1, "mid": 1, "low": 1})
        self.assertFalse(out["any_non_finite"])
        self.assertAlmostEqual(out["metrics"]["high_net_mean"], 0.099, places=15)
        self.assertAlmostEqual(out["metrics"]["low_net_mean"], -0.051, places=15)
        self.assertAlmostEqual(
            out["metrics"]["high_low_diff_net"], 0.15, places=15
        )
        self.assertAlmostEqual(
            out["metrics"]["high_low_diff_gross"], 0.15, places=15
        )

    def test_cost_cancellation_holds_on_synthetic(self):
        formations = [
            {"formation_date": "2025-01-01", "state": "high", "spread_gross": 0.10},
            {"formation_date": "2025-02-01", "state": "low", "spread_gross": -0.05},
        ]
        hi_gross = 0.10
        lo_gross = -0.05
        for c in COST_GRID:
            out = self.script.recompute_at_cost(formations, c)
            m = out["metrics"]
            self.assertAlmostEqual(
                m["high_low_diff_net"], m["high_low_diff_gross"], places=12
            )
            self.assertAlmostEqual(m["high_net_mean"], hi_gross - c, places=15)
            self.assertAlmostEqual(m["low_net_mean"], lo_gross - c, places=15)

    def test_non_finite_detection(self):
        good = {"formation_date": "2025-01-01", "spread_gross": 0.02}
        bad = dict(good, spread_gross=float("nan"))
        result = self.script.recompute_at_cost([good, bad], 0.001)
        self.assertTrue(result["any_non_finite"])

    def test_import_has_no_side_effects(self):
        before = sorted(p.name for p in AUDIT_DIR.glob("*.json"))
        module_again = load_script()
        after = sorted(p.name for p in AUDIT_DIR.glob("*.json"))
        self.assertEqual(before, after)
        self.assertEqual(
            module_again.CANONICAL_SHA256, self.script.CANONICAL_SHA256
        )


@unittest.skipUnless(
    os.environ.get("RUN_SLOW_H60_AUDIT") == "1",
    "set RUN_SLOW_H60_AUDIT=1 to re-run the full audit from disk",
)
class H60SlowIntegrationTests(unittest.TestCase):
    def test_full_audit_rebuild_matches_committed_verdict(self):
        script = load_script()
        artifact = script.build_artifact()
        self.assertEqual(
            artifact["decision"]["verdict"], "COST_CANCELLATION_CONFIRMED"
        )
        self.assertTrue(artifact["decision"]["quality_pass"])
        self.assertEqual(
            artifact["cost_sensitivity_checks"]["checks_passed"], 38
        )
        self.assertTrue(artifact["decision"]["cost_cancellation_confirmed"])
        self.assertTrue(artifact["decision"]["linearity_confirmed"])
        self.assertFalse(artifact["decision"]["estimate_as_winner"])
        self.assertEqual(artifact["decision"]["modified_frozen_artifacts"], [])

    def test_execute_to_temp_does_not_modify_frozen_artifacts(self):
        script = load_script()
        frozen_before = {
            name: script.sha256_file(path)
            for name, path in script.FROZEN_PATHS.items()
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "h60_test.json"
            rc = script.main(["--execute", "--output", str(out)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(
                payload["decision"]["verdict"], "COST_CANCELLATION_CONFIRMED"
            )
        for name, path in script.FROZEN_PATHS.items():
            self.assertEqual(
                script.sha256_file(path), frozen_before[name], name
            )


if __name__ == "__main__":
    unittest.main()
