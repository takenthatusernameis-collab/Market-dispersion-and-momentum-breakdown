"""Hermetic seam/branch tests for scripts/audit_integrity_audit_references.py.

No frozen artifact is touched: the module-level ``ROOT`` / ``STATE_DIR`` /
``FROZEN`` / ``F1_INTEGRITY_AUDIT_DIRS`` constants (and, where a test needs a
deterministic git-HEAD answer, ``git_head_sha256``) are redirected to a
temporary tree for every test, and one test asserts the real DISP-003
integrity_audit tree is byte-for-byte unchanged after a run.

The two committed modules (``test_integrity_audit_reference_consistency.py`` and
``..._committed.py``) only exercise the real-tree happy path. This module closes
the branch gap: ``audit_one`` error/INFO severities (JSON parse error, missing
referenced artifact, FROZEN/GIT-HEAD hash mismatch, recorded-hash mismatch,
ID/filename loose mismatch, frozen_record stale pointer), the ``run_audit``
orchestration (injected dirs, missing dir, frozen-drift CRITICAL, fixed
timestamp) and the ``main()`` CLI (``--out``, ``--no-f1-frozen-integrity-audits``,
exit codes).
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
SPEC = ROOT / "scripts" / "audit_integrity_audit_references.py"
spec = importlib.util.spec_from_file_location("integrity_audit_ref_seams", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

EXP = mod.EXP
REAL_AUDIT_DIR = ROOT / "artifacts" / EXP / "integrity_audit"


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class _TempTreeMixin:
    """Redirect every module path constant at a synthetic tree."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.audit_dir = self.tmp / "artifacts" / EXP / "integrity_audit"
        self.audit_dir.mkdir(parents=True)
        self.state_dir = self.tmp / "research_state"
        self.state_dir.mkdir(parents=True)
        self._patches = [
            mock.patch.object(mod, "ROOT", self.tmp),
            mock.patch.object(mod, "STATE_DIR", self.state_dir),
            mock.patch.object(mod, "AUDIT_DIR", self.audit_dir),
            mock.patch.object(mod, "FROZEN", {}),
            mock.patch.object(mod, "F1_INTEGRITY_AUDIT_DIRS", []),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()

    def write_json(self, name, obj):
        p = self.audit_dir / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return p

    def write_raw(self, name, text):
        p = self.audit_dir / name
        p.write_text(text, encoding="utf-8")
        return p


class AuditOneBranchTests(_TempTreeMixin, unittest.TestCase):
    def test_clean_json_is_ok(self):
        p = self.write_json("clean.json", {"note": "no pointers"})
        row = mod.audit_one(p)
        self.assertTrue(row["parse_ok"])
        self.assertEqual(row["severity"], "OK")
        self.assertEqual(row["findings"], [])
        self.assertEqual(row["references"], [])
        self.assertFalse(row["frozen_record"])

    def test_parse_error_is_critical(self):
        p = self.write_raw("broken.json", "{not valid json")
        row = mod.audit_one(p)
        self.assertFalse(row["parse_ok"])
        self.assertEqual(row["severity"], "CRITICAL")
        self.assertTrue(any("JSON parse error" in f for f in row["findings"]))

    def test_missing_referenced_artifact_is_error(self):
        missing = "artifacts/does/not/exist.json"
        p = self.write_json("ref.json", {"audited_artifact": missing})
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "ERROR")
        self.assertTrue(any("missing referenced artifact" in f for f in row["findings"]))
        self.assertFalse(row["references"][0]["exists"])

    def test_existing_referenced_artifact_ok(self):
        target = self.tmp / "target.json"
        target.write_text("{}", encoding="utf-8")
        rel = str(target.relative_to(self.tmp))
        p = self.write_json("ref.json", {"audited_artifact": rel})
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "OK")
        self.assertTrue(row["references"][0]["exists"])
        self.assertTrue(row["references"][0]["matches_git_head"])

    def test_frozen_hash_mismatch_is_critical(self):
        rel = "artifacts/frozen.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("hello", encoding="utf-8")
        with mock.patch.object(mod, "FROZEN", {rel: "0" * 64}):
            p = self.write_json("ref.json", {"canonical_artifact": rel})
            row = mod.audit_one(p)
        self.assertEqual(row["severity"], "CRITICAL")
        self.assertTrue(any("FROZEN HASH MISMATCH" in f for f in row["findings"]))
        self.assertFalse(row["references"][0]["matches_frozen"])

    def test_frozen_hash_match_ok(self):
        rel = "artifacts/frozen.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        body = b"canonical"
        (self.tmp / rel).write_bytes(body)
        with mock.patch.object(mod, "FROZEN", {rel: _sha256_bytes(body)}):
            p = self.write_json("ref.json", {"canonical_artifact": rel})
            row = mod.audit_one(p)
        self.assertEqual(row["severity"], "OK")
        self.assertTrue(row["references"][0]["matches_frozen"])

    def test_git_head_mismatch_is_critical(self):
        rel = "artifacts/tracked.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("disk", encoding="utf-8")
        with mock.patch.object(mod, "git_head_sha256", lambda r: "1" * 64):
            p = self.write_json("ref.json", {"audited_artifact": rel})
            row = mod.audit_one(p)
        self.assertEqual(row["severity"], "CRITICAL")
        self.assertTrue(any("GIT HEAD HASH MISMATCH" in f for f in row["findings"]))
        self.assertFalse(row["references"][0]["matches_git_head"])

    def test_recorded_hash_mismatch_is_error(self):
        rel = "artifacts/rec.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("body", encoding="utf-8")
        p = self.write_json(
            "ref.json", {"audited_artifact": rel, "artifact_sha256": "a" * 64}
        )
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "ERROR")
        self.assertTrue(any("recorded hash mismatch" in f for f in row["findings"]))
        self.assertFalse(row["recorded_hash_checks"][0]["match"])

    def test_recorded_hash_match_ok(self):
        rel = "artifacts/rec.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        body = b"body-bytes"
        (self.tmp / rel).write_bytes(body)
        p = self.write_json(
            "ref.json",
            {"audited_artifact": rel, "artifact_sha256": _sha256_bytes(body)},
        )
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "OK")
        self.assertTrue(row["recorded_hash_checks"][0]["match"])

    def test_non_hex_recorded_hash_ignored(self):
        rel = "artifacts/rec.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("x", encoding="utf-8")
        p = self.write_json(
            "ref.json", {"audited_artifact": rel, "artifact_sha256": "not-a-hash"}
        )
        row = mod.audit_one(p)
        self.assertEqual(row["recorded_hash_checks"], [])
        self.assertEqual(row["severity"], "OK")

    def test_id_filename_loose_mismatch_is_info(self):
        p = self.write_json("mismatch.json", {"audit_id": "COMPLETELY-DIFFERENT-ID"})
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "INFO")
        self.assertTrue(any("ID/filename loose mismatch" in f for f in row["findings"]))

    def test_id_filename_match_ok(self):
        p = self.write_json("INTEGRITY_AUDIT_XYZ.json", {"audit_id": "INTEGRITY_AUDIT_XYZ"})
        row = mod.audit_one(p)
        self.assertEqual(row["severity"], "OK")
        self.assertTrue(all(c["loose_match"] for c in row["id_consistency"]))

    def test_frozen_record_stale_pointer_is_info_not_error(self):
        missing = "artifacts/gone.json"
        p = self.write_json("ref.json", {"audited_artifact": missing})
        row = mod.audit_one(p, frozen_record=True)
        self.assertTrue(row["frozen_record"])
        self.assertEqual(row["severity"], "INFO")
        self.assertTrue(any("frozen_record_stale_pointer" in f for f in row["findings"]))
        self.assertFalse(any("missing referenced artifact" in f for f in row["findings"]))

    def test_frozen_record_clean_is_ok(self):
        p = self.write_json("clean.json", {"note": "x"})
        row = mod.audit_one(p, frozen_record=True)
        self.assertEqual(row["severity"], "OK")


