"""Hermetic seam tests for scripts/audit_prereg_and_h10_fresh_references.py.

No frozen artifact is touched: the module-level ``ROOT`` / ``PREREG_DIR`` /
``H10_DIR`` / ``FORWARD_BLOCK_DIR`` / ``DISP002_PREREG_DIR`` /
``DISP003_FROZEN_PREREG_DIRS`` / ``STATE_DIR`` / ``FROZEN`` / ``git_head_sha256``
are redirected or stubbed to a temporary tree for every test, and one test
asserts the real DISP-003 preregistration and forward-block trees are
byte-for-byte unchanged after a run.

Covers the pure helpers (``_norm``, ``_path_like``, ``sha256_file``),
``git_head_sha256`` with a mocked subprocess, ``audit_prereg_md`` (clean /
missing-ref / frozen-record-INFO / frozen-hash-mismatch branches),
``audit_forward_block_json`` / ``audit_h10_json`` (clean / missing-artifact /
frozen-hash-mismatch / parse-error / canonical self-check), ``run_audit``
orchestration (counts, pass/fail, frozen-drift checks) and the ``main()`` CLI
(exit codes, ``--out``, ``--include-disp002-preregs``,
``--no-disp003-frozen-preregs``).
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "audit_prereg_and_h10_fresh_references.py"
spec = importlib.util.spec_from_file_location("audit_prereg_and_h10_fresh_references", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

EXP = mod.EXP
REAL_PREREG_DIR = ROOT / "artifacts" / EXP / "preregistrations"
REAL_FORWARD_BLOCK_DIR = ROOT / "artifacts" / EXP / "forward_block"
REAL_H10_DIR = ROOT / "artifacts" / EXP / "forward_block_h10_fresh"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _TempTreeMixin:
    """Redirect every module path constant to a synthetic experiment tree."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.prereg_dir = self.tmp / "artifacts" / EXP / "preregistrations"
        self.h10_dir = self.tmp / "artifacts" / EXP / "forward_block_h10_fresh"
        self.fb_dir = self.tmp / "artifacts" / EXP / "forward_block"
        self.disp002_dir = (
            self.tmp / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-002" / "preregistrations"
        )
        self.state_dir = self.tmp / "research_state"
        for d in (self.prereg_dir, self.h10_dir, self.fb_dir, self.disp002_dir, self.state_dir):
            d.mkdir(parents=True)
        self._patches = [
            mock.patch.object(mod, "ROOT", self.tmp),
            mock.patch.object(mod, "PREREG_DIR", self.prereg_dir),
            mock.patch.object(mod, "H10_DIR", self.h10_dir),
            mock.patch.object(mod, "FORWARD_BLOCK_DIR", self.fb_dir),
            mock.patch.object(mod, "DISP002_PREREG_DIR", self.disp002_dir),
            mock.patch.object(mod, "DISP003_FROZEN_PREREG_DIRS", []),
            mock.patch.object(mod, "STATE_DIR", self.state_dir),
            mock.patch.object(mod, "FROZEN", {}),
            mock.patch.object(mod, "git_head_sha256", return_value=None),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def write_prereg(self, name, text="# prereg\n"):
        (self.prereg_dir / name).write_text(text, encoding="utf-8")

    def write_disp002_prereg(self, name, text="# prereg\n"):
        (self.disp002_dir / name).write_text(text, encoding="utf-8")

    def write_json(self, directory, name, obj):
        (directory / name).write_text(json.dumps(obj), encoding="utf-8")


class NormTests(unittest.TestCase):
    def test_strips_leading_dot_slash(self):
        self.assertEqual(mod._norm("./artifacts/X/y.json"), "artifacts/X/y.json")

    def test_normalizes_backslashes(self):
        self.assertEqual(mod._norm("artifacts\\X\\y.json"), "artifacts/X/y.json")

    def test_returns_string_unchanged_otherwise(self):
        self.assertEqual(mod._norm("artifacts/X/y.json"), "artifacts/X/y.json")


class PathLikeTests(unittest.TestCase):
    def test_artifact_extensions_are_path_like(self):
        self.assertTrue(mod._path_like("artifacts/X/y.json"))
        self.assertTrue(mod._path_like("artifacts/X/y.md"))
        self.assertTrue(mod._path_like("artifacts/X/y.csv"))
        self.assertTrue(mod._path_like("scripts/foo.py"))

    def test_prose_without_slash_or_extension_is_not_path_like(self):
        self.assertFalse(mod._path_like("some free text"))
        self.assertFalse(mod._path_like(""))
        self.assertFalse(mod._path_like("2026-10-31"))
        self.assertFalse(mod._path_like("artifacts/X/y"))


class Sha256FileTests(unittest.TestCase):
    def test_known_content_hashes(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "f.json"
            f.write_text('{"a": 1}', encoding="utf-8")
            expected = hashlib.sha256(b'{"a": 1}').hexdigest()
            self.assertEqual(mod.sha256_file(f), expected)


class GitHeadSha256Tests(unittest.TestCase):
    def test_success_returns_hash_of_git_show_stdout(self):
        content = b"blob content"
        h = hashlib.sha256(content).hexdigest()
        proc = mock.Mock(returncode=0, stdout=content)
        with mock.patch.object(mod.subprocess, "run", return_value=proc):
            self.assertEqual(mod.git_head_sha256("artifacts/X/y.json"), h)

    def test_missing_or_failed_git_show_returns_none(self):
        proc = mock.Mock(returncode=128, stdout=b"")
        with mock.patch.object(mod.subprocess, "run", return_value=proc):
            self.assertIsNone(mod.git_head_sha256("artifacts/X/y.json"))


class AuditPreregMdTests(_TempTreeMixin, unittest.TestCase):
    def test_clean_md_with_existing_ref_passes(self):
        ref = "artifacts/X/y.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        self.write_prereg("P_v1.md", f"see `{ref}`")
        row = mod.audit_prereg_md(self.prereg_dir / "P_v1.md")
        self.assertEqual(row["severity"], "OK")
        self.assertEqual(row["path_refs"], [{"path": ref, "exists": True,
                                             "disk_sha256": _sha256(self.tmp / ref),
                                             "frozen_expected": None,
                                             "matches_frozen": True}])
        self.assertEqual(row["findings"], [])

    def test_missing_ref_is_error(self):
        self.write_prereg("P_v1.md", "see `artifacts/missing.json`")
        row = mod.audit_prereg_md(self.prereg_dir / "P_v1.md")
        self.assertEqual(row["severity"], "ERROR")
        self.assertIn("missing referenced path: artifacts/missing.json", row["findings"])

    def test_frozen_record_missing_ref_is_info_not_error(self):
        self.write_prereg("P_v1.md", "see `artifacts/missing.json`")
        row = mod.audit_prereg_md(self.prereg_dir / "P_v1.md", frozen_record=True)
        self.assertEqual(row["severity"], "INFO")
        self.assertTrue(any("frozen_record_stale_pointer" in f for f in row["findings"]))

    def test_frozen_hash_mismatch_is_critical(self):
        ref = "artifacts/X/y.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        with mock.patch.object(mod, "FROZEN", {ref: "0" * 64}):
            self.write_prereg("P_v1.md", f"see `{ref}`")
            row = mod.audit_prereg_md(self.prereg_dir / "P_v1.md")
            self.assertEqual(row["severity"], "CRITICAL")
            self.assertTrue(any("FROZEN HASH MISMATCH" in f for f in row["findings"]))

    def test_hash_refs_recorded(self):
        self.write_prereg("P_v1.md", "ref " + "a" * 64 + " end")
        row = mod.audit_prereg_md(self.prereg_dir / "P_v1.md")
        self.assertEqual(len(row["hash_refs"]), 1)
        self.assertEqual(row["hash_refs"][0]["sha256"], "a" * 64)


class AuditForwardBlockJsonTests(_TempTreeMixin, unittest.TestCase):
    def test_clean_json_without_refs_passes(self):
        self.write_json(self.fb_dir, "x.json", {"audit_id": "A1"})
        row = mod.audit_forward_block_json(self.fb_dir / "x.json")
        self.assertEqual(row["severity"], "OK")
        self.assertEqual(row["references"], [])

    def test_referenced_existing_artifact_is_ok(self):
        ref = "artifacts/X/y.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        self.write_json(self.fb_dir, "x.json", {"artifact_path": ref})
        row = mod.audit_forward_block_json(self.fb_dir / "x.json")
        self.assertEqual(row["severity"], "OK")
        self.assertTrue(row["references"][0]["exists"])

    def test_referenced_missing_artifact_is_error(self):
        self.write_json(self.fb_dir, "x.json", {"artifact_path": "artifacts/missing.json"})
        row = mod.audit_forward_block_json(self.fb_dir / "x.json")
        self.assertEqual(row["severity"], "ERROR")
        self.assertIn("missing referenced artifact: artifact_path=artifacts/missing.json",
                      row["findings"])

    def test_frozen_hash_mismatch_is_critical(self):
        ref = "artifacts/X/y.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        with mock.patch.object(mod, "FROZEN", {ref: "0" * 64}):
            self.write_json(self.fb_dir, "x.json", {"artifact_path": ref})
            row = mod.audit_forward_block_json(self.fb_dir / "x.json")
            self.assertEqual(row["severity"], "CRITICAL")
            self.assertTrue(any("FROZEN HASH MISMATCH" in f for f in row["findings"]))

    def test_parse_error_is_critical(self):
        (self.fb_dir / "broken.json").write_text("{not json", encoding="utf-8")
        row = mod.audit_forward_block_json(self.fb_dir / "broken.json")
        self.assertEqual(row["severity"], "CRITICAL")
        self.assertTrue(any("JSON parse error" in f for f in row["findings"]))

    def test_canonical_self_check_matches_frozen(self):
        ref = "artifacts/" + EXP + "/forward_block/forward_block_evaluation.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        digest = _sha256(self.tmp / ref)
        with mock.patch.object(mod, "FROZEN", {ref: digest}):
            row = mod.audit_forward_block_json(self.fb_dir / "forward_block_evaluation.json",
                                               kind="forward_block_canonical_json")
            self.assertEqual(row["severity"], "OK")
            self.assertEqual(row["findings"], [])
            self.assertNotIn("FROZEN SELF HASH MISMATCH", " ".join(row["findings"]))

    def test_canonical_self_check_mismatch_is_reported(self):
        ref = "artifacts/" + EXP + "/forward_block/forward_block_evaluation.json"
        (self.tmp / ref).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        with mock.patch.object(mod, "FROZEN", {ref: "0" * 64}):
            row = mod.audit_forward_block_json(self.fb_dir / "forward_block_evaluation.json",
                                               kind="forward_block_canonical_json")
            self.assertTrue(any("FROZEN SELF HASH MISMATCH" in f for f in row["findings"]))

    def test_audit_h10_json_alias(self):
        self.write_json(self.h10_dir, "h.json", {"audit_id": "H1"})
        a = mod.audit_forward_block_json(self.h10_dir / "h.json", kind="h10_fresh_json")
        b = mod.audit_h10_json(self.h10_dir / "h.json")
        self.assertEqual(a, b)


class RunAuditTests(_TempTreeMixin, unittest.TestCase):
    def test_empty_tree_passes_with_zero_counts(self):
        res = mod.run_audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["critical"], [])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["files_scanned"], 0)

    def test_prereg_missing_ref_fails(self):
        self.write_prereg("P_v1.md", "see `artifacts/missing.json`")
        res = mod.run_audit()
        self.assertFalse(res["pass"])
        self.assertGreater(len(res["errors"]), 0)
        self.assertEqual(res["prereg_files_scanned"], 1)

    def test_frozen_drift_puts_path_in_critical(self):
        ref = "artifacts/" + EXP + "/forward_block/forward_block_evaluation.json"
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        with mock.patch.object(mod, "FROZEN", {ref: "0" * 64}):
            res = mod.run_audit()
            self.assertFalse(res["pass"])
            self.assertIn(f"FROZEN_DRIFT:{ref}", res["critical"])

    def test_frozen_match_not_in_critical(self):
        ref = "artifacts/" + EXP + "/forward_block/forward_block_evaluation.json"
        (self.tmp / ref).write_text("{}", encoding="utf-8")
        digest = _sha256(self.tmp / ref)
        with mock.patch.object(mod, "FROZEN", {ref: digest}):
            res = mod.run_audit()
            self.assertTrue(res["pass"])
            self.assertNotIn(f"FROZEN_DRIFT:{ref}", res["critical"])
            check = next(c for c in res["frozen_checks"] if c["path"] == ref)
            self.assertTrue(check["matches_frozen"])

    def test_counts_reflect_scanned_files(self):
        self.write_prereg("P1_v1.md", "# p")
        self.write_json(self.h10_dir, "h1.json", {"audit_id": "H1"})
        self.write_json(self.fb_dir, "f1.json", {"audit_id": "F1"})
        self.write_json(self.fb_dir, "forward_block_evaluation.json", {"audit_id": "CANON"})
        res = mod.run_audit()
        self.assertTrue(res["pass"])
        self.assertEqual(res["prereg_files_scanned"], 1)
        self.assertEqual(res["h10_json_files_scanned"], 1)
        self.assertGreaterEqual(res["forward_block_json_files_scanned"], 1)
        self.assertEqual(res["files_scanned"], 1 + 1 + res["forward_block_json_files_scanned"])


