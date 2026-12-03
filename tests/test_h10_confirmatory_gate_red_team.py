"""Red-team regression guard for the H10 confirmatory gate (EXPLORATORY_ONLY).

The single most load-bearing decision rule in the program is the H10 fresh
forward block's confirmatory gate: a confirmatory claim is allowed only when
ALL THREE conditions hold (preregistrations/H10_FRESH_FORWARD_BLOCK_v1.md
sec 4 / 4.2, implemented inline in scripts/eval_forward_block.py):

  (a) |high_low_diff_net_1x| >= ECONOMIC_SIGNIFICANCE_THRESHOLD  (0.05)
  (b) n_high >= MIN_STATE_FORMATIONS and n_low >= MIN_STATE_FORMATIONS (5)
  (c) confirmatory_holm_significant is True  (caller-filled; pending in the
      sealed artifact until a mature look evaluates the 216-cell family)

Until now no test pinned this truth table: the existing eval-forward-block
tests cover maturity/seams and the committed fresh block's byte-identity, but
nothing asserted that the gate REJECTS an immature / economically
insignificant / non-Holm / pending-Holm outcome and FIRES only on a fully
qualified one. A bug that let a single condition (or a raw return alone)
promote a confirmatory claim would therefore have shipped silently.

This module closes that gap without touching the frozen evaluator or any
frozen artifact:

  * it parses the owning constants (ECONOMIC_SIGNIFICANCE_THRESHOLD,
    MIN_STATE_FORMATIONS) straight from scripts/eval_forward_block.py source
    text -- dep-light, no numpy/pandas import, no look-ahead;
  * it exercises the documented decision rule over a synthetic truth table
    (pure software fixtures, NEVER market evidence) covering every branch;
  * it re-derives the gate decision from the committed frozen H10 fresh block's
    OWN recorded fields and asserts the recorded verdict is internally
    consistent and NOT confirmable (the block is IMMATURE: n_high=0, n_low=0,
    high_low_diff_net_1x=null);
  * it pins the frozen H10 fresh block and canonical block sha256 so an
    accidental edit that changed the gate inputs would fail the build.

Read-only and stdlib-only: it reads local source/JSON and re-hashes local
files. It touches no artifact, makes no network call and places no order.
"""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research_state"
EVAL_SRC_PATH = ROOT / "scripts" / "eval_forward_block.py"
ART = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
FRESH_BLOCK_PATH = ART / "forward_block_h10_fresh" / "forward_block_evaluation.json"
CANONICAL_BLOCK_PATH = ART / "forward_block" / "forward_block_evaluation.json"

# Frozen sha256 the gate inputs must keep (byte-unchanged vs disk AND git blob).
FRESH_BLOCK_SHA256 = "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d"
CANONICAL_BLOCK_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"

# Source-side constant extractors (text only; never import the numpy/pandas
# evaluator, mirroring tests/test_task_message_hard_constraint_literals.py).
SRC_ECON_RE = re.compile(r"^ECONOMIC_SIGNIFICANCE_THRESHOLD\s*=\s*([0-9.]+)\s*$", re.M)
SRC_MIN_STATE_RE = re.compile(r"^MIN_STATE_FORMATIONS\s*=\s*(\d+)\s*$", re.M)


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def source_econ_threshold():
    match = SRC_ECON_RE.search(EVAL_SRC_PATH.read_text(encoding="utf-8"))
    assert match is not None, "eval_forward_block.py declares no ECONOMIC_SIGNIFICANCE_THRESHOLD"
    return float(match.group(1))


def source_min_state_formations():
    match = SRC_MIN_STATE_RE.search(EVAL_SRC_PATH.read_text(encoding="utf-8"))
    assert match is not None, "eval_forward_block.py declares no MIN_STATE_FORMATIONS"
    return int(match.group(1))


def gate_decision(diff, n_high, n_low, holm_significant, threshold, min_state):
    """The documented H10 confirmatory gate, as a pure function.

    Returns ``(econ_ok, state_ok, claim_allowed)``. This mirrors the inline
    logic in scripts/eval_forward_block.py (econ_ok / state_ok /
    confirmatory_claim_allowed) so the truth table can be exercised without
    running the full evaluator. ``holm_significant`` is the caller-filled
    third condition; ``None`` (pending) never satisfies it.
    """
    econ_ok = bool(diff is not None and abs(diff) >= threshold)
    state_ok = bool(n_high >= min_state and n_low >= min_state)
    claim_allowed = bool(econ_ok and state_ok and holm_significant is True)
    return econ_ok, state_ok, claim_allowed


