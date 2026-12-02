"""Hermetic seam/branch tests for the H53 wave-B panel normalization
(PANELNORM-WAVEB-001) -- the gaps left by
``tests/test_panel_wave_b_normalization.py``.

These tests close the thin-coverage branches flagged in
``research_state/test_coverage_audit_extended_20261201T130000Z.md`` for the
panel Wave A/B normalization scripts: malformed-archive content re-validation
(non-integer timestamp, wrong field count, float/int parse failure, repeated
``symbol`` row, multiple CSV members), the ``normalize_series`` CONTENT_INVALID
branch, the ``scope_problems`` guard branches, ``index_records`` /
``plan_record_keys`` and every ``main()`` CLI guard branch.

All fixtures are synthetic and hermetic: temp dirs only, no network, no frozen
artifact read or written (module path constants are redirected to a temp tree).
The study is EXPLORATORY_ONLY source-coverage: these tests verify
reconciliation, schema and read-only behaviour -- not an economic claim.
"""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import scripts.panel_wave_b_normalization as norm

ROOT = Path(__file__).resolve().parents[1]


def _zip_bytes(csv_text, member="XUSDT-klines-2023-09.csv", extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member, csv_text)
        if extra:
            for name, text in extra:
                zf.writestr(name, text)
    return buf.getvalue()


def _write_zip(tmp, name, csv_text, member="XUSDT-klines-2023-09.csv"):
    path = Path(tmp) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_zip_bytes(csv_text, member=member))
    return path


def _klines_row(ts, bad=None):
    vals = ["1.0", "1.1", "0.9", "1.05", "10.0", str(ts + 1), "10.0", "2", "5.0", "5.0", "0"]
    if bad is not None:
        vals[bad] = "NOTNUM"
    return f"{ts}," + ",".join(vals)


def _funding_row(ts, bad=None):
    interval, rate = "8", "0.0001"
    if bad == 1:
        interval = "NOTINT"
    if bad == 2:
        rate = "NOTFLOAT"
    return f"{ts},{interval},{rate}"


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ParseArchiveBranchTests(unittest.TestCase):
    """Malformed-archive branches of ``parse_archive`` (outcome-blind)."""

    def _parse(self, tmp, text, kind, member="X-klines-2023-09.csv"):
        path = _write_zip(tmp, "a.zip", text, member=member)
        return norm.parse_archive(path, kind)

    def test_non_integer_timestamp_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = norm.KLINES_HEADER + "\n" + _klines_row(1000).replace("1000,", "NOTTS,", 1) + "\n"
            with self.assertRaises(ValueError):
                self._parse(tmp, text, "klines")

    def test_wrong_row_field_count_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = norm.KLINES_HEADER + "\n1000,1.0,1.1\n"
            with self.assertRaises(ValueError):
                self._parse(tmp, text, "klines")

    def test_klines_float_parse_failure_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = norm.KLINES_HEADER + "\n" + _klines_row(1000, bad=3) + "\n"
            with self.assertRaises(ValueError):
                self._parse(tmp, text, "klines")

    def test_funding_int_parse_failure_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = ",".join(norm.FUNDING_FIELDS) + "\n" + _funding_row(1000, bad=1) + "\n"
            with self.assertRaises(ValueError):
                self._parse(tmp, text, "funding", member="f.csv")

    def test_funding_float_parse_failure_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = ",".join(norm.FUNDING_FIELDS) + "\n" + _funding_row(1000, bad=2) + "\n"
            with self.assertRaises(ValueError):
                self._parse(tmp, text, "funding", member="f.csv")

    def test_repeated_symbol_row_is_skipped_not_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = (
                ",".join(norm.FUNDING_FIELDS)
                + "\nsymbol,8,0.0001\n"
                + _funding_row(1000)
                + "\n"
            )
            header, rows = self._parse(tmp, text, "funding", member="f.csv")
            self.assertEqual(header, norm.FUNDING_FIELDS)
            self.assertEqual([r[0] for r in rows], [1000])

    def test_two_csv_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "two.zip"
            path.write_bytes(
                _zip_bytes(
                    norm.KLINES_HEADER + "\n" + _klines_row(1000) + "\n",
                    member="a.csv",
                    extra=[("b.csv", norm.KLINES_HEADER + "\n" + _klines_row(1000) + "\n")],
                )
            )
            with self.assertRaises(ValueError):
                norm.parse_archive(path, "klines")

    def test_valid_klines_parse_returns_header_and_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            header, rows = self._parse(
                tmp, norm.KLINES_HEADER + "\n" + _klines_row(1000) + "\n", "klines"
            )
            self.assertEqual(header, norm.KLINES_FIELDS)
            self.assertEqual([r[0] for r in rows], [1000])


