#!/usr/bin/env python3
r"""DISP-003 record_test_claim.py source-integrity audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file):

  estimand
    Document, on committed sources, that ``scripts/record_test_claim.py`` --
    the single writer of the verified test-suite claim
    (``research_state/latest_verified_test_claim``) and of the machine-readable
    snapshot ``research_state/verified_test_claim_claim_snapshot.json`` -- has
    not been silently edited (its working-tree bytes equal the committed git
    blob) and that its snapshot path, manifest path, claim format, suite
    command, input-directory set, "snapshot only written on a passing suite"
    rule and credential-free local-I/O surface match the predeclared contract
    the durable-state guards rely on.

    None of the five pinned frozen-artifact hashes covers
    ``scripts/record_test_claim.py``: the canonical block hash pins the
    *outcome* artifact, not the *code* that maintains the verified-test-claim
    narrative. A silent edit to the writer (for example changing the snapshot
    path, weakening the claim format, dropping the "snapshot only written on
    pass" guard, or writing into a different manifest field) would therefore be
    invisible to the frozen-hash guards and could silently corrupt the durable
    claim the guards quote. This audit closes that single-source-of-truth gap.

  code-level checks
    - ``scripts/record_test_claim.py`` on disk is byte-identical to its
      committed git blob ``HEAD:scripts/record_test_claim.py``.
    - ``SNAPSHOT_PATH = STATE / "verified_test_claim_claim_snapshot.json"``.
    - ``MANIFEST_PATH = STATE / "run_manifest.json"``.
    - ``CLAIM_FORMAT = re.compile(r"^(\d+)/(\d+)/(\d+)$")``.
    - ``suite = "python3 -m unittest discover -s tests"``.
    - ``INPUT_DIRS = ("tests", "scripts")`` with discovery prefix ``"test"``.
    - The snapshot is written only when the suite passes (exit 0); a failing
      suite can never be recorded as a verified claim.
    - The HTTP/request surface carries no credential-bearing header token
      (authorization/bearer/api-key/apikey/x-api/secret/password/token) -- the
      script is local file I/O plus a local subprocess running the unittest
      suite; no network.
    - Pure stdlib (hashlib/json/re/subprocess/sys/pathlib/time); no numpy/pandas
      import (source parsed as text); no network imports.

  hard non-claims
    EXPLORATORY_ONLY. Does NOT re-probe probe_month=2026-11, does NOT execute
    Option A, does NOT modify the frozen block or any confirmatory constant,
    does NOT relax 30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile
    state rule or alpha_k = 0.05/(k*(k+1)), does NOT validate, replace or
    unlock any confirmatory track. No new hypothesis allocated (registry
    next_sequence_number remains 57). Writes only under
    ``research_state/record_test_claim_source_integrity_20261129/`` (never the
    pinned integrity_audit/ directory). Does not write the committed
    research_state/run_manifest.json itself (the audit only reads it for the
    git-blob comparison via `git show`).

Pure stdlib; subprocess calls out to ``git show HEAD:<path>`` only to resolve
the committed blob. No network; no numpy/pandas import (source is parsed as
text).

Usage:
    python3 scripts/record_test_claim_source_integrity_audit.py [--output-dir DIR]
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = ROOT / "scripts" / "record_test_claim.py"
SRC_REL = "scripts/record_test_claim.py"
OUT_DIR = ROOT / "research_state" / "record_test_claim_source_integrity_20261129"

# Committed blob sha256 of scripts/record_test_claim.py (independent ground
# truth from `git show HEAD:scripts/record_test_claim.py`, kept as a literal
# here so a change to the module constant alone cannot satisfy the committed
# pin test).
EXPECTED_SRC_SHA256 = (
    "b845a6deda30bf3d5ea825e2f9887f23e879bd23b3d76ef7bf423b07e7fc6f55"
)
EXPECTED_SNAPSHOT_FILE = "verified_test_claim_claim_snapshot.json"
EXPECTED_MANIFEST_FILE = "run_manifest.json"
EXPECTED_STATE_DIR = "research_state"
EXPECTED_CLAIM_FORMAT = r"^(\d+)/(\d+)/(\d+)$"
EXPECTED_SUITE_COMMAND = "python3 -m unittest discover -s tests"
EXPECTED_INPUT_DIRS = ("tests", "scripts")
EXPECTED_DISCOVERY_PREFIX = "test"
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_RECORD_TEST_CLAIM_SOURCE_INTEGRITY"
HYPOTHESIS_ID = "H5"

FORBIDDEN_HEADER_TOKENS = (
    "authorization",
    "bearer",
    "api-key",
    "apikey",
    "x-api",
    "secret",
    "password",
    "token",
)

TOL = 1e-9


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git_blob_sha256(rel_path: str) -> str:
    """sha256 of the committed blob ``HEAD:<rel_path>`` (git ground truth)."""
    proc = subprocess.run(
        ["git", "show", f"HEAD:{rel_path}"],
        cwd=ROOT,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git show HEAD:{rel_path} failed: {proc.stderr.decode(errors='replace')}"
        )
    return hashlib.sha256(proc.stdout).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_equal(name, expected, actual, results):
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": expected == actual,
    })


def check_true(name, expected, actual, results):
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": bool(actual) is expected,
    })


def parse_quoted_state_path(source: str, key: str):
    """Return the quoted path segment of ``key = STATE / "..."``."""
    m = re.search(
        rf'{re.escape(key)}\s*=\s*STATE\s*/\s*"([^"]+)"', source
    )
    return m.group(1) if m else None


def parse_claim_format(source: str):
    m = re.search(
        r'CLAIM_FORMAT\s*=\s*re\.compile\(r"([^"]+)"\)', source
    )
    return m.group(1) if m else None


def parse_suite_command(source: str):
    m = re.search(
        r'suite\s*=\s*"([^"]+)"', source
    )
    return m.group(1) if m else None


def parse_input_dirs(source: str):
    m = re.search(
        r'INPUT_DIRS\s*=\s*\(([^)]+)\)', source
    )
    if not m:
        return None
    body = m.group(1)
    items = re.findall(r'"([^"]+)"', body)
    return tuple(items)


def parse_discovery_prefix(source: str):
    m = re.search(
        r'TEST_DISCOVERY_PREFIX\s*=\s*"([^"]+)"', source
    )
    return m.group(1) if m else None


def snapshot_only_written_on_pass(source: str):
    return {
        "snapshot_not_written_on_fail": 'snapshot NOT written' in source,
        "pass_gate": 'if proc.returncode != 0 or not ok or failures:' in source,
    }


def forbidden_header_tokens(source: str):
    low = source.lower()
    return {tok: (tok in low) for tok in FORBIDDEN_HEADER_TOKENS}


def audit_source_integrity() -> dict:
    results: list[dict] = []
    source = SRC_PATH.read_text(encoding="utf-8")

    disk_sha = sha256_file(SRC_PATH)
    git_sha = git_blob_sha256(SRC_REL)

    check_true("script_file_exists", True, SRC_PATH.exists(), results)

    check_equal("disk_sha256_matches_expected_blob",
                EXPECTED_SRC_SHA256, disk_sha, results)
    check_equal("disk_sha256_matches_git_blob", git_sha, disk_sha, results)

    snapshot_file = parse_quoted_state_path(source, "SNAPSHOT_PATH")
    manifest_file = parse_quoted_state_path(source, "MANIFEST_PATH")
    check_equal("snapshot_path_is_verified_test_claim_claim_snapshot_json",
                EXPECTED_SNAPSHOT_FILE, snapshot_file, results)
    check_equal("manifest_path_is_run_manifest_json",
                EXPECTED_MANIFEST_FILE, manifest_file, results)

    claim_format = parse_claim_format(source)
    check_equal("claim_format_is_run_run_failures",
                EXPECTED_CLAIM_FORMAT, claim_format, results)

    suite_command = parse_suite_command(source)
    check_equal("suite_command_is_unittest_discover",
                EXPECTED_SUITE_COMMAND, suite_command, results)

    input_dirs = parse_input_dirs(source)
    check_equal("input_dirs_are_tests_and_scripts",
                EXPECTED_INPUT_DIRS, input_dirs, results)

    discovery_prefix = parse_discovery_prefix(source)
    check_equal("discovery_prefix_is_test",
                EXPECTED_DISCOVERY_PREFIX, discovery_prefix, results)

    sop = snapshot_only_written_on_pass(source)
    check_true("snapshot_only_written_on_passing_suite", True,
               sop["snapshot_not_written_on_fail"] and sop["pass_gate"], results)
    results[-1]["detail"] = sop

    tokens = forbidden_header_tokens(source)
    check_true("no_credential_header_tokens", True, not any(tokens.values()), results)
    results[-1]["detail"] = {
        "forbidden_header_tokens_present": tokens,
    }

    out_dir_not_under_integrity_audit = (
        "integrity_audit" not in str(OUT_DIR)
    )
    check_true("audit_writes_outside_integrity_audit", True,
               out_dir_not_under_integrity_audit, results)

    stdlib_only = (
        "import numpy" not in source and "import pandas" not in source
    )
    check_true("stdlib_only_no_numpy_pandas_import", True, stdlib_only, results)

    no_network = (
        "urllib" not in source and "requests" not in source
        and "http.client" not in source and "socket" not in source
    )
    check_true("no_network_imports", True, no_network, results)

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"

    findings = [{
        "id": "record_test_claim_source_integrity",
        "detail": (
            "scripts/record_test_claim.py on disk is byte-identical to its "
            f"committed git blob (sha256 {disk_sha}); no silent edit to the "
            "verified-test-claim writer is present. SNAPSHOT_PATH pins "
            f"{EXPECTED_STATE_DIR}/{EXPECTED_SNAPSHOT_FILE}; MANIFEST_PATH pins "
            f"{EXPECTED_STATE_DIR}/{EXPECTED_MANIFEST_FILE}; CLAIM_FORMAT pins "
            f"{EXPECTED_CLAIM_FORMAT}; the suite command is "
            f"{EXPECTED_SUITE_COMMAND}; INPUT_DIRS is {EXPECTED_INPUT_DIRS} with "
            f"discovery prefix {EXPECTED_DISCOVERY_PREFIX}; the snapshot is "
            "written only when the suite passes; the source carries no "
            "credential-bearing header token; it uses only stdlib "
            "(hashlib/json/re/subprocess/sys/pathlib/time), performs local file "
            "I/O plus a local subprocess running the unittest suite (no "
            "network), and writes its artifact outside the pinned "
            "integrity_audit/ directory."
        ),
        "disk_sha256": disk_sha,
        "git_blob_sha256": git_sha,
        "snapshot_file": snapshot_file,
        "manifest_file": manifest_file,
        "claim_format": claim_format,
        "suite_command": suite_command,
        "input_dirs": input_dirs,
        "discovery_prefix": discovery_prefix,
        "snapshot_only_written_on_pass": sop,
        "forbidden_header_tokens_present": tokens,
    }]

    return {
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "audit_id": AUDIT_ID,
        "verdict": verdict,
        "audited_artifact": SRC_REL,
        "source_sha256": disk_sha,
        "committed_blob_sha256": EXPECTED_SRC_SHA256,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "snapshot_file": snapshot_file,
        "manifest_file": manifest_file,
        "claim_format": claim_format,
        "suite_command": suite_command,
        "input_dirs": input_dirs,
        "discovery_prefix": discovery_prefix,
        "snapshot_only_written_on_pass": sop,
        "forbidden_header_tokens_present": tokens,
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/record_test_claim_source_integrity_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that scripts/record_test_claim.py is byte-identical to "
            "its committed git blob and that its snapshot path, manifest path, "
            "claim format, suite command, input-directory set, discovery "
            "prefix, snapshot-only-on-pass rule and credential-free local-I/O "
            "surface match the predeclared contract. This is a source-integrity "
            "cross-check on committed sources and does not validate, replace or "
            "unlock any confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: pins the "
            "record_test_claim source to its committed blob and re-derives "
            "its verified-test-claim contract. Does not change any frozen "
            "artifact, the frozen H10 preregistration or the 2026-11-30 gate. "
            "No new hypothesis allocated (next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_source_integrity()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_record_test_claim_source_integrity_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"[record-test-claim-source-integrity] verdict={result['verdict']} "
        f"checks={result['checks_passed']}/{result['checks_total']} "
        f"-> {out_path}"
    )
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
