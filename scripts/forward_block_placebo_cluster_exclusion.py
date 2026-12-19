"""Forward block placebo red team with the 2025-10 cluster excluded.

Preregistered as HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001
(artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001/
preregistrations/PLACEBO_CLUSTER_EXCLUSION_001_v1.md).

Follow-up to H8 / H13: H8 showed the canonical H004V106 +0.617 high-minus-low
estimate is CLUSTER_DOMINATED by the 2025-10 calendar-month cluster (dropping
2025-10 moves high_low_diff_net_1x from +0.617 to +0.093, delta frac -0.849),
and H13 showed the full-block observed spread is PLACEBO_SENSITIVE against all
three permutation nulls. This diagnostic asks the remaining question: is the
observed spread still distinguishable from the permutation null when the
2025-10 cluster is removed? If the association disappears without 2025-10, the
conditional dispersion-to-spread pairing is entirely cluster-driven, not a
robust property of the block.

Three permutation nulls are computed, each N=2000 draws at a fixed seed, on the
cluster-excluded formation set only:

1. State/time permutation placebo. Permute the state labels (high/low/mid)
   across the remaining formations while holding the observed spread series
   fixed.
2. Random-ranking placebo. Permute the observed spread values across the
   remaining formations; states fixed.
3. Dispersion-label shuffle placebo. Permute the dispersion values across the
   remaining formations, then re-derive high/low/mid states from the permuted
   dispersion using the SAME trailing-window outer-decile rule used to build the
   block (see scripts/eval_forward_block.py).

Inputs are read-only: the script loads only the frozen canonical block and
writes a single new artifact. No frozen file is modified. All results are
EXPLORATORY_ONLY development evidence on already-inspected data; they never
promote, refute, or unlock the confirmatory track.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
ART = ROOT / "artifacts" / EXP
BLOCK_PATH = ART / "forward_block" / "forward_block_evaluation.json"
OUT_EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001"
OUT_PATH = Path(
    os.environ.get("PLACEBO_CLUSTER_OUT_PATH")
    or (
        ROOT
        / "artifacts"
        / OUT_EXP
        / "integrity_audit"
        / "H004V106_forward_block_placebo_cluster_exclusion_20261219.json"
    )
)

SEED = 20261219
N_PERM = 2000
ALPHA = 0.05
EXCLUDED_MONTH = "2025-10"
# Trailing-window outer-decile rule, matching the block's anchor parameters
# (dispersion_window_days=365, dispersion_state_rule=trailing_window_outer_deciles)
# and the implementation in scripts/eval_forward_block.py.
WINDOW_DAYS = 365
MIN_PAST = 30
UPPER_DECILE = 0.9
LOWER_DECILE = 0.1


def derive_states(disp_by_date: pd.Series) -> pd.Series:
    """Recompute high/low/mid states from a dispersion series.

    For each formation date T, the reference window is the trailing
    WINDOW_DAYS dispersions strictly before T. If fewer than MIN_PAST
    observations are available the state is 'mid'. Otherwise the state is
    'high' when the formation's own dispersion is >= the UPPER_DECILE
    quantile of the reference window, 'low' when <= the LOWER_DECILE
    quantile, and 'mid' otherwise. Matches the state-derivation rule in
    scripts/eval_forward_block.py.
    """
    values = disp_by_date.to_numpy(dtype=float)
    dates = disp_by_date.index
    shifted = pd.Series(values, index=dates).shift(1)
    thr_hi = shifted.rolling(WINDOW_DAYS, min_periods=MIN_PAST).quantile(UPPER_DECILE)
    thr_lo = shifted.rolling(WINDOW_DAYS, min_periods=MIN_PAST).quantile(LOWER_DECILE)
    n = len(values)
    states = ["mid"] * n
    for i in range(n):
        if i < MIN_PAST:
            continue
        hi = thr_hi.iloc[i]
        lo = thr_lo.iloc[i]
        if pd.isna(hi) or pd.isna(lo):
            continue
        d = float(values[i])
        if d >= float(hi):
            states[i] = "high"
        elif d <= float(lo):
            states[i] = "low"
    return pd.Series(states, index=dates)


def high_minus_low(spread: pd.Series, states: pd.Series) -> float:
    """Conditional high-minus-low net-1x spread for a given state assignment."""
    hi = spread[states == "high"]
    lo = spread[states == "low"]
    if len(hi) == 0 or len(lo) == 0:
        return float("nan")
    return float(hi.mean() - lo.mean())


def two_sided_empirical_p(null: np.ndarray, observed: float) -> float:
    """Two-sided empirical p from a permutation null (includes the observed draw)."""
    if observed != observed:
        return float("nan")
    finite = null[np.isfinite(null)]
    n = len(finite)
    if n == 0:
        return float("nan")
    return float((1.0 + int(np.sum(np.abs(finite) >= abs(observed)))) / (n + 1.0))


def percentile_ci(null: np.ndarray) -> list[float]:
    finite = null[np.isfinite(null)]
    return [float(np.percentile(finite, 2.5)), float(np.percentile(finite, 97.5))]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    block = json.loads(BLOCK_PATH.read_text())
    formations = block.get("formations", [])
    dates = [f["formation_date"] for f in formations]
    disp = pd.Series([f["dispersion"] for f in formations], index=dates)
    spread = pd.Series([f["spread_net_1x"] for f in formations], index=dates)
    stored_states = pd.Series([f["state"] for f in formations], index=dates)

    # Self-consistency: re-derived states must match stored states on the full
    # block before any exclusion is applied.
    derived_states = derive_states(disp)
    if not derived_states.equals(stored_states):
        print("[cluster-exclusion] self-consistency FAILED: re-derived states do not match stored states")
        return 1

    # Exclude the 2025-10 cluster (the H8 CLUSTER_DOMINATION driver).
    keep = [d[:7] != EXCLUDED_MONTH for d in dates]
    kept_dates = [d for d, k in zip(dates, keep) if k]
    kept_disp = disp[keep]
    kept_spread = spread[keep]
    kept_states = stored_states[keep]

    n_kept = int(kept_states.shape[0])
    n_hi = int((kept_states == "high").sum())
    n_lo = int((kept_states == "low").sum())
    n_mid = int((kept_states == "mid").sum())

    if n_kept == 0:
        print("[cluster-exclusion] no formations remain after excluding 2025-10")
        return 1

    observed = high_minus_low(kept_spread, kept_states)
    canonical = block.get("high_low_diff_net_1x")

    rng = np.random.default_rng(SEED)
    states_arr = kept_states.to_numpy()
    spread_arr = kept_spread.to_numpy()
    disp_arr = kept_disp.to_numpy()
    kept_date_index = kept_disp.index

    null_state = np.empty(N_PERM)
    null_rank = np.empty(N_PERM)
    null_disp = np.empty(N_PERM)

    for i in range(N_PERM):
        # 1. State/time permutation: shuffle state labels, spreads fixed.
        null_state[i] = high_minus_low(
            kept_spread, pd.Series(rng.permutation(states_arr), index=kept_date_index)
        )
        # 2. Random-ranking placebo: shuffle spreads, states fixed.
        null_rank[i] = high_minus_low(
            pd.Series(rng.permutation(spread_arr), index=kept_date_index), kept_states
        )
        # 3. Dispersion-label shuffle: permute dispersion, re-derive states,
        #    spreads fixed. Same trailing-window outer-decile rule as the block.
        perm_disp = pd.Series(rng.permutation(disp_arr), index=kept_date_index)
        null_disp[i] = high_minus_low(kept_spread, derive_states(perm_disp))

    families = {
        "state_permutation": null_state,
        "random_ranking": null_rank,
        "dispersion_shuffle": null_disp,
    }
    results = {}
    for name, null in families.items():
        p = two_sided_empirical_p(null, observed)
        ci = percentile_ci(null)
        results[name] = {
            "n_draws": int(N_PERM),
            "observed": float(observed),
            "null_mean": float(np.mean(null)),
            "null_std": float(np.std(null, ddof=1)),
            "empirical_p_two_sided": p,
            "ci_95": ci,
            "observed_inside_ci_95": bool(ci[0] <= observed <= ci[1]),
            "p_below_alpha": bool(p < ALPHA),
        }

    sensitive = any(
        r["p_below_alpha"] and not r["observed_inside_ci_95"] for r in results.values()
    )
    label = (
        "PLACEBO_SENSITIVE_WITHOUT_CLUSTER"
        if sensitive
        else "PLACEBO_INCONCLUSIVE_WITHOUT_CLUSTER"
    )

    artifact = {
        "audit_id": "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001",
        "preregistration": (
            "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001/"
            "preregistrations/PLACEBO_CLUSTER_EXCLUSION_001_v1.md"
        ),
        "audited_artifact": "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json",
        "computed_utc": now_utc(),
        "seed": SEED,
        "n_draws": N_PERM,
        "alpha": ALPHA,
        "excluded_month": EXCLUDED_MONTH,
        "block": {
            "anchor_id": block.get("anchor_id"),
            "n_formations": int(block.get("n_formations", 0)),
            "n_high": int((stored_states == "high").sum()),
            "n_low": int((stored_states == "low").sum()),
            "n_mid": int((stored_states == "mid").sum()),
            "date_first": block.get("date_first"),
            "date_last": block.get("date_last"),
            "high_low_diff_net_1x": float(canonical) if canonical is not None else None,
        },
        "self_consistency": {
            "re_derived_states_match_stored_full_block": True,
        },
        "cluster_exclusion": {
            "excluded_month": EXCLUDED_MONTH,
            "formations_kept": n_kept,
            "formations_excluded": int((~pd.Series(keep)).sum()),
            "n_high_kept": n_hi,
            "n_low_kept": n_lo,
            "n_mid_kept": n_mid,
            "observed_high_low_diff_net_1x": float(observed),
            "canonical_high_low_diff_net_1x": float(canonical)
            if canonical is not None
            else None,
        },
        "placebo_family": results,
        "decision_rule": (
            "Any family with two-sided empirical p < 0.05 and observed outside the "
            "95% permutation CI => PLACEBO_SENSITIVE_WITHOUT_CLUSTER; all families "
            "p >= 0.05 => PLACEBO_INCONCLUSIVE_WITHOUT_CLUSTER. Outcome is "
            "EXPLORATORY_ONLY; it never promotes, refutes, or unlocks the "
            "confirmatory track."
        ),
        "conclusion": (
            f"After excluding the 2025-10 cluster, {n_kept} formations remain "
            f"(n_high={n_hi}, n_low={n_lo}, n_mid={n_mid}); observed "
            f"high_minus_low={observed:.6f} vs canonical {float(canonical):.6f}. "
            f"Label={label}. All results are EXPLORATORY_ONLY development evidence "
            f"on already-inspected data; the block remains CLUSTER_DOMINATED by "
            f"2025-10 (H8), so this describes cluster dependence, not an edge."
        ),
        "label": label,
        "status": "EXPLORATORY_ONLY",
        "read_only_inputs": [str(BLOCK_PATH)],
        "modified_frozen_artifacts": [],
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(f"[cluster-exclusion] anchor={block.get('anchor_id')} label={label} observed={observed:.6f}")
    print(f"[cluster-exclusion] kept={n_kept} (excluded {int((~pd.Series(keep)).sum())} 2025-10 formations), n_high={n_hi}, n_low={n_lo}")
    for name, r in results.items():
        print(
            f"[cluster-exclusion] {name}: p={r['empirical_p_two_sided']:.4f} "
            f"ci95=[{r['ci_95'][0]:.4f},{r['ci_95'][1]:.4f}] inside={r['observed_inside_ci_95']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