class NormalizeSeriesContentInvalidTests(unittest.TestCase):
    """The CONTENT_INVALID branch: digest matches but content is malformed."""

    def test_malformed_content_is_reported_not_repaired(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "ark-klines-2023-09.zip"
            path = _write_zip(tmp, rel, "foo,bar\n1,2\n")
            rec = {
                "asset": "ark",
                "kind": "klines",
                "month": "2023-09",
                "archive_path": rel,
                "sha256": _sha(path),
                "http_status": 200,
                "content_ok": True,
                "n_csv_rows": 1,
            }
            result = norm.normalize_series([rec], tmp, "ark", "ARKUSDT", "klines")
            self.assertEqual(result["n_files_bad"], 1)
            self.assertEqual(result["n_files_ok"], 0)
            self.assertEqual(result["bad_files"][0]["status"], "CONTENT_INVALID")
            self.assertEqual(result["n_rows_out"], 0)


class ScopeProblemsBranchTests(unittest.TestCase):
    """The ``scope_problems`` guard branches (each fires its own message)."""

    def _h52(self, records, verdict="WAVEB_ACQUISITION_COMPLETE", hypothesis="H52"):
        return {"verdict": verdict, "hypothesis": hypothesis, "records": records}

    def _rec(self, asset, kind, month):
        return {"asset": asset, "kind": kind, "month": month}

    def _plan(self, months_by_asset, hypothesis="H51"):
        series = []
        for asset, months in months_by_asset.items():
            for kind in norm.KINDS:
                series.append(
                    {
                        "asset": asset,
                        "symbol": f"{asset.upper()}USDT",
                        "kind": kind,
                        "admissible_months": list(months),
                    }
                )
        return {
            "hypothesis": hypothesis,
            "series": series,
            "symbol_map": {a: f"{a.upper()}USDT" for a in months_by_asset},
        }

    def test_wrong_h52_hypothesis_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")], hypothesis="H99")
        problems = norm.scope_problems(h52, self._plan({"ark": ["2023-09"]}), {})
        self.assertTrue(any("h52_hypothesis" in p for p in problems))

    def test_record_count_mismatch_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        problems = norm.scope_problems(h52, self._plan({"ark": ["2023-09"]}), {})
        self.assertTrue(any("record_count" in p for p in problems))

    def test_canonical_pin_mismatch_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        problems = norm.scope_problems(h52, self._plan({"ark": ["2023-09"]}), {})
        self.assertIn("h52_records_canonical_sha256 mismatch", problems)

    def test_wrong_plan_hypothesis_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        plan = self._plan({"ark": ["2023-09"]}, hypothesis="H50")
        problems = norm.scope_problems(h52, plan, {})
        self.assertTrue(any("plan_hypothesis" in p for p in problems))

    def test_planned_asset_set_mismatch_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        problems = norm.scope_problems(h52, self._plan({"ark": ["2023-09"]}), {})
        self.assertTrue(any("planned_asset_set" in p for p in problems))

    def test_planned_files_per_asset_mismatch_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        problems = norm.scope_problems(h52, self._plan({"ark": ["2023-09"]}), {})
        self.assertTrue(any("planned_files" in p for p in problems))

    def test_planned_month_without_h52_record_is_a_scope_problem(self):
        # Plan declares a month the H52 audit has no record for.
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        plan = self._plan({"ark": ["2023-09", "2023-10"]})
        problems = norm.scope_problems(h52, plan, {})
        self.assertTrue(any("planned_months_without_h52_record" in p for p in problems))

    def test_h52_record_outside_plan_is_a_scope_problem(self):
        # H52 carries a record the plan does not declare.
        h52 = self._h52(
            [self._rec("ark", "klines", "2023-09"), self._rec("ark", "klines", "2023-08")]
        )
        plan = self._plan({"ark": ["2023-09"]})
        problems = norm.scope_problems(h52, plan, {})
        self.assertTrue(any("h52_records_outside_plan" in p for p in problems))

    def test_h50_trim_month_disagreement_is_a_scope_problem(self):
        h52 = self._h52([self._rec("ark", "klines", "2023-09")])
        plan = self._plan({"ark": ["2023-09"]})
        h50 = {
            "scope_declaration": {
                "admissible_months_by_asset": {"ark": ["2023-09", "2023-10"]}
            }
        }
        problems = norm.scope_problems(h52, plan, h50)
        self.assertTrue(any("months_disagree_with_h50_trim" in p for p in problems))


class IndexAndKeysTests(unittest.TestCase):
    """``index_records`` and ``plan_record_keys`` (pure helpers)."""

    def test_index_records_maps_asset_kind_month(self):
        h52 = {
            "records": [
                {"asset": "ark", "kind": "klines", "month": "2023-09", "sha256": "a"},
                {"asset": "astr", "kind": "funding", "month": "2023-02", "sha256": "b"},
            ]
        }
        idx = norm.index_records(h52)
        self.assertEqual(idx[("ark", "klines", "2023-09")]["sha256"], "a")
        self.assertEqual(idx[("astr", "funding", "2023-02")]["sha256"], "b")

    def test_plan_record_keys_collects_declared_keys(self):
        scope = {
            "ark": {"klines": ["2023-09"], "funding": ["2023-09"]},
            "astr": {"klines": ["2023-02"], "funding": []},
        }
        keys = norm.plan_record_keys(scope)
        self.assertIn(("ark", "klines", "2023-09"), keys)
        self.assertIn(("ark", "funding", "2023-09"), keys)
        self.assertIn(("astr", "klines", "2023-02"), keys)
        self.assertNotIn(("astr", "funding", "2023-02"), keys)


class FrozenHashesTests(unittest.TestCase):
    def test_frozen_hashes_match(self):
        details = norm.frozen_hashes()
        for name, info in details.items():
            with self.subTest(frozen=name):
                self.assertTrue(info["match"], f"{name} drifted")


class MainCliGuardTests(unittest.TestCase):
    """Every ``main()`` CLI guard branch, hermetic via redirected paths."""

    def _synthetic_inputs(self, tmp):
        h52 = {
            "verdict": "WAVEB_ACQUISITION_COMPLETE",
            "hypothesis": "H52",
            "records": [
                {"asset": "ark", "kind": "klines", "month": "2023-09", "sha256": "0" * 64}
            ],
        }
        plan = {
            "hypothesis": "H51",
            "series": [
                {
                    "asset": "ark",
                    "symbol": "ARKUSDT",
                    "kind": "klines",
                    "admissible_months": ["2023-09"],
                }
            ],
            "symbol_map": {"ark": "ARKUSDT"},
        }
        h52_path = Path(tmp) / "h52.json"
        plan_path = Path(tmp) / "plan.json"
        prereg_path = Path(tmp) / "prereg.md"
        h52_path.write_text(json.dumps(h52))
        plan_path.write_text(json.dumps(plan))
        prereg_path.write_text("# prereg\n")
        return h52_path, plan_path, prereg_path

    def _run_main(self, argv, tmp, h52_path, plan_path, prereg_path):
        patches = {
            "H52_AUDIT": h52_path,
            "H51A_PLAN": plan_path,
            "H50_TRIM": Path(tmp) / "absent_trim.json",
            "PREREG": prereg_path,
            "PANEL_DIR": Path(tmp) / "panels",
            "AUDIT_DIR": Path(tmp) / "audit",
            "CACHE_DIR": Path(tmp) / "cache",
        }
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(norm, name, value))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = norm.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_missing_h52_audit_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            h52, plan, prereg = self._synthetic_inputs(tmp)
            rc, _out, _err = self._run_main(
                [], tmp, Path(tmp) / "nope.json", plan, prereg
            )
            self.assertEqual(rc, 2)

    def test_missing_preregistration_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            h52, plan, _prereg = self._synthetic_inputs(tmp)
            # A prereg path under the real ROOT that does not exist, so the
            # guard's ``PREREG.relative_to(ROOT)`` stays valid while
            # ``PREREG.exists()`` is False.
            missing = ROOT / "_nonexistent_prereg_20261202T101600Z.md"
            self.assertFalse(missing.exists())
            rc, _out, _err = self._run_main([], tmp, h52, plan, missing)
            self.assertEqual(rc, 2)

    def test_plan_mode_returns_0_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            h52, plan, prereg = self._synthetic_inputs(tmp)
            rc, out, _err = self._run_main([], tmp, h52, plan, prereg)
            self.assertEqual(rc, 0)
            self.assertIn("dry run", out)
            self.assertFalse((Path(tmp) / "panels").exists())

    def test_execute_with_pinned_mismatch_returns_1_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            h52, plan, prereg = self._synthetic_inputs(tmp)
            rc, _out, err = self._run_main(
                ["--execute"], tmp, h52, plan, prereg
            )
            self.assertEqual(rc, 1)
            self.assertIn("pinned input digest mismatch", err)
            self.assertFalse((Path(tmp) / "panels").exists())


if __name__ == "__main__":
    unittest.main()