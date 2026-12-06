"""Committed-disk verdict pin for scripts/panel_breadth_arity_diagnostic.py
(DISP-003-BREADTH-ARITY-001, hypothesis H55).

The static suite (test_panel_breadth_arity_diagnostic.py) exercises the pure
seams on synthetic fixtures and binds the committed audit to the committed
wave-B panels, but it never pins the committed artifact to an INDEPENDENT
sha256 literal and has no synthetic-drift self-tests proving those field
assertions are real constraints. If the committed artifact were regenerated
against different panels, truncated, or silently edited, the recomputation-
based checks could in principle be re-satisfied by a coordinated rewrite;
nothing pins the artifact bytes themselves. This is the same single-source-of-
truth hazard the committed-disk pins for the placebo red-team
(DISP-003-FORWARD-BLOCK-PLACEBO-001), F1 coverage-outcome sensitivity
(DISP-003-F1SENS-002), rolling-window (DISP-003-REGIME-002), tail-influence,
state-representativeness, maturity-timeline, independent-recomputation, frozen-
tree, expanding-universe and point-in-time-eligibility audits already close.

This module pins the committed artifact's sha256 to an independent literal and
pins every load-bearing field (identity, status, label, verdict, frozen-hash
matches, arity rule, 2-asset algebraic identity, breadth inventory, narrow-
sample maturity counts, input vintage, preregistration timestamp, non-claims)
to independent literals. It then proves the pins are real constraints via
synthetic-drift self-tests: a tampered copy (flipped status, perturbed identity
deviation, dropped non-claim, mutated breadth count, zeroed frozen-hash match,
stripped CLOSED_BY_CONSTRUCTION decision) must NOT satisfy the pins. The slow
panel recomputation is intentionally NOT re-run here (it is covered by the
static suite's integration checks); this module is a fast, deterministic
committed-bytes pin. Read-only; path constants are derived from ``__file__`` so
the test is CWD-independent.
"""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-BREADTH-ARITY-001"
COMMITTED_AUDIT = (
    ROOT
    / "artifacts"
    / EXP
    / "integrity_audit"
    / "panel_breadth_arity_diagnostic_20261206T025639Z.json"
)
CANONICAL = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "forward_block"
    / "forward_block_evaluation.json"
)
H10_FRESH = (
    ROOT
    / "artifacts"
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
    / "forward_block_h10_fresh"
    / "forward_block_evaluation.json"
)
GRID_V3 = ROOT / "configs" / "dispersion_momentum_grid_v3.json"
FRONTIER = ROOT / "research_state" / "universe_frontier.json"

# Independent copy of the committed breadth/arity artifact's sha256 so a
# regenerated or edited artifact is caught even if a module constant were edited.
EXPECTED_AUDIT_SHA256 = (
    "34fee71173d876c5d8e161e5ed524a306a59cc2d5e6cfb3d855be398ee8dd194"
)
# Independent copies of the four frozen-artifact hashes the audit verifies.
EXPECTED_CANONICAL_SHA256 = (
    "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
)
EXPECTED_H10_FRESH_SHA256 = (
    "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d"
)
EXPECTED_GRID_V3_SHA256 = (
    "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176"
)
EXPECTED_FRONTIER_SHA256 = (
    "2219cb38834fec3e1c996a772de3fc64011d436d90066f9059b1e2b9e99f1723"
)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _assert_pins(audit: dict) -> None:
    """Assert every load-bearing pin on a breadth/arity artifact dict.

    Factored out so the synthetic-drift self-tests can prove that a tampered
    copy fails these same assertions.
    """
    assert audit["experiment_id"] == EXP
    assert audit["audit_id"] == "H004V106_BREADTH_ARITY_001"
    assert audit["hypothesis"] == "H55"
    assert audit["status"] == "EXPLORATORY_ONLY"
    assert audit["label"] == "feasibility_identification_diagnostic"
    assert audit["verdict"] == "BREADTH_ARITY_UNEXPECTED"
    assert audit["confirmatory_claim_allowed"] is False
    assert audit["network_io"] == "none"
    assert audit["preregistration_created_utc"] == "2026-11-20T02:33:35Z"
    assert audit["computed_utc"] == "2026-12-06T02:56:39Z"

    # Frozen-hash verification: all four frozen artifacts match, byte-identical
    # to the independent literals pinned above.
    fz = audit["frozen_hashes_verified"]
    assert fz["all_match"] is True
    det = fz["details"]
    assert set(det.keys()) == {
        "canonical_forward_block",
        "h10_fresh_block",
        "universe_frontier",
        "grid_v3_config",
    }
    for key, digest in (
        ("canonical_forward_block", EXPECTED_CANONICAL_SHA256),
        ("h10_fresh_block", EXPECTED_H10_FRESH_SHA256),
        ("universe_frontier", EXPECTED_FRONTIER_SHA256),
        ("grid_v3_config", EXPECTED_GRID_V3_SHA256),
    ):
        assert det[key]["match"] is True
        assert det[key]["expected_sha256"] == digest
        assert det[key]["actual_sha256"] == digest

    # Input vintage.
    inp = audit["inputs"]
    assert inp["horizon_days"] == 30
    assert inp["lookback_days"] == 30
    assert inp["legacy_panel_count"] == 28
    assert inp["legacy_panels_modified"] is False
    assert inp["panel_end_utc"] == "2026-10-31"

    # M1 arity rule.
    m1 = audit["m1_arity"]
    assert m1["min_breadth_outer_deciles"] == 20
    assert m1["required_tail_size"] == 2
    assert len(m1["table"]) == 40
    assert m1["table"][0] == {
        "both_tails_nonempty": False,
        "long_leg_size": 0,
        "n_assets": 1,
        "short_leg_size": 0,
        "tail_size_k": 0,
    }

    # M2 two-asset algebraic identity.
    m2 = audit["m2_identity"]
    assert m2["assets"] == ["ARKUSDT", "ASTRUSDT"]
    assert m2["n_formations"] == 37
    assert m2["identity_holds_all_formations"] is True
    assert m2["max_abs_deviation"] == 0.0
    assert m2["ratio_min"] == 0.5
    assert m2["ratio_max"] == 0.5

    # M3 breadth inventory.
    m3 = audit["m3_breadth_inventory"]
    assert m3["n_months"] == 46
    assert m3["n_months_with_breadth_ge_20"] == 24
    assert m3["n_months_waveb_only"] == 22
    assert m3["max_breadth"] == 30
    assert m3["legacy_latest_observed_month"] == "2024-12"
    assert m3["waveb_only_breadth_below_20_in_every_month"] is True
    assert m3["window"] == ["2023-01-01", "2026-10-31"]

    # M4 narrow-sample maturity accounting.
    m4 = audit["m4_narrow_sample"]
    assert m4["min_maturity_required"] == 30
    assert m4["n_candidate_formations"] == 37
    assert m4["n_forward_matured"] == 36
    assert m4["n_lookback_complete"] == 37
    assert m4["overlap_window"] == ["2023-09-19", "2026-10-31"]

    # Decision: the narrow 2-asset route is closed by construction.
    assert (
        audit["decision"]["narrow_two_asset_mechanism_test"]
        == "CLOSED_BY_CONSTRUCTION"
    )
    assert audit["verdict_reasons"] == ["wave-B or narrow-maturity condition not met"]

    # Non-claims are present and carry the required qualifiers.
    non_claims = audit["non_claims"]
    assert len(non_claims) == 7
    joined = " ".join(non_claims)
    assert "Not market evidence" in joined
    assert "confirmatory_claim_allowed=false" in joined
    assert "A green test suite proves only what the tests cover." in joined


class CommittedBreadthArityVerdictPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = [
            str(p)
            for p in (COMMITTED_AUDIT, CANONICAL, H10_FRESH, GRID_V3, FRONTIER)
            if not p.exists()
        ]
        if missing:
            raise unittest.SkipTest(
                "committed artifacts absent in this checkout: " + ", ".join(missing)
            )
        cls.committed = _load(COMMITTED_AUDIT)

    def test_committed_artifact_sha256_pinned(self):
        # Pin the committed artifact bytes to an independent literal so a
        # regenerated or edited artifact is caught even if every field-level
        # assertion were also updated.
        self.assertEqual(_sha256(COMMITTED_AUDIT), EXPECTED_AUDIT_SHA256)

    def test_frozen_artifact_hashes_pinned(self):
        # The audit verifies four frozen artifacts; pin each to an independent
        # literal so a swapped frozen input is caught.
        self.assertEqual(_sha256(CANONICAL), EXPECTED_CANONICAL_SHA256)
        self.assertEqual(_sha256(H10_FRESH), EXPECTED_H10_FRESH_SHA256)
        self.assertEqual(_sha256(GRID_V3), EXPECTED_GRID_V3_SHA256)
        self.assertEqual(_sha256(FRONTIER), EXPECTED_FRONTIER_SHA256)

    def test_committed_artifact_satisfies_all_pins(self):
        _assert_pins(self.committed)

    def test_synthetic_drift_is_detected(self):
        # Each tampered copy must violate at least one pin, proving the pins are
        # real constraints rather than rubber stamps.

        # 1. Flipped status.
        t = json.loads(json.dumps(self.committed))
        t["status"] = "INCONCLUSIVE"
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 2. Perturbed M2 identity deviation.
        t = json.loads(json.dumps(self.committed))
        t["m2_identity"]["max_abs_deviation"] = 1e-9
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 3. Dropped non-claim.
        t = json.loads(json.dumps(self.committed))
        t["non_claims"] = t["non_claims"][:-1]
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 4. Mutated breadth count.
        t = json.loads(json.dumps(self.committed))
        t["m3_breadth_inventory"]["n_months_with_breadth_ge_20"] = 25
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 5. Zeroed frozen-hash match.
        t = json.loads(json.dumps(self.committed))
        t["frozen_hashes_verified"]["details"]["canonical_forward_block"]["match"] = False
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 6. Stripped CLOSED_BY_CONSTRUCTION decision.
        t = json.loads(json.dumps(self.committed))
        t["decision"]["narrow_two_asset_mechanism_test"] = "OPEN"
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 7. Mutated narrow-sample matured count.
        t = json.loads(json.dumps(self.committed))
        t["m4_narrow_sample"]["n_forward_matured"] = 35
        with self.assertRaises(AssertionError):
            _assert_pins(t)

        # 8. Wrong hypothesis id.
        t = json.loads(json.dumps(self.committed))
        t["hypothesis"] = "H54"
        with self.assertRaises(AssertionError):
            _assert_pins(t)


if __name__ == "__main__":
    unittest.main()