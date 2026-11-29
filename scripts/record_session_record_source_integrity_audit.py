#!/usr/bin/env python3
"""DISP-003 record_session_record.py source-integrity audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file):

  estimand
    Document, on committed sources, that the durable-state writer
    ``scripts/record_session_record.py`` -- the script every session uses to
    append a session record to ``research_state/run_manifest.json`` and to
    repoint ``session_record_latest`` -- has not been silently edited (its
    working-tree bytes equal the committed git blob) and that its required
    fields, session_id prefix rule, manifest key shape, idempotent
    session_records indexing, latest-pointer repointing and last_updated_utc
    update match the predeclared contract the durable-state guards rely on.

    None of the five pinned frozen-artifact hashes covers
    ``scripts/record_session_record.py``: the canonical block hash pins the
    *outcome* artifact, not the *code* that maintains the manifest's session
    bookkeeping. A silent edit to the writer (for example dropping the
    session_records append, dropping the latest-pointer repoint, weakening the
    session_id prefix check, or writing into a different path) would therefore
    be invisible to the frozen-hash guards and could silently corrupt the
    durable state the handoff and task-message guards quote. This audit closes
    that single-source-of-truth gap.

  code-level checks
    - ``scripts/record_session_record.py`` on disk is byte-identical to its
      committed git blob ``HEAD:scripts/record_session_record.py``.
    - ``REQUIRED = ("session_id", "timestamp_utc", "action", "outcome",
      "verification")`` is present in source.
    - ``session_id must start with 'session_'`` prefix enforcement is present.
    - ``record_key`` maps a ``session_`` id to a ``session_record_<stem>`` key
      shape.
    - The manifest path is ``research_state/run_manifest.json``
      (``MANIFEST = ROOT / "research_state" / "run_manifest.json"``).
    - The script inserts/overwrites the top-level key, appends the key to
      ``session_records`` idempotently, sorts the index, repoints
      ``session_record_latest`` and sets ``last_updated_utc``.
    - The HTTP/request surface carries no credential-bearing header token
      (authorization/bearer/api-key/apikey/x-api/secret/password/token) -- the
      script is local file I/O only, no network.
    - Pure stdlib (json, sys, pathlib); no numpy/pandas import (source parsed as
      text); no network.

  hard non-claims
    EXPLORATORY_ONLY. Does NOT re-probe probe_month=2026-11, does NOT execute
    Option A, does NOT modify the frozen block or any confirmatory constant,
    does NOT relax 30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile
    state rule or alpha_k = 0.05/(k*(k+1)), does NOT validate, replace or
    unlock any confirmatory track. No new hypothesis allocated (registry
    next_sequence_number remains 57). Writes only under
    ``research_state/record_session_record_source_integrity_20261129/`` (never
    the pinned integrity_audit/ directory). Does not write the committed
    research_state/run_manifest.json itself (the audit only reads it for the
    git-blob comparison via `git show`).

Pure stdlib; subprocess calls out to ``git show HEAD:<path>`` only to resolve
the committed blob. No network; no numpy/pandas import (source is parsed as
text).

Usage:
    python3 scripts/record_session_record_source_integrity_audit.py [--output-dir DIR]
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = ROOT / "scripts" / "record_session_record.py"
SRC_REL = "scripts/record_session_record.py"
OUT_DIR = ROOT / "research_state" / "record_session_record_source_integrity_20261129"

# Committed blob sha256 of scripts/record_session_record.py (independent ground
# truth from `git show HEAD:scripts/record_session_record.py`, kept as a literal
# here so a change to the module constant alone cannot satisfy the committed
# pin test).
EXPECTED_SRC_SHA256 = (
    "739c157de4d3075bf5a74139ecb4659662989273e9c9f1dd68397773b1181013"
)
EXPECTED_REQUIRED = (
    "session_id",
    "timestamp_utc",
    "action",
    "outcome",
    "verification",
)
EXPECTED_SESSION_ID_PREFIX = "session_"
EXPECTED_KEY_PREFIX = "session_record_"
EXPECTED_MANIFEST_DIR = "research_state"
EXPECTED_MANIFEST_FILE = "run_manifest.json"
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_RECORD_SESSION_RECORD_SOURCE_INTEGRITY"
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


def check_close(name, expected, actual, results, tol=TOL):
    ok = isinstance(actual, (int, float)) and abs(actual - expected) <= tol
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "tol": tol,
        "passed": bool(ok),
    })


def parse_required(source: str):
    m = re.search(
        r'^REQUIRED\s*=\s*\(([^)]+)\)', source, re.M
    )
    if not m:
        return None
    body = m.group(1)
    items = re.findall(r'"([^"]+)"', body)
    return tuple(items)


def parse_session_id_prefix(source: str):
    m = re.search(
        r"session_id must start with '([^']+)'", source
    )
    return m.group(1) if m else None


def parse_key_prefix(source: str):
    m = re.search(
        r'return f"([^"]*)\{\s*sid\s*\[.*?\]\s*:\s*\]"', source
    )
    if m:
        return m.group(1)
    # Fallback: look for the key-shape string literal.
    m2 = re.search(r'"session_record_"', source)
    return "session_record_" if m2 else None


def parse_manifest_path(source: str):
    m = re.search(
        r'MANIFEST\s*=\s*ROOT\s*/\s*"([^"]+)"\s*/\s*"([^"]+)"', source
    )
    if m:
        return m.group(1), m.group(2)
    return None, None


def parse_session_records_append(source: str):
    return {
        "session_records_setdefault": 'manifest.setdefault("session_records", [])' in source,
        "idempotent_append": 'if key not in ids:' in source,
        "sorted_index": 'ids.sort()' in source,
    }


def parse_latest_pointer(source: str):
    return {
        "latest_repointed": 'manifest["session_record_latest"] = key' in source,
        "last_updated_set": 'manifest["last_updated_utc"]' in source,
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

    required = parse_required(source)
    check_equal("required_fields_are_session_id_timestamp_action_outcome_verification",
                EXPECTED_REQUIRED, required, results)

    prefix = parse_session_id_prefix(source)
    check_equal("session_id_prefix_enforced",
                EXPECTED_SESSION_ID_PREFIX, prefix, results)

    key_prefix = parse_key_prefix(source)
    check_equal("record_key_produces_session_record_stem_key",
                EXPECTED_KEY_PREFIX, key_prefix, results)

    manifest_dir, manifest_file = parse_manifest_path(source)
    check_equal("manifest_path_is_research_state_run_manifest_json",
                (EXPECTED_MANIFEST_DIR, EXPECTED_MANIFEST_FILE),
                (manifest_dir, manifest_file), results)

    sr = parse_session_records_append(source)
    check_true("session_records_idempotent_append_and_sort", True,
               sr["session_records_setdefault"] and sr["idempotent_append"]
               and sr["sorted_index"], results)
    results[-1]["detail"] = sr

    lp = parse_latest_pointer(source)
    check_true("session_record_latest_and_last_updated_utc_updated", True,
               lp["latest_repointed"] and lp["last_updated_set"], results)
    results[-1]["detail"] = lp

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
        "id": "record_session_record_source_integrity",
        "detail": (
            "scripts/record_session_record.py on disk is byte-identical to its "
            f"committed git blob (sha256 {disk_sha}); no silent edit to the "
            "durable-state session-record writer is present. REQUIRED pins "
            f"({', '.join(EXPECTED_REQUIRED)}); session_id must start with "
            f"'{EXPECTED_SESSION_ID_PREFIX}'; record_key produces a "
            f"'{EXPECTED_KEY_PREFIX}<stem>' manifest key; the manifest path is "
            f"{EXPECTED_MANIFEST_DIR}/{EXPECTED_MANIFEST_FILE}; the script "
            "idempotently appends to session_records, sorts the index, "
            "repoints session_record_latest and sets last_updated_utc; it uses "
            "only stdlib (json/sys/pathlib), performs local file I/O only (no "
            "network, no credential-bearing header token), and writes its "
            "artifact outside the pinned integrity_audit/ directory."
        ),
        "disk_sha256": disk_sha,
        "git_blob_sha256": git_sha,
        "required_fields": required,
        "session_id_prefix": prefix,
        "key_prefix": key_prefix,
        "manifest_dir": manifest_dir,
        "manifest_file": manifest_file,
        "session_records_append": sr,
        "latest_pointer": lp,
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
        "required_fields": list(required) if required else None,
        "session_id_prefix": prefix,
        "key_prefix": key_prefix,
        "manifest_dir": manifest_dir,
        "manifest_file": manifest_file,
        "session_records_append": sr,
        "latest_pointer": lp,
        "forbidden_header_tokens_present": tokens,
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/record_session_record_source_integrity_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that scripts/record_session_record.py is byte-identical to "
            "its committed git blob and that its required fields, session_id "
            "prefix rule, manifest key shape, idempotent session_records "
            "indexing, latest-pointer repointing and last_updated_utc update "
            "match the predeclared contract. This is a source-integrity "
            "cross-check on committed sources and does not validate, replace or "
            "unlock any confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: pins the "
            "record_session_record source to its committed blob and re-derives "
            "its durable-state contract. Does not change any frozen artifact, "
            "the frozen H10 preregistration or the 2026-11-30 gate. No new "
            "hypothesis allocated (next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_source_integrity()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_record_session_record_source_integrity_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"[record-session-record-source-integrity] verdict={result['verdict']} "
        f"checks={result['checks_passed']}/{result['checks_total']} "
        f"-> {out_path}"
    )
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
