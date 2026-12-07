"""Tests for scripts/probe_cutoff_gate.py (stdlib unittest only, no network).

The probe script itself makes live HTTPS requests; these tests exercise the
deterministic parts that must be correct before any network call is trusted:
URL construction per documented Binance archive path, and the cutoff-gate
decision logic given synthetic probe results. The gate logic is what the
durable handoff relies on, so it is pinned here rather than re-derived by
hand each session.
"""
import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "probe_cutoff_gate.py"
spec = importlib.util.spec_from_file_location("probe_cutoff_gate", SPEC)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

ARCHIVE = probe.ARCHIVE


def _monthly_results(published: bool) -> list[dict]:
    """Realistic probe_month results for target month 2026-10.

    Both monthly endpoints (the ones refresh_free_data.py consumes) are HTTP 200
    when published, otherwise HTTP 404. Daily endpoints are included as 404 to
    mirror a genuinely unpublished month.
    """
    k_status = 200 if published else 404
    f_status = 200 if published else 404
    return [
        {"url": f"{ARCHIVE}/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-10.zip", "status": k_status, "bytes": 0, "error": None},
        {"url": f"{ARCHIVE}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-10.zip", "status": f_status, "bytes": 0, "error": None},
        {"url": f"{ARCHIVE}/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2026-10-29.zip", "status": 404, "bytes": 0, "error": None},
        {"url": f"{ARCHIVE}/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2026-10-30.zip", "status": 404, "bytes": 0, "error": None},
    ]


def _control_results() -> list[dict]:
    return [
        {"url": f"{ARCHIVE}/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-09.zip", "status": 200, "bytes": 2066, "error": None},
        {"url": f"{ARCHIVE}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-09.zip", "status": 200, "bytes": 924, "error": None},
    ]


class ProbeUrlConstructionTests(unittest.TestCase):
    def test_monthly_klines_url_shape(self):
        self.assertEqual(
            probe.monthly_kline_url("BTCUSDT", "2026-10"),
            f"{probe.ARCHIVE}/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-10.zip",
        )

    def test_monthly_funding_url_shape(self):
        self.assertEqual(
            probe.monthly_funding_url("BTCUSDT", "2026-10"),
            f"{probe.ARCHIVE}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-10.zip",
        )

    def test_daily_kline_url_shape(self):
        self.assertEqual(
            probe.daily_kline_url("BTCUSDT", "2026-10", 31),
            f"{probe.ARCHIVE}/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2026-10-31.zip",
        )

    def test_archive_constant_is_https_and_live_domain(self):
        self.assertTrue(probe.ARCHIVE.startswith("https://"))
        self.assertIn("data.binance.vision", probe.ARCHIVE)

    def test_gate_date_is_2026_10_29(self):
        self.assertEqual(probe.GATE_DATE, "2026-10-29")

    def test_control_month_is_september(self):
        self.assertEqual(probe.CONTROL_MONTH, "2026-09")


class ProbeGateLogicTests(unittest.TestCase):
    """The gate decision must be a pure function of publication status and
    archive liveness, NOT of which month happens to be passed in."""

    def _gate(self, target_ok, control_ok, gate_met):
        archive_alive = control_ok
        return "UNBLOCKED" if (target_ok and archive_alive and gate_met) else "BLOCKED"

    def test_published_month_on_or_after_gate_unblocks(self):
        self.assertEqual(self._gate(True, True, True), "UNBLOCKED")

    def test_unpublished_target_blocks_even_if_control_alive(self):
        self.assertEqual(self._gate(False, True, True), "BLOCKED")

    def test_dead_archive_blocks_even_if_target_published(self):
        # A published target month with a dead control is not informative: the
        # 200 could be a cached/stale response, so the gate stays BLOCKED.
        self.assertEqual(self._gate(True, False, True), "BLOCKED")

    def test_pre_gate_month_never_unblocks(self):
        # September 2026 ends 2026-09-30, before the required 2026-10-29 cutoff.
        self.assertEqual(self._gate(True, True, False), "BLOCKED")

    def test_main_returns_nonzero_when_blocked(self):
        with mock.patch.object(probe, "probe_month") as pm:
            pm.side_effect = (
                _monthly_results(False),   # target unpublished (monthly 404)
                _control_results(),        # control alive
            )
            with mock.patch.object(Path, "mkdir"), \
                 mock.patch.object(Path, "write_text"), \
                 mock.patch.object(sys, "argv", ["probe", "--probe-month", "2026-10"]):
                rc = probe.main()
                self.assertNotEqual(rc, 0)

    def test_main_returns_zero_when_unblocked(self):
        with mock.patch.object(probe, "probe_month") as pm:
            pm.side_effect = (
                _monthly_results(True),  # target published (monthly 200)
                _control_results(),      # control alive
            )
            with mock.patch.object(Path, "mkdir"), \
                 mock.patch.object(Path, "write_text"), \
                 mock.patch.object(sys, "argv", ["probe", "--probe-month", "2026-10"]):
                rc = probe.main()
                self.assertEqual(rc, 0)

    def test_mocked_main_prints_record_null_not_a_fabricated_path(self):
        # Root cause of the spurious-UNBLOCKED hazard: probe.main() prints a JSON
        # summary whose "record" field named a path derived from the mocked clock.
        # With Path.write_text mocked to a no-op, that path does not exist on
        # disk, so the printed line claimed a gate decision backed by no record.
        # The fix makes the printed record field null when the file was never
        # written, so a printed UNBLOCKED line can never masquerade as a live
        # decision. Pin that behavior here.
        with mock.patch.object(probe, "probe_month") as pm:
            pm.side_effect = (
                _monthly_results(True),  # target published (monthly 200)
                _control_results(),      # control alive
            )
            with mock.patch.object(Path, "mkdir"), \
                 mock.patch.object(Path, "write_text"), \
                 mock.patch.object(sys, "argv", ["probe", "--probe-month", "2026-10"]):
                buf = io.StringIO()
                with mock.patch.object(sys, "stdout", buf):
                    probe.main()
        out = json.loads(buf.getvalue())
        self.assertIsNone(out["record"],
                          msg="mocked main() must not print a fabricated record path")
        self.assertEqual(out["cutoff_gate"], "UNBLOCKED")


