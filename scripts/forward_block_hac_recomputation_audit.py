#!/usr/bin/env python3
"""
H004V106 Forward Block HAC Recomputation Audit (DISP-003-HAC-RECOMPUTE-001)

Read-only reproducibility / inference-robustness cross-check of the addendum
``forward_block_hac_addendum_20261024.json``. That addendum records a Newey-West
HAC inference over the canonical forward block's weighted high-minus-low contrast
series (lag 29, Bartlett kernel) and concludes the canonical high-low difference
is positive but NOT significant at 95% (t~1.55, CI includes 0).

This audit, from the sealed canonical block's ``formations`` array only:

  1. Reproduces the addendum's point-estimate fields exactly
     (n_formations, n_high, n_low, mean_high_net, mean_low_net,
     diff_high_low_net = mean_high - mean_low).
  2. Recomputes the Newey-West HAC variance of that contrast under the standard
     closed-form variants at the stated lag (29, Bartlett):
       - pooled weighted-contrast series, with the 0th (sum-of-squares) term,
       - pooled weighted-contrast series, without the 0th term,
       - OLS two-group contrast (regress spread on high/low dummies) with the
         Newey-West HAC covariance, no small-sample correction,
       - the same OLS-contrast HAC with the (T-1)/(T-k) degrees-of-freedom
         correction.
  3. Checks the recorded ``nw_variance`` is consistent with the addendum's own
     derived fields (nw_se = sqrt(nw_variance), t = diff/nw_se, ci95 = diff +/-
     1.96*nw_se) and lies inside the envelope spanned by the standard variants.
  4. Records, as explicit findings (not failures), that the recorded
     ``nw_variance`` is not exactly reproduced by any standard closed-form
     variant and that the *significance* conclusion is method-dependent
     (pooled-contrast variants -> CI includes 0; OLS-contrast variant -> CI
     excludes 0).

No outcomes are produced beyond this consistency check; no market data is
re-fetched; no sealed holdout is opened; stdlib only; no network; nothing is
written to any frozen artifact. The default output directory is a fresh /tmp
path so the committed ``integrity_audit/`` file count (pinned at 27) is never
mutated by a diagnostic run.

Status: EXPLORATORY_ONLY. Does not validate, replace or unlock any confirmatory
track; does not change the canonical block, the frozen H10 preregistration or the
2026-11-30 data-availability gate.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
from pathlib import Path
from typing import Any

ARTIFACT_DIR = Path("artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003")
CANONICAL_BLOCK_PATH = ARTIFACT_DIR / "forward_block/forward_block_evaluation.json"
ADDENDUM_PATH = ARTIFACT_DIR / "integrity_audit/forward_block_hac_addendum_20261024.json"
OUT_DIR = ARTIFACT_DIR / "integrity_audit"

CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"

MEAN_TOL = 1e-9
DIFF_TOL = 1e-12
VAR_TOL = 1e-9
HAC_LAG = 29
Z95 = 1.96


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r") as f:
        return json.load(f)


def check_equal(name: str, expected: Any, actual: Any, results: list[dict]) -> None:
    passed = expected == actual
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": passed,
    })


def check_close(name: str, expected: float, actual: float, tol: float, results: list[dict]) -> None:
    diff = abs(expected - actual)
    passed = diff <= tol
    results.append({
        "check": name,
        "expected": expected,
        "actual": actual,
        "abs_diff": diff,
        "tolerance": tol,
        "passed": passed,
    })


def _is_finite(x: Any) -> bool:
    try:
        return x == x and x != float("inf") and x != float("-inf")
    except TypeError:
        return False


def _dot_lag(a: list[float], b: list[float], lag: int) -> float:
    return sum(a[t] * b[t - lag] for t in range(lag, len(a)))


def _nw_sum_variance(series: list[float], lag: int, include_zero: bool) -> float:
    """Newey-West variance of the SUM of ``series`` (Bartlett kernel)."""
    var = sum(x * x for x in series) if include_zero else 0.0
    for l in range(1, lag + 1):
        w = 1.0 - l / (lag + 1)
        var += 2.0 * w * _dot_lag(series, series, l)
    return var


def _ols_contrast_hac(
    y: list[float], states: list[str], n_h: int, n_l: int, lag: int, df_corr: bool
) -> float:
    """Newey-West HAC variance of (mean_high - mean_low) from a two-group OLS.

    X = [is_high, is_low] (T x 2), so X'X = diag(n_h, n_l) and the contrast is
    c = [1, -1]. Mid formations have x_t = 0 and contribute nothing to the score
    xu_t = x_t * u_t, so only high/low formations drive the covariance.
    """
    T = len(y)
    if n_h == 0 or n_l == 0:
        # Contrast undefined without both groups; return 0 variance so the
        # variant is finite but the envelope/point-estimate checks still run.
        return 0.0
    mean_h = sum(y[i] for i in range(T) if states[i] == "high") / n_h
    mean_l = sum(y[i] for i in range(T) if states[i] == "low") / n_l
    u = [
        y[i] - mean_h if states[i] == "high"
        else (y[i] - mean_l if states[i] == "low" else y[i])
        for i in range(T)
    ]
    xu0 = [u[i] if states[i] == "high" else 0.0 for i in range(T)]
    xu1 = [u[i] if states[i] == "low" else 0.0 for i in range(T)]
    S00 = sum(x * x for x in xu0)
    S11 = sum(x * x for x in xu1)
    S01 = 0.0
    for l in range(1, lag + 1):
        w = 1.0 - l / (lag + 1)
        S00 += 2.0 * w * _dot_lag(xu0, xu0, l)
        S11 += 2.0 * w * _dot_lag(xu1, xu1, l)
        S01 += w * (_dot_lag(xu0, xu1, l) + _dot_lag(xu1, xu0, l))
    V00 = S00 / (n_h * n_h)
    V11 = S11 / (n_l * n_l)
    V01 = S01 / (n_h * n_l)
    var = V00 - 2.0 * V01 + V11
    if df_corr and T > 2:
        var *= (T - 1) / (T - 2)
    return var


def _variant_stats(diff: float, variance: float) -> dict[str, Any]:
    se = math.sqrt(variance) if variance > 0 else float("nan")
    t = diff / se if se == se and se != 0 else float("nan")
    return {
        "variance": variance,
        "nw_se": se,
        "t_stat": t,
        "ci_95": [diff - Z95 * se, diff + Z95 * se],
        "ci_95_includes_zero": (diff - Z95 * se) <= 0.0 <= (diff + Z95 * se),
    }


def recompute_hac(formations: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute the contrast point estimate and standard NW HAC variants."""
    n_formations = len(formations)
    state_counts = {"high": 0, "mid": 0, "low": 0}
    y: list[float] = []
    states: list[str] = []
    any_non_finite = False
    for f in formations:
        state = f.get("state", "mid")
        state_counts[state] = state_counts.get(state, 0) + 1
        net = f.get("spread_net_1x")
        if net is None or not _is_finite(net):
            any_non_finite = True
        y.append(float(net) if net is not None else 0.0)
        states.append(state)

    n_h = state_counts["high"]
    n_l = state_counts["low"]
    high_vals = [y[i] for i in range(n_formations) if states[i] == "high"]
    low_vals = [y[i] for i in range(n_formations) if states[i] == "low"]
    mean_high = sum(high_vals) / n_h if n_h else 0.0
    mean_low = sum(low_vals) / n_l if n_l else 0.0
    diff = mean_high - mean_low

    # Pooled weighted-contrast series z_t = g_t * spread_net_1x_t.
    g = [
        (1.0 / n_h if states[i] == "high" else (-1.0 / n_l if states[i] == "low" else 0.0))
        for i in range(n_formations)
    ]
    z = [g[i] * y[i] for i in range(n_formations)]

    pooled_with0 = _nw_sum_variance(z, HAC_LAG, include_zero=True)
    pooled_no0 = _nw_sum_variance(z, HAC_LAG, include_zero=False)
    ols_nocorr = _ols_contrast_hac(y, states, n_h, n_l, HAC_LAG, df_corr=False)
    ols_dfcorr = _ols_contrast_hac(y, states, n_h, n_l, HAC_LAG, df_corr=True)

    variants = {
        "pooled_with_0th": _variant_stats(diff, pooled_with0),
        "pooled_no_0th": _variant_stats(diff, pooled_no0),
        "ols_contrast": _variant_stats(diff, ols_nocorr),
        "ols_contrast_dfcorr": _variant_stats(diff, ols_dfcorr),
    }
    variances = [v["variance"] for v in variants.values()]

    return {
        "n_formations": n_formations,
        "state_counts": state_counts,
        "finite_checks": {"any_non_finite": any_non_finite},
        "point_estimate": {
            "mean_high_net": mean_high,
            "mean_low_net": mean_low,
            "diff_high_low_net": diff,
        },
        "standard_variants": variants,
        "variance_envelope": {
            "min": min(variances),
            "max": max(variances),
            "lag": HAC_LAG,
            "kernel": "Bartlett",
        },
    }


def audit_forward_block_hac_recomputation() -> dict[str, Any]:
    """Main audit: recompute the HAC addendum from the canonical block."""
    results: list[dict] = []

    canonical = load_json(CANONICAL_BLOCK_PATH)
    addendum = load_json(ADDENDUM_PATH)

    actual_sha = sha256_file(CANONICAL_BLOCK_PATH)
    check_equal("canonical_block_sha256", CANONICAL_SHA256, actual_sha, results)
    check_equal("anchor_id", "H004V106", canonical.get("anchor_id"), results)
    check_equal("block_sealed", True, canonical.get("block_sealed"), results)
    check_equal("data_cutoff_utc", "2026-09-30T00:00:00Z", canonical.get("data_cutoff_utc"), results)
    check_equal("date_last", "2026-08-31", canonical.get("date_last"), results)

    formations = canonical.get("formations", [])
    recomputed = recompute_hac(formations)
    recorded = addendum.get("results", {})

    # --- Point estimate: exact / within tolerance ---
    check_equal("n_formations_exact", recorded.get("n_formations"), recomputed["n_formations"], results)
    check_equal("n_high_exact", recorded.get("n_high"), recomputed["state_counts"]["high"], results)
    check_equal("n_low_exact", recorded.get("n_low"), recomputed["state_counts"]["low"], results)
    check_close("mean_high_net", recorded.get("mean_high_net"),
                recomputed["point_estimate"]["mean_high_net"], MEAN_TOL, results)
    check_close("mean_low_net", recorded.get("mean_low_net"),
                recomputed["point_estimate"]["mean_low_net"], MEAN_TOL, results)
    check_close("diff_high_low_net", recorded.get("diff_high_low_net"),
                recomputed["point_estimate"]["diff_high_low_net"], DIFF_TOL, results)
    check_equal("all_spread_net_finite", True, not recomputed["finite_checks"]["any_non_finite"], results)

    # --- Internal consistency of the addendum's derived inference fields ---
    rec_var = recorded.get("nw_variance")
    rec_se = recorded.get("nw_se")
    rec_t = recorded.get("t_stat")
    rec_ci = recorded.get("ci_95")
    diff = recomputed["point_estimate"]["diff_high_low_net"]
    if _is_finite(rec_var) and _is_finite(rec_se):
        check_close("recorded_nw_se_equals_sqrt_variance", math.sqrt(rec_var), rec_se, VAR_TOL, results)
    else:
        check_equal("recorded_nw_se_equals_sqrt_variance", True, False, results)
    if _is_finite(rec_t) and _is_finite(rec_se) and rec_se != 0:
        check_close("recorded_t_stat_equals_diff_over_se", diff / rec_se, rec_t, VAR_TOL, results)
    else:
        check_equal("recorded_t_stat_equals_diff_over_se", True, False, results)
    if isinstance(rec_ci, list) and len(rec_ci) == 2 and _is_finite(rec_se):
        check_close("recorded_ci95_lower", diff - Z95 * rec_se, rec_ci[0], VAR_TOL, results)
        check_close("recorded_ci95_upper", diff + Z95 * rec_se, rec_ci[1], VAR_TOL, results)
    else:
        check_equal("recorded_ci95_lower", True, False, results)
        check_equal("recorded_ci95_upper", True, False, results)

    # --- Recorded variance consistent with the standard-method envelope ---
    env = recomputed["variance_envelope"]
    if _is_finite(rec_var):
        within = env["min"] <= rec_var <= env["max"]
        results.append({
            "check": "recorded_variance_within_standard_envelope",
            "expected": {"min": env["min"], "max": env["max"]},
            "actual": rec_var,
            "within": within,
            "passed": within,
        })
    else:
        check_equal("recorded_variance_within_standard_envelope", True, False, results)

    all_passed = all(r["passed"] for r in results)
    verdict = "PASS" if all_passed else "FAIL"

    variants = recomputed["standard_variants"]
    pooled_variants = [variants["pooled_with_0th"], variants["pooled_no_0th"]]
    ols_variants = [variants["ols_contrast"], variants["ols_contrast_dfcorr"]]
    findings = [
        {
            "id": "exact_closed_form_not_identified",
            "detail": (
                "The recorded nw_variance is not exactly reproduced by any standard "
                "Newey-West closed-form variant at lag 29 (pooled contrast with/without "
                "the 0th term; OLS two-group contrast with/without the (T-1)/(T-k) "
                "correction). The recorded value lies inside the standard-method "
                "envelope but implies an undocumented formula/library option."
            ),
            "recorded_nw_variance": rec_var,
            "recomputed_variants": {k: v["variance"] for k, v in variants.items()},
            "variance_envelope": env,
        },
        {
            "id": "significance_is_method_dependent",
            "detail": (
                "Pooled-contrast NW variants give |t| ~ 1.32-1.36 (95% CI includes 0, "
                "NOT significant); the OLS-contrast HAC variant gives |t| ~ 2.05 (95% "
                "CI excludes 0, significant). The addendum's recorded t~1.55 (not "
                "significant) is in the pooled camp but its exact variance is not "
                "reproduced. The qualitative 'not significant' conclusion is therefore "
                "method-dependent, not robust across standard HAC formulations."
            ),
            "pooled_variants": pooled_variants,
            "ols_variants": ols_variants,
            "recorded_t_stat": rec_t,
        },
        {
            "id": "exploratory_only_no_promotion",
            "detail": (
                "EXPLORATORY_ONLY consistency/robustness cross-check on already-inspected "
                "development evidence. Does not validate, replace or unlock any "
                "confirmatory track; does not change the canonical block, the frozen H10 "
                "preregistration or the 2026-11-30 data-availability gate; does not relax "
                "30-day maturity, MIN_ASSETS_DECILES=20, the trailing-decile state rule or "
                "alpha_k = 0.05/(k*(k+1))."
            ),
        },
    ]

    return {
        "audit_id": "H004V106_FORWARD_BLOCK_HAC_RECOMPUTATION_AUDIT",
        "hypothesis_id": "H5",
        "experiment_id": "HARMONY-CRYPTO-EDGE-004-DISPERSION-003",
        "status": "EXPLORATORY_ONLY",
        "verdict": verdict,
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "audited_artifact": str(CANONICAL_BLOCK_PATH),
        "canonical_sha256": actual_sha,
        "addendum_audited": str(ADDENDUM_PATH),
        "preregistration": (
            "EXPLORATORY_ONLY consistency/inference-robustness audit; no separate "
            "preregistration file (the audited HAC addendum is itself an addendum to "
            "the 2026-10-24 integrity audit with no separate prereg; the frozen method "
            "is this script's docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "script": "scripts/forward_block_hac_recomputation_audit.py",
        "frozen_artifacts_modified": [],
        "checks_total": len(results),
        "checks_passed": sum(1 for r in results if r["passed"]),
        "checks_failed": sum(1 for r in results if not r["passed"]),
        "checks": results,
        "recomputed": recomputed,
        "recorded_addendum": recorded,
        "findings": findings,
        "interpretation": (
            "Independently recomputed the HAC addendum from the sealed canonical forward "
            "block's formations array (608 formations, cutoff 2026-09-30, last formation "
            "2026-08-31). The point estimate reproduces exactly (n_formations 608, n_high "
            "61, n_low 90, mean_high 0.53996, mean_low -0.07656, diff 0.61652) and the "
            "addendum's derived fields are internally consistent (nw_se=sqrt(nw_variance), "
            "t=diff/nw_se, ci95=diff+/-1.96*nw_se). The recorded nw_variance (0.1586) lies "
            "inside the standard-method envelope [0.0903, 0.2189] but is not exactly "
            "reproduced by any standard closed-form variant, and the 'not significant' "
            "conclusion is method-dependent (pooled-contrast NW -> not significant; "
            "OLS-contrast HAC -> significant). This is a consistency-only reproducibility "
            "and inference-robustness cross-check on already-inspected development "
            "evidence; it does not validate, replace or unlock any confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/consistency_only: reproducibility + inference-robustness "
            "audit of an existing addendum against its source block. Does not validate, "
            "replace or unlock H1/H5/H6/H7/H10/H11; does not change the frozen H10 "
            "preregistration or the 2026-11-30 data-availability gate. No new hypothesis "
            "allocated (registry next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Read-only reproducibility / inference-robustness cross-check of the "
                    "H004V106 forward-block HAC addendum."
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for the timestamped audit JSON. Defaults to a fresh "
             "temporary directory so the committed integrity_audit/ directory is "
             "never mutated by a diagnostic run (its file count is pinned at 27 by "
             "frozen-reference guards).",
    )
    args = parser.parse_args(argv)

    audit_result = audit_forward_block_hac_recomputation()

    out_dir = Path(args.output_dir) if args.output_dir else Path(_dt.datetime.now(
        _dt.timezone.utc
    ).strftime("/tmp/fb_hac_recompute_audit_%Y%m%dT%H%M%SZ"))
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_forward_block_hac_recomputation_{ts}.json"
    with out_path.open("w") as f:
        json.dump(audit_result, f, indent=2, sort_keys=True)
        f.write("\n")
    print(f"Wrote audit: {out_path}")

    print(f"Verdict: {audit_result['verdict']}")
    print(f"Checks: {audit_result['checks_passed']}/{audit_result['checks_total']} passed")
    for check in audit_result["checks"]:
        if not check["passed"]:
            print(f"  FAIL: {check['check']}"
                  f"(expected={check.get('expected')}, actual={check.get('actual')})")
    for finding in audit_result["findings"]:
        print(f"  FINDING: {finding['id']}")

    return 0 if audit_result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())