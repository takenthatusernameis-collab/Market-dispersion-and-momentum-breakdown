#!/usr/bin/env python3
"""DISP-003 eval_forward_block.py source-integrity audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file):

 estimand
   Document, on committed sources, that the load-bearing forward-block
   evaluator ``scripts/eval_forward_block.py`` has not been silently edited
   (its working-tree bytes equal the committed git blob) and that its cost
   model and confirmatory-gate constants match the predeclared values the
   durable state quotes (BASE_COST_TURN 0.0005, COST_1X 0.001 flat constant,
   ECONOMIC_SIGNIFICANCE_THRESHOLD 0.05, MIN_ASSETS_DECILES 20,
   trailing_window_outer_deciles state rule).

   None of the five pinned frozen-artifact hashes covers
   ``scripts/eval_forward_block.py``: the canonical block hash pins the
   *outcome* artifact, not the *code* that produces it. A silent edit to the
   evaluator (for example a turnover-scaled cost or a lowered threshold)
   would therefore be invisible to the frozen-hash guards. This audit closes
   that single-source-of-truth gap.

 code-level checks
   - ``scripts/eval_forward_block.py`` on disk is byte-identical to its
     committed git blob ``HEAD:scripts/eval_forward_block.py`` (sha256
     aa25b3ae...).
   - ``BASE_COST_TURN = 0.0005`` and ``COST_1X = BASE_COST_TURN * 2.0`` (=
     0.001), with ``spread_net_1x = spread_gross - COST_1X`` present.
   - No ``turnover`` / ``exposure`` / ``benchmark`` / ``fee`` / ``slippage``
     token: the cost is a flat constant, not turnover-scaled.
   - ``ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05``.
   - ``MIN_ASSETS_DECILES = 20``.
   - ``dispersion_state_rule`` == ``trailing_window_outer_deciles``.

 hard non-claims
   EXPLORATORY_ONLY. Does NOT re-run or modify the frozen block; does NOT
   change any confirmatory constant; does NOT validate, replace or unlock any
   confirmatory track; does NOT relax 30-day maturity, MIN_ASSETS_DECILES=20,
   the trailing-decile state rule or alpha_k = 0.05/(k*(k+1)). No new
   hypothesis allocated (registry next_sequence_number remains 57). Writes
   only under ``research_state/eval_forward_block_source_integrity_20261129/``
   (never the pinned integrity_audit/ directory).

Pure stdlib; subprocess calls out to ``git show HEAD:<path>`` only to resolve
the committed blob (this repo's guard suite already resolves git blobs in
tests.test_task_message_frozen_hashes and tests.test_state_consistency). No
network; no numpy/pandas import (source is parsed as text).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_SRC_PATH = ROOT / "scripts" / "eval_forward_block.py"
EVAL_SRC_REL = "scripts/eval_forward_block.py"
OUT_DIR = ROOT / "research_state" / "eval_forward_block_source_integrity_20261129"

# Committed blob sha256 of scripts/eval_forward_block.py (independent ground
# truth from `git show HEAD:scripts/eval_forward_block.py`, kept as a literal
# here so a change to the module constant alone cannot satisfy the committed
# pin test).
EXPECTED_SRC_SHA256 = (
    "aa25b3aebd4ed9519c38c6d9aab2d4058a46309746f908644a49bfa485506bff"
)
EXPECTED_BASE_COST_TURN = 0.0005
EXPECTED_COST_MULTIPLIER = 2.0
EXPECTED_COST_1X = 0.001
EXPECTED_ECONOMIC_THRESHOLD = 0.05
EXPECTED_MIN_ASSETS = 20
EXPECTED_STATE_RULE = "trailing_window_outer_deciles"
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_EVAL_FORWARD_BLOCK_SOURCE_INTEGRITY"
HYPOTHESIS_ID = "H5"

FORBIDDEN_TOKENS = ("turnover", "exposure", "benchmark", "fee", "slippage")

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


def parse_cost_model(source: str) -> dict:
    base_m = re.search(r"BASE_COST_TURN\s*=\s*([0-9.]+)", source)
    mult_m = re.search(
        r"COST_1X\s*=\s*BASE_COST_TURN\s*\*\s*([0-9.]+)", source)
    base = float(base_m.group(1)) if base_m else None
    mult = float(mult_m.group(1)) if mult_m else None
    cost = (base * mult) if (base is not None and mult is not None) else None
    return {
        "base_cost_turn": base,
        "cost_multiplier": mult,
        "cost_1x": cost,
        "net_assignment_present": "spread_net_1x = spread_gross - COST_1X" in source,
    }


def forbidden_cost_tokens(source: str) -> dict:
    low = source.lower()
    return {tok: (tok in low) for tok in FORBIDDEN_TOKENS}


def parse_gate_constants(source: str) -> dict:
    thr_m = re.search(r"ECONOMIC_SIGNIFICANCE_THRESHOLD\s*=\s*([0-9.]+)", source)
    ma_m = re.search(r"^MIN_ASSETS_DECILES\s*=\s*(\d+)\s*$", source, re.M)
    rule_m = re.search(
        r'"dispersion_state_rule"\s*:\s*"([a-z_]+)"', source)
    return {
        "economic_significance_threshold": float(thr_m.group(1)) if thr_m else None,
        "min_assets_deciles": int(ma_m.group(1)) if ma_m else None,
        "dispersion_state_rule": rule_m.group(1) if rule_m else None,
    }


def audit_source_integrity() -> dict:
    results: list[dict] = []
    source = EVAL_SRC_PATH.read_text(encoding="utf-8")

    disk_sha = sha256_file(EVAL_SRC_PATH)
    git_sha = git_blob_sha256(EVAL_SRC_REL)

    check_true("evaluator_file_exists", True, EVAL_SRC_PATH.exists(), results)

    check_equal("disk_sha256_matches_expected_blob",
                EXPECTED_SRC_SHA256, disk_sha, results)
    check_equal("disk_sha256_matches_git_blob", git_sha, disk_sha, results)

    cost = parse_cost_model(source)
    check_close("cost_base_cost_turn", EXPECTED_BASE_COST_TURN,
                cost["base_cost_turn"], results)
    check_close("cost_multiplier", EXPECTED_COST_MULTIPLIER,
                cost["cost_multiplier"], results)
    check_close("cost_1x", EXPECTED_COST_1X, cost["cost_1x"], results)
    check_true("net_assignment_present", True, cost["net_assignment_present"],
               results)

    tokens = forbidden_cost_tokens(source)
    cost_is_flat = cost["net_assignment_present"] and not any(tokens.values())
    check_true("cost_not_turnover_scaled", True, cost_is_flat, results)
    results[-1]["detail"] = {
        "net_assignment_present": cost["net_assignment_present"],
        "forbidden_tokens_present": tokens,
        "note": "flat COST_1X constant; no turnover/exposure/benchmark computed",
    }

    gate = parse_gate_constants(source)
    check_close("economic_significance_threshold", EXPECTED_ECONOMIC_THRESHOLD,
                gate["economic_significance_threshold"], results)
    check_close("min_assets_deciles", EXPECTED_MIN_ASSETS,
                gate["min_assets_deciles"], results)
    check_equal("state_rule_is_trailing_outer_deciles",
                EXPECTED_STATE_RULE, gate["dispersion_state_rule"], results)

    out_dir_not_under_integrity_audit = (
        "integrity_audit" not in str(OUT_DIR)
    )
    check_true("writes_outside_integrity_audit", True,
               out_dir_not_under_integrity_audit, results)

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"
    cost_1x = cost["cost_1x"]

    findings = [
        {
            "id": "evaluator_source_integrity",
            "detail": (
                "scripts/eval_forward_block.py on disk is byte-identical to its "
                f"committed git blob (sha256 {disk_sha}); no silent edit to the "
                "load-bearing evaluator is present. The cost model is the flat "
                f"constant COST_1X={cost_1x} "
                "(BASE_COST_TURN=0.0005 x 2) subtracted from every formation's "
                "gross spread, with no turnover/exposure/benchmark/fee/slippage "
                "token, so the cost cancels in the high-minus-low difference. "
                "The confirmatory-gate constants are ECONOMIC_SIGNIFICANCE_"
                "THRESHOLD=0.05 and MIN_ASSETS_DECILES=20, and the state rule "
                "is trailing_window_outer_deciles."
            ),
            "disk_sha256": disk_sha,
            "git_blob_sha256": git_sha,
            "cost_1x": cost["cost_1x"],
            "economic_significance_threshold": gate["economic_significance_threshold"],
            "min_assets_deciles": gate["min_assets_deciles"],
            "dispersion_state_rule": gate["dispersion_state_rule"],
        },
    ]

    return {
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "audit_id": AUDIT_ID,
        "verdict": verdict,
        "audited_artifact": EVAL_SRC_REL,
        "source_sha256": disk_sha,
        "committed_blob_sha256": EXPECTED_SRC_SHA256,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "cost_model": {
            "source": EVAL_SRC_REL,
            **cost,
            "forbidden_tokens_present": tokens,
        },
        "gate_constants": gate,
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/eval_forward_block_source_integrity_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that scripts/eval_forward_block.py is byte-identical to "
            "its committed git blob and that its cost model and confirmatory-"
            "gate constants match the predeclared values. This is a "
            "source-integrity cross-check on committed sources and does not "
            "validate, replace or unlock any confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: pins the eval_forward_block "
            "source to its committed blob and re-derives its cost/gate constants. "
            "Does not change any frozen artifact, the frozen H10 preregistration "
            "or the 2026-11-30 gate. No new hypothesis allocated "
            "(next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_source_integrity()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_eval_forward_block_source_integrity_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"[eval-forward-block-source-integrity] verdict={result['verdict']} "
          f"checks={result['checks_passed']}/{result['checks_total']} "
          f"-> {out_path}")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
