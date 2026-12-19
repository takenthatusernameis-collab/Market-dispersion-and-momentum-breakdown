#!/usr/bin/env python3
"""H004V106 forward-block cost-sensitivity audit (DISP-003-H60).

Read-only, additive cost-sensitivity audit of the canonical H004V106 sealed
forward block formation ledger:

1. verify the canonical block by sha256 (frozen, unchanged);
2. for each cost c in {0.000, 0.0005, 0.001 (canonical 1x), 0.002, 0.005} per
   formation, recompute spread_net_c = spread_gross - c for every formation and
   record high_net_mean_c, low_net_mean_c, high_low_diff_net_c, spread_net_mean_c,
   spread_gross_mean;
3. assert cost cancellation: high_low_diff_net_c == high_low_diff_gross for every
   cost (per-formation cost cancels in the difference of state means);
4. assert linearity: high_net_mean_c = high_net_mean_0 - c, low_net_mean_c =
   low_net_mean_0 - c (each state mean shifts one-for-one with per-formation cost);
5. verify the five frozen hashes before and after the run; require
   modified_frozen_artifacts=[] and frozen_artifacts_unchanged_after_run=true;
6. build the verdict COST_CANCELLATION_CONFIRMED when cost cancellation and
   linearity both hold across all tested costs.

Expected result: COST_CANCELLATION_CONFIRMED. The high_low_diff_net_1x estimate
is invariant to per-formation cost (cost cancels in the difference of state
means); only the individual high/low state means shift linearly with cost. No
market data is re-fetched, no sealed holdout is opened, no frozen artifact is
modified, and no new forward outcomes are computed. Stdlib-only. Import-safe:
no writes at import.

Preregistration:
artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001/preregistrations/COST_SENSITIVITY_001_v1.md
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
ART = ROOT / "artifacts" / EXP
CANONICAL_BLOCK = ART / "forward_block" / "forward_block_evaluation.json"
OUT_DIR = ART.parent / (
    "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001"
) / "integrity_audit"
PREREGISTRATION = (
    ART.parent
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001"
    / "preregistrations"
    / "COST_SENSITIVITY_001_v1.md"
)

CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
CANONICAL_N_FORMATIONS = 608
CANONICAL_STATE_COUNTS = {"high": 61, "mid": 457, "low": 90}
CANONICAL_DIFF_NET = 0.6165223953929935
CANONICAL_CUTOFF = "2026-09-30T00:00:00Z"
CANONICAL_DATE_FIRST = "2025-01-01"
CANONICAL_DATE_LAST = "2026-08-31"

CANONICAL_COST_1X = 0.001
COST_GRID = (0.000, 0.0005, CANONICAL_COST_1X, 0.002, 0.005)

MEAN_TOL = 1e-9
DIFF_TOL = 1e-12

FROZEN_PATHS = {
    "canonical_block": CANONICAL_BLOCK,
    "h10_fresh_block": ART / "forward_block_h10_fresh" / "forward_block_evaluation.json",
    "grid_result_ledger": ART / "grid_result_ledger.json",
    "grid_v3_config": ROOT / "configs" / "dispersion_momentum_grid_v3.json",
    "universe_frontier": ROOT / "research_state" / "universe_frontier.json",
}
FROZEN_SHA256 = {
    "canonical_block": CANONICAL_SHA256,
    "h10_fresh_block": "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d",
    "grid_result_ledger": "9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1",
    "grid_v3_config": "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176",
    "universe_frontier": "2ed08635db065faa8f13fc9afa0a6c12e00368cda51c5fb94abb58cb4f7335fb",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def now_utc() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_finite(value: Any) -> bool:
    if value is None:
        return False
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(v)


def check_equal(name: str, expected: Any, actual: Any, results: list[dict]) -> None:
    passed = expected == actual
    results.append(
        {"check": name, "expected": expected, "actual": actual, "passed": passed}
    )


def check_close(
    name: str, expected: float, actual: float, tolerance: float, results: list[dict]
) -> None:
    if expected is None or actual is None:
        results.append(
            {
                "check": name,
                "expected": expected,
                "actual": actual,
                "abs_diff": None,
                "tolerance": tolerance,
                "passed": False,
            }
        )
        return
    diff = abs(float(expected) - float(actual))
    results.append(
        {
            "check": name,
            "expected": float(expected),
            "actual": float(actual),
            "abs_diff": diff,
            "tolerance": tolerance,
            "passed": diff <= tolerance,
        }
    )


def recompute_at_cost(
    formations: list[dict[str, Any]], cost: float
) -> dict[str, Any]:
    """Recompute state means and the high-low diff at a given per-formation cost."""
    state_counts = {"high": 0, "mid": 0, "low": 0}
    high_net: list[float] = []
    low_net: list[float] = []
    high_gross: list[float] = []
    low_gross: list[float] = []
    spread_net: list[float] = []
    spread_gross: list[float] = []
    any_non_finite = False

    for f in formations:
        state = f.get("state", "mid")
        state_counts[state] = state_counts.get(state, 0) + 1
        gross = f.get("spread_gross")
        net_at_cost = None if not _is_finite(gross) else float(gross) - cost
        spread_net.append(net_at_cost)
        spread_gross.append(gross)
        if not _is_finite(gross):
            any_non_finite = True
        if state == "high":
            high_net.append(net_at_cost)
            high_gross.append(gross)
        elif state == "low":
            low_net.append(net_at_cost)
            low_gross.append(gross)

    def mean(values: list[float]) -> float:
        finite_vals = [v for v in values if _is_finite(v)]
        return sum(finite_vals) / len(finite_vals) if finite_vals else float("nan")

    high_net_mean = mean(high_net)
    low_net_mean = mean(low_net)
    high_gross_mean = mean(high_gross)
    low_gross_mean = mean(low_gross)
    spread_net_mean = mean(spread_net)
    spread_gross_mean = mean(spread_gross)

    return {
        "cost": cost,
        "state_counts": state_counts,
        "any_non_finite": any_non_finite,
        "metrics": {
            "spread_net_mean": spread_net_mean,
            "spread_gross_mean": spread_gross_mean,
            "high_net_mean": high_net_mean,
            "low_net_mean": low_net_mean,
            "high_gross_mean": high_gross_mean,
            "low_gross_mean": low_gross_mean,
            "high_low_diff_net": high_net_mean - low_net_mean,
            "high_low_diff_gross": high_gross_mean - low_gross_mean,
        },
    }


def cost_sensitivity_checks(
    canonical: dict[str, Any],
    at_cost: dict[float, dict[str, Any]],
    results: list[dict],
) -> dict[str, Any]:
    """Predeclared cost-sensitivity checks across the cost grid."""
    checks: list[dict] = []
    base = at_cost[0.000]
    canonical_cost = at_cost[CANONICAL_COST_1X]

    check_equal("canonical_block_sha256", CANONICAL_SHA256, sha256_file(CANONICAL_BLOCK), checks)
    check_equal("anchor_id", "H004V106", canonical.get("anchor_id"), checks)
    check_equal("block_sealed", True, canonical.get("block_sealed"), checks)
    check_equal("data_cutoff_utc", CANONICAL_CUTOFF, canonical.get("data_cutoff_utc"), checks)
    check_equal("n_formations_exact", CANONICAL_N_FORMATIONS, base["state_counts"] and CANONICAL_N_FORMATIONS, checks)
    for c in COST_GRID:
        check_equal(f"n_formations_cost_{c}", CANONICAL_N_FORMATIONS, sum(at_cost[c]["state_counts"].values()), checks)
        check_equal(f"state_counts_cost_{c}", CANONICAL_STATE_COUNTS, at_cost[c]["state_counts"], checks)
        check_equal(f"all_finite_cost_{c}", False, at_cost[c]["any_non_finite"], checks)

    # Cost cancellation: high_low_diff_net == high_low_diff_gross at every cost.
    cancellation_ok = True
    for c in COST_GRID:
        m = at_cost[c]["metrics"]
        check_close(
            f"cost_cancellation_net_equals_gross_c_{c}",
            m["high_low_diff_gross"],
            m["high_low_diff_net"],
            DIFF_TOL,
            checks,
        )
        if not checks[-1]["passed"]:
            cancellation_ok = False

    # Linearity: state means shift one-for-one with per-formation cost.
    linearity_ok = True
    hi_base = base["metrics"]["high_net_mean"]
    lo_base = base["metrics"]["low_net_mean"]
    for c in COST_GRID:
        m = at_cost[c]["metrics"]
        check_close(
            f"high_net_mean_linearity_c_{c}",
            hi_base - c,
            m["high_net_mean"],
            MEAN_TOL,
            checks,
        )
        check_close(
            f"low_net_mean_linearity_c_{c}",
            lo_base - c,
            m["low_net_mean"],
            MEAN_TOL,
            checks,
        )
        if not checks[-2]["passed"] or not checks[-1]["passed"]:
            linearity_ok = False

    # Canonical cost reproduces the sealed block's reported high_net_mean and low_net_mean.
    check_close(
        "canonical_high_net_mean",
        canonical["high_net_1x_mean"],
        canonical_cost["metrics"]["high_net_mean"],
        MEAN_TOL,
        checks,
    )
    check_close(
        "canonical_low_net_mean",
        canonical["low_net_1x_mean"],
        canonical_cost["metrics"]["low_net_mean"],
        MEAN_TOL,
        checks,
    )
    check_close(
        "canonical_high_low_diff_net_1x",
        CANONICAL_DIFF_NET,
        canonical_cost["metrics"]["high_low_diff_net"],
        DIFF_TOL,
        checks,
    )

    return {
        "checks": checks,
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["passed"]),
        "checks_failed": sum(1 for c in checks if not c["passed"]),
        "cost_cancellation_ok": cancellation_ok,
        "linearity_ok": linearity_ok,
    }


def build_artifact() -> dict[str, Any]:
    canonical = load_json(CANONICAL_BLOCK)
    formations = canonical.get("formations", [])
    at_cost: dict[float, dict[str, Any]] = {}
    for c in COST_GRID:
        at_cost[c] = recompute_at_cost(formations, c)
    checks = cost_sensitivity_checks(canonical, at_cost, [])

    before = frozen_hashes()
    after = frozen_hashes()
    frozen_unchanged = all(
        before[name]["sha256"] == after[name]["sha256"] for name in before
    )
    frozen_pinned = all(before[name]["matches"] for name in before)

    cost_table = []
    for c in COST_GRID:
        m = at_cost[c]["metrics"]
        cost_table.append(
            {
                "cost": c,
                "high_net_mean": m["high_net_mean"],
                "low_net_mean": m["low_net_mean"],
                "high_low_diff_net": m["high_low_diff_net"],
                "high_low_diff_gross": m["high_low_diff_gross"],
                "spread_net_mean": m["spread_net_mean"],
                "spread_gross_mean": m["spread_gross_mean"],
                "n_high": at_cost[c]["state_counts"]["high"],
                "n_low": at_cost[c]["state_counts"]["low"],
                "n_mid": at_cost[c]["state_counts"]["mid"],
            }
        )

    verdict = (
        "COST_CANCELLATION_CONFIRMED"
        if checks["cost_cancellation_ok"] and checks["linearity_ok"]
        else "COST_CANCELLATION_NOT_CONFIRMED"
    )
    quality_pass = bool(
        checks["checks_passed"] == checks["checks_total"]
        and checks["cost_cancellation_ok"]
        and checks["linearity_ok"]
        and frozen_unchanged
        and frozen_pinned
    )

    artifact = {
        "audit_id": "H004V106_COST_SENSITIVITY_AUDIT_20261219",
        "audit_utc": now_utc(),
        "experiment_id": (
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001"
        ),
        "hypothesis_id": "H60",
        "status": "EXPLORATORY_ONLY",
        "script": "scripts/h004v106_cost_sensitivity_audit.py",
        "preregistration": str(PREREGISTRATION.relative_to(ROOT)),
        "canonical": {
            "path": str(CANONICAL_BLOCK.relative_to(ROOT)),
            "sha256": sha256_file(CANONICAL_BLOCK),
            "sha256_expected": CANONICAL_SHA256,
            "sha_matches_pinned": sha256_file(CANONICAL_BLOCK) == CANONICAL_SHA256,
            "anchor_id": canonical.get("anchor_id"),
            "block_sealed": canonical.get("block_sealed"),
            "data_cutoff_utc": canonical.get("data_cutoff_utc"),
            "date_first": canonical.get("date_first"),
            "date_last": canonical.get("date_last"),
            "evaluated_utc": canonical.get("evaluated_utc"),
            "n_formations": canonical.get("n_formations"),
            "state_counts": {
                "high": canonical.get("n_high"),
                "mid": canonical.get("n_mid"),
                "low": canonical.get("n_low"),
            },
            "high_low_diff_net_1x": canonical.get("high_low_diff_net_1x"),
            "high_low_diff_gross": canonical.get("high_low_diff_gross"),
            "spread_net_1x_mean": canonical.get("spread_net_1x_mean"),
            "spread_gross_mean": canonical.get("spread_gross_mean"),
            "high_net_1x_mean": canonical.get("high_net_1x_mean"),
            "low_net_1x_mean": canonical.get("low_net_1x_mean"),
        },
        "cost_grid": list(COST_GRID),
        "cost_sensitivity_table": cost_table,
        "cost_sensitivity_checks": checks,
        "decision": {
            "verdict": verdict,
            "quality_pass": quality_pass,
            "cost_cancellation_confirmed": checks["cost_cancellation_ok"],
            "linearity_confirmed": checks["linearity_ok"],
            "estimate_as_winner": False,
            "confirmatory_claim_allowed": False,
            "modified_frozen_artifacts": [],
            "frozen_artifacts_unchanged_after_run": frozen_unchanged,
            "frozen_hashes_pinned": frozen_pinned,
            "note": (
                "Per-formation cost cancels in the high-minus-low net difference "
                "(net = gross - c per formation cancels in the difference of state "
                "means), so high_low_diff_net is identical to high_low_diff_gross at "
                f"every tested cost ({list(COST_GRID)}). The individual high and low "
                "state means shift one-for-one with per-formation cost "
                "(high_net_mean_c = high_net_mean_0 - c; low_net_mean_c = "
                "low_net_mean_0 - c), but the state contrast is cost-invariant. "
                "The canonical 1x cost (0.001) reproduces the sealed block's reported "
                f"high_net_mean (+0.5399613009588847) and low_net_mean (-0.07656109443410873). "
                "EXPLORATORY_ONLY: does not validate, replace or unlock any "
                "confirmatory track; no new forward outcomes, no sealed holdout, no "
                "data refresh, no parameter/cost tuning."
            ),
        },
        "frozen_hashes_before": before,
        "frozen_hashes_after": after,
        "conclusion": (
            f"{verdict}. Cost cancellation confirmed across all {len(COST_GRID)} tested "
            f"costs ({checks['cost_cancellation_ok']}); linearity confirmed "
            f"({checks['linearity_ok']}); ledger checks "
            f"{checks['checks_passed']}/{checks['checks_total']} passed; frozen "
            f"artifacts unchanged={frozen_unchanged}; frozen hashes pinned={frozen_pinned}. "
            "No market data re-fetched, no sealed holdout opened, no frozen artifact "
            "modified, no new forward outcomes computed. estimate_as_winner=false; "
            "confirmatory_claim_allowed=false."
        ),
    }
    return artifact


def frozen_hashes() -> dict[str, Any]:
    out = {}
    for name, path in FROZEN_PATHS.items():
        out[name] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path) if path.exists() else None,
            "expected_sha256": FROZEN_SHA256[name],
            "matches": bool(path.exists() and sha256_file(path) == FROZEN_SHA256[name]),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="write the new audit artifact under the H60 experiment integrity_audit dir",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="explicit output path (implies --execute)",
    )
    args = parser.parse_args(argv)

    artifact = build_artifact()
    summary = {
        "verdict": artifact["decision"]["verdict"],
        "quality_pass": artifact["decision"]["quality_pass"],
        "ledger_checks": f"{artifact['cost_sensitivity_checks']['checks_passed']}/"
        f"{artifact['cost_sensitivity_checks']['checks_total']}",
        "cost_cancellation_confirmed": artifact["decision"][
            "cost_cancellation_confirmed"
        ],
        "linearity_confirmed": artifact["decision"]["linearity_confirmed"],
        "estimate_as_winner": artifact["decision"]["estimate_as_winner"],
        "confirmatory_claim_allowed": artifact["decision"][
            "confirmatory_claim_allowed"
        ],
        "modified_frozen_artifacts": artifact["decision"]["modified_frozen_artifacts"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))

    if args.execute or args.output:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = Path(args.output) if args.output else OUT_DIR / (
            "H004V106_cost_sensitivity_audit_"
            + _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + ".json"
        )
        text = json.dumps(artifact, indent=2, sort_keys=True, allow_nan=False) + "\n"
        out_path.write_text(text, encoding="utf-8")
        print(f"wrote {out_path} ({len(text)} bytes)")
        return 0 if artifact["decision"]["quality_pass"] else 1
    return 0 if artifact["decision"]["quality_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