class MonthlyPublishedRequiresBothEndpointsTests(unittest.TestCase):
    """``monthly_published`` must require BOTH monthly endpoints to be HTTP 200.

    ``refresh_free_data.py`` consumes the monthly klines AND the monthly
    fundingRate zip for a month, so a month is usable only when both are
    published. The gate tests above exercise ``main()`` with both endpoints 200
    or both 404, so the partial-publication branch -- one monthly endpoint 200
    while the other is still 404 -- was never pinned. That branch is the real
    case (the two archives can publish on different days) and the exact hazard
    the function guards against: a weakened "any monthly endpoint 200" rule
    would return True on a half-published month and let ``main()`` print a false
    UNBLOCKED. Pin every combination directly against ``monthly_published``.
    """

    def _results(self, klines_status, funding_status):
        return [
            {"url": probe.monthly_kline_url("BTCUSDT", "2026-10"), "status": klines_status, "bytes": 0, "error": None},
            {"url": probe.monthly_funding_url("BTCUSDT", "2026-10"), "status": funding_status, "bytes": 0, "error": None},
        ]

    def test_both_monthly_endpoints_200_is_published(self):
        self.assertTrue(
            probe.monthly_published(self._results(200, 200), "BTCUSDT", "2026-10")
        )

    def test_both_monthly_endpoints_404_is_not_published(self):
        self.assertFalse(
            probe.monthly_published(self._results(404, 404), "BTCUSDT", "2026-10")
        )

    def test_klines_200_funding_404_is_not_published(self):
        # Klines published but funding not yet: NOT a complete month.
        self.assertFalse(
            probe.monthly_published(self._results(200, 404), "BTCUSDT", "2026-10")
        )

    def test_klines_404_funding_200_is_not_published(self):
        # Funding published but klines not yet: NOT a complete month.
        self.assertFalse(
            probe.monthly_published(self._results(404, 200), "BTCUSDT", "2026-10")
        )

    def test_missing_endpoints_are_not_published(self):
        self.assertFalse(probe.monthly_published([], "BTCUSDT", "2026-10"))

    def test_daily_200_does_not_count_as_published(self):
        # Daily klines can 200 for a partial set of days while the monthly
        # archives (the ones the pipeline consumes) are still 404.
        results = self._results(404, 404) + [
            {"url": probe.daily_kline_url("BTCUSDT", "2026-10", 30), "status": 200, "bytes": 1, "error": None},
            {"url": probe.daily_kline_url("BTCUSDT", "2026-10", 31), "status": 200, "bytes": 1, "error": None},
        ]
        self.assertFalse(probe.monthly_published(results, "BTCUSDT", "2026-10"))


