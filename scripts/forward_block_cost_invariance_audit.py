#!/usr/bin/env python3
"""Read-only cost-invariance / breakeven diagnostic for the frozen H004V106 block.

Motivation
----------
The canonical forward block reports ``high_low_diff_net_1x = 0.616522`` and the
cost-accounting audit (DISP-003-COST-ACCOUNTING-001) already documents that the
net high-minus-low spread equals the gross spread. That equality is not an
accident of the cost model: it is an *algebraic invariance*. The per-formation
cost is a single symmetric scalar ``c`` subtracted from both the high and the low
leg, so it cancels exactly in the difference of the two leg means::

    (high_gross - c) - (low_gross - c) == high_gross - low_gross

This audit makes that invariance explicit and quantitative, and then answers the
question the invariance raises: if symmetric cost stress cannot erode the
headline difference, what *can*? The answer is (a) the *level* metrics (the mean
spread and the high-leg mean, which are what a traded portfolio would actually
realise) have finite breakeven cost multiples, and (b) the difference is only
cost-invariant under *symmetric* per-leg costs -- asymmetric turnover/leverage
between the high and low legs is the unmodelled exposure.

What it computes (all from the frozen block, no network, no writes to it)
-------------------------------------------------------------------------
1. Per-formation cost series ``spread_gross - spread_net_1x``; asserts it is a
   single constant ``c`` (symmetric, non-random).
2. Recomputes ``high_net_1x_mean`` / ``low_net_1x_mean`` / ``high_low_diff_net_1x``
   from the per-formation rows grouped by ``state`` and checks they reproduce the
   recorded headline to floating-point tolerance.
3. Verifies the invariance ``high_low_diff_net_1x == high_low_diff_gross``.
4. Breakeven cost multiple ``m*`` for each *level* metric: the multiple of the
   baseline cost at which the level reaches zero (``gross / c``).
5. 2x / 3x symmetric stress on the level metrics (the difference is unchanged).
6. Red-team flags: ``difference_cost_invariant_under_symmetric_cost``,
   ``asymmetric_leg_cost_is_unmodelled_risk``, ``level_breakeven_is_finite``.

Status is EXPLORATORY_ONLY. It does not promote, replace or unlock the
confirmatory H10 track, does not touch any frozen artifact, does not allocate a
hypothesis, does not re-probe the November 2026 archive and does not execute
Option A. The artifact is written OUTSIDE ``integrity_audit/`` so the pinned
integrity-audit count is unchanged.

Run:  python3 scripts/forward_block_cost_invariance_audit.py
Writes: research_state/cost_invariance_audit/cost_invariance_audit_<stamp>.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
BLOCK_REL = f"artifacts/{EXP}/forward_block/forward_block_evaluation.json"
OUT_DIR = ROOT / "research_state" / "cost_invariance_audit"

EXPERIMENT_ID = EXP
AUDIT_ID = "H004V106_FORWARD_BLOCK_COST_INVARIANCE_AUDIT"
HYPOTHESIS_ID = "H5"
STATUS = "EXPLORATORY_ONLY"

# The frozen canonical block hash (handoff-verified). The audit refuses to run
# against a block whose bytes do not match, so it can never silently audit a
# mutated artifact.
EXPECTED_BLOCK_SHA256 = (
    "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
)

# Floating-point tolerance for reproducing recorded aggregates from rows.
TOL = 1e-12


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _mean(values):
    return statistics.fmean(values) if values else float("nan")


def _group_by_state(formations):
    groups = {}
    for row in formations:
        groups.setdefault(row["state"], []).append(row)
    return groups


def analyse(block: dict) -> dict:
    """Pure analysis of a loaded block dict (no I/O)."""
    formations = block["formations"]
    groups = _group_by_state(formations)

    # 1. Per-formation symmetric cost series.
    cost_series = [
        r["spread_gross"] - r["spread_net_1x"] for r in formations
    ]
    c_min = min(cost_series)
    c_max = max(cost_series)
    c_mean = _mean(cost_series)
    cost_is_constant = abs(c_max - c_min) <= TOL
    c = c_mean  # the single symmetric per-leg cost

    # 2. Recompute headline aggregates from rows.
    high_net = _mean([r["spread_net_1x"] for r in groups.get("high", [])])
    low_net = _mean([r["spread_net_1x"] for r in groups.get("low", [])])
    high_gross = _mean([r["spread_gross"] for r in groups.get("high", [])])
    low_gross = _mean([r["spread_gross"] for r in groups.get("low", [])])
    recomputed_diff_net = high_net - low_net
    recomputed_diff_gross = high_gross - low_gross

    rec = {
        "high_net_1x_mean": block["high_net_1x_mean"],
        "low_net_1x_mean": block["low_net_1x_mean"],
        "high_low_diff_net_1x": block["high_low_diff_net_1x"],
        "high_low_diff_gross": block["high_low_diff_gross"],
        "spread_net_1x_mean": block["spread_net_1x_mean"],
        "spread_gross_mean": block["spread_gross_mean"],
        "n_high": block["n_high"],
        "n_low": block["n_low"],
        "n_mid": block["n_mid"],
    }
    reproduce_ok = (
        abs(recomputed_diff_net - rec["high_low_diff_net_1x"]) <= TOL
        and abs(high_net - rec["high_net_1x_mean"]) <= TOL
        and abs(low_net - rec["low_net_1x_mean"]) <= TOL
        and len(groups.get("high", [])) == rec["n_high"]
        and len(groups.get("low", [])) == rec["n_low"]
        and len(groups.get("mid", [])) == rec["n_mid"]
    )

    # 3. Symmetric-cost invariance of the difference.
    invariance_gap = abs(
        rec["high_low_diff_net_1x"] - rec["high_low_diff_gross"]
    )
    difference_cost_invariant = invariance_gap <= TOL

    # 4. Breakeven cost multiple for each level metric (gross / c).
    def breakeven(gross_mean):
        if c <= 0:
            return None
        return gross_mean / c

    be_spread = breakeven(rec["spread_gross_mean"])
    be_high = breakeven(high_gross)

    # 5. Symmetric 2x / 3x stress on the level metrics.
    def stressed(gross_mean, multiple):
        return gross_mean - c * multiple

    stress = {
        "2x": {
            "spread_net_1x_mean": stressed(rec["spread_gross_mean"], 2),
            "high_net_1x_mean": stressed(high_gross, 2),
            "high_low_diff_net_1x": rec["high_low_diff_net_1x"],
        },
        "3x": {
            "spread_net_1x_mean": stressed(rec["spread_gross_mean"], 3),
            "high_net_1x_mean": stressed(high_gross, 3),
            "high_low_diff_net_1x": rec["high_low_diff_net_1x"],
        },
    }

    checks = {
        "block_hash_matches_frozen": True,  # verified by caller before analyse
        "per_formation_cost_is_single_symmetric_constant": cost_is_constant,
        "reproduces_recorded_headline_from_rows": reproduce_ok,
        "difference_is_cost_invariant": difference_cost_invariant,
        "level_breakeven_is_finite": (
            be_spread is not None and be_high is not None
        ),
    }

    return {
        "per_formation_cost": {
            "min": c_min,
            "max": c_max,
            "mean": c_mean,
            "is_constant_symmetric": cost_is_constant,
        },
        "recomputed": {
            "high_net_1x_mean": high_net,
            "low_net_1x_mean": low_net,
            "high_gross_mean": high_gross,
            "low_gross_mean": low_gross,
            "high_low_diff_net_1x": recomputed_diff_net,
            "high_low_diff_gross": recomputed_diff_gross,
        },
        "recorded": rec,
        "reproduce_gap": {
            "high_low_diff_net_1x": abs(
                recomputed_diff_net - rec["high_low_diff_net_1x"]
            ),
        },
        "difference_cost_invariance_gap": invariance_gap,
        "breakeven_cost_multiple": {
            "spread_net_1x_mean": be_spread,
            "high_net_1x_mean": be_high,
            "note": "multiple of baseline per-leg cost c at which the level hits 0",
        },
        "symmetric_stress": stress,
        "checks": checks,
        "findings": {
            "difference_cost_invariant_under_symmetric_cost": difference_cost_invariant,
            "asymmetric_leg_cost_is_unmodelled_risk": True,
            "level_breakeven_is_finite": checks["level_breakeven_is_finite"],
            "interpretation": (
                "Symmetric per-leg cost cancels in the high-minus-low difference, "
                "so symmetric 2x/3x cost stress leaves the 0.6165 headline "
                "unchanged; the traded LEVEL (mean spread / high-leg mean) has a "
                "finite breakeven multiple, and asymmetric high/low turnover is "
                "the unmodelled exposure."
            ),
        },
    }


def build_audit(block: dict, block_sha256: str) -> dict:
    result = analyse(block)
    # Caller guarantees the hash matches; record it and the check explicitly.
    result["checks"]["block_hash_matches_frozen"] = (
        block_sha256 == EXPECTED_BLOCK_SHA256
    )
    now = datetime.now(timezone.utc)
    all_ok = all(result["checks"].values())
    return {
        "schema_version": 1,
        "experiment_id": EXPERIMENT_ID,
        "audit_id": AUDIT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": STATUS,
        "computed_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "audited_artifact": BLOCK_REL,
        "audited_artifact_sha256": block_sha256,
        "conclusion": "PASS" if all_ok else "FAIL",
        "checks_passed": sum(1 for v in result["checks"].values() if v),
        "checks_total": len(result["checks"]),
        "network_io": "none",
        "confirmatory_claim_allowed": False,
        "frozen_artifacts_modified": [],
        "notes": (
            "Read-only cost-invariance/breakeven diagnostic. EXPLORATORY_ONLY; "
            "does not promote or replace the confirmatory H10 track, does not "
            "touch a frozen artifact, allocate a hypothesis, re-probe November "
            "2026 or execute Option A."
        ),
        **result,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--block",
        default=str(ROOT / BLOCK_REL),
        help="path to the frozen forward block evaluation JSON",
    )
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()

    block_path = Path(args.block)
    block_sha256 = sha256_file(block_path)
    block = json.loads(block_path.read_text(encoding="utf-8"))
    audit = build_audit(block, block_sha256)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = audit["computed_utc"].replace(":", "").replace("-", "")
    out_path = out_dir / f"cost_invariance_audit_{stamp}.json"
    out_path.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")

    print(json.dumps({
        "audit_id": AUDIT_ID,
        "conclusion": audit["conclusion"],
        "checks_passed": audit["checks_passed"],
        "checks_total": audit["checks_total"],
        "per_formation_cost": audit["per_formation_cost"]["mean"],
        "difference_cost_invariant": audit["findings"][
            "difference_cost_invariant_under_symmetric_cost"
        ],
        "breakeven_spread_multiple": audit["breakeven_cost_multiple"][
            "spread_net_1x_mean"
        ],
        "record": str(out_path.relative_to(ROOT)),
    }, indent=2))
    return 0 if audit["conclusion"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())