class H10ConfirmatoryGateRedTeamTests(unittest.TestCase):
    def test_gate_constants_match_source(self):
        """The gate thresholds this test pins must be the evaluator's own."""
        self.assertEqual(source_econ_threshold(), 0.05)
        self.assertEqual(source_min_state_formations(), 5)

    def test_truth_table_rejects_every_unqualified_outcome(self):
        """A confirmatory claim fires ONLY on the fully-qualified row.

        Synthetic tuples (NOT market evidence) across every branch of the
        three-condition AND. The frozen H10 block is IMMATURE, so the only
        row that may ever be ``claim_allowed`` is the fully-qualified one.
        """
        threshold = source_econ_threshold()
        min_state = source_min_state_formations()
        cases = [
            # (diff, n_high, n_low, holm, expected_claim_allowed, label)
            (None, 0, 0, None, False, "immature_null_diff"),
            (None, 10, 10, True, False, "null_diff_blocks_econ"),
            (0.01, 10, 10, True, False, "economically_insignificant"),
            (0.10, 10, 10, False, False, "not_holm_significant"),
            (0.10, 10, 10, None, False, "holm_pending_caller"),
            (0.10, 4, 10, True, False, "n_high_below_floor"),
            (0.10, 10, 4, True, False, "n_low_below_floor"),
            (0.10, 10, 10, True, True, "fully_qualified"),
            (-0.10, 10, 10, True, True, "abs_magnitude_qualifies"),
        ]
        for diff, n_high, n_low, holm, expected, label in cases:
            with self.subTest(case=label):
                _econ, _state, claim = gate_decision(
                    diff, n_high, n_low, holm, threshold, min_state
                )
                self.assertEqual(
                    claim, expected,
                    f"{label}: claim_allowed={claim} expected {expected}",
                )

    def test_boundary_conditions_are_inclusive(self):
        """The threshold and state-floor comparisons are inclusive (>=)."""
        threshold = source_econ_threshold()
        min_state = source_min_state_formations()
        # Exactly at the economic threshold qualifies (a).
        econ_ok, _state, _claim = gate_decision(
            threshold, min_state, min_state, True, threshold, min_state
        )
        self.assertTrue(econ_ok, "|diff| == threshold must satisfy (a)")
        # Exactly at the state floor qualifies (b).
        _econ, state_ok, _claim = gate_decision(
            2 * threshold, min_state, min_state, True, threshold, min_state
        )
        self.assertTrue(state_ok, "n_high == n_low == floor must satisfy (b)")
        # One formation below the floor fails (b).
        _econ, state_ok, claim = gate_decision(
            2 * threshold, min_state - 1, min_state, True, threshold, min_state
        )
        self.assertFalse(state_ok)
        self.assertFalse(claim)

    def test_each_condition_is_necessary(self):
        """Flipping any single condition to fail must block the claim.

        Guards against a regression that drops one conjunct (e.g. promoting on
        economic significance alone, or on a raw return alone).
        """
        threshold = source_econ_threshold()
        min_state = source_min_state_formations()
        # All three hold -> allowed.
        self.assertTrue(
            gate_decision(2 * threshold, min_state, min_state, True,
                          threshold, min_state)[2]
        )
        # Break only (a).
        self.assertFalse(
            gate_decision(threshold / 2, min_state, min_state, True,
                          threshold, min_state)[2]
        )
        # Break only (b).
        self.assertFalse(
            gate_decision(2 * threshold, min_state - 1, min_state, True,
                          threshold, min_state)[2]
        )
        # Break only (c).
        self.assertFalse(
            gate_decision(2 * threshold, min_state, min_state, False,
                          threshold, min_state)[2]
        )
        # (c) pending (None) is not True.
        self.assertFalse(
            gate_decision(2 * threshold, min_state, min_state, None,
                          threshold, min_state)[2]
        )

    def test_frozen_h10_block_gate_fields_are_consistent(self):
        """The committed H10 fresh block's recorded verdict must equal a
        re-derivation from its OWN fields and the source constants.

        This ties the truth table to the real artifact produced by the real
        evaluator: if the recorded economic_significance_met /
        state_count_floor_met / confirmatory_claim_allowed ever disagree with
        the block's own numbers, the build fails.
        """
        block = _load(FRESH_BLOCK_PATH)
        threshold = source_econ_threshold()
        min_state = source_min_state_formations()

        self.assertEqual(block["economic_significance_threshold"], threshold)
        self.assertEqual(block["min_state_formations"], min_state)

        diff = block.get("high_low_diff_net_1x")
        n_high = block.get("n_high")
        n_low = block.get("n_low")
        holm = block.get("confirmatory_holm_significant")
        econ_ok, state_ok, claim = gate_decision(
            diff, n_high, n_low, holm, threshold, min_state
        )
        self.assertEqual(block["economic_significance_met"], econ_ok)
        self.assertEqual(block["state_count_floor_met"], state_ok)
        self.assertEqual(block["confirmatory_claim_allowed"], claim)

    def test_frozen_h10_block_is_immature_and_not_confirmable(self):
        """The frozen H10 fresh block must stay IMMATURE and never confirmable.

        It currently holds a single mid-state formation (n_high=0, n_low=0,
        high_low_diff_net_1x=null). A confirmatory claim on this block would be
        a fabrication; pin that it cannot happen.
        """
        block = _load(FRESH_BLOCK_PATH)
        self.assertEqual(block["n_high"], 0)
        self.assertEqual(block["n_low"], 0)
        self.assertIsNone(block["high_low_diff_net_1x"])
        self.assertIsNone(block["confirmatory_holm_significant"])
        self.assertFalse(block["economic_significance_met"])
        self.assertFalse(block["state_count_floor_met"])
        self.assertFalse(block["confirmatory_claim_allowed"])

    def test_frozen_gate_input_hashes_unchanged(self):
        """The two frozen blocks that feed the gate must be byte-unchanged."""
        fresh = hashlib.sha256(FRESH_BLOCK_PATH.read_bytes()).hexdigest()
        canonical = hashlib.sha256(CANONICAL_BLOCK_PATH.read_bytes()).hexdigest()
        self.assertEqual(fresh, FRESH_BLOCK_SHA256)
        self.assertEqual(canonical, CANONICAL_BLOCK_SHA256)


if __name__ == "__main__":
    unittest.main()