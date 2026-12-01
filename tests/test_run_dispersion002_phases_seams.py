"""Hermetic seam tests for scripts/run_dispersion002_phases.py.

No frozen artifact is touched: the module-level ``OUT_DIR`` and ``CONFIG_PATH``
are redirected to a temporary tree for every test, and one test asserts the real
DISPERSION-002 ``experiment_setup.json`` is byte-for-byte unchanged after a run.

The script is the DISPERSION-002 initialization entry point. It had no direct
test references before this file. Covers the deterministic ``main()`` path:
setup-file fields, ``data/panels`` directory creation, config read, byte-for-byte
idempotency, the missing-config error branch and hermeticity against the real
frozen artifact tree.
"""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "scripts" / "run_dispersion002_phases.py"
spec = importlib.util.spec_from_file_location("run_dispersion002_phases", SPEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

REAL_SETUP = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-002" / "experiment_setup.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RunDispersion002PhasesMainTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.out_dir = self.tmp / "artifacts" / "DISPERSION-002"
        self.cfg_path = self.tmp / "config.json"
        self.cfg_path.write_text(json.dumps({"schema_version": "1.0", "experiment_id": "HARMONY-CRYPTO-EDGE-004-DISPERSION-002"}))
        self._out_patch = mock.patch.object(mod, "OUT_DIR", self.out_dir)
        self._cfg_patch = mock.patch.object(mod, "CONFIG_PATH", self.cfg_path)
        self._out_patch.start()
        self._cfg_patch.start()

    def tearDown(self):
        self._cfg_patch.stop()
        self._out_patch.stop()
        self._tmp.cleanup()

    def test_main_writes_setup_with_expected_fields(self):
        mod.main()
        setup_path = self.out_dir / "experiment_setup.json"
        self.assertTrue(setup_path.is_file())
        setup = json.loads(setup_path.read_text())
        self.assertEqual(setup["experiment_id"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-002")
        self.assertEqual(setup["status"], "initialized")
        self.assertEqual(setup["based_on"], "HARMONY-CRYPTO-EDGE-004-DISPERSION-001")
        self.assertEqual(setup["created_utc"], "2026-10-23T10:30:00Z")
        self.assertEqual(setup["config"], str(self.cfg_path))
        self.assertEqual(
            setup["controls"],
            {
                "free_data_only": True,
                "point_in_time_universe": True,
                "no_lookahead": True,
                "chronological_oos": True,
            },
        )

    def test_main_creates_data_panels_subdir(self):
        mod.main()
        self.assertTrue((self.out_dir / "data" / "panels").is_dir())

    def test_main_is_byte_for_byte_idempotent(self):
        mod.main()
        first = (self.out_dir / "experiment_setup.json").read_bytes()
        mod.main()
        second = (self.out_dir / "experiment_setup.json").read_bytes()
        self.assertEqual(first, second)

    def test_main_missing_config_raises_and_still_creates_out_dir(self):
        self.cfg_path.unlink()
        with self.assertRaises(FileNotFoundError):
            mod.main()
        self.assertTrue(self.out_dir.is_dir())
        self.assertFalse((self.out_dir / "experiment_setup.json").exists())

    def test_main_does_not_touch_real_frozen_artifact(self):
        self.assertTrue(REAL_SETUP.is_file())
        before = _sha256(REAL_SETUP)
        mod.main()
        after = _sha256(REAL_SETUP)
        self.assertEqual(before, after)
        self.assertEqual(
            json.loads(REAL_SETUP.read_text())["experiment_id"],
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-002",
        )


if __name__ == "__main__":
    unittest.main()