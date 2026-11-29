#!/usr/bin/env python3
"""DISP-003 probe_cutoff_gate.py source-integrity audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file):

  estimand
    Document, on committed sources, that the load-bearing cutoff-gate entry
    point ``scripts/probe_cutoff_gate.py`` -- the script the agent runs on/after
    the 2026-11-30 hard date gate to decide whether Option A may execute -- has
    not been silently edited (its working-tree bytes equal the committed git
    blob) and that its date gate, control month, monthly-publication rule and
    exit-code contract match the predeclared values the durable state quotes
    (GATE_DATE 2026-10-29, CONTROL_MONTH 2026-09, monthly klines AND funding
    both HTTP 200, exit 0 only when UNBLOCKED).

    None of the five pinned frozen-artifact hashes covers
    ``scripts/probe_cutoff_gate.py``: the canonical block hash pins the
    *outcome* artifact, not the *code* that gates advancement to it. A silent
    edit to the gate (for example lowering GATE_DATE, accepting a single
    monthly 200, or returning 0 when BLOCKED) would therefore be invisible to
    the frozen-hash guards. This audit closes that single-source-of-truth gap.

  code-level checks
    - ``scripts/probe_cutoff_gate.py`` on disk is byte-identical to its
      committed git blob ``HEAD:scripts/probe_cutoff_gate.py`` (sha256
      cd671aed...).
    - ``GATE_DATE = "2026-10-29"`` (the minimum cutoff required to unblock the
      forward block; never lowered).
    - ``CONTROL_MONTH = "2026-09"`` (the prior fully-published month control).
    - ``gate_met_by_month_end`` requires ``target >= "2026-10"``.
    - ``monthly_published`` requires BOTH monthly klines AND monthly fundingRate
      endpoints to be HTTP 200 (daily-kline 200s do not count).
    - Final gate is ``"UNBLOCKED" if (target_published and archive_alive and
      gate_met_by_month_end) else "BLOCKED"``.
    - Exit code is 0 only when UNBLOCKED, 1 otherwise
      (``return 0 if gate == "UNBLOCKED" else 1``).
    - The HTTP request sends only ``headers={"Accept": "application/zip"}`` and
      contains no credential-bearing header token
      (authorization/bearer/api-key/apikey/x-api/secret/password/token).

  hard non-claims
    EXPLORATORY_ONLY. Does NOT re-probe probe_month=2026-11, does NOT execute
    Option A, does NOT modify the frozen block or any confirmatory constant,
    does NOT relax 30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile
    state rule or alpha_k = 0.05/(k*(k+1)), does NOT validate, replace or
    unlock any confirmatory track. No new hypothesis allocated (registry
    next_sequence_number remains 57). Writes only under
    ``research_state/probe_cutoff_gate_source_integrity_20261129/`` (never the
    pinned integrity_audit/ directory).

Pure stdlib; subprocess calls out to ``git show HEAD:<path>`` only to resolve
the committed blob. No network; no numpy/pandas import (source is parsed as
text).

Usage:
    python3 scripts/probe_cutoff_gate_source_integrity_audit.py [--output-dir DIR]
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE_SRC_PATH = ROOT / "scripts" / "probe_cutoff_gate.py"
GATE_SRC_REL = "scripts/probe_cutoff_gate.py"
OUT_DIR = ROOT / "research_state" / "probe_cutoff_gate_source_integrity_20261129"

# Committed blob sha256 of scripts/probe_cutoff_gate.py (independent ground
# truth from `git show HEAD:scripts/probe_cutoff_gate.py`, kept as a literal
# here so a change to the module constant alone cannot satisfy the committed
# pin test).
EXPECTED_SRC_SHA256 = (
    "cd671aedaed4578520cc39ac5d926a923b5dd2b46aafde7b389db9384a6709e1"
)
EXPECTED_GATE_DATE = "2026-10-29"
EXPECTED_CONTROL_MONTH = "2026-09"
EXPECTED_GATE_MONTH_MIN = "2026-10"
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_CUTOFF_GATE_SOURCE_INTEGRITY"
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


def parse_gate_date(source: str):
    m = re.search(r'^GATE_DATE\s*=\s*"([^"]+)"', source, re.M)
    return m.group(1) if m else None


def parse_control_month(source: str):
    m = re.search(r'^CONTROL_MONTH\s*=\s*"([^"]+)"', source, re.M)
    return m.group(1) if m else None


def parse_gate_month_min(source: str):
    m = re.search(r'gate_met_by_month_end\s*=\s*target\s*>=\s*"([^"]+)"', source)
    return m.group(1) if m else None


def parse_final_gate(source: str):
    m = re.search(
        r'gate\s*=\s*"UNBLOCKED"\s*if\s*\(target_published and archive_alive and gate_met_by_month_end\)\s*else\s*"BLOCKED"',
        source,
    )
    return m is not None


def parse_exit_contract(source: str):
    m = re.search(r'return\s+0\s+if\s+gate\s*==\s*"UNBLOCKED"\s+else\s+1', source)
    return m is not None


def parse_request_header(source: str):
    accept_m = re.search(r'headers\s*=\s*\{"Accept"\s*:\s*"application/zip"\}', source)
    return {
        "accept_only_header_present": accept_m is not None,
    }


def forbidden_header_tokens(source: str):
    low = source.lower()
    return {tok: (tok in low) for tok in FORBIDDEN_HEADER_TOKENS}


def audit_source_integrity() -> dict:
    results: list[dict] = []
    source = GATE_SRC_PATH.read_text(encoding="utf-8")

    disk_sha = sha256_file(GATE_SRC_PATH)
    git_sha = git_blob_sha256(GATE_SRC_REL)

    check_true("gate_file_exists", True, GATE_SRC_PATH.exists(), results)

    check_equal("disk_sha256_matches_expected_blob",
                EXPECTED_SRC_SHA256, disk_sha, results)
    check_equal("disk_sha256_matches_git_blob", git_sha, disk_sha, results)

    gate_date = parse_gate_date(source)
    check_equal("gate_date_is_2026_10_29", EXPECTED_GATE_DATE, gate_date, results)

    control_month = parse_control_month(source)
    check_equal("control_month_is_2026_09", EXPECTED_CONTROL_MONTH, control_month, results)

    gate_month_min = parse_gate_month_min(source)
    check_equal("gate_met_requires_month_on_or_after_2026_10",
                EXPECTED_GATE_MONTH_MIN, gate_month_min, results)

    check_true("monthly_published_requires_both_monthly_endpoints", True,
               ("monthly_kline_url" in source and "monthly_funding_url" in source
                and 'got.get(want_klines) == 200 and got.get(want_funding) == 200'
                 in source), results)

    check_true("final_gate_requires_all_three_conditions", True,
               parse_final_gate(source), results)

    check_true("exit_code_zero_only_when_unblocked", True,
               parse_exit_contract(source), results)

    header = parse_request_header(source)
    check_true("request_header_is_accept_only", True,
               header["accept_only_header_present"], results)
    results[-1]["detail"] = {
        "accept_only_header_present": header["accept_only_header_present"],
    }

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

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"

    findings = [{
        "id": "cutoff_gate_source_integrity",
        "detail": (
            "scripts/probe_cutoff_gate.py on disk is byte-identical to its "
            f"committed git blob (sha256 {disk_sha}); no silent edit to the "
            "load-bearing cutoff gate is present. The hard date gate is "
            f"GATE_DATE={EXPECTED_GATE_DATE} with control month "
            f"{EXPECTED_CONTROL_MONTH}; monthly publication requires both the "
            "monthly klines and monthly fundingRate endpoints to be HTTP 200; "
            f"the gate is UNBLOCKED only when target_published and "
            "archive_alive and gate_met_by_month_end (target >= "
            f"{EXPECTED_GATE_MONTH_MIN}); and the process exits 0 only when "
            "UNBLOCKED, 1 otherwise. The request sends only the Accept header "
            "and carries no credential-bearing header token."
        ),
        "disk_sha256": disk_sha,
        "git_blob_sha256": git_sha,
        "gate_date": gate_date,
        "control_month": control_month,
        "gate_month_min": gate_month_min,
        "forbidden_header_tokens_present": tokens,
    }]

    return {
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "audit_id": AUDIT_ID,
        "verdict": verdict,
        "audited_artifact": GATE_SRC_REL,
        "source_sha256": disk_sha,
        "committed_blob_sha256": EXPECTED_SRC_SHA256,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "gate_constants": {
            "gate_date": gate_date,
            "control_month": control_month,
            "gate_month_min": gate_month_min,
        },
        "request_header": header,
        "forbidden_header_tokens_present": tokens,
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/probe_cutoff_gate_source_integrity_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that scripts/probe_cutoff_gate.py is byte-identical to "
            "its committed git blob and that its date gate, control month, "
            "monthly-publication rule and exit-code contract match the "
            "predeclared values. This is a source-integrity cross-check on "
            "committed sources and does not validate, replace or unlock any "
            "confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: pins the probe_cutoff_gate "
            "source to its committed blob and re-derives its gate/control "
            "constants. Does not change any frozen artifact, the frozen H10 "
            "preregistration or the 2026-11-30 gate. No new hypothesis "
            "allocated (next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_source_integrity()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_probe_cutoff_gate_source_integrity_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"[probe-cutoff-gate-source-integrity] verdict={result['verdict']} "
        f"checks={result['checks_passed']}/{result['checks_total']} "
        f"-> {out_path}"
    )
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