class MainCliTests(_TempTreeMixin, unittest.TestCase):
    def _run_main(self, argv):
        with mock.patch.object(sys, "argv", ["audit_prereg_and_h10_fresh_references"] + argv):
            return mod.main()

    def test_main_writes_out_and_returns_zero_on_pass(self):
        self.write_prereg("P_v1.md", "# p")
        rc = self._run_main(["--out", "research_state/out.json"])
        self.assertEqual(rc, 0)
        out = self.state_dir / "out.json"
        self.assertTrue(out.is_file())
        self.assertTrue(json.loads(out.read_text())["pass"])

    def test_main_returns_one_on_failure(self):
        self.write_prereg("P_v1.md", "see `artifacts/missing.json`")
        rc = self._run_main(["--out", "research_state/out.json"])
        self.assertEqual(rc, 1)

    def test_include_disp002_preregs_scans_disp002_dir(self):
        self.write_disp002_prereg("D_v1.md", "see `artifacts/missing.md`")
        rc = self._run_main(["--out", "research_state/out.json", "--include-disp002-preregs"])
        self.assertEqual(rc, 0)
        out = json.loads((self.state_dir / "out.json").read_text())
        self.assertGreater(out["frozen_prereg_files_scanned"], 0)
        self.assertGreater(len(out["info"]), 0)

    def test_no_disp003_frozen_preregs_flag_is_accepted(self):
        self.write_prereg("P_v1.md", "# p")
        rc = self._run_main(["--out", "research_state/out.json", "--no-disp003-frozen-preregs"])
        self.assertEqual(rc, 0)


