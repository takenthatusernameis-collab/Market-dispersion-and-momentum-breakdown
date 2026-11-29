"""Durable-state guard: the task message's hand-quoted ``session_record_latest``
pointer must equal the manifest's ``session_record_latest``.

``research_state/agent_task_message.md`` is the first file the next agent reads.
Its "State carried in" line quotes the manifest's session-record pointer by hand,
in ``session_record_verify_<ts>`` form:

    ... `run_manifest.json` `session_record_latest` -> `session_record_verify_<ts>`.

The same line also quotes the newest verification record in ``session_verify_``
form (``newest verified session `session_verify_<ts>.json```), and
``test_task_message_newest_session`` already pins *that* quote to the newest
``session_verify_*.json`` on disk and to the manifest pointer. But the task
message quotes the pointer **twice**, in two different shapes, and only the
``session_verify_`` form was pinned. The second, ``session_record_latest ->``
form was left unguarded.

That gap is not hypothetical. The 2026-11-29T16:45:27Z session registered
``session_record_verify_20261129T164527Z`` and repointed the manifest, and
updated the "newest verified session" quote to ``...164527Z`` -- but left the
``session_record_latest -> ...162400Z`` quote from the previous session in place.
The first file the next agent reads therefore carried two contradictory pointers
to the same field (162400Z and 164527Z) while every structural guard still
passed, because no test compared the ``session_record_latest ->`` quote to the
manifest.

This guard closes that gap. It parses the `` `session_record_latest` ->
`session_record_verify_<ts>` `` quote and pins it to ground truth:
  * it is present and well-formed;
  * it equals the manifest's ``session_record_latest`` pointer;
  * it names a real top-level ``session_record_*`` block in the manifest;
  * it agrees with the ``newest verified session`` quote in the same message
    (the two quotes of one pointer cannot drift apart).

It does not deadlock ``scripts/record_session_record.py``: that script repoints
``session_record_latest`` and the session re-quotes both forms in the same
change, exactly as ``test_task_message_newest_session`` already requires for the
``session_verify_`` form.

Read-only and stdlib-only: it parses the markdown and reads the manifest. It
touches no artifact and makes no network call.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research_state"
TASK_MESSAGE = STATE / "agent_task_message.md"
MANIFEST = STATE / "run_manifest.json"

# `` `session_record_latest` -> `session_record_verify_<ts>` `` -- the backtick-
# wrapped manifest pointer the task message quotes in ``session_record_`` form.
LATEST_RE = re.compile(
    r"`session_record_latest`\s*->\s*`(session_record_verify_\d{8}T\d{6}Z)`"
)
# ``newest verified session `session_verify_<ts>.json` `` -- the other quote of
# the same pointer, in ``session_verify_`` form.
NEWEST_RE = re.compile(
    r"newest verified session `(session_verify_\d{8}T\d{6}Z\.json)`"
)


def parse_manifest_latest(text):
    """Return the quoted ``session_record_verify_<ts>`` pointer, or ``None``.

    Pure function so the guard can be exercised against synthetic text as well
    as the committed message.
    """
    match = LATEST_RE.search(text)
    return match.group(1) if match else None


def parse_newest_session(text):
    """Return the quoted ``session_verify_<ts>.json`` filename, or ``None``."""
    match = NEWEST_RE.search(text)
    return match.group(1) if match else None


def newest_to_record_key(filename):
    """Map a ``session_verify_<ts>.json`` filename to its manifest key.

    Mirrors ``scripts/record_session_record.py``: ``session_verify_<ts>`` ->
    ``session_record_verify_<ts>``.
    """
    stem = filename[: -len(".json")]
    return "session_record_" + stem[len("session_"):]


class TaskMessageManifestLatestTests(unittest.TestCase):
    def test_task_message_quotes_a_manifest_latest_pointer(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        self.assertIsNotNone(
            parse_manifest_latest(text),
            "agent_task_message.md carries no '`session_record_latest` -> "
            "`session_record_verify_<ts>`' quote; the next agent cannot tell from "
            "the first file it reads which session record the manifest points at",
        )

    def test_quoted_pointer_matches_manifest(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_manifest_latest(text)
        self.assertIsNotNone(quoted, "task message has no session_record_latest quote")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        latest = manifest.get("session_record_latest")
        self.assertEqual(
            quoted, latest,
            f"task message quotes session_record_latest -> {quoted}; the manifest "
            f"session_record_latest points at {latest}",
        )

    def test_quoted_pointer_is_a_real_session_record_block(self):
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_manifest_latest(text)
        self.assertIsNotNone(quoted, "task message has no session_record_latest quote")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertIn(
            quoted, manifest,
            f"task message quotes session_record_latest -> {quoted}, which has no "
            f"top-level block in run_manifest.json; register it via "
            f"scripts/record_session_record.py",
        )

    def test_quoted_pointer_agrees_with_newest_session_quote(self):
        """The two quotes of the same pointer must not drift apart.

        This is the exact defect the guard exists for: the 2026-11-29T16:45:27Z
        message quoted ``session_record_latest -> ...162400Z`` while its
        ``newest verified session`` quote read ``...164527Z``. The ``->`` quote
        and the ``session_verify_`` quote are two renderings of one field, so
        they must resolve to the same manifest key.
        """
        text = TASK_MESSAGE.read_text(encoding="utf-8")
        quoted = parse_manifest_latest(text)
        newest = parse_newest_session(text)
        self.assertIsNotNone(quoted, "task message has no session_record_latest quote")
        self.assertIsNotNone(newest, "task message has no newest-session quote")
        self.assertEqual(
            quoted, newest_to_record_key(newest),
            f"task message quotes session_record_latest -> {quoted} but newest "
            f"verified session {newest} maps to {newest_to_record_key(newest)}; the "
            f"two quotes of the same pointer disagree",
        )

    def test_helper_flags_a_synthetic_drift(self):
        """The parser must faithfully surface a stale pointer.

        The committed-message tests above pass only because the real message is
        clean; on their own they could not distinguish a working guard from one
        that silently accepts everything. This exercises the same helper against
        synthetic text carrying a stale pointer and requires the mismatch to be
        visible, mirroring the newest-session / suite-count self-tests.
        """
        good = "`session_record_latest` -> `session_record_verify_20261129T164527Z`"
        self.assertEqual(
            parse_manifest_latest(good), "session_record_verify_20261129T164527Z"
        )
        stale = "`session_record_latest` -> `session_record_verify_20261129T162400Z`"
        self.assertEqual(
            parse_manifest_latest(stale), "session_record_verify_20261129T162400Z"
        )
        self.assertNotEqual(parse_manifest_latest(stale), parse_manifest_latest(good))
        # Prose that names the field without the `->` shape is not a quote.
        self.assertIsNone(
            parse_manifest_latest("the session_record_latest is unchanged")
        )
        # The newest-session mapping used by the agreement test is faithful.
        self.assertEqual(
            newest_to_record_key("session_verify_20261129T164527Z.json"),
            "session_record_verify_20261129T164527Z",
        )


if __name__ == "__main__":
    unittest.main()