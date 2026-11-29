"""Durable-state guard: the task message's "newest verified session" quote must
name the newest ``session_verify_*.json`` on disk and agree with the manifest.

``research_state/agent_task_message.md`` is the first file the next agent reads.
Its "State carried in" line quotes the newest verification record by hand:

    ... newest verified session `session_verify_20261129T160302Z.json`.

The durable handoff already carries a newest-on-disk guard
(``test_handoff_session_entries``::
``test_handoff_quotes_the_newest_session_verification_record``), but the task
message did not: the only check on the task message's session-verify quotes was
existence (``test_state_consistency``::
``test_durable_state_has_no_dangling_session_verify_pointer``), which passes for
any existing file whether it is the newest or a stale one. A session that writes
a new ``session_verify_*.json`` but forgets to repoint the task message's
"newest verified session" line would leave the first file the next agent reads
pointing at a stale record while every structural guard still passes -- the same
single-source-of-truth hazard the handoff guard closes, applied to the task
message.

This guard pins three things about the task message's quote:
  * it is present and well-formed;
  * it equals the newest ``session_verify_*.json`` on disk;
  * it is registered as a ``session_record_*`` block in ``run_manifest.json``
    and agrees with the manifest's ``session_record_latest`` pointer.

Read-only and stdlib-only: it parses the markdown, lists the session
verifications directory and reads the manifest. It touches no artifact and makes
no network call.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research_state"
TASK_MESSAGE = STATE / "agent_task_message.md"
MANIFEST = STATE / "run_manifest.json"
VERIFY_DIR = STATE / "session_verifications"

# ``newest verified session `session_verify_<ts>.json` `` -- the backtick-wrapped
# filename the task message quotes.
NEWEST_SESSION_RE = re.compile(
    r"newest verified session `(session_verify_\d{8}T\d{6}Z\.json)`"
)


def parse_newest_session(text):
    """Return the quoted ``session_verify_*.json`` filename, or ``None``.

    Pure function so the guard can be exercised against synthetic text as well
    as the committed message.
    """
    match = NEWEST_SESSION_RE.search(text)
    return match.group(1) if match else None


def newest_on_disk():
    """The lexicographically newest ``session_verify_*.json`` filename on disk.

    Filenames are fixed-width ``session_verify_YYYYMMDDTHHMMSSZ.json``, so a
    lexicographic sort is the chronological order.
    """
    records = sorted(VERIFY_DIR.glob("session_verify_*.json"))
    return records[-1].name if records else None


def manifest_record_key_for(filename):
    """The manifest ``session_record_*`` key for a ``session_verify_*`` filename.

    Mirrors ``scripts/record_session_record.py``: ``session_verify_<ts>`` ->
    ``session_record_verify_<ts>``.
    """
    stem = filename[: -len(".json")]
    return "session_record_" + stem[len("session_"):]


class TaskMessageNewestSessionTests(unittest.TestCase):
    def test_task_message_quotes_a_newest_session(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        self.assertIsNotNone(
            parse_newest_session(text),
            "agent_task_message.md carries no 'newest verified session "
            "`session_verify_*.json`'; the next agent cannot tell from the first "
            "file it reads which verification record is newest",
        )

    def test_quoted_newest_session_is_the_newest_on_disk(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_newest_session(text)
        self.assertIsNotNone(quoted, "task message has no newest-session quote")
        disk = newest_on_disk()
        self.assertIsNotNone(disk, "no session_verify files on disk")
        self.assertEqual(
            quoted, disk,
            f"task message quotes newest verified session {quoted}; the newest "
            f"session_verify file on disk is {disk}",
        )

    def test_quoted_newest_session_is_registered_in_manifest(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_newest_session(text)
        self.assertIsNotNone(quoted, "task message has no newest-session quote")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        key = manifest_record_key_for(quoted)
        self.assertIn(
            key, manifest,
            f"task message quotes newest session {quoted}, which has no manifest "
            f"{key} block; register it via scripts/record_session_record.py",
        )

    def test_quoted_newest_session_agrees_with_manifest_latest(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_newest_session(text)
        self.assertIsNotNone(quoted, "task message has no newest-session quote")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        latest = manifest.get("session_record_latest")
        expected_key = manifest_record_key_for(quoted)
        self.assertEqual(
            latest, expected_key,
            f"task message newest session maps to {expected_key}, but the "
            f"manifest session_record_latest points at {latest}",
        )

    def test_helper_flags_a_synthetic_drift(self):
        """The parser must faithfully surface a stale quote.

        The committed-message tests above pass only because the real message is
        clean; on their own they could not distinguish a working guard from one
        that silently accepts everything. This exercises the same helper against
        synthetic text carrying a stale filename and requires the mismatch to be
        visible, mirroring the artifact-count / frozen-hash self-tests.
        """
        good = "newest verified session `session_verify_20261129T160302Z.json`"
        self.assertEqual(
            parse_newest_session(good), "session_verify_20261129T160302Z.json"
        )
        stale = "newest verified session `session_verify_20261101T000000Z.json`"
        self.assertEqual(
            parse_newest_session(stale), "session_verify_20261101T000000Z.json"
        )
        self.assertNotEqual(parse_newest_session(stale), parse_newest_session(good))
        # Prose that names no filename is not a quote.
        self.assertIsNone(parse_newest_session("newest verified session is green"))


if __name__ == "__main__":
    unittest.main()