"""Gate-flip pins for scripts/pre_gate_readiness_audit.py (H5).

The hermetic seam suite (``test_pre_gate_readiness_audit_seams.py``) and the
committed-disk pin (``test_pre_gate_readiness_audit_committed.py``) both accept
EITHER ``READY_PENDING_GATE`` or ``READY_GATE_REACHED`` for the
``pre_gate_readiness`` field, and the committed pin only asserts the phase
matches the *current* wall clock. Neither suite pins the date comparison
itself, so the audit's core job -- telling the gate-day agent whether the
2026-11-30 hard date gate has been reached -- is currently untested. A broken
comparison (for example ``today <= GATE_DATE`` instead of ``<``, or a wrong
``GATE_DATE`` constant) would silently mislabel the phase and every existing
guard would still pass. That is the same self-attesting-footnote hazard the
state-consistency guards exist to catch, applied to the one field that decides
whether the next agent may execute Option A.

These tests inject a fixed clock (patching the module's ``datetime``) and build
the same synthetic READY tree the seam suite uses, then pin the flip exactly:

  * today <  2026-11-30 -> phase PRE_GATE,     READY_PENDING_GATE;
  * today == 2026-11-30 -> phase GATE_REACHED, READY_GATE_REACHED;
  * today >  2026-11-30 -> phase GATE_REACHED, READY_GATE_REACHED;
  * a failed precondition stays NOT_READY even after the gate (the date flip
    never rescues a red check).

Read-only, stdlib-only: no network, no reads of committed artifacts beyond the
module import, and writes only inside temporary directories (the synthetic
tree builder is reused from the seam suite so the fixture cannot drift).
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "pre_gate_readiness_audit.py"
SEAMS_PATH = ROOT / "tests" / "test_pre_gate_readiness_audit_seams.py"

spec = importlib.util.spec_from_file_location(
    "pre_gate_readiness_audit_gateflip", SPEC_PATH
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Reuse the seam suite's synthetic READY-tree builder so this fixture cannot
# drift from the one the rest of the suite already exercises.
_seams_spec = importlib.util.spec_from_file_location(
    "pre_gate_readiness_audit_seams_fixture", SEAMS_PATH
)
seams = importlib.util.module_from_spec(_seams_spec)
_seams_spec.loader.exec_module(seams)

# Independent literal: the gate date this audit must compare against. Kept here
# (not read from the module) so a change to the module constant alone cannot
# satisfy the flip tests.
EXPECTED_GATE_DATE = "2026-11-30"


class _FixedClock:
    """Stand-in for ``datetime`` whose ``now`` returns a fixed aware value."""

    fixed: datetime | None = None

    @classmethod
    def now(cls, tz=None):
        return cls.fixed


def _run_at(td, fixed_utc, mutate=None):
    """Run ``audit_readiness`` against the synthetic tree with a fixed clock."""
    tree = seams._build_tree(Path(td))
    patches = {
        "ROOT": tree["root"],
        "STATE": tree["state"],
        "ART": tree["art"],
        "OUT_DIR": tree["out_dir"],
        "FROZEN": tree["frozen"],
        "EXPECTED_FROZEN": dict(tree["expected_frozen"]),
        "EXPECTED_SRC": dict(tree["expected_src"]),
        "PROBE_GATE_REL": "scripts/probe_cutoff_gate.py",
        "EVAL_REL": "scripts/eval_forward_block.py",
    }
    if mutate:
        mutate(patches, tree)
    _FixedClock.fixed = fixed_utc
    with patch.multiple(mod, **patches):
        with patch.object(
            mod, "git_blob_sha256",
            lambda rel: mod.sha256_file(tree["root"] / rel),
        ):
            with patch.object(mod, "datetime", _FixedClock):
                return mod.audit_readiness()


class GateFlipTests(unittest.TestCase):
    def test_module_gate_date_constant_is_the_hard_gate(self):
        self.assertEqual(mod.GATE_DATE, EXPECTED_GATE_DATE)

    def test_day_before_gate_is_pending(self):
        with tempfile.TemporaryDirectory() as td:
            res = _run_at(td, datetime(2026, 11, 29, 23, 59, 59, tzinfo=timezone.utc))
        self.assertEqual(res["today_utc"], "2026-11-29")
        self.assertTrue(res["pre_gate"])
        self.assertEqual(res["phase"], "PRE_GATE")
        self.assertEqual(res["verdict"], "READY")
        self.assertEqual(res["pre_gate_readiness"], "READY_PENDING_GATE")

    def test_gate_day_is_reached(self):
        with tempfile.TemporaryDirectory() as td:
            res = _run_at(td, datetime(2026, 11, 30, 0, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(res["today_utc"], "2026-11-30")
        self.assertFalse(res["pre_gate"])
        self.assertEqual(res["phase"], "GATE_REACHED")
        self.assertEqual(res["verdict"], "READY")
        self.assertEqual(res["pre_gate_readiness"], "READY_GATE_REACHED")

    def test_day_after_gate_is_reached(self):
        with tempfile.TemporaryDirectory() as td:
            res = _run_at(td, datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(res["phase"], "GATE_REACHED")
        self.assertFalse(res["pre_gate"])
        self.assertEqual(res["pre_gate_readiness"], "READY_GATE_REACHED")

    def test_flip_is_exactly_at_the_gate_date(self):
        # The boundary is exact: the last instant before 2026-11-30 is PENDING,
        # the first instant on 2026-11-30 is REACHED. A ``<=``/``>=`` mistake or
        # an off-by-one constant would fail one of these two.
        with tempfile.TemporaryDirectory() as td_before, \
                tempfile.TemporaryDirectory() as td_on:
            before = _run_at(td_before, datetime(2026, 11, 29, 23, 59, 59, tzinfo=timezone.utc))
            on = _run_at(td_on, datetime(2026, 11, 30, 0, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(before["pre_gate_readiness"], "READY_PENDING_GATE")
        self.assertEqual(on["pre_gate_readiness"], "READY_GATE_REACHED")
        self.assertNotEqual(before["phase"], on["phase"])

    def test_failed_precondition_is_not_ready_even_after_gate(self):
        # Reaching the gate must never rescue a red precondition: the verdict
        # stays NOT_READY and the readiness label is NOT_READY, not a READY_*.
        def mutate(patches, tree):
            patches["EXPECTED_FROZEN"]["canonical"] = "0" * 64

        with tempfile.TemporaryDirectory() as td:
            res = _run_at(
                td, datetime(2026, 12, 31, 0, 0, 0, tzinfo=timezone.utc), mutate=mutate
            )
        self.assertEqual(res["verdict"], "NOT_READY")
        self.assertEqual(res["phase"], "GATE_REACHED")  # date is still computed
        self.assertEqual(res["pre_gate_readiness"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("five_frozen_hashes_match_disk_and_git_blob", failed)


if __name__ == "__main__":
    unittest.main()