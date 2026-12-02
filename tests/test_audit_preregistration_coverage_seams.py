"""Hermetic seam tests for scripts/audit_preregistration_coverage.py.

No frozen artifact is touched: the module-level ``ROOT`` / ``AUDIT_DIR`` /
``PREREQ_DIR`` / ``F1_INTEGRITY_AUDIT_DIRS`` / ``F1_PREREG_DIRS`` are redirected
to a temporary tree for every test, and one test asserts the real DISP-003
preregistration tree is byte-for-byte unchanged after a run.

The script is the single-source-of-truth guard: every integrity-audit JSON under
``integrity_audit/`` must name a preregistration that exists on disk and every
preregistration must be covered by at least one audit. It had no direct test
references before this file. Covers the pure helpers (``_normalize_id``,
``resolve_prereq_for_audit``, ``_find_prereq``), the ``audit()`` orchestration
(clean / missing-prereq / addendum / additive / uncovered / F1-frozen /
unreadable branches) and the ``main()`` CLI (exit codes, ``--out``,
``--no-f1-frozen-coverage``).
"""
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "audit_preregistration_coverage.py"
spec = importlib.util.spec_from_file_location("audit_preregistration_coverage", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

EXP = mod.EXP
REAL_PREREG_DIR = ROOT / "artifacts" / EXP / "preregistrations"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _TempTreeMixin:
    """Redirect every module path constant at a synthetic experiment tree."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.audit_dir = self.tmp / "artifacts" / EXP / "integrity_audit"
        self.prereg_dir = self.tmp / "artifacts" / EXP / "preregistrations"
        self.audit_dir.mkdir(parents=True)
        self.prereg_dir.mkdir(parents=True)
        self._patches = [
            mock.patch.object(mod, "ROOT", self.tmp),
            mock.patch.object(mod, "AUDIT_DIR", self.audit_dir),
            mock.patch.object(mod, "PREREQ_DIR", self.prereg_dir),
            mock.patch.object(mod, "F1_INTEGRITY_AUDIT_DIRS", []),
            mock.patch.object(mod, "F1_PREREG_DIRS", []),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()

    def write_audit(self, name, obj):
        (self.audit_dir / name).write_text(json.dumps(obj), encoding="utf-8")

    def write_prereg(self, name):
        (self.prereg_dir / name).write_text("# prereg\n", encoding="utf-8")


class NormalizeIdTests(unittest.TestCase):
    def test_strips_md_extension_and_lowercases(self):
        self.assertEqual(mod._normalize_id("H004V106_FOO_v1.md"), "h004v106_foo")

    def test_strips_trailing_date_suffix(self):
        self.assertEqual(
            mod._normalize_id(
                "H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_20261029"
            ),
            "h004v106_forward_block_temporal_stability",
        )

    def test_date_and_vn_audit_forms_normalize_to_same(self):
        a = mod._normalize_id(
            "H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_20261029"
        )
        b = mod._normalize_id(
            "H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_v1.md"
        )
        self.assertEqual(a, b)

    def test_strips_vn_and_audit_tokens(self):
        self.assertEqual(mod._normalize_id("FOO_BAR_AUDIT_v2"), "foo_bar")

    def test_plain_id_keeps_dashes_and_digits(self):
        self.assertEqual(
            mod._normalize_id("DISP-003-F1SENS-002"), "disp-003-f1sens-002"
        )


class ResolvePrereqForAuditTests(unittest.TestCase):
    def test_direct_preregistration_field_wins(self):
        d = {"preregistration": "FOO_v1.md", "audit_id": "BAR"}
        self.assertEqual(mod.resolve_prereq_for_audit(d, []), "FOO_v1.md")

    def test_alias_maps_audit_id_to_prereq_filename(self):
        d = {"audit_id": "DISP-003-SOURCECOV-001"}
        self.assertEqual(
            mod.resolve_prereq_for_audit(d, []),
            "SOURCE_COVERAGE_GAP_AUDIT_v1.md",
        )

    def test_alias_with_none_value_returns_none(self):
        d = {"audit_id": "H004V106_FORWARD_BLOCK_OVERLAP_AWARE_AUDIT_20261102"}
        self.assertIsNone(mod.resolve_prereq_for_audit(d, []))

    def test_id_match_against_prereq_names(self):
        names = ["H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_v1.md"]
        d = {"audit_id": "H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_20261029"}
        self.assertEqual(
            mod.resolve_prereq_for_audit(d, names),
            "H004V106_FORWARD_BLOCK_TEMPORAL_STABILITY_AUDIT_v1.md",
        )

    def test_no_match_returns_none(self):
        d = {"audit_id": "UNKNOWN_AUDIT_20260101"}
        self.assertIsNone(mod.resolve_prereq_for_audit(d, ["OTHER_v1.md"]))

    def test_empty_dict_returns_none(self):
        self.assertIsNone(mod.resolve_prereq_for_audit({}, ["X_v1.md"]))


class FindPrereqTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_absolute_path_found(self):
        f = self.tmp / "abs.md"
        f.write_text("x", encoding="utf-8")
        self.assertEqual(mod._find_prereq(str(f), []), f)

    def test_absolute_path_missing_returns_none(self):
        self.assertIsNone(mod._find_prereq(str(self.tmp / "nope.md"), []))

    def test_artifacts_prefix_resolved_against_root(self):
        art = self.tmp / "artifacts" / "X"
        art.mkdir(parents=True)
        f = art / "p.md"
        f.write_text("x", encoding="utf-8")
        with mock.patch.object(mod, "ROOT", self.tmp):
            self.assertEqual(mod._find_prereq("artifacts/X/p.md", []), f)

    def test_search_dir_lookup(self):
        d = self.tmp / "preregs"
        d.mkdir()
        f = d / "r.md"
        f.write_text("x", encoding="utf-8")
        self.assertEqual(mod._find_prereq("r.md", [d]), f)

    def test_search_dir_miss_returns_none(self):
        d = self.tmp / "preregs"
        d.mkdir()
        self.assertIsNone(mod._find_prereq("missing.md", [d]))


class AuditOrchestrationTests(_TempTreeMixin, unittest.TestCase):
    def test_clean_tree_passes_and_marks_covered(self):
        self.write_prereg("P_v1.md")
        self.write_audit("a1.json", {"audit_id": "A1", "preregistration": "P_v1.md"})
        res = mod.audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["audits_scanned"], 1)
        self.assertEqual(res["audits_missing_prereq"], [])
        self.assertEqual(res["preregistrations_uncovered_by_any_audit"], [])
        self.assertEqual(res["preregistrations_on_disk"], ["P_v1.md"])

    def test_missing_prereq_fails(self):
        self.write_audit("a1.json", {"audit_id": "A1", "preregistration": "GONE_v1.md"})
        res = mod.audit()
        self.assertFalse(res["pass"])
        self.assertIn("a1.json", res["audits_missing_prereq"])

    def test_addendum_needs_no_prereq_and_passes(self):
        name = sorted(mod.ADDENDA)[0]
        self.write_audit(name, {"addendum_id": "ADD"})
        res = mod.audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["audits_missing_prereq"], [])
        addenda_rows = [r for r in res["rows"] if r["audit"] == name]
        self.assertEqual(len(addenda_rows), 1)
        self.assertIsNone(addenda_rows[0]["preregistration"])

    def test_additive_computation_without_prereq_is_not_missing(self):
        # resolve -> None (no field, no alias, no id match) is an additive
        # computation on the sealed block, not a missing prereq.
        self.write_audit("a1.json", {"audit_id": "TOTALLY_UNKNOWN_20260101"})
        res = mod.audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["audits_missing_prereq"], [])
        row = next(r for r in res["rows"] if r["audit"] == "a1.json")
        self.assertTrue(row["exists"])
        self.assertIsNone(row["preregistration"])

    def test_uncovered_prereg_fails(self):
        self.write_prereg("ORPHAN_v1.md")
        res = mod.audit()
        self.assertFalse(res["pass"])
        self.assertIn("ORPHAN_v1.md", res["preregistrations_uncovered_by_any_audit"])

    def test_alias_resolution_covers_prereg(self):
        self.write_prereg("SOURCE_COVERAGE_GAP_AUDIT_v1.md")
        self.write_audit("a1.json", {"audit_id": "DISP-003-SOURCECOV-001"})
        res = mod.audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["preregistrations_uncovered_by_any_audit"], [])

    def test_unreadable_audit_json_is_recorded_and_fails(self):
        (self.audit_dir / "broken.json").write_text("{not json", encoding="utf-8")
        res = mod.audit()
        self.assertFalse(res["pass"])
        self.assertIn("broken.json", res["audits_missing_prereq"])
        row = next(r for r in res["rows"] if r["audit"] == "broken.json")
        self.assertIn("unreadable", row["error"])

    def test_f1_frozen_audit_and_prereg_are_scanned(self):
        f1_audit = self.tmp / "artifacts" / "F1X" / "integrity_audit"
        f1_prereg = self.tmp / "artifacts" / "F1X" / "preregistrations"
        f1_audit.mkdir(parents=True)
        f1_prereg.mkdir(parents=True)
        (f1_prereg / "F1P_v1.md").write_text("# p\n", encoding="utf-8")
        (f1_audit / "f1a.json").write_text(
            json.dumps({"audit_id": "F1A", "preregistration": "F1P_v1.md"}),
            encoding="utf-8",
        )
        res = mod.audit(
            f1_integrity_audit_dirs=[f1_audit], f1_prereg_dirs=[f1_prereg]
        )
        self.assertTrue(res["pass"])
        self.assertEqual(res["f1_audit_files_scanned"], 1)
        f1_row = next(r for r in res["rows"] if r["audit"] == "f1a.json")
        self.assertTrue(f1_row["frozen_record"])
        self.assertTrue(f1_row["exists"])


class MainCliTests(_TempTreeMixin, unittest.TestCase):
    def _run_main(self, argv):
        with mock.patch.object(sys, "argv", ["audit_preregistration_coverage"] + argv):
            return mod.main()

    def test_main_writes_out_and_returns_zero_on_pass(self):
        self.write_prereg("P_v1.md")
        self.write_audit("a1.json", {"audit_id": "A1", "preregistration": "P_v1.md"})
        rc = self._run_main(["--out", "research_state/cov.json"])
        self.assertEqual(rc, 0)
        out = self.tmp / "research_state" / "cov.json"
        self.assertTrue(out.is_file())
        self.assertTrue(json.loads(out.read_text())["pass"])

    def test_main_returns_one_on_failure(self):
        self.write_audit("a1.json", {"audit_id": "A1", "preregistration": "GONE_v1.md"})
        rc = self._run_main(["--out", "research_state/cov.json"])
        self.assertEqual(rc, 1)

    def test_no_f1_frozen_coverage_flag_disables_f1_scan(self):
        # A real-looking F1 dir that would fail if scanned; the flag must skip it.
        f1_audit = self.tmp / "artifacts" / "F1X" / "integrity_audit"
        f1_audit.mkdir(parents=True)
        (f1_audit / "f1a.json").write_text(
            json.dumps({"audit_id": "F1A", "preregistration": "MISSING_v1.md"}),
            encoding="utf-8",
        )
        rc = self._run_main(
            ["--out", "research_state/cov.json", "--no-f1-frozen-coverage"]
        )
        self.assertEqual(rc, 0)
        res = json.loads((self.tmp / "research_state" / "cov.json").read_text())
        self.assertEqual(res["f1_audit_files_scanned"], 0)


class RealTreeUntouchedTests(unittest.TestCase):
    def test_real_prereg_tree_byte_for_byte_unchanged(self):
        self.assertTrue(REAL_PREREG_DIR.is_dir())
        sample = sorted(REAL_PREREG_DIR.glob("*.md"))
        self.assertTrue(sample, "expected real preregistration docs on disk")
        before = {p.name: _sha256(p) for p in sample}
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            audit_dir = tmp / "artifacts" / EXP / "integrity_audit"
            prereg_dir = tmp / "artifacts" / EXP / "preregistrations"
            audit_dir.mkdir(parents=True)
            prereg_dir.mkdir(parents=True)
            with mock.patch.object(mod, "ROOT", tmp), \
                 mock.patch.object(mod, "AUDIT_DIR", audit_dir), \
                 mock.patch.object(mod, "PREREQ_DIR", prereg_dir), \
                 mock.patch.object(mod, "F1_INTEGRITY_AUDIT_DIRS", []), \
                 mock.patch.object(mod, "F1_PREREG_DIRS", []):
                mod.audit()
        after = {p.name: _sha256(p) for p in sample}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()