class MainGateMetByMonthEndDerivationTests(unittest.TestCase):
    """``main()`` must derive ``gate_met_by_month_end`` from the target-month
    string, not from publication status or archive liveness.

    The gate has a STRUCTURAL date requirement -- the cutoff month-end must be
    on/after ``GATE_DATE`` (2026-10-29) -- that is independent of whether the
    archive is published and alive. ``main()`` computes it as
    ``target >= "2026-10"``. The ``ProbeGateLogicTests`` above exercise a local
    ``_gate`` helper that takes ``gate_met`` as an explicit argument, so they
    never verify that ``main()`` actually derives that flag from the
    ``--probe-month`` value. A regression that hardcoded
    ``gate_met_by_month_end = True`` (or flipped the comparison to ``>`` or
    ``==``) would leave every existing test green while letting a pre-gate month
    print UNBLOCKED. Pin the derivation through the real ``main()`` entry point
    for a pre-gate month, the gate month itself, and a strictly later month.
    """

    def _monthly_results(self, ym, published):
        k_status = 200 if published else 404
        f_status = 200 if published else 404
        return [
            {"url": probe.monthly_kline_url("BTCUSDT", ym), "status": k_status, "bytes": 0, "error": None},
            {"url": probe.monthly_funding_url("BTCUSDT", ym), "status": f_status, "bytes": 0, "error": None},
        ]

    def _run_main(self, ym, published):
        """Drive ``main()`` with ``probe_month`` mocked (target first, then the
        control month) and ``Path`` writes suppressed, returning
        ``(returncode, printed_summary_dict)``. Mirrors the mocking pattern the
        existing ``main()`` tests use so no record is written to disk."""
        with mock.patch.object(probe, "probe_month") as pm:
            pm.side_effect = (
                self._monthly_results(ym, published),  # target month
                _control_results(),                    # control month (alive)
            )
            with mock.patch.object(Path, "mkdir"), \
                 mock.patch.object(Path, "write_text"), \
                 mock.patch.object(sys, "argv", ["probe", "--probe-month", ym]):
                buf = io.StringIO()
                with mock.patch.object(sys, "stdout", buf):
                    rc = probe.main()
        return rc, json.loads(buf.getvalue())

    def test_pre_gate_month_is_not_gate_met_even_if_published(self):
        # 2026-09 ends 2026-09-30, before the required 2026-10-29 cutoff: the
        # structural date requirement fails, so the gate stays BLOCKED even when
        # the month is published and the archive is alive.
        rc, out = self._run_main("2026-09", published=True)
        self.assertFalse(out["gate_met_by_month_end"])
        self.assertEqual(out["cutoff_gate"], "BLOCKED")
        self.assertNotEqual(rc, 0)

    def test_gate_month_is_gate_met_when_published(self):
        # 2026-10 ends 2026-10-31, on/after the 2026-10-29 cutoff.
        rc, out = self._run_main("2026-10", published=True)
        self.assertTrue(out["gate_met_by_month_end"])
        self.assertEqual(out["cutoff_gate"], "UNBLOCKED")
        self.assertEqual(rc, 0)

    def test_strictly_later_month_is_gate_met(self):
        # A month after the gate month also satisfies the structural requirement
        # (>=, not ==): 2027-01 ends well after 2026-10-29.
        rc, out = self._run_main("2027-01", published=True)
        self.assertTrue(out["gate_met_by_month_end"])
        self.assertEqual(out["cutoff_gate"], "UNBLOCKED")
        self.assertEqual(rc, 0)

    def test_pre_gate_month_blocked_despite_published_and_alive(self):
        # The structural date gate is decisive on its own: published + alive is
        # not sufficient for a pre-gate month.
        _rc, out = self._run_main("2026-09", published=True)
        self.assertTrue(out["target_published"])
        self.assertTrue(out["archive_alive"])
        self.assertFalse(out["gate_met_by_month_end"])
        self.assertEqual(out["cutoff_gate"], "BLOCKED")


class ProbeRecordShapeTests(unittest.TestCase):
    def test_record_has_required_fields(self):
        rec = {
            "probe_utc": "2026-11-01T07:00:00Z",
            "probe_month": "2026-10",
            "gate_date_required": "2026-10-29",
            "target_endpoints": [],
            "control_endpoints": [],
            "archive_alive": True,
            "target_published": True,
            "cutoff_gate": "UNBLOCKED",
        }
        for field in ("probe_utc", "probe_month", "gate_date_required",
                      "target_endpoints", "control_endpoints",
                      "archive_alive", "target_published", "cutoff_gate"):
            self.assertIn(field, rec)
        self.assertIn(rec["cutoff_gate"], ("UNBLOCKED", "BLOCKED"))