class RealTreeUntouchedTests(unittest.TestCase):
    def test_real_prereg_and_forward_block_trees_byte_for_byte_unchanged(self):
        self.assertTrue(REAL_PREREG_DIR.is_dir())
        self.assertTrue(REAL_FORWARD_BLOCK_DIR.is_dir())
        pre = {p.name: _sha256(p) for p in sorted(REAL_PREREG_DIR.glob("*.md"))}
        fb_pre = {p.name: _sha256(p) for p in sorted(REAL_FORWARD_BLOCK_DIR.glob("*.json"))}
        h10_pre = {p.name: _sha256(p) for p in sorted(REAL_H10_DIR.glob("*.json"))} if REAL_H10_DIR.is_dir() else {}
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            prereg_dir = tmp / "artifacts" / EXP / "preregistrations"
            h10_dir = tmp / "artifacts" / EXP / "forward_block_h10_fresh"
            fb_dir = tmp / "artifacts" / EXP / "forward_block"
            for d in (prereg_dir, h10_dir, fb_dir):
                d.mkdir(parents=True)
            with mock.patch.object(mod, "ROOT", tmp), \
                 mock.patch.object(mod, "PREREG_DIR", prereg_dir), \
                 mock.patch.object(mod, "H10_DIR", h10_dir), \
                 mock.patch.object(mod, "FORWARD_BLOCK_DIR", fb_dir), \
                 mock.patch.object(mod, "DISP002_PREREG_DIR", tmp / "disp002"), \
                 mock.patch.object(mod, "DISP003_FROZEN_PREREG_DIRS", []), \
                 mock.patch.object(mod, "STATE_DIR", tmp / "research_state"), \
                 mock.patch.object(mod, "FROZEN", {}), \
                 mock.patch.object(mod, "git_head_sha256", return_value=None):
                mod.run_audit()
        post = {p.name: _sha256(p) for p in sorted(REAL_PREREG_DIR.glob("*.md"))}
        fb_post = {p.name: _sha256(p) for p in sorted(REAL_FORWARD_BLOCK_DIR.glob("*.json"))}
        h10_post = {p.name: _sha256(p) for p in sorted(REAL_H10_DIR.glob("*.json"))} if REAL_H10_DIR.is_dir() else {}
        self.assertEqual(pre, post)
        self.assertEqual(fb_pre, fb_post)
        self.assertEqual(h10_pre, h10_post)


if __name__ == "__main__":
    unittest.main()
