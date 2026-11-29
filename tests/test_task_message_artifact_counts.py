"""Durable-state guard: the task message's hand-quoted artifact counts must
match disk.

``research_state/agent_task_message.md`` is the first file the next agent reads.
Its "State carried in" summary answers the resume question "how many integrity
audits and preregistrations are on disk?" by hand:

    ... integrity_audit count 29 (was 27; +2 new ...);
    preregistrations/ 20 main + 3 F1 = 23 (no new preregistration file added
    this session).

Those two counts are the last hand-quoted artifact counts in the task message
that no guard pinned against ground truth. The probe census
(``test_task_message_probe_evidence``), the frontier-exhaustion counts
(``test_task_message_frontier_exhaustion``), the five frozen hashes
(``test_task_message_frozen_hashes``), the registry ``next_sequence_number``
(``test_task_message_next_sequence_number``), the hard date gate
(``test_task_message_gate_date``) and the durable-state guard total
(``test_task_message_guard_count``) are all pinned; the integrity-audit count
and the main/F1 preregistration split were not.

This is the same single-source-of-truth hazard class. The integrity-audit count
has already moved once (27 -> 29 when the overlap-aware / independent-
recomputation / HAC audits were added), and a future session that adds an audit
or a preregistration file must update the task message in the same commit. If it
forgets, the hand-quoted count drifts from disk while every structural guard
still passes -- exactly the drift this suite exists to prevent.

The "3 F1" is the three F1 sub-experiment preregistration directories the
preregistration-coverage audit scans as frozen records (F1COVERAGE-001,
F1SENS-002, F1STAB-003); the other F1GRID-* preregistration files belong to
separate experiments outside that audit's scope and are not part of this split.
The main/F1 decomposition and total are cross-checked against the committed
``research_state/preregistration_coverage_audit.json``
(``preregistrations_on_disk``), so the quoted split cannot disagree with the
coverage audit either.

Read-only and stdlib-only: it parses the markdown and counts files on disk. It
touches no artifact and makes no network call.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research_state"
TASK_MESSAGE = STATE / "agent_task_message.md"
COVERAGE_AUDIT = STATE / "preregistration_coverage_audit.json"

EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_DIR = ROOT / "artifacts" / EXP / "integrity_audit"
PREREG_DIR = ROOT / "artifacts" / EXP / "preregistrations"
# The three F1 sub-experiment preregistration dirs the coverage audit scans as
# frozen records (scripts/audit_preregistration_coverage.py F1_PREREG_DIRS).
F1_PREREG_DIRS = [
    ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-F1COVERAGE-001" / "preregistrations",
    ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-F1SENS-002" / "preregistrations",
    ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-F1STAB-003" / "preregistrations",
]

# ``integrity_audit count 29`` -- the count is the first integer after the anchor.
INTEGRITY_COUNT_RE = re.compile(r"integrity_audit count (\d+)")
# ``preregistrations/ 20 main + 3 F1 = 23`` -- main, F1 and the declared total.
PREREG_SPLIT_RE = re.compile(
    r"preregistrations/\s*(\d+)\s*main\s*\+\s*(\d+)\s*F1\s*=\s*(\d+)"
)


def _disk_integrity_audit_count():
    """Number of integrity-audit JSON files under the DISP-003 integrity_audit dir."""
    return len(list(AUDIT_DIR.glob("*.json")))


def _disk_prereg_split():
    """Return ``(main, f1, total)`` preregistration counts from disk.

    ``main`` counts ``*.md`` under the DISP-003 preregistrations dir; ``f1``
    counts ``*.md`` across the three F1 sub-experiment preregistration dirs the
    coverage audit scans; ``total`` is their sum.
    """
    main = len(list(PREREG_DIR.glob("*.md")))
    f1 = sum(
        len(list(d.glob("*.md"))) for d in F1_PREREG_DIRS if d.exists()
    )
    return main, f1, main + f1


def _coverage_on_disk_total():
    """The ``preregistrations_on_disk`` length from the committed coverage audit."""
    data = json.loads(COVERAGE_AUDIT.read_text(encoding="utf-8"))
    return len(data["preregistrations_on_disk"])


def parse_integrity_count(text):
    """Return the hand-quoted integrity-audit count, or ``None``."""
    match = INTEGRITY_COUNT_RE.search(text)
    return int(match.group(1)) if match else None


def parse_prereg_split(text):
    """Return ``(main, f1, total)`` from the task message, or ``None``.

    Pure function so the guard can be exercised against synthetic text as well
    as the committed message.
    """
    match = PREREG_SPLIT_RE.search(text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


class TaskMessageArtifactCountTests(unittest.TestCase):
    def test_task_message_quotes_an_integrity_audit_count(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        self.assertIsNotNone(
            parse_integrity_count(text),
            "agent_task_message.md carries no 'integrity_audit count N' quote; the "
            "next agent cannot tell from the first file it reads how many integrity "
            "audits are on disk",
        )

    def test_integrity_audit_count_matches_disk(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_integrity_count(text)
        self.assertIsNotNone(quoted, "task message has no integrity_audit count")
        disk = _disk_integrity_audit_count()
        self.assertEqual(
            quoted, disk,
            f"task message quotes integrity_audit count {quoted}; disk has {disk} "
            f"integrity-audit JSON files under {AUDIT_DIR.relative_to(ROOT)}",
        )

    def test_task_message_quotes_a_preregistration_split(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        self.assertIsNotNone(
            parse_prereg_split(text),
            "agent_task_message.md carries no 'preregistrations/ N main + M F1 = T' "
            "quote",
        )

    def test_preregistration_split_matches_disk(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        parsed = parse_prereg_split(text)
        self.assertIsNotNone(parsed, "task message has no preregistration split")
        main, f1, total = parsed
        disk_main, disk_f1, disk_total = _disk_prereg_split()
        self.assertEqual(
            main, disk_main,
            f"task message quotes {main} main preregistrations; disk has {disk_main}",
        )
        self.assertEqual(
            f1, disk_f1,
            f"task message quotes {f1} F1 preregistrations; disk has {disk_f1} across "
            f"the three F1 sub-experiment prereg dirs",
        )
        self.assertEqual(
            total, disk_total,
            f"task message quotes total {total}; disk main+F1 = {disk_total}",
        )
        # The declared total must equal main + F1 (internal arithmetic).
        self.assertEqual(
            total, main + f1,
            f"task message total {total} != main {main} + F1 {f1}",
        )

    def test_preregistration_total_matches_coverage_audit(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        parsed = parse_prereg_split(text)
        self.assertIsNotNone(parsed, "task message has no preregistration split")
        _main, _f1, total = parsed
        coverage_total = _coverage_on_disk_total()
        self.assertEqual(
            total, coverage_total,
            f"task message quotes preregistration total {total}; the committed "
            f"preregistration_coverage_audit.json records {coverage_total} "
            f"preregistrations_on_disk",
        )

    def test_helper_flags_a_synthetic_drift(self):
        """The parsers must reject a wrong count.

        The committed-message tests above pass only because the real message is
        clean; on their own they could not distinguish a working guard from one
        that silently accepts everything. This exercises the same helpers against
        synthetic text carrying wrong counts and requires the mismatch to be
        visible, mirroring the frozen-hash / frontier-exhaustion self-tests.
        """
        good = (
            "integrity_audit count 29 (was 27); "
            "preregistrations/ 20 main + 3 F1 = 23 (no new preregistration file)"
        )
        self.assertEqual(parse_integrity_count(good), 29)
        self.assertEqual(parse_prereg_split(good), (20, 3, 23))

        # A wrong integrity count is parsed faithfully so the comparison fails.
        bad_ia = good.replace("integrity_audit count 29", "integrity_audit count 30")
        self.assertEqual(parse_integrity_count(bad_ia), 30)
        self.assertNotEqual(parse_integrity_count(bad_ia), parse_integrity_count(good))

        # A wrong F1 count is parsed faithfully so the comparison fails.
        bad_f1 = good.replace("20 main + 3 F1 = 23", "20 main + 4 F1 = 23")
        self.assertEqual(parse_prereg_split(bad_f1), (20, 4, 23))
        self.assertNotEqual(parse_prereg_split(bad_f1), parse_prereg_split(good))

        # Prose that names no counts is not a quote.
        self.assertIsNone(parse_integrity_count("integrity_audit count is green"))
        self.assertIsNone(parse_prereg_split("preregistrations/ are green"))


if __name__ == "__main__":
    unittest.main()