class RunAuditOrchestrationTests(_TempTreeMixin, unittest.TestCase):
    def test_scans_injected_main_and_f1_dirs(self):
        self.write_json("a.json", {"note": "a"})
        self.write_json("b.json", {"note": "b"})
        f1 = self.tmp / "f1"
        f1.mkdir()
        (f1 / "f1a.json").write_text(json.dumps({"note": "f1"}), encoding="utf-8")
        res = mod.run_audit(f1_integrity_audit_dirs=[f1], timestamp_utc="2026-01-01T00:00:00Z")
        self.assertEqual(res["main_integrity_audit_files_scanned"], 2)
        self.assertEqual(res["frozen_integrity_audit_files_scanned"], 1)
        self.assertEqual(res["files_scanned"], 3)
        self.assertEqual(res["timestamp_utc"], "2026-01-01T00:00:00Z")
        self.assertTrue(res["pass"])

    def test_missing_audit_dir_yields_empty_pass(self):
        missing = self.tmp / "nope"
        res = mod.run_audit(audit_dir=missing, f1_integrity_audit_dirs=[])
        self.assertEqual(res["files_scanned"], 0)
        self.assertEqual(res["main_integrity_audit_files_scanned"], 0)
        self.assertTrue(res["pass"])

    def test_frozen_drift_is_critical(self):
        rel = "artifacts/frozen.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("tampered", encoding="utf-8")
        self.write_json("a.json", {"note": "a"})
        with mock.patch.object(mod, "FROZEN", {rel: "b" * 64}):
            res = mod.run_audit(f1_integrity_audit_dirs=[])
        self.assertFalse(res["pass"])
        self.assertIn(f"FROZEN_DRIFT:{rel}", res["critical"])

    def test_frozen_git_head_drift_is_critical(self):
        rel = "artifacts/frozen.json"
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text("disk", encoding="utf-8")
        expected = "c" * 64
        with mock.patch.object(mod, "FROZEN", {rel: expected}), \
                mock.patch.object(mod, "git_head_sha256", lambda r: expected):
            res = mod.run_audit(f1_integrity_audit_dirs=[])
        self.assertFalse(res["pass"])
        self.assertIn(f"GIT_HEAD_DRIFT:{rel}", res["critical"])
        by_path = {c["path"]: c for c in res["frozen_git_head_checks"]}
        self.assertTrue(by_path[rel]["git_head_drift"])

    def test_error_row_flips_pass_false(self):
        self.write_json("ref.json", {"audited_artifact": "artifacts/missing.json"})
        res = mod.run_audit(f1_integrity_audit_dirs=[])
        self.assertFalse(res["pass"])
        self.assertTrue(res["errors"])

    def test_f1_frozen_scan_can_be_disabled(self):
        self.write_json("a.json", {"note": "a"})
        f1 = self.tmp / "f1"
        f1.mkdir()
        (f1 / "f1a.json").write_text(json.dumps({"note": "f1"}), encoding="utf-8")
        res = mod.run_audit(f1_integrity_audit_dirs=[])
        self.assertEqual(res["frozen_integrity_audit_files_scanned"], 0)
        self.assertFalse(any(r.get("frozen_record") for r in res["rows"]))


