#!/usr/bin/env python3
"""DISP-003 cost-and-accounting-field completeness audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file,
matching the 2026-11-29 funding-attribution and HAC recomputation audits):

 estimand
   Document, on already-inspected development evidence, whether the canonical
   H004V106 sealed forward block satisfies research_protocol.md section 5's
   requirement to "Report gross price return, funding PnL, fees, slippage,
   turnover, exposure, net return and benchmark fields separately", and
   characterise the cost treatment of the headline ``high_low_diff_net_1x``.

 code-level checks
   ``scripts/eval_forward_block.py`` sets ``BASE_COST_TURN = 0.0005`` and
   ``COST_1X = BASE_COST_TURN * 2.0`` (= 0.001) and subtracts that single
   constant from every formation's gross spread
   (``spread_net_1x = spread_gross - COST_1X``). The evaluator contains no
   ``turnover`` / ``exposure`` / ``benchmark`` / ``fee`` / ``slippage`` token,
   i.e. the cost is a flat constant, not a turnover-scaled or exposure-weighted
   charge. This audit pins those facts.

 the finding (cost invariance of the net spread)
   Because the same constant ``COST_1X`` is subtracted from the high-state and
   the low-state spread means, it cancels in the high-minus-low difference:
   ``high_low_diff_net_1x == high_low_diff_gross`` exactly. The reported
   ``+0.6165`` "net" figure is therefore a gross spread; it is NOT evidence that
   the long-short spread survives transaction costs. The predeclared
   economic-significance gate compares ``abs(high_low_diff_net_1x)`` to a fixed
   threshold, so that gate is, in effect, a gross-spread gate.

 separate-field completeness
   The block reports gross and net means/medians but does NOT carry separate
   ``fees`` / ``slippage`` / ``turnover`` / ``exposure`` / ``benchmark`` /
   ``funding_pnl`` fields. Section 5's "report ... separately" is therefore only
   partially satisfied in the artifact. (Funding PnL omission is separately
   documented by DISP-003-FUNDING-ATTR-001; this audit does not re-measure it.)

 hard non-claims
   EXPLORATORY_ONLY. Does NOT re-run or modify the frozen block; does NOT change
   ``high_low_diff_net_1x`` (+0.6165); does NOT compute a turnover-scaled,
   exposure-weighted or funding-adjusted spread (those are preregistered future
   tasks); does NOT validate, replace or unlock any confirmatory track; does NOT
   relax 30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile state rule
   or alpha_k = 0.05/(k*(k+1)). No new hypothesis allocated (registry
   next_sequence_number remains 57).

Pure stdlib; no network; no numpy/pandas. Writes only under
``research_state/cost_accounting_audit_20261129/`` (never the pinned
integrity_audit/ directory).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
CANONICAL_BLOCK_PATH = ART / "forward_block" / "forward_block_evaluation.json"
EVALUATOR_PATH = ROOT / "scripts" / "eval_forward_block.py"
OUT_DIR = ROOT / "research_state" / "cost_accounting_audit_20261129"

CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
ANCHOR_ID = "H004V106"
EXPECTED_N_FORMATIONS = 608
EXPECTED_BASE_COST_TURN = 0.0005
EXPECTED_COST_MULTIPLIER = 2.0
EXPECTED_COST_1X = 0.001
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_COST_ACCOUNTING_AUDIT"
HYPOTHESIS_ID = "H5"

# Fields research_protocol.md section 5 requires to be reported separately.
REQUIRED_SEPARATE_FIELDS = (
    "fees",
    "slippage",
    "turnover",
    "exposure",
    "benchmark",
    "funding_pnl",
)

TOL = 1e-9


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _rel(p: Path) -> str:
    """Repo-relative path string, or the absolute string if outside the repo.

    Keeps the audit output stable when path constants are patched to temp dirs
    in tests (a bare ``relative_to`` would raise there)."""
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def check_equal(name: str, expected, actual, results: list) -> None:
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": expected == actual,
    })


def check_true(name: str, expected: bool, actual, results: list) -> None:
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": bool(actual) is expected,
    })


def check_close(name: str, expected: float, actual, results: list,
                tol: float = TOL) -> None:
    ok = isinstance(actual, (int, float)) and abs(actual - expected) <= tol
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "tol": tol,
        "passed": bool(ok),
    })


def parse_cost_model(source: str) -> dict:
    """Extract BASE_COST_TURN, the COST_1X multiplier and the derived COST_1X."""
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
        "assignment_present": "spread_net_1x = spread_gross - COST_1X" in source,
    }


def forbidden_cost_tokens(source: str) -> dict:
    """Return presence of turnover/exposure/benchmark/fee/slippage tokens."""
    low = source.lower()
    return {tok: (tok in low) for tok in
            ("turnover", "exposure", "benchmark", "fee", "slippage")}


def gate_uses_net(source: str) -> dict:
    """Confirm the economic-significance gate compares |high_low_diff_net_1x|."""
    return {
        "reads_net_diff": 'diff = freeze_record["high_low_diff_net_1x"]' in source,
        "compares_abs_to_threshold": (
            "abs(diff) >= ECONOMIC_SIGNIFICANCE_THRESHOLD" in source),
    }


def audit_cost_accounting() -> dict:
    results: list[dict] = []
    block = load_json(CANONICAL_BLOCK_PATH)
    source = EVALUATOR_PATH.read_text(encoding="utf-8")

    check_equal("canonical_block_sha256", CANONICAL_SHA256,
                sha256_file(CANONICAL_BLOCK_PATH), results)
    check_equal("anchor_id", ANCHOR_ID, block.get("anchor_id"), results)
    check_true("block_sealed", True, block.get("block_sealed"), results)
    check_equal("data_cutoff_utc", "2026-09-30T00:00:00Z",
                block.get("data_cutoff_utc"), results)
    check_equal("n_formations_exact", EXPECTED_N_FORMATIONS,
                block.get("n_formations"), results)

    cost = parse_cost_model(source)
    check_close("cost_base_cost_turn", EXPECTED_BASE_COST_TURN,
                cost["base_cost_turn"], results)
    check_close("cost_multiplier", EXPECTED_COST_MULTIPLIER,
                cost["cost_multiplier"], results)
    check_close("cost_1x", EXPECTED_COST_1X, cost["cost_1x"], results)

    hi_g = block.get("high_gross_mean")
    hi_n = block.get("high_net_1x_mean")
    lo_g = block.get("low_gross_mean")
    lo_n = block.get("low_net_1x_mean")
    cost_1x = cost["cost_1x"]
    if isinstance(hi_g, (int, float)) and isinstance(hi_n, (int, float)) \
            and cost_1x is not None:
        check_close("high_net_equals_gross_minus_cost", hi_g - cost_1x, hi_n,
                    results)
    else:
        check_true("high_net_equals_gross_minus_cost", True, False, results)
    if isinstance(lo_g, (int, float)) and isinstance(lo_n, (int, float)) \
            and cost_1x is not None:
        check_close("low_net_equals_gross_minus_cost", lo_g - cost_1x, lo_n,
                    results)
    else:
        check_true("low_net_equals_gross_minus_cost", True, False, results)

    diff_g = block.get("high_low_diff_gross")
    diff_n = block.get("high_low_diff_net_1x")
    check_close("high_low_diff_net_equals_gross", diff_g, diff_n, results)

    present_separate = [f for f in REQUIRED_SEPARATE_FIELDS if f in block]
    check_equal("required_separate_fields_absent", [], present_separate,
                results)
    results[-1]["detail"] = {
        "required_separate_fields": list(REQUIRED_SEPARATE_FIELDS),
        "present_in_block": present_separate,
        "note": "section 5 'report separately' only partially satisfied",
    }

    gross_net_present = all(
        isinstance(block.get(k), (int, float))
        for k in ("high_gross_mean", "high_net_1x_mean", "low_gross_mean",
                  "low_net_1x_mean", "spread_gross_mean", "spread_net_1x_mean")
    )
    check_true("gross_and_net_fields_present", True, gross_net_present, results)

    tokens = forbidden_cost_tokens(source)
    cost_is_flat = cost["assignment_present"] and not any(tokens.values())
    check_true("cost_not_turnover_scaled", True, cost_is_flat, results)
    results[-1]["detail"] = {
        "assignment_present": cost["assignment_present"],
        "forbidden_tokens_present": tokens,
        "note": "flat COST_1X constant; no turnover/exposure/benchmark computed",
    }

    gate = gate_uses_net(source)
    check_true("economic_significance_gate_uses_net", True,
               gate["reads_net_diff"] and gate["compares_abs_to_threshold"],
               results)
    results[-1]["detail"] = gate

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"

    findings = [
        {
            "id": "cost_invariant_spread",
            "detail": (
                "scripts/eval_forward_block.py subtracts a single constant "
                f"COST_1X={cost_1x} from every formation's gross spread. The "
                "same constant is applied to the high-state and low-state "
                "means, so it cancels in the high-minus-low difference: "
                "high_low_diff_net_1x == high_low_diff_gross exactly "
                f"(both {diff_n}). The reported +0.6165 'net' figure is a gross "
                "spread and is NOT evidence the long-short spread survives "
                "transaction costs. Because the economic-significance gate "
                "compares |high_low_diff_net_1x| to a fixed threshold, that "
                "gate is in effect a gross-spread gate. This is a "
                "methodological limitation of the 'net' label, not a change to "
                "the recorded value."
            ),
            "high_low_diff_gross": diff_g,
            "high_low_diff_net_1x": diff_n,
            "cost_1x": cost_1x,
        },
        {
            "id": "separate_fields_not_reported",
            "detail": (
                "The canonical block reports gross and net means/medians but "
                "does not carry separate fees / slippage / turnover / exposure "
                "/ benchmark / funding_pnl fields, so research_protocol.md "
                "section 5's 'report ... separately' is only partially "
                "satisfied in the artifact. Funding PnL omission is separately "
                "documented by DISP-003-FUNDING-ATTR-001; this audit does not "
                "re-measure it."
            ),
            "required_separate_fields": list(REQUIRED_SEPARATE_FIELDS),
            "present_in_block": present_separate,
        },
    ]

    return {
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "audit_id": AUDIT_ID,
        "verdict": verdict,
        "audited_artifact": _rel(CANONICAL_BLOCK_PATH),
        "canonical_sha256": CANONICAL_SHA256,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "cost_model": {
            "source": _rel(EVALUATOR_PATH),
            **cost,
            "forbidden_tokens_present": tokens,
        },
        "block_means": {
            "high_gross_mean": hi_g,
            "high_net_1x_mean": hi_n,
            "low_gross_mean": lo_g,
            "low_net_1x_mean": lo_n,
            "high_low_diff_gross": diff_g,
            "high_low_diff_net_1x": diff_n,
        },
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/cost_accounting_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that the canonical H004V106 forward block (608 "
            "formations, cutoff 2026-09-30, last formation 2026-08-31) applies "
            "a flat constant cost that cancels in the high-low difference, so "
            "its 'net' high-low spread equals the gross spread and the "
            "economic-significance gate is effectively a gross gate; and that "
            "the section-5 separate accounting fields are not reported. This is "
            "a measurement-feasibility cross-check on already-inspected "
            "development evidence and does not validate, replace or unlock any "
            "confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: documents the "
            "cost-invariance of the net spread and the section-5 separate-field "
            "gap in the canonical block. Does not change "
            "high_low_diff_net_1x, the frozen H10 preregistration or the "
            "2026-11-30 gate. No new hypothesis allocated (next_sequence_number "
            "remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_cost_accounting()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_cost_accounting_audit_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"[cost-accounting-audit] verdict={result['verdict']} "
          f"checks={result['checks_passed']}/{result['checks_total']} "
          f"-> {out_path}")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))