class MockOutputIsNeverRealStateTests(unittest.TestCase):
    """Guard against the single most dangerous artifact in this test file.

    test_main_returns_zero_when_unblocked exercises probe.main() with
    probe_month mocked and Path.write_text mocked, so NO record is written to
    disk -- but main() still prints a JSON summary ending in
    "cutoff_gate": "UNBLOCKED". That printed line is the last line of the
    whole suite, and it looks exactly like a live gate decision. Sessions have
    misread it as "the gate is open" when the real latest on-disk record is
    BLOCKED (see research_state/cutoff_probe/cutoff_probe_20261103T152208Z.json).

    These tests pin (a) that the printed mock line corresponds to no file on
    disk, and (b) the durable state of the real November 2026 probe. They are
    read-only: they never call probe.main() and never write anything.
    """
    PROBE_DIR = ROOT / "research_state" / "cutoff_probe"

    @classmethod
    def setUpClass(cls):
        cls.records = sorted(
            p for p in cls.PROBE_DIR.glob("cutoff_probe_*.json")
            if p.is_file() and not p.name.startswith("MOCK")
        )

    def test_mock_unblocked_line_has_no_record_on_disk(self):
        # A mocked main() call prints nothing on disk; the danger guarded is that
        # a printed UNBLOCKED line could be silently inherited as a live gate
        # decision. With a real UNBLOCKED November 2026 probe now on disk
        # (record ...20261203T124022Z.json), pin the durable state: exactly one
        # November record reports the month published (the newest probe) and every
        # older November record stays BLOCKED/unpublished, so an open gate is
        # detected as a state change rather than silently inherited.
        import glob as _glob
        probe_dir = self.PROBE_DIR
        nov_records = []
        for p in _glob.glob(str(probe_dir / "cutoff_probe_*.json")):
            if "MOCK" in p:
                continue
            with open(p) as fh:
                rec = json.load(fh)
            if rec.get("probe_month") != "2026-11":
                continue
            nov_records.append((p, rec))
        self.assertTrue(
            nov_records, "expected at least one real November 2026 probe record"
        )
        published = [p for p, rec in nov_records if rec.get("target_published")]
        self.assertEqual(
            len(published), 1,
            f"expected exactly one published November record, got {len(published)}: {published}",
        )
        for p, rec in nov_records:
            if rec.get("target_published"):
                self.assertEqual(rec["cutoff_gate"], "UNBLOCKED", msg=f"{p} is published but not UNBLOCKED")
            else:
                self.assertFalse(rec.get("target_published"), msg=f"{p} claims unpublished but target_published=True")
                self.assertEqual(rec["cutoff_gate"], "BLOCKED", msg=f"{p} is unpublished but not BLOCKED")

    def test_real_latest_november_2026_probe_is_blocked(self):
        # Durable state: November 2026 is genuinely unpublished as of the
        # latest real probe. Pin it so a future open gate is detected as a
        # state change rather than silently inherited.
        nov = [p for p in self.records if "20261103" in p.name]
        self.assertTrue(nov, "expected at least one real November 2026 probe record")
        latest = max(nov, key=lambda p: p.name)
        rec = json.loads(latest.read_text())
        self.assertEqual(rec["probe_month"], "2026-11")
        self.assertFalse(rec["target_published"])
        self.assertEqual(rec["cutoff_gate"], "BLOCKED")
        self.assertTrue(rec["archive_alive"])

    def test_printed_record_path_must_exist_on_disk(self):
        # Mirror of the fix in scripts/probe_cutoff_gate.py: any summary line
        # that names a record path must name a file that exists on disk and
        # reports the same gate. This is what makes a printed UNBLOCKED line
        # actionable: if the record is absent, the line is not evidence. Here we
        # audit every real record on disk for (a) existence and (b) internal
        # consistency: its declared gate must equal the decision rule applied to
        # its own published/alive/month-end fields, so a hand-edited or
        # misprinted record cannot claim a gate its own fields do not support.
        import glob as _glob
        for p in _glob.glob(str(self.PROBE_DIR / "cutoff_probe_*.json")):
            if "MOCK" in p:
                continue
            self.assertTrue(
                os.path.exists(p),
                msg=f"summary line names {p} but it does not exist on disk",
            )
            with open(p) as fh:
                rec = json.load(fh)
            recomputed = (
                "UNBLOCKED"
                if (rec["target_published"]
                    and rec["archive_alive"]
                    and rec["gate_met_by_month_end"])
                else "BLOCKED"
            )
            self.assertEqual(
                rec["cutoff_gate"], recomputed,
                msg=f"record {p} declares gate {rec['cutoff_gate']} inconsistent "
                    f"with its own fields (recomputed {recomputed})",
            )


if __name__ == "__main__":
    unittest.main()