class MainCliTests(_TempTreeMixin, unittest.TestCase):
    def _run_main(self, argv):
        with mock.patch.object(sys, "argv", ["audit_integrity_audit_references.py"] + argv):
            return mod.main()

    def test_main_writes_out_and_returns_zero(self):
        self.write_json("a.json", {"note": "a"})
        out = self.tmp / "out.json"
        rc = self._run_main(["--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue(out.is_file())
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["audit_id"], "INTEGRITY_AUDIT_REFERENCE_CONSISTENCY")
        self.assertTrue(data["pass"])
        self.assertEqual(data["main_integrity_audit_files_scanned"], 1)

    def test_main_no_f1_flag_disables_frozen_scan(self):
        self.write_json("a.json", {"note": "a"})
        f1 = self.tmp / "f1"
        f1.mkdir()
        (f1 / "f1a.json").write_text(json.dumps({"note": "f1"}), encoding="utf-8")
        with mock.patch.object(mod, "F1_INTEGRITY_AUDIT_DIRS", [f1]):
            out = self.tmp / "out.json"
            rc = self._run_main(["--out", str(out), "--no-f1-frozen-integrity-audits"])
        self.assertEqual(rc, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["frozen_integrity_audit_files_scanned"], 0)

    def test_main_returns_one_on_failure(self):
        self.write_json("ref.json", {"audited_artifact": "artifacts/missing.json"})
        out = self.tmp / "out.json"
        rc = self._run_main(["--out", str(out)])
        self.assertEqual(rc, 1)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertFalse(data["pass"])

    def test_main_relative_out_resolved_against_root(self):
        self.write_json("a.json", {"note": "a"})
        rc = self._run_main(["--out", "nested/out.json"])
        self.assertEqual(rc, 0)
        self.assertTrue((self.tmp / "nested" / "out.json").is_file())


class RealTreeUnchangedTests(unittest.TestCase):
    def test_real_integrity_audit_tree_unchanged(self):
        """A run against the real tree must not mutate any committed audit JSON."""
        before = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(REAL_AUDIT_DIR.glob("*.json"))
            if p.is_file()
        }
        res = mod.run_audit()
        after = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(REAL_AUDIT_DIR.glob("*.json"))
            if p.is_file()
        }
        self.assertEqual(before, after)
        self.assertGreaterEqual(res["main_integrity_audit_files_scanned"], 14)


if __name__ == "__main__":
    unittest.main()