"""Regression tests for the H59 H004V106 sealed-input reconciliation audit.

Covers the committed artifact and the pure helper seams of
``scripts/h004v106_sealed_input_reconciliation_audit.py``. The full panel
diagnostic is slow and is guarded by ``RUN_SLOW_H59_AUDIT=1``.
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
SCRIPT = ROOT / "scripts" / "h004v106_sealed_input_reconciliation_audit.py"
EXP_DIR = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001"
)
AUDIT_DIR = EXP_DIR / "integrity_audit"
CANONICAL = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "forward_block"
    / "forward_block_evaluation.json"
)
DEFECTIVE = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "archive_defective_momentum_20261024"
    / "forward_block_evaluation.json"
)

CANONICAL_SHA = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
DEFECTIVE_SHA = "37a781541daffb56d0828296036e1cc4a4ce4bf4279b75d4b6e05bc6f27571b1"


def load_script():
    spec = importlib.util.spec_from_file_location("h59_audit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def latest_artifact() -> Path:
    files = sorted(AUDIT_DIR.glob("H004V106_sealed_input_reconciliation_*.json"))
    if not files:
        raise unittest.SkipTest(f"H59 audit artifact not found under {AUDIT_DIR}")
    return files[-1]


class H59CommittedArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact_path = latest_artifact()
        cls.artifact = json.loads(cls.artifact_path.read_text(encoding="utf-8"))

    def test_artifact_identity_and_status(self):
        self.assertEqual(
            self.artifact["audit_id"], "H004V106_SEALED_INPUT_RECONCILIATION_AUDIT_20261219"
        )
        self.assertEqual(self.artifact["hypothesis_id"], "H59")
        self.assertEqual(self.artifact["status"], "EXPLORATORY_ONLY")
        self.assertEqual(
            self.artifact["experiment_id"],
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001",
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
        self.assertEqual(
            canonical["state_counts"],
            {"high": 61, "mid": 457, "low": 90},
        )
        self.assertAlmostEqual(
            canonical["high_low_diff_net_1x"], 0.6165223953929935, places=15
        )

    def test_defective_archive_preserved_and_unused(self):
        defective = self.artifact["defective_archive"]
        self.assertEqual(defective["sha256"], DEFECTIVE_SHA)
        self.assertTrue(defective["sha_matches_pinned"])
        self.assertFalse(defective["used_in_audit"])
        self.assertTrue(defective["preserved_unchanged"])
        self.assertFalse(defective["block_sealed"])
        self.assertEqual(defective["n_formations"], 637)
        self.assertEqual(
            defective["state_counts"], {"high": 113, "mid": 361, "low": 163}
        )
        self.assertAlmostEqual(
            defective["high_low_diff_net_1x"], -0.009684087712605649, places=15
        )
        first = defective["first_formation"]
        self.assertIsNotNone(first)
        self.assertGreater(abs(first["dispersion"]), 1e100)

    def test_input_reconciliation_counts_and_classification(self):
        rec = self.artifact["input_hash_reconciliation"]
        self.assertEqual(rec["recorded_hash_count"], 69)
        self.assertEqual(rec["on_disk_hash_count"], 69)
        self.assertEqual(rec["exact_match_count"], 3)
        self.assertEqual(rec["mismatch_count"], 66)
        self.assertEqual(
            rec["classification_counts"],
            {
                "exact_match": 3,
                "post_cutoff_extension": 63,
                "superseded_grid_ledger": 1,
                "manifest_vintage": 2,
            },
        )
        self.assertTrue(rec["all_files_classified"])
        self.assertTrue(rec["no_missing_or_extra_unclassified"])
        self.assertFalse(rec["sealed_inputs_reproducible_from_current_panels"])
        per_file = {row["file"]: row for row in rec["per_file"]}
        self.assertEqual(per_file["grid_config_manifest.json"]["classification"], "exact_match")
        self.assertEqual(per_file["grid_result_ledger.json"]["classification"], "superseded_grid_ledger")
        self.assertEqual(per_file["binance_panel_manifest.json"]["classification"], "manifest_vintage")
        self.assertEqual(per_file["marketcap_panel_manifest.json"]["classification"], "manifest_vintage")
        self.assertEqual(per_file["binance_klines_EOSUSDT.csv"]["classification"], "exact_match")
        self.assertEqual(per_file["binance_klines_MATICUSDT.csv"]["classification"], "exact_match")
        post = [
            row for row in rec["per_file"] if row["classification"] == "post_cutoff_extension"
        ]
        self.assertEqual(len(post), 63)
        for row in post:
            self.assertIsNotNone(row["max_data_date"])
            self.assertGreater(row["max_data_date"], "2026-09-30")

    def test_ledger_recomputation_19_of_19(self):
        ledger = self.artifact["ledger_recomputation"]
        self.assertEqual(ledger["checks_total"], 19)
        self.assertEqual(ledger["checks_passed"], 19)
        self.assertEqual(ledger["checks_failed"], 0)
        self.assertTrue(all(check["passed"] for check in ledger["checks"]))
        self.assertEqual(ledger["n_formations"], 608)
        self.assertEqual(
            ledger["state_counts"], {"high": 61, "mid": 457, "low": 90}
        )
        self.assertAlmostEqual(
            ledger["metrics"]["high_low_diff_net"], 0.6165223953929935, places=12
        )
        self.assertAlmostEqual(
            ledger["metrics"]["high_low_diff_gross"], 0.6165223953929935, places=12
        )
        self.assertAlmostEqual(
            ledger["metrics"]["spread_net_mean"], 0.09962482788703451, places=12
        )
        self.assertAlmostEqual(
            ledger["metrics"]["spread_gross_mean"], 0.10062482788703447, places=12
        )

    def test_finite_cost_tail_overlap(self):
        self.assertTrue(self.artifact["finite_value_checks"]["all_finite"])
        self.assertEqual(self.artifact["finite_value_checks"]["offending_count"], 0)
        self.assertTrue(
            self.artifact["cost_treatment"]["net_equals_gross_minus_cost"]
        )
        self.assertEqual(len(self.artifact["cost_treatment"]["violations"]), 0)
        tail = self.artifact["tail_influence"]
        self.assertTrue(tail["overall_pass"])
        self.assertLess(tail["leave_one_out"]["max_delta_frac"], 0.10)
        self.assertLess(tail["trim_k3"]["delta_frac"], 0.20)
        self.assertLess(tail["winsorize_p010"]["delta_frac"], 0.20)
        self.assertAlmostEqual(
            tail["baseline_high_low_diff_net_1x"], 0.6165223953929935, places=12
        )
        overlap = self.artifact["overlap_aware_uncertainty"]
        self.assertEqual(overlap["status"], "OK")
        self.assertTrue(overlap["ci_includes_zero"])
        self.assertGreaterEqual(overlap["n_boot"], 1000)
        self.assertEqual(overlap["rng_seed"], 20261219)

    def test_current_panel_diagnostic_is_not_a_valid_sealed_recompute(self):
        panel = self.artifact["current_panel_recomputation"]
        self.assertEqual(panel["status"], "OK")
        self.assertFalse(
            panel["is_valid_independent_recomputation_of_sealed_estimate"]
        )
        self.assertEqual(panel["n_formations"], 608)
        self.assertEqual(
            panel["state_counts"], {"high": 49, "mid": 433, "low": 126}
        )
        self.assertAlmostEqual(
            panel["high_low_diff_net_1x"], 0.5397762360511249, places=12
        )
        self.assertEqual(panel["sealed_n_assets_min"], 26)
        self.assertEqual(panel["sealed_n_assets_max"], 27)
        self.assertEqual(panel["panel_n_assets_min"], 29)
        self.assertEqual(panel["panel_n_assets_max"], 31)
        self.assertEqual(panel["state_disagreements"], 72)
        self.assertGreater(panel["max_abs_dispersion_delta"], 0.1)
        self.assertGreater(panel["max_abs_spread_net_delta"], 1.0)
        self.assertTrue(panel["panel_vintage_after_seal"])
        self.assertTrue(panel["panel_universe_expanded_after_seal"])

    def test_decision_and_frozen_artifacts(self):
        decision = self.artifact["decision"]
        self.assertEqual(
            decision["verdict"],
            "SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE",
        )
        self.assertTrue(decision["quality_pass"])
        self.assertEqual(decision["ledger_internal_consistency"], "PASS")
        self.assertEqual(
            decision["exact_sealed_input_reproduction"],
            "NOT_POSSIBLE_FROM_CURRENT_PANELS",
        )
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


class H59PureFunctionSeamTests(unittest.TestCase):
    def setUp(self):
        self.script = load_script()

    def test_recompute_from_ledger_synthetic(self):
        formations = [
            {"formation_date": "2025-01-01", "state": "high", "dispersion": 0.2,
             "spread_gross": 0.10, "spread_net_1x": 0.099},
            {"formation_date": "2025-02-01", "state": "low", "dispersion": 0.1,
             "spread_gross": -0.05, "spread_net_1x": -0.051},
            {"formation_date": "2025-03-01", "state": "mid", "dispersion": 0.15,
             "spread_gross": 0.02, "spread_net_1x": 0.019},
        ]
        out = self.script.recompute_from_ledger(formations)
        self.assertEqual(out["n_formations"], 3)
        self.assertEqual(out["state_counts"], {"high": 1, "mid": 1, "low": 1})
        self.assertAlmostEqual(out["metrics"]["high_net_mean"], 0.099, places=15)
        self.assertAlmostEqual(out["metrics"]["low_net_mean"], -0.051, places=15)
        self.assertAlmostEqual(out["metrics"]["high_low_diff_net"], 0.15, places=15)
        self.assertFalse(out["finite_checks"]["any_non_finite"])

    def test_finite_value_checks_detects_non_finite(self):
        good = {"formation_date": "2025-01-01", "dispersion": 0.1,
                "spread_gross": 0.02, "spread_net_1x": 0.019}
        bad = dict(good, spread_net_1x=float("nan"))
        result = self.script.finite_value_checks([good, bad])
        self.assertFalse(result["all_finite"])
        self.assertEqual(result["offending_count"], 1)
        self.assertEqual(result["offending"][0]["field"], "spread_net_1x")

    def test_cost_treatment_check_detects_violation(self):
        good = {"formation_date": "2025-01-01", "spread_gross": 0.02,
                "spread_net_1x": 0.019}
        bad = dict(good, spread_net_1x=0.03)
        self.assertTrue(
            self.script.cost_treatment_check([good])["net_equals_gross_minus_cost"]
        )
        result = self.script.cost_treatment_check([good, bad])
        self.assertFalse(result["net_equals_gross_minus_cost"])
        self.assertEqual(len(result["violations"]), 1)

    def test_tail_influence_thresholds(self):
        formations = []
        for i in range(100):
            state = "high" if i < 20 else ("low" if i >= 80 else "mid")
            formations.append(
                {
                    "formation_date": f"2025-{i % 12 + 1:02d}-01",
                    "state": state,
                    "spread_net_1x": 0.5 if state == "high" else (-0.5 if state == "low" else 0.0),
                }
            )
        result = self.script.tail_influence(formations)
        self.assertTrue(result["overall_pass"])
        self.assertAlmostEqual(
            result["baseline_high_low_diff_net_1x"], 1.0, places=12
        )

    def test_classify_input_file(self):
        self.assertEqual(
            self.script.classify_input_file(
                "x.csv", "a" * 64, "a" * 64, "2026-08-31"
            ),
            "exact_match",
        )
        self.assertEqual(
            self.script.classify_input_file(
                "x.csv", "a" * 64, "b" * 64, "2026-11-30"
            ),
            "post_cutoff_extension",
        )
        self.assertEqual(
            self.script.classify_input_file(
                "grid_result_ledger.json", "a" * 64, "b" * 64, None
            ),
            "superseded_grid_ledger",
        )
        self.assertEqual(
            self.script.classify_input_file(
                "panel_manifest.json", "a" * 64, "b" * 64, None
            ),
            "manifest_vintage",
        )
        self.assertEqual(
            self.script.classify_input_file(
                "other.csv", "a" * 64, "b" * 64, "2026-09-01"
            ),
            "other",
        )

    def test_import_has_no_side_effects(self):
        before = sorted(p.name for p in AUDIT_DIR.glob("*.json"))
        module_again = load_script()
        after = sorted(p.name for p in AUDIT_DIR.glob("*.json"))
        self.assertEqual(before, after)
        self.assertEqual(
            module_again.CANONICAL_SHA256, self.script.CANONICAL_SHA256
        )
        self.assertEqual(
            module_again.DEFECTIVE_SHA256, self.script.DEFECTIVE_SHA256
        )


@unittest.skipUnless(
    os.environ.get("RUN_SLOW_H59_AUDIT") == "1",
    "set RUN_SLOW_H59_AUDIT=1 to re-run the full audit from disk",
)
class H59SlowIntegrationTests(unittest.TestCase):
    def test_full_audit_rebuild_matches_committed_verdict(self):
        script = load_script()
        artifact = script.build_artifact()
        self.assertEqual(
            artifact["decision"]["verdict"],
            "SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE",
        )
        self.assertTrue(artifact["decision"]["quality_pass"])
        self.assertEqual(artifact["ledger_recomputation"]["checks_passed"], 19)
        self.assertEqual(
            artifact["input_hash_reconciliation"]["exact_match_count"], 3
        )
        self.assertFalse(
            artifact["current_panel_recomputation"][
                "is_valid_independent_recomputation_of_sealed_estimate"
            ]
        )
        self.assertFalse(artifact["decision"]["estimate_as_winner"])
        self.assertEqual(artifact["decision"]["modified_frozen_artifacts"], [])

    def test_execute_to_temp_does_not_modify_frozen_artifacts(self):
        script = load_script()
        frozen_before = {
            name: script.sha256_file(path)
            for name, path in script.FROZEN_PATHS.items()
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "h59_test.json"
            rc = script.main(["--execute", "--output", str(out)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(
                payload["decision"]["verdict"],
                "SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE",
            )
        for name, path in script.FROZEN_PATHS.items():
            self.assertEqual(script.sha256_file(path), frozen_before[name], name)


if __name__ == "__main__":
    unittest.main()