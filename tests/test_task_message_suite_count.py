"""Durable-state guard: the task message's hand-quoted full-suite count must
match the machine-readable verified-test-claim snapshot and the manifest claim.

``research_state/agent_task_message.md`` is the first file the next agent reads.
Its "State carried in" line quotes the verified suite size by hand:

    ... full suite 1961 run, 1961 OK (8 skipped); ...

The durable handoff and the task message already cross-check that they quote the
same ``N run, N OK`` (``test_handoff_session_entries``::
``test_handoff_and_task_message_quote_the_same_suite_count``), but that gate only
pins the two hand-edited narratives to *each other* -- it deliberately does not
pin either to the manifest claim, because the manifest claim is suite-derived
and rewritten by ``scripts/record_test_claim.py`` after the suite runs. The
result is a remaining single-source-of-truth gap: the "1961 run, 1961 OK
(8 skipped)" the next agent reads first is not checked against the snapshot's
``tests_run`` / ``tests_ok`` / ``tests_skipped`` or the manifest's
``latest_verified_test_claim``. A session that adds tests and refreshes the
snapshot/manifest but forgets to re-quote the task message (or vice versa) would
leave the first file the next agent reads stating the wrong suite size while
every structural guard still passes.

This guard closes that gap without deadlocking ``record_test_claim.py``: it
compares the task message's quote to the snapshot that is on disk *while the
suite runs*. On the run that changes the suite size the snapshot still holds the
previous (matching) count, so the record script can refresh it; the session then
re-quotes the task message in the same change. The skipped count is pinned too,
because it is the one part of the quote the ``run/run/failures`` claim format
does not carry.

Read-only and stdlib-only: it parses the markdown and reads the snapshot and
manifest. It touches no artifact and makes no network call.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research_state"
TASK_MESSAGE = STATE / "agent_task_message.md"
MANIFEST = STATE / "run_manifest.json"
SNAPSHOT = STATE / "verified_test_claim_claim_snapshot.json"

# ``full suite <run> run, <ok> OK (<skipped> skipped)`` -- the hand-quoted
# verified-suite claim in the task message's "State carried in" line.
SUITE_COUNT_RE = re.compile(
    r"full suite\s+(\d+)\s+run,\s+(\d+)\s+OK\s+\((\d+)\s+skipped\)"
)
CLAIM_FORMAT = re.compile(r"^(\d+)/(\d+)/(\d+)$")


def parse_suite_count(text):
    """Return ``(run, ok, skipped)`` from the task message, or ``None``.

    Pure function so the guard can be exercised against synthetic text as well
    as the committed message.
    """
    match = SUITE_COUNT_RE.search(text)
    if not match:
        return None
    return tuple(int(g) for g in match.groups())


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class TaskMessageSuiteCountTests(unittest.TestCase):
    def setUp(self):
        self.text = TASK_MESSAGE.read_text(encoding="utf-8")
        self.snapshot = _load(SNAPSHOT)
        self.manifest = _load(MANIFEST)

    def test_task_message_quotes_a_suite_count(self):
        parsed = parse_suite_count(self.text)
        self.assertIsNotNone(
            parsed,
            "agent_task_message.md carries no 'full suite <N> run, <N> OK "
            "(<S> skipped)' quote; the next agent cannot tell from the first "
            "file it reads how large the verified suite is",
        )
        run, ok, _skipped = parsed
        self.assertEqual(run, ok, "quoted run count must equal quoted ok count")

    def test_quoted_run_and_ok_match_snapshot(self):
        parsed = parse_suite_count(self.text)
        self.assertIsNotNone(parsed, "task message has no suite-count quote")
        run, ok, _skipped = parsed
        self.assertEqual(
            run, self.snapshot["tests_run"],
            f"task message quotes {run} tests run but the verified_test_claim "
            f"snapshot records tests_run={self.snapshot['tests_run']}",
        )
        self.assertEqual(
            ok, self.snapshot["tests_ok"],
            f"task message quotes {ok} tests OK but the snapshot records "
            f"tests_ok={self.snapshot['tests_ok']}",
        )

    def test_quoted_skipped_matches_snapshot(self):
        parsed = parse_suite_count(self.text)
        self.assertIsNotNone(parsed, "task message has no suite-count quote")
        _run, _ok, skipped = parsed
        self.assertEqual(
            skipped, self.snapshot["tests_skipped"],
            f"task message quotes {skipped} skipped but the snapshot records "
            f"tests_skipped={self.snapshot['tests_skipped']}",
        )

    def test_quoted_run_matches_manifest_claim(self):
        parsed = parse_suite_count(self.text)
        self.assertIsNotNone(parsed, "task message has no suite-count quote")
        run, ok, _skipped = parsed
        claim = self.manifest["latest_verified_test_claim"]
        match = CLAIM_FORMAT.match(claim)
        self.assertIsNotNone(
            match, f"latest_verified_test_claim {claim!r} is not run/run/failures"
        )
        claim_run, claim_ok, _failures = (int(g) for g in match.groups())
        self.assertEqual(
            (run, ok), (claim_run, claim_ok),
            f"task message quotes {run} run / {ok} OK but the manifest "
            f"latest_verified_test_claim is {claim}",
        )

    def test_helper_flags_a_synthetic_drift(self):
        """The parser must faithfully surface a stale count.

        The committed-message tests above pass only because the real message is
        clean; on their own they could not distinguish a working guard from one
        that silently accepts everything. This exercises the same helper against
        synthetic text carrying a stale run count and requires the mismatch to be
        visible, mirroring the newest-session / artifact-count self-tests.
        """
        good = "full suite 1961 run, 1961 OK (8 skipped)"
        self.assertEqual(parse_suite_count(good), (1961, 1961, 8))
        stale = "full suite 1900 run, 1900 OK (3 skipped)"
        self.assertEqual(parse_suite_count(stale), (1900, 1900, 3))
        self.assertNotEqual(parse_suite_count(stale), parse_suite_count(good))
        # A malformed run != ok is parsed faithfully so a comparison would fail.
        malformed = parse_suite_count("full suite 10 run, 9 OK (0 skipped)")
        self.assertEqual(malformed, (10, 9, 0))
        # Prose that names no suite count is not a quote.
        self.assertIsNone(parse_suite_count("the suite is green"))


if __name__ == "__main__":
    unittest.main()