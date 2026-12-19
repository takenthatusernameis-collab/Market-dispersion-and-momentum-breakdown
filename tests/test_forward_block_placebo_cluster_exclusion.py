"""Regression tests for the H004V106 forward block placebo cluster-exclusion audit
(scripts/forward_block_placebo_cluster_exclusion.py).

The preregistration
(artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001/
preregistrations/PLACEBO_CLUSTER_EXCLUSION_001_v1.md, sec 7) commits to a
regression test in this file. The audit is read-only: it consumes only the
sealed canonical forward block and writes a single new artifact under
integrity_audit/. The sealed block itself must never be modified.

All audits here are EXPLORATORY_ONLY development evidence on the frozen
canonical block (a strict subset of the grid ledger's development window that
was already inspected); none promotes H1/H6/H7 or unlocks the confirmatory
track.
"""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001"
ART = ROOT / "artifacts" / EXP
AUDIT = ART / "integrity_audit" / "H004V106_forward_block_placebo_cluster_exclusion_20261219.json"
CANONICAL = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003" / "forward_block" / "forward_block_evaluation.json"
SCRIPT = ROOT / "scripts" / "forward_block_placebo_cluster_exclusion.py"
TMP_AUDIT = Path(tempfile.mkdtemp(prefix="placebo_cluster_throwaway_")) / "forward_block_evaluation.json"
_raw_before = AUDIT.read_bytes()

FAMILIES = ("state_permutation", "random_ranking", "dispersion_shuffle")


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class ForwardBlockPlaceboClusterExclusionTests(unittest.TestCase):
    def test_audit_artifact_exists_and_parses(self):
        self.assertTrue(AUDIT.exists(), f"missing audit artifact: {AUDIT}")
        audit = _load(AUDIT)
        self.assertEqual(
            audit["audit_id"],
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001",
        )
        self.assertEqual(audit["status"], "EXPLORATORY_ONLY")
        self.assertIn("EXPLORATORY_ONLY", audit["decision_rule"])

    def test_audit_targets_the_canonical_sealed_block(self):
        audit = _load(AUDIT)
        self.assertEqual(
            audit["audited_artifact"],
            "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json",
        )
        # The audit must not have modified the audited block: the on-disk
        # canonical blob must still match the committed blob.
        canonical = hashlib.sha256(
            subprocess.run(
                ["git", "show", "HEAD:artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json"],
                cwd=ROOT, capture_output=True,
            ).stdout
        ).hexdigest()
        self.assertEqual(hashlib.sha256(CANONICAL.read_bytes()).hexdigest(), canonical)

    def test_placebo_family_is_complete_and_predeclared(self):
        audit = _load(AUDIT)
        self.assertEqual(set(audit["placebo_family"].keys()), set(FAMILIES))
        for name in FAMILIES:
            r = audit["placebo_family"][name]
            self.assertEqual(r["n_draws"], 2000)
            self.assertGreater(r["n_draws"], 0)
            self.assertTrue(all(
                key in r for key in (
                    "null_mean", "null_std", "empirical_p_two_sided",
                    "ci_95", "observed_inside_ci_95", "p_below_alpha",
                )
            ))
            self.assertEqual(len(r["ci_95"]), 2)
            self.assertLessEqual(r["ci_95"][0], r["ci_95"][1])
            self.assertIsInstance(r["observed_inside_ci_95"], bool)
            self.assertIsInstance(r["p_below_alpha"], bool)

    def test_exclusion_and_counts_match_the_block(self):
        audit = _load(AUDIT)
        ce = audit["cluster_exclusion"]
        self.assertEqual(ce["excluded_month"], "2025-10")
        self.assertEqual(ce["formations_kept"], 577)
        self.assertEqual(ce["formations_excluded"], 31)
        self.assertEqual(ce["n_high_kept"], 30)
        self.assertEqual(ce["n_low_kept"], 90)
        self.assertEqual(ce["n_mid_kept"], 457)

    def test_observed_matches_cluster_exclusion_point_estimate(self):
        # H8: dropping 2025-10 moves high_low_diff_net_1x from +0.617 to +0.093.
        audit = _load(AUDIT)
        ce = audit["cluster_exclusion"]
        self.assertAlmostEqual(ce["observed_high_low_diff_net_1x"], 0.093, places=2)
        self.assertAlmostEqual(ce["canonical_high_low_diff_net_1x"], 0.6165223953929935, places=12)

    def test_no_family_is_significant_without_the_cluster(self):
        audit = _load(AUDIT)
        for name in FAMILIES:
            r = audit["placebo_family"][name]
            self.assertFalse(r["p_below_alpha"], msg=f"{name} unexpectedly significant without cluster")
            self.assertTrue(r["observed_inside_ci_95"], msg=f"{name} observed outside CI without cluster")
        self.assertEqual(audit["label"], "PLACEBO_INCONCLUSIVE_WITHOUT_CLUSTER")

    def test_null_means_are_centered_near_zero(self):
        audit = _load(AUDIT)
        for name in FAMILIES:
            r = audit["placebo_family"][name]
            self.assertLess(abs(r["null_mean"]), 0.02,
                            msg=f"{name} null mean not centered near zero")

    def test_self_consistency_check_passed(self):
        audit = _load(AUDIT)
        sc = audit["self_consistency"]
        self.assertTrue(sc["re_derived_states_match_stored_full_block"])

    def test_block_summary_matches_sealed_block(self):
        block = _load(CANONICAL)
        audit = _load(AUDIT)
        b = audit["block"]
        self.assertEqual(b["anchor_id"], block["anchor_id"])
        self.assertEqual(b["n_formations"], block["n_formations"])
        self.assertEqual(b["n_formations"], 608)
        self.assertEqual(b["n_high"], 61)
        self.assertEqual(b["n_low"], 90)
        self.assertEqual(b["n_mid"], 457)
        self.assertEqual(b["date_first"], "2025-01-01")
        self.assertEqual(b["date_last"], "2026-08-31")
        self.assertAlmostEqual(b["high_low_diff_net_1x"], 0.6165223953929935, places=12)

    def test_no_frozen_artifact_was_modified(self):
        audit = _load(AUDIT)
        self.assertEqual(audit["modified_frozen_artifacts"], [])
        self.assertEqual(
            audit["read_only_inputs"], [str(CANONICAL)],
        )

    def test_script_is_reproducible_and_read_only(self):
        # Re-running the audit script must reproduce the same artifact and must
        # not modify the sealed canonical block. The permutation loop is
        # N=2000 x 3 families, so this check is gated behind the
        # RUN_SLOW_PLACEBO_CLUSTER=1 environment variable and is excluded from
        # the default discovery run.
        if os.environ.get("RUN_SLOW_PLACEBO_CLUSTER") != "1":
            raise unittest.SkipTest(
                "slow reproducibility check (N=2000 x 3 permutation families); "
                "set RUN_SLOW_PLACEBO_CLUSTER=1 to run it"
            )
        audit = _load(AUDIT)
        before = CANONICAL.read_bytes()
        env = dict(os.environ, PLACEBO_CLUSTER_OUT_PATH=str(TMP_AUDIT))
        r = subprocess.run(
            ["python", str(SCRIPT)], cwd=ROOT, capture_output=True, text=True, env=env,
        )
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(CANONICAL.read_bytes(), before)
        # The committed audit artifact must be byte-identical: the slow test
        # re-runs the script into a throwaway path, never the committed file.
        self.assertEqual(AUDIT.read_bytes(), _raw_before)
        reloaded = _load(TMP_AUDIT)
        self.assertEqual(reloaded["label"], "PLACEBO_INCONCLUSIVE_WITHOUT_CLUSTER")
        self.assertAlmostEqual(
            reloaded["cluster_exclusion"]["observed_high_low_diff_net_1x"],
            audit["cluster_exclusion"]["observed_high_low_diff_net_1x"], places=12,
        )


if __name__ == "__main__":
    unittest.main()
