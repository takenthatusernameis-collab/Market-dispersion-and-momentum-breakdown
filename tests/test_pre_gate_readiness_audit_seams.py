"""Hermetic seam tests for scripts/pre_gate_readiness_audit.py.

Exercises the pure seams (sha256_file, git_blob_sha256, probe_census,
compile_ok) and the full ``audit_readiness`` function against a synthetic
fixture tree built under a temporary directory, with no network access and no
reads of committed artifacts beyond the module import. ``git_blob_sha256`` is
patched to resolve against the fixture tree so the suite never depends on a
live git checkout; the committed-disk test covers the real ``HEAD:`` resolution.

Read-only, stdlib-only: no numpy/pandas import, no writes outside temporary
directories. The default-output isolation test proves ``main`` never writes
into the pinned integrity_audit/ directory.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "scripts" / "pre_gate_readiness_audit.py"

spec = importlib.util.spec_from_file_location("pre_gate_readiness_audit", SPEC_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

GATE_SRC = 'GATE_DATE = "2026-10-29"\nCONTROL_MONTH = "2026-09"\n'
EVAL_SRC = (
    "MIN_ASSETS_DECILES = 20\n"
    "ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05\n"
    "import alpha_spending\n"
    'freeze_record["sequential_alpha_rule"] = spend.rule\n'
    'STATE_RULE = {"dispersion_state_rule": "trailing_window_outer_deciles"}\n'
)
FROZEN_LABELS = ["canonical", "h10_fresh", "grid_result_ledger", "grid v3 config", "frontier"]
SRC_RELS = [
    "scripts/probe_cutoff_gate.py",
    "scripts/eval_forward_block.py",
    "scripts/alpha_spending.py",
]
ART_REL = "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003"


def _write_probe_census(probe_dir: Path) -> None:
    """Create the exact 415-file census the audit pins (271 Oct / 50 pub, 144 Nov / 0)."""
    probe_dir.mkdir(parents=True, exist_ok=True)
    specs = [("2026-10", 271, 50), ("2026-11", 144, 0)]
    idx = 0
    for month, count, published in specs:
        for i in range(count):
            idx += 1
            rec = {
                "probe_month": month,
                "target_published": i < published,
                "probe_utc": "2026-11-30T00:21:29Z",
            }
            name = ("cutoff_probe_20261130T095903Z.json" if idx == 415
                    else f"cutoff_probe_{idx:04d}.json")
            (probe_dir / name).write_text(json.dumps(rec))


def _build_tree(td: Path) -> dict:
    root = Path(td)
    frozen, expected_frozen = {}, {}
    for label in FROZEN_LABELS:
        rel = f"frozen/{label.replace(' ', '_')}.json"
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{"x": 1}\n')
        frozen[label] = rel
        expected_frozen[label] = mod.sha256_file(p)

    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "probe_cutoff_gate.py").write_text(GATE_SRC)
    (root / "scripts" / "eval_forward_block.py").write_text(EVAL_SRC)
    (root / "scripts" / "alpha_spending.py").write_text("x = 1\n")
    expected_src = {rel: mod.sha256_file(root / rel) for rel in SRC_RELS}

    state = root / "research_state"
    _write_probe_census(state / "cutoff_probe")
    (state / "hypothesis_registry.json").write_text('{"next_sequence_number": 57}\n')

    art = root / ART_REL
    ia = art / "integrity_audit"
    ia.mkdir(parents=True, exist_ok=True)
    for i in range(30):
        (ia / f"audit_{i:02d}.json").write_text("{}")
    pre = art / "preregistrations"
    pre.mkdir(parents=True, exist_ok=True)
    for i in range(20):
        (pre / f"prereg_{i:02d}.md").write_text("# prereg\n")

    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "test_ok.py").write_text("def f():\n    return 1\n")

    return {
        "root": root,
        "state": state,
        "art": art,
        "out_dir": state / "pre_gate_readiness_audit_20261129",
        "frozen": frozen,
        "expected_frozen": expected_frozen,
        "expected_src": expected_src,
    }


class HelperSeamTests(unittest.TestCase):
    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            p.write_bytes(b"hello")
            self.assertEqual(mod.sha256_file(p), hashlib.sha256(b"hello").hexdigest())

    def test_probe_census_recomputes_from_disk(self):
        with tempfile.TemporaryDirectory() as td:
            probe = Path(td) / "cutoff_probe"
            _write_probe_census(probe)
            with patch.object(mod, "STATE", Path(td)):
                census = mod.probe_census()
            self.assertEqual(census["total_real"], 415)
            self.assertEqual(census["months"], {"2026-10": (271, 50), "2026-11": (144, 0)})
            self.assertTrue(census["newest"].startswith("cutoff_probe_"))

    def test_compile_ok_flags_a_syntax_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "scripts").mkdir()
            (root / "tests").mkdir()
            (root / "scripts" / "bad.py").write_text("def (:\n")
            with patch.object(mod, "ROOT", root):
                ok, failures = mod.compile_ok()
            self.assertFalse(ok)
            self.assertTrue(any("bad.py" in f for f in failures))

    def test_compile_ok_passes_clean_tree(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "scripts").mkdir()
            (root / "tests").mkdir()
            (root / "scripts" / "good.py").write_text("x = 1\n")
            with patch.object(mod, "ROOT", root):
                ok, failures = mod.compile_ok()
            self.assertTrue(ok)
            self.assertEqual(failures, [])


class AuditReadinessFixtureTests(unittest.TestCase):
    def _run(self, td, mutate=None):
        tree = _build_tree(td)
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
        with patch.multiple(mod, **patches):
            with patch.object(mod, "git_blob_sha256",
                              lambda rel: mod.sha256_file(tree["root"] / rel)):
                return mod.audit_readiness()

    def test_synthetic_tree_is_ready(self):
        with tempfile.TemporaryDirectory() as td:
            res = self._run(td)
        self.assertEqual(res["verdict"], "READY")
        self.assertEqual(res["checks_failed"], 0)
        self.assertEqual(res["checks_total"], 12)
        self.assertIn(res["pre_gate_readiness"],
                      {"READY_PENDING_GATE", "READY_GATE_REACHED"})
        self.assertEqual(res["network_io"], "none")
        self.assertFalse(res["confirmatory_claim_allowed"])
        self.assertEqual(res["frozen_artifacts_modified"], [])

    def test_wrong_expected_frozen_hash_flips_to_not_ready(self):
        def mutate(patches, tree):
            patches["EXPECTED_FROZEN"]["canonical"] = "0" * 64
        with tempfile.TemporaryDirectory() as td:
            res = self._run(td, mutate=mutate)
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("five_frozen_hashes_match_disk_and_git_blob", failed)

    def test_wrong_git_blob_flips_to_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            tree = _build_tree(td)
            patches = {
                "ROOT": tree["root"], "STATE": tree["state"], "ART": tree["art"],
                "OUT_DIR": tree["out_dir"], "FROZEN": tree["frozen"],
                "EXPECTED_FROZEN": dict(tree["expected_frozen"]),
                "EXPECTED_SRC": dict(tree["expected_src"]),
                "PROBE_GATE_REL": "scripts/probe_cutoff_gate.py",
                "EVAL_REL": "scripts/eval_forward_block.py",
            }
            with patch.multiple(mod, **patches):
                with patch.object(mod, "git_blob_sha256", lambda rel: "0" * 64):
                    res = mod.audit_readiness()
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("load_bearing_sources_match_git_blob", failed)

    def test_wrong_probe_census_flips_to_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            tree = _build_tree(td)
            patches = {
                "ROOT": tree["root"], "STATE": tree["state"], "ART": tree["art"],
                "OUT_DIR": tree["out_dir"], "FROZEN": tree["frozen"],
                "EXPECTED_FROZEN": dict(tree["expected_frozen"]),
                "EXPECTED_SRC": dict(tree["expected_src"]),
                "PROBE_GATE_REL": "scripts/probe_cutoff_gate.py",
                "EVAL_REL": "scripts/eval_forward_block.py",
            }
            drifted = {"total_real": 1, "months": {"2026-11": (127, 5)}, "newest": "x.json"}
            with patch.multiple(mod, **patches):
                with patch.object(mod, "git_blob_sha256",
                                  lambda rel: mod.sha256_file(tree["root"] / rel)):
                    with patch.object(mod, "probe_census", lambda: drifted):
                        res = mod.audit_readiness()
        self.assertEqual(res["verdict"], "NOT_READY")
        failed = {c["check"] for c in res["checks"] if not c["passed"]}
        self.assertIn("probe_census_matches_disk", failed)
        self.assertIn("november_2026_not_published", failed)

    def test_main_never_writes_into_integrity_audit(self):
        with tempfile.TemporaryDirectory() as td:
            tree = _build_tree(td)
            patches = {
                "ROOT": tree["root"], "STATE": tree["state"], "ART": tree["art"],
                "OUT_DIR": tree["out_dir"], "FROZEN": tree["frozen"],
                "EXPECTED_FROZEN": dict(tree["expected_frozen"]),
                "EXPECTED_SRC": dict(tree["expected_src"]),
                "PROBE_GATE_REL": "scripts/probe_cutoff_gate.py",
                "EVAL_REL": "scripts/eval_forward_block.py",
            }
            with patch.multiple(mod, **patches):
                with patch.object(mod, "git_blob_sha256",
                                  lambda rel: mod.sha256_file(tree["root"] / rel)):
                    rc = mod.main()
            self.assertEqual(rc, 0)
            self.assertTrue(any(tree["out_dir"].glob("pre_gate_readiness_audit_*.json")))
            self.assertEqual(list((tree["art"] / "integrity_audit").glob("*.json")).__len__(), 30)


if __name__ == "__main__":
    unittest.main()