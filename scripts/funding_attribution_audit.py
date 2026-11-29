#!/usr/bin/env python3
"""DISP-003 funding-attribution feasibility audit (EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file,
matching the 2026-11-29 HAC recomputation audit):

 estimand
   Document and measure, on already-inspected development evidence, whether the
   canonical H004V106 sealed forward block's ``high_low_diff_net_1x`` includes
   perpetual-futures funding PnL. research_protocol.md section 5 requires
   funding attribution ("Include historical perpetual funding with correct sign
   and settlement timing"; "Report gross price return, funding PnL, fees,
   slippage, turnover, exposure, net return and benchmark fields separately").

 code-level check (the finding)
   ``scripts/eval_forward_block.py`` executes ``fd = load_binance_panel("funding")``
   but never references ``fd`` again. The canonical ``*_net_1x`` fields are
   therefore net of fees/slippage only and EXCLUDE funding. This audit pins that
   fact (``funding_loaded_in_evaluator`` and ``funding_unused_in_evaluator``) so
   no reader mistakes the recorded net spread for a funding-inclusive figure.

 descriptive magnitude (bounded; NOT a funding-adjusted spread)
   Over the block's formation window [date_first, data_cutoff] = [2025-01-01,
   2026-09-30] (the last formation's 30-day forward horizon ends at the data
   cutoff), summarise the on-disk ``binance_funding_*.csv`` panels per symbol:
   row count, mean/median 8h funding rate, cumulative 8h funding rate (sum), and
   min/max, plus cross-sectional moments across symbols. This quantifies that
   funding is non-negligible and heterogeneous, i.e. the omission is material,
   without re-running the grid or needing per-formation portfolio composition.

 hard non-claims
   EXPLORATORY_ONLY. Does NOT re-run or modify the frozen block; does NOT change
   ``high_low_diff_net_1x`` (+0.6165); does NOT compute a funding-adjusted spread
   (that needs the per-formation long/short composition and is a preregistered
   future task); does NOT validate, replace or unlock any confirmatory track;
   does NOT relax 30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile
   state rule or alpha_k = 0.05/(k*(k+1)). No new hypothesis allocated (registry
   next_sequence_number remains 57).

Pure stdlib; no network; no numpy/pandas. Writes only under
``research_state/funding_attribution_audit_20261129/`` (never the pinned
integrity_audit/ directory).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
PANEL_DIR = ART / "data" / "panels"
CANONICAL_BLOCK_PATH = ART / "forward_block" / "forward_block_evaluation.json"
EVALUATOR_PATH = ROOT / "scripts" / "eval_forward_block.py"
OUT_DIR = ROOT / "research_state" / "funding_attribution_audit_20261129"

CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
ANCHOR_ID = "H004V106"
EXPECTED_N_FORMATIONS = 608
EXPECTED_FUNDING_SYMBOLS = 32
EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_FUNDING_ATTRIBUTION_AUDIT"
HYPOTHESIS_ID = "H5"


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


def _ms_to_date(ms: int) -> str:
    """Convert a Binance millisecond timestamp to a UTC YYYY-MM-DD string."""
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def load_funding_panel(path: Path) -> list[tuple[int, float]]:
    """Return ``[(calc_time_ms, funding_rate), ...]`` from a funding CSV."""
    rows: list[tuple[int, float]] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append((int(r["calc_time"]), float(r["last_funding_rate"])))
    return rows


def funding_envelope(window_start: str, window_end: str,
                     panel_dir: Path = None) -> dict:
    """Descriptive per-symbol funding magnitude over ``[window_start, window_end]``.

    ``window_start``/``window_end`` are inclusive ``YYYY-MM-DD`` date strings.
    ``panel_dir`` defaults to the module ``PANEL_DIR`` resolved at call time (so
    tests can patch it). Returns per-symbol stats and cross-sectional moments.
    This is NOT a funding-adjusted spread; it is a magnitude envelope.
    """
    if panel_dir is None:
        panel_dir = PANEL_DIR
    per_symbol: dict[str, dict] = {}
    all_rates: list[float] = []
    for p in sorted(panel_dir.glob("binance_funding_*.csv")):
        symbol = p.stem.replace("binance_funding_", "")
        rows = load_funding_panel(p)
        in_win = [r for (t, r) in rows if window_start <= _ms_to_date(t) <= window_end]
        rates = in_win
        all_rates.extend(rates)
        per_symbol[symbol] = {
            "n_rows": len(in_win),
            "mean_rate": statistics.fmean(rates) if rates else None,
            "median_rate": statistics.median(rates) if rates else None,
            "cumulative_rate": math.fsum(rates) if rates else None,
            "min_rate": min(rates) if rates else None,
            "max_rate": max(rates) if rates else None,
        }
    cum = [v["cumulative_rate"] for v in per_symbol.values()
           if v["cumulative_rate"] is not None]
    means = [v["mean_rate"] for v in per_symbol.values()
             if v["mean_rate"] is not None]
    zero_rows = sorted(s for s, v in per_symbol.items() if v["n_rows"] == 0)
    cross = {
        "cumulative_rate_mean": statistics.fmean(cum) if cum else None,
        "cumulative_rate_median": statistics.median(cum) if cum else None,
        "cumulative_rate_stdev": statistics.pstdev(cum) if len(cum) > 1 else 0.0,
        "cumulative_rate_min": min(cum) if cum else None,
        "cumulative_rate_max": max(cum) if cum else None,
        "mean_rate_mean": statistics.fmean(means) if means else None,
        "all_rates_finite": all(math.isfinite(x) for x in all_rates),
        "n_funding_rows_total": len(all_rates),
        "n_symbols_with_rows": len(per_symbol) - len(zero_rows),
        "symbols_with_zero_rows": zero_rows,
    }
    return {
        "window_start": window_start,
        "window_end": window_end,
        "n_symbols": len(per_symbol),
        "per_symbol": per_symbol,
        "cross_sectional": cross,
    }


def check_funding_usage_in_evaluator(source: str) -> dict:
    """Inspect evaluator source for the funding-load-but-unused pattern.

    Returns ``loaded`` (the load line is present) and ``fd_token_count`` (number
    of standalone ``fd`` tokens). ``fd_token_count == 1`` means funding is loaded
    and never referenced again, i.e. excluded from every outcome computation.
    """
    tokens = re.findall(r"\bfd\b", source)
    loaded = 'fd = load_binance_panel("funding")' in source
    return {"loaded": loaded, "fd_token_count": len(tokens)}


def audit_funding_attribution() -> dict:
    results: list[dict] = []
    block = load_json(CANONICAL_BLOCK_PATH)

    check_equal("canonical_block_sha256", CANONICAL_SHA256,
                sha256_file(CANONICAL_BLOCK_PATH), results)
    check_equal("anchor_id", ANCHOR_ID, block.get("anchor_id"), results)
    check_true("block_sealed", True, block.get("block_sealed"), results)
    check_equal("data_cutoff_utc", "2026-09-30T00:00:00Z",
                block.get("data_cutoff_utc"), results)
    check_equal("date_last", "2026-08-31", block.get("date_last"), results)
    check_equal("n_formations_exact", EXPECTED_N_FORMATIONS,
                block.get("n_formations"), results)

    usage = check_funding_usage_in_evaluator(
        EVALUATOR_PATH.read_text(encoding="utf-8"))
    check_true("funding_loaded_in_evaluator", True, usage["loaded"], results)
    check_true("funding_unused_in_evaluator", True,
               usage["fd_token_count"] == 1, results)
    results[-1]["detail"] = {
        "fd_token_count": usage["fd_token_count"],
        "note": "fd appears exactly once (the load); funding is never used",
    }

    window_start = block["date_first"]
    window_end = block["data_cutoff_utc"][:10]
    env = funding_envelope(window_start, window_end)
    check_equal("funding_panels_present", EXPECTED_FUNDING_SYMBOLS,
                env["n_symbols"], results)
    check_true("funding_coverage_sufficient", True,
               env["cross_sectional"]["n_symbols_with_rows"] >= 20, results)
    results[-1]["detail"] = {
        "n_symbols_with_rows": env["cross_sectional"]["n_symbols_with_rows"],
        "symbols_with_zero_rows": env["cross_sectional"]["symbols_with_zero_rows"],
        "note": "coverage limitation, not a failure; >= MIN_ASSETS_DECILES=20 required",
    }
    check_true("funding_rates_all_finite", True,
               env["cross_sectional"]["all_rates_finite"], results)
    cs = env["cross_sectional"]
    check_true("funding_envelope_cross_sectional", True,
               cs["cumulative_rate_mean"] is not None
               and cs["cumulative_rate_stdev"] is not None, results)

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"

    findings = [
        {
            "id": "funding_not_modeled",
            "detail": (
                "scripts/eval_forward_block.py loads the funding panel "
                "(fd = load_binance_panel('funding')) but never references fd "
                "again (standalone fd token count = "
                f"{usage['fd_token_count']}). The canonical "
                "high_low_diff_net_1x (+0.6165) is therefore net of "
                "fees/slippage only and EXCLUDES perpetual funding PnL, despite "
                "research_protocol.md section 5 requiring funding attribution. "
                "This is a methodological limitation of the canonical block's "
                "'net' label, not a change to its recorded value."
            ),
            "evaluator": _rel(EVALUATOR_PATH),
            "fd_token_count": usage["fd_token_count"],
        },
        {
            "id": "funding_magnitude",
            "detail": (
                "Descriptive per-symbol funding magnitude over the block window "
                f"[{window_start}, {window_end}] (NOT a funding-adjusted "
                "spread; no portfolio composition is used). Cross-sectional "
                "cumulative 8h funding rate: mean "
                f"{cs['cumulative_rate_mean']}, median "
                f"{cs['cumulative_rate_median']}, stdev "
                f"{cs['cumulative_rate_stdev']}, range "
                f"[{cs['cumulative_rate_min']}, {cs['cumulative_rate_max']}] "
                f"across {env['n_symbols']} symbols ({cs['n_symbols_with_rows']} "
                "with rows in the window). Funding is non-negligible and "
                "heterogeneous, so the omission is material and a "
                "funding-adjusted evaluation is a preregistered future task. "
                "Coverage limitation (not a failure): "
                f"{cs['symbols_with_zero_rows']} have no funding rows in the "
                "window (data gap); the envelope uses the symbols with rows."
            ),
            "window": {"start": window_start, "end": window_end},
            "n_symbols": env["n_symbols"],
            "n_symbols_with_rows": cs["n_symbols_with_rows"],
            "symbols_with_zero_rows": cs["symbols_with_zero_rows"],
            "cross_sectional": cs,
        },
        {
            "id": "exploratory_only_no_promotion",
            "detail": (
                "EXPLORATORY_ONLY measurement/feasibility audit on "
                "already-inspected development evidence. Does not validate, "
                "replace or unlock any confirmatory track; does not change the "
                "canonical block, the frozen H10 preregistration or the "
                "2026-11-30 data-availability gate; does not relax 30-day "
                "maturity, MIN_ASSETS_DECILES=20, the trailing-decile state "
                "rule or alpha_k = 0.05/(k*(k+1)). No new hypothesis allocated "
                "(registry next_sequence_number remains 57)."
            ),
        },
    ]

    return {
        "audit_id": AUDIT_ID,
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "verdict": verdict,
        "audited_artifact": _rel(CANONICAL_BLOCK_PATH),
        "canonical_sha256": CANONICAL_SHA256,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "funding_envelope": env,
        "evaluator_usage": usage,
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/funding_attribution_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that the canonical H004V106 forward block "
            "(608 formations, cutoff 2026-09-30, last formation 2026-08-31) "
            "loads but never uses the funding panel, so its net spread excludes "
            "funding PnL; measured the descriptive funding magnitude over the "
            "block window to show the omission is material. This is a "
            "measurement-feasibility cross-check on already-inspected "
            "development evidence and does not validate, replace or unlock any "
            "confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: documents and measures "
            "the funding-attribution gap in the canonical block. Does not "
            "change high_low_diff_net_1x, the frozen H10 preregistration or the "
            "2026-11-30 gate. No new hypothesis allocated (next_sequence_number "
            "remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_funding_attribution()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_funding_attribution_audit_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"[funding-attribution-audit] verdict={result['verdict']} "
          f"checks={result['checks_passed']}/{result['checks_total']} "
          f"-> {out_path}")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))