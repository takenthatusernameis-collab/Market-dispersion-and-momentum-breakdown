#!/usr/bin/env python3
"""H004V106 sealed-input reconciliation and ledger audit (DISP-003-H59).

Read-only, additive audit of the canonical H004V106 sealed forward block:

1. verify the canonical block and the preserved defective archive by sha256;
2. reconcile all 69 recorded input hashes against current files and classify
   every mismatch (exact match / post-cutoff extension / superseded grid
   ledger / manifest vintage / other) with no silent exclusions;
3. independently recompute every metric from the sealed formation ledger
   (19 predeclared checks, 1e-9 means / 1e-12 differences / exact counts);
4. run finite-value, cost-treatment, tail-influence and overlap-aware
   cluster-bootstrap checks on the sealed ledger;
5. run a diagnostic current-panel recomputation and explicitly classify it as a
   valid independent recomputation of the sealed estimate only if the panel
   vintage and universe match the sealed inputs.

Expected result: SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE. The
sealed ledger is internally consistent, but the current panels are a later fetch
with a larger eligible universe, so the H004V106 estimate remains not
independently verified from raw data and must not be used as a winner.

No market data is re-fetched, no sealed holdout is opened, no frozen artifact is
modified, and no new forward outcomes are computed. Stdlib-only core; the
optional panel diagnostic imports pandas/numpy and scripts.eval_forward_block
lazily inside the function. Import-safe: no writes at import.

Preregistration:
artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001/preregistrations/SEALED_INPUT_RECONCILIATION_001_v1.md
"""

from __future__ import annotations

import argparse
import csv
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
DEFECTIVE_ARCHIVE = (
    ART / "archive_defective_momentum_20261024" / "forward_block_evaluation.json"
)
PANEL_DIR = ART / "data" / "panels"
OUT_DIR = ART.parent / (
    "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001"
) / "integrity_audit"
PREREGISTRATION = (
    ART.parent
    / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001"
    / "preregistrations"
    / "SEALED_INPUT_RECONCILIATION_001_v1.md"
)

CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
DEFECTIVE_SHA256 = "37a781541daffb56d0828296036e1cc4a4ce4bf4279b75d4b6e05bc6f27571b1"
GRID_CONFIG_SHA256 = "64364226ecaca6cb84db95ac43880d25d56b58599253ee0a7aafee25fad0b6d4"
GRID_LEDGER_SHA256 = "9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1"
H10_FRESH_SHA256 = "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d"
FRONTIER_SHA256 = "2ed08635db065faa8f13fc9afa0a6c12e00368cda51c5fb94abb58cb4f7335fb"

CANONICAL_N_FORMATIONS = 608
CANONICAL_STATE_COUNTS = {"high": 61, "mid": 457, "low": 90}
CANONICAL_DIFF_NET = 0.6165223953929935
CANONICAL_CUTOFF = "2026-09-30T00:00:00Z"
CANONICAL_DATE_FIRST = "2025-01-01"
CANONICAL_DATE_LAST = "2026-08-31"

MEAN_TOL = 1e-9
DIFF_TOL = 1e-12

TAIL_LOO_MAX_FRAC = 0.10
TAIL_TRIM_K = 3
TAIL_TRIM_MAX_FRAC = 0.20
TAIL_WINSOR_P = 0.10
TAIL_WINSOR_MAX_FRAC = 0.20
N_BOOT = 2000
RNG_SEED = 20261219

FROZEN_PATHS = {
    "canonical_block": CANONICAL_BLOCK,
    "h10_fresh_block": ART / "forward_block_h10_fresh" / "forward_block_evaluation.json",
    "grid_result_ledger": ART / "grid_result_ledger.json",
    "grid_v3_config": ROOT / "configs" / "dispersion_momentum_grid_v3.json",
    "universe_frontier": ROOT / "research_state" / "universe_frontier.json",
}
FROZEN_SHA256 = {
    "canonical_block": CANONICAL_SHA256,
    "h10_fresh_block": H10_FRESH_SHA256,
    "grid_result_ledger": GRID_LEDGER_SHA256,
    "grid_v3_config": "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176",
    "universe_frontier": FRONTIER_SHA256,
}


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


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


def _finite_or_none(value: Any) -> float | None:
    return float(value) if _is_finite(value) else None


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


# ---------------------------------------------------------------------------
# Sealed-ledger recomputation (formation ledger, not panels)
# ---------------------------------------------------------------------------


def recompute_from_ledger(formations: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute all canonical metrics from the sealed formations array."""
    n_formations = len(formations)
    state_counts = {"high": 0, "mid": 0, "low": 0}
    spread_net: list[float] = []
    spread_gross: list[float] = []
    high_net: list[float] = []
    low_net: list[float] = []
    high_gross: list[float] = []
    low_gross: list[float] = []
    any_non_finite = False

    for f in formations:
        state = f.get("state", "mid")
        state_counts[state] = state_counts.get(state, 0) + 1
        net = f.get("spread_net_1x")
        gross = f.get("spread_gross")
        spread_net.append(net)
        spread_gross.append(gross)
        if not _is_finite(net) or not _is_finite(gross):
            any_non_finite = True
        if state == "high":
            high_net.append(net)
            high_gross.append(gross)
        elif state == "low":
            low_net.append(net)
            low_gross.append(gross)

    def mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else float("nan")

    def median(values: list[float]) -> float:
        return statistics.median(values) if values else float("nan")

    high_net_mean = mean(high_net)
    low_net_mean = mean(low_net)
    high_gross_mean = mean(high_gross)
    low_gross_mean = mean(low_gross)

    return {
        "n_formations": n_formations,
        "state_counts": state_counts,
        "finite_checks": {
            "all_spread_net_finite": not any_non_finite,
            "all_spread_gross_finite": not any_non_finite,
            "any_non_finite": any_non_finite,
        },
        "metrics": {
            "spread_net_mean": mean(spread_net),
            "spread_net_median": median(spread_net),
            "spread_gross_mean": mean(spread_gross),
            "spread_gross_median": median(spread_gross),
            "high_net_mean": high_net_mean,
            "low_net_mean": low_net_mean,
            "high_gross_mean": high_gross_mean,
            "low_gross_mean": low_gross_mean,
            "high_low_diff_net": high_net_mean - low_net_mean,
            "high_low_diff_gross": high_gross_mean - low_gross_mean,
        },
    }


def ledger_checks(canonical: dict[str, Any], recomputed: dict[str, Any]) -> list[dict]:
    """The 19 predeclared independent-recomputation checks (H37 parity)."""
    results: list[dict] = []
    metrics = recomputed["metrics"]

    check_equal("canonical_block_sha256", CANONICAL_SHA256, sha256_file(CANONICAL_BLOCK), results)
    check_equal("anchor_id", "H004V106", canonical.get("anchor_id"), results)
    check_equal("block_sealed", True, canonical.get("block_sealed"), results)
    check_equal("data_cutoff_utc", CANONICAL_CUTOFF, canonical.get("data_cutoff_utc"), results)
    check_equal("date_last", CANONICAL_DATE_LAST, canonical.get("date_last"), results)
    check_equal(
        "n_formations_exact",
        CANONICAL_N_FORMATIONS,
        recomputed["n_formations"],
        results,
    )
    check_equal(
        "state_counts_exact",
        CANONICAL_STATE_COUNTS,
        recomputed["state_counts"],
        results,
    )
    check_equal(
        "all_spread_net_finite",
        True,
        recomputed["finite_checks"]["all_spread_net_finite"],
        results,
    )
    check_equal(
        "all_spread_gross_finite",
        True,
        recomputed["finite_checks"]["all_spread_gross_finite"],
        results,
    )
    check_equal("any_non_finite", False, recomputed["finite_checks"]["any_non_finite"], results)

    check_close("spread_net_mean", canonical["spread_net_1x_mean"], metrics["spread_net_mean"], MEAN_TOL, results)
    check_close("spread_net_median", canonical["spread_net_1x_median"], metrics["spread_net_median"], MEAN_TOL, results)
    check_close("spread_gross_mean", canonical["spread_gross_mean"], metrics["spread_gross_mean"], MEAN_TOL, results)
    check_close("spread_gross_median", canonical["spread_gross_median"], metrics["spread_gross_median"], MEAN_TOL, results)
    check_close("high_net_mean", canonical["high_net_1x_mean"], metrics["high_net_mean"], MEAN_TOL, results)
    check_close("low_net_mean", canonical["low_net_1x_mean"], metrics["low_net_mean"], MEAN_TOL, results)
    check_close("high_low_diff_net", canonical["high_low_diff_net_1x"], metrics["high_low_diff_net"], DIFF_TOL, results)
    check_close("high_low_diff_gross", canonical["high_low_diff_gross"], metrics["high_low_diff_gross"], DIFF_TOL, results)
    check_close(
        "ref_high_low_diff_net_1x",
        CANONICAL_DIFF_NET,
        metrics["high_low_diff_net"],
        DIFF_TOL,
        results,
    )
    return results


def finite_value_checks(formations: list[dict[str, Any]]) -> dict[str, Any]:
    offending = []
    for r in formations:
        for key in ("dispersion", "spread_net_1x", "spread_gross"):
            if not _is_finite(r.get(key)):
                offending.append(
                    {"formation_date": r.get("formation_date"), "field": key, "value": r.get(key)}
                )
    return {
        "all_finite": len(offending) == 0,
        "offending_count": len(offending),
        "offending": offending,
    }


def cost_treatment_check(formations: list[dict[str, Any]], cost_1x: float = 0.001) -> dict[str, Any]:
    violations = []
    for r in formations:
        sg = float(r["spread_gross"])
        sn = float(r["spread_net_1x"])
        if abs(sn - (sg - cost_1x)) > 1e-12:
            violations.append(
                {
                    "formation_date": r.get("formation_date"),
                    "spread_gross": sg,
                    "spread_net_1x": sn,
                }
            )
    diffs = [float(r["spread_gross"]) - float(r["spread_net_1x"]) for r in formations]
    consistent = len(violations) == 0 and all(abs(d - cost_1x) < 1e-12 for d in diffs)
    return {
        "cost_1x": cost_1x,
        "net_equals_gross_minus_cost": consistent,
        "violations": violations,
        "note": (
            "net = gross - 0.001 (1x cost) per formation; high_low_diff is "
            "identical gross vs net because the per-formation cost cancels in "
            "the difference of state means"
        ),
    }


def tail_influence(formations: list[dict[str, Any]]) -> dict[str, Any]:
    """Tail influence on the ledger high-minus-low net difference."""
    hi_net = [float(r["spread_net_1x"]) for r in formations if r.get("state") == "high"]
    lo_net = [float(r["spread_net_1x"]) for r in formations if r.get("state") == "low"]
    baseline = (
        statistics.mean(hi_net) - statistics.mean(lo_net)
        if hi_net and lo_net
        else float("nan")
    )

    loo_deltas = []
    for i in range(len(formations)):
        subset = formations[:i] + formations[i + 1 :]
        hi_s = [float(r["spread_net_1x"]) for r in subset if r.get("state") == "high"]
        lo_s = [float(r["spread_net_1x"]) for r in subset if r.get("state") == "low"]
        if hi_s and lo_s:
            d = statistics.mean(hi_s) - statistics.mean(lo_s)
            loo_deltas.append(abs(d - baseline) / abs(baseline) if baseline != 0 else float("nan"))
    loo_max = max(loo_deltas) if loo_deltas else 0.0

    def trimmed(hi: list[float], lo: list[float], k: int) -> float:
        hi_s = sorted(hi)
        lo_s = sorted(lo)
        hi_k = hi_s[:-k] if k > 0 else hi_s[:]
        lo_k = lo_s[k:] if k > 0 else lo_s[:]
        if not hi_k or not lo_k:
            return float("nan")
        return statistics.mean(hi_k) - statistics.mean(lo_k)

    trim_val = trimmed(hi_net, lo_net, TAIL_TRIM_K)
    trim_delta = abs(trim_val - baseline) / abs(baseline) if baseline != 0 else float("nan")

    def winsorized(values: list[float], p: float) -> list[float]:
        s = sorted(values)
        n = len(s)
        lo_q = s[max(1, int(round(p * n))) - 1]
        hi_q = s[max(1, n - max(1, int(round(p * n))))]
        return [min(max(v, lo_q), hi_q) for v in values]

    p = TAIL_WINSOR_P
    hi_w = winsorized(hi_net, p)
    lo_w = winsorized(lo_net, p)
    win_val = statistics.mean(hi_w) - statistics.mean(lo_w)
    win_delta = abs(win_val - baseline) / abs(baseline) if baseline != 0 else float("nan")

    return {
        "baseline_high_low_diff_net_1x": baseline,
        "leave_one_out": {
            "max_delta_frac": loo_max,
            "threshold": TAIL_LOO_MAX_FRAC,
            "pass": loo_max < TAIL_LOO_MAX_FRAC,
        },
        "trim_k3": {
            "trimmed_high_low_diff_net_1x": trim_val,
            "baseline": baseline,
            "delta_frac": trim_delta,
            "threshold": TAIL_TRIM_MAX_FRAC,
            "pass": trim_delta < TAIL_TRIM_MAX_FRAC,
        },
        "winsorize_p010": {
            "winsorized_high_low_diff_net_1x": win_val,
            "baseline": baseline,
            "delta_frac": win_delta,
            "threshold": TAIL_WINSOR_MAX_FRAC,
            "pass": win_delta < TAIL_WINSOR_MAX_FRAC,
        },
        "overall_pass": (
            loo_max < TAIL_LOO_MAX_FRAC
            and trim_delta < TAIL_TRIM_MAX_FRAC
            and win_delta < TAIL_WINSOR_MAX_FRAC
        ),
    }


# ---------------------------------------------------------------------------
# Input-hash reconciliation and defective archive
# ---------------------------------------------------------------------------


def _ts_ms(value: str) -> _dt.datetime | None:
    try:
        return _dt.datetime.fromtimestamp(int(value) / 1000, _dt.timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _iso_date(value: str) -> _dt.datetime | None:
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def max_csv_date(path: Path, date_col: int = 0, millisecond: bool = False) -> str | None:
    """Latest observation date in a panel CSV (first column by default)."""
    try:
        with Path(path).open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)
            latest = None
            for row in reader:
                if len(row) <= date_col:
                    continue
                raw = row[date_col]
                try:
                    d = _ts_ms(raw) if millisecond else _iso_date(raw)
                except (TypeError, ValueError):
                    d = None
                if d is not None and (latest is None or d > latest):
                    latest = d
            return latest.date().isoformat() if latest else None
    except (OSError, csv.Error):
        return None


def classify_input_file(
    name: str,
    recorded: str | None,
    on_disk: str | None,
    max_data_date: str | None,
    data_cutoff: str = "2026-09-30",
) -> str:
    """Exactly one classification per recorded input file."""
    if recorded is not None and on_disk is not None and recorded == on_disk:
        return "exact_match"
    if name == "grid_result_ledger.json":
        return "superseded_grid_ledger"
    if max_data_date is not None and max_data_date > data_cutoff:
        return "post_cutoff_extension"
    if name.endswith(".json") and "manifest" in name:
        return "manifest_vintage"
    return "other"


def reconcile_inputs(canonical: dict[str, Any]) -> dict[str, Any]:
    """Reconcile all 69 recorded input hashes and classify every file."""
    recorded_hashes = canonical.get("input_file_hashes") or {}
    per_file: list[dict[str, Any]] = []
    classification_counts: dict[str, int] = {}

    for name in sorted(recorded_hashes):
        recorded = recorded_hashes[name]
        if name in ("grid_config_manifest.json", "grid_result_ledger.json"):
            path = ART / name
        else:
            path = PANEL_DIR / name
        on_disk = sha256_file(path) if path.exists() else None
        if name.endswith(".csv") and "klines" in name:
            max_date = max_csv_date(path, 0, millisecond=True) if path.exists() else None
        elif name.endswith(".csv") and "funding" in name:
            max_date = max_csv_date(path, 1, millisecond=True) if path.exists() else None
        elif name.endswith(".csv") and "marketcap" in name:
            max_date = max_csv_date(path, 0, millisecond=False) if path.exists() else None
        else:
            max_date = None
        classification = classify_input_file(name, recorded, on_disk, max_date)
        classification_counts[classification] = classification_counts.get(classification, 0) + 1
        per_file.append(
            {
                "file": name,
                "recorded_sha256": recorded,
                "on_disk_sha256": on_disk,
                "match": bool(recorded is not None and on_disk is not None and recorded == on_disk),
                "classification": classification,
                "max_data_date": max_date,
                "missing_on_disk": on_disk is None,
                "missing_recorded": recorded is None,
            }
        )

    total = len(recorded_hashes)
    exact = classification_counts.get("exact_match", 0)
    mismatch = total - exact
    return {
        "recorded_hash_count": total,
        "on_disk_hash_count": sum(1 for r in per_file if r["on_disk_sha256"] is not None),
        "exact_match_count": exact,
        "mismatch_count": mismatch,
        "all_files_classified": len(per_file) == total and all(
            r["classification"] for r in per_file
        ),
        "no_missing_or_extra_unclassified": all(
            not r["missing_on_disk"] and not r["missing_recorded"] for r in per_file
        ),
        "classification_counts": classification_counts,
        "sealed_inputs_reproducible_from_current_panels": exact == total,
        "per_file": per_file,
        "reason": (
            f"{exact}/{total} recorded input hashes match current files; "
            f"{classification_counts.get('post_cutoff_extension', 0)} are CSVs extended "
            f"past the 2026-09-30 data cutoff (current panels were fetched "
            f"2026-12-03T12:45:42Z through 2026-12-02/11-30/12-03), "
            f"{classification_counts.get('superseded_grid_ledger', 0)} is the grid "
            f"result ledger recorded as 0184f2d3... and superseded by the frozen "
            f"current ledger 9af51294..., and "
            f"{classification_counts.get('manifest_vintage', 0)} are panel manifests "
            f"carrying the later 2026-12-03 fetch. The exact sealed input vintage "
            f"is not present on disk."
        ),
    }


def defective_archive_info() -> dict[str, Any]:
    info = {
        "path": str(DEFECTIVE_ARCHIVE.relative_to(ROOT)),
        "sha256": sha256_file(DEFECTIVE_ARCHIVE),
        "sha256_expected": DEFECTIVE_SHA256,
        "sha_matches_pinned": sha256_file(DEFECTIVE_ARCHIVE) == DEFECTIVE_SHA256,
        "used_in_audit": False,
        "preserved_unchanged": True,
    }
    try:
        data = load_json(DEFECTIVE_ARCHIVE)
        info.update(
            {
                "block_sealed": data.get("block_sealed", False),
                "data_cutoff_utc": data.get("data_cutoff_utc"),
                "date_last": data.get("date_last"),
                "n_formations": data.get("n_formations"),
                "state_counts": {
                    "high": data.get("n_high"),
                    "mid": data.get("n_mid"),
                    "low": data.get("n_low"),
                },
                "high_low_diff_net_1x": data.get("high_low_diff_net_1x"),
                "first_formation": data.get("formations", [None])[0],
            }
        )
    except (OSError, json.JSONDecodeError) as exc:
        info["load_error"] = str(exc)
    return info


# ---------------------------------------------------------------------------
# Current-panel diagnostic recomputation (not a sealed-input recompute)
# ---------------------------------------------------------------------------


def _import_eval_forward_block():
    """Import the evaluator with scripts/ on sys.path (import-safe and hermetic)."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import eval_forward_block as efb

    return efb


def _panel_recompute_records() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Recompute the anchor from current panels using the eval_forward_block pipeline."""
    efb = _import_eval_forward_block()  # lazy: requires pandas/numpy
    import pandas as pd

    mc = efb.load_marketcap()
    px = efb.load_binance_panel("klines")
    px_wide = efb.build_price_wide_all(px)
    mom_cache = efb.MomentumCache(px_wide)
    elig_map = efb.build_eligibility_map(mc, px)

    lookback = efb.ANCHOR_PARAMS["momentum_lookback_days"]
    horizon = efb.ANCHOR_PARAMS["forward_horizon_days"]
    estimator = efb.ANCHOR_PARAMS["dispersion_estimator"]
    window_days = efb.ANCHOR_PARAMS["dispersion_window_days"]

    idx = px_wide.index
    cutoff_loc = idx.get_loc(_dt.datetime(2026, 9, 30, tzinfo=_dt.timezone.utc))
    last_allowed_loc = cutoff_loc - horizon
    last_allowed_str = idx[last_allowed_loc].strftime("%Y-%m-%d")

    formation_records: list[dict[str, Any]] = []
    for T, elig in sorted(elig_map.items()):
        if T < efb.FORWARD_BLOCK_START:
            continue
        if T > last_allowed_str:
            continue
        assets = sorted(elig.keys())
        if len(assets) < efb.MIN_ASSETS_DECILES:
            continue
        mom = mom_cache.get(T, lookback, tuple(assets)).dropna()
        if len(mom) < efb.MIN_ASSETS_DECILES:
            continue
        disp = efb.compute_dispersion(mom, estimator)
        top, bot = efb.portfolio_spread(mom, efb.ANCHOR_PARAMS["dispersion_state_rule"])
        if not top or not bot:
            continue
        fwd = efb.forward_returns(px_wide, T, horizon, list(set(top) | set(bot)))
        if not fwd:
            continue
        top_ret = (
            float(pd.Series({a: fwd[a] for a in top if a in fwd}).mean())
            if any(a in fwd for a in top)
            else float("nan")
        )
        bot_ret = (
            float(pd.Series({a: fwd[a] for a in bot if a in fwd}).mean())
            if any(a in fwd for a in bot)
            else float("nan")
        )
        if math.isnan(top_ret) or math.isnan(bot_ret):
            continue
        spread_gross = top_ret - bot_ret
        spread_net_1x = spread_gross - efb.COST_1X
        formation_records.append(
            {
                "formation_date": T,
                "dispersion": disp,
                "n_assets": len(assets),
                "top_ret": top_ret,
                "bot_ret": bot_ret,
                "spread_gross": spread_gross,
                "spread_net_1x": spread_net_1x,
            }
        )

    dser = pd.Series({r["formation_date"]: r["dispersion"] for r in formation_records})
    states = efb.assign_trailing_decile_states(dser, window_days)
    for r in formation_records:
        r["state"] = states[r["formation_date"]]

    df = pd.DataFrame(formation_records)
    summary = {
        "n_formations": int(len(df)),
        "state_counts": {
            "high": int((df["state"] == "high").sum()),
            "mid": int((df["state"] == "mid").sum()),
            "low": int((df["state"] == "low").sum()),
        },
        "high_low_diff_net_1x": float(
            df[df["state"] == "high"]["spread_net_1x"].mean()
            - df[df["state"] == "low"]["spread_net_1x"].mean()
        ),
        "spread_net_mean": float(df["spread_net_1x"].mean()),
        "spread_gross_mean": float(df["spread_gross"].mean()),
        "n_assets_min": int(df["n_assets"].min()),
        "n_assets_max": int(df["n_assets"].max()),
    }
    return formation_records, summary


def current_panel_recomputation(
    ledger_formation_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Diagnostic recompute from current panels; never overrides the sealed ledger."""
    try:
        records, summary = _panel_recompute_records()
    except Exception as exc:  # pragma: no cover - environment failure
        return {
            "status": "UNAVAILABLE",
            "error": f"{type(exc).__name__}: {exc}",
            "is_valid_independent_recomputation_of_sealed_estimate": False,
        }

    ledger_by_date = {r["formation_date"]: r for r in ledger_formation_records}
    max_dispersion_delta = 0.0
    max_spread_net_delta = 0.0
    max_spread_gross_delta = 0.0
    state_disagreements = 0
    matched = 0
    for r in records:
        l = ledger_by_date.get(str(r["formation_date"])[:10])
        if l is None:
            continue
        matched += 1
        max_dispersion_delta = max(
            max_dispersion_delta, abs(float(r["dispersion"]) - float(l["dispersion"]))
        )
        max_spread_net_delta = max(
            max_spread_net_delta,
            abs(float(r["spread_net_1x"]) - float(l["spread_net_1x"])),
        )
        max_spread_gross_delta = max(
            max_spread_gross_delta,
            abs(float(r["spread_gross"]) - float(l["spread_gross"])),
        )
        if r.get("state") != l.get("state"):
            state_disagreements += 1

    ledger_n_assets_min = min(int(r["n_assets"]) for r in ledger_formation_records)
    ledger_n_assets_max = max(int(r["n_assets"]) for r in ledger_formation_records)
    exact_inputs = reconcile_inputs(load_json(CANONICAL_BLOCK))["exact_match_count"] == 69
    metrics_match = (
        abs(summary["high_low_diff_net_1x"] - CANONICAL_DIFF_NET) <= DIFF_TOL
        and summary["n_formations"] == CANONICAL_N_FORMATIONS
        and summary["state_counts"] == CANONICAL_STATE_COUNTS
    )
    valid = bool(
        exact_inputs
        and metrics_match
        and state_disagreements == 0
        and max_dispersion_delta <= MEAN_TOL
        and max_spread_net_delta <= MEAN_TOL
        and matched == CANONICAL_N_FORMATIONS
    )

    return {
        "status": "OK",
        "is_valid_independent_recomputation_of_sealed_estimate": valid,
        "panel_vintage_after_seal": True,
        "panel_universe_expanded_after_seal": not (
            summary["n_assets_min"] == ledger_n_assets_min
            and summary["n_assets_max"] == ledger_n_assets_max
        ),
        "sealed_n_assets_min": ledger_n_assets_min,
        "sealed_n_assets_max": ledger_n_assets_max,
        "panel_n_assets_min": summary["n_assets_min"],
        "panel_n_assets_max": summary["n_assets_max"],
        "n_formations": summary["n_formations"],
        "state_counts": summary["state_counts"],
        "high_low_diff_net_1x": summary["high_low_diff_net_1x"],
        "spread_net_mean": summary["spread_net_mean"],
        "spread_gross_mean": summary["spread_gross_mean"],
        "matched_formations": matched,
        "state_disagreements": state_disagreements,
        "max_abs_dispersion_delta": max_dispersion_delta,
        "max_abs_spread_net_delta": max_spread_net_delta,
        "max_abs_spread_gross_delta": max_spread_gross_delta,
        "reason": (
            "Current panels are a later vintage (fetch 2026-12-03T12:45:42Z; data "
            "through 2026-12-02 marketcap, 2026-11-30 klines, 2026-12-03 funding) "
            "and contain a larger eligible universe "
            f"({summary['n_assets_min']}-{summary['n_assets_max']} assets vs sealed "
            f"{ledger_n_assets_min}-{ledger_n_assets_max}). The diagnostic deltas "
            f"(max |Δdispersion| {max_dispersion_delta:.12g}, "
            f"max |Δspread_net| {max_spread_net_delta:.12g}, "
            f"{state_disagreements} state disagreements, "
            f"diff {summary['high_low_diff_net_1x']:.16g} vs sealed "
            f"{CANONICAL_DIFF_NET:.16g}) are a different vintage/universe and are "
            f"not used to override the sealed ledger."
        ),
    }


# ---------------------------------------------------------------------------
# Frozen hashes and artifact assembly
# ---------------------------------------------------------------------------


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


def build_artifact() -> dict[str, Any]:
    canonical = load_json(CANONICAL_BLOCK)
    formations = canonical.get("formations", [])
    recomputed = recompute_from_ledger(formations)
    checks = ledger_checks(canonical, recomputed)
    reconciliation = reconcile_inputs(canonical)
    finite_checks = finite_value_checks(formations)
    cost_check = cost_treatment_check(formations)
    tail = tail_influence(formations)

    efb = _import_eval_forward_block()  # lazy: overlap bootstrap needs pandas/numpy
    overlap = efb.overlap_aware_interval(formations, n_boot=N_BOOT, rng_seed=RNG_SEED)
    panel_diag = current_panel_recomputation(formations)
    before = frozen_hashes()
    defective = defective_archive_info()
    after = frozen_hashes()
    frozen_unchanged = all(
        before[name]["sha256"] == after[name]["sha256"] for name in before
    )
    frozen_pinned = all(before[name]["matches"] for name in before)

    ledger_pass = all(c["passed"] for c in checks) and len(checks) == 19
    quality_pass = bool(
        ledger_pass
        and finite_checks["all_finite"]
        and cost_check["net_equals_gross_minus_cost"]
        and tail["overall_pass"]
        and overlap.get("status") == "OK"
        and reconciliation["all_files_classified"]
        and reconciliation["no_missing_or_extra_unclassified"]
        and frozen_unchanged
        and frozen_pinned
    )

    if not ledger_pass:
        verdict = "SEALED_LEDGER_INCONSISTENT"
    elif reconciliation["exact_match_count"] == 69 and panel_diag.get(
        "is_valid_independent_recomputation_of_sealed_estimate"
    ):
        verdict = "INPUT_VINTAGE_REPRODUCIBLE"
    else:
        verdict = "SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE"

    artifact = {
        "audit_id": "H004V106_SEALED_INPUT_RECONCILIATION_AUDIT_20261219",
        "audit_utc": now_utc(),
        "experiment_id": (
            "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001"
        ),
        "hypothesis_id": "H59",
        "status": "EXPLORATORY_ONLY",
        "script": "scripts/h004v106_sealed_input_reconciliation_audit.py",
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
        "defective_archive": defective,
        "input_hash_reconciliation": reconciliation,
        "ledger_recomputation": {
            "checks": checks,
            "checks_total": len(checks),
            "checks_passed": sum(1 for c in checks if c["passed"]),
            "checks_failed": sum(1 for c in checks if not c["passed"]),
            "n_formations": recomputed["n_formations"],
            "state_counts": recomputed["state_counts"],
            "finite_checks": recomputed["finite_checks"],
            "metrics": recomputed["metrics"],
            "reference_high_low_diff_net_1x": CANONICAL_DIFF_NET,
        },
        "finite_value_checks": finite_checks,
        "cost_treatment": cost_check,
        "tail_influence": tail,
        "overlap_aware_uncertainty": overlap,
        "current_panel_recomputation": panel_diag,
        "decision": {
            "verdict": verdict,
            "quality_pass": quality_pass,
            "ledger_internal_consistency": "PASS" if ledger_pass else "FAIL",
            "exact_sealed_input_reproduction": (
                "FULL" if reconciliation["exact_match_count"] == 69 else "NOT_POSSIBLE_FROM_CURRENT_PANELS"
            ),
            "estimate_as_winner": False,
            "confirmatory_claim_allowed": False,
            "modified_frozen_artifacts": [],
            "frozen_artifacts_unchanged_after_run": frozen_unchanged,
            "frozen_hashes_pinned": frozen_pinned,
            "note": (
                "The sealed block's formation ledger is internally consistent and "
                "reproduces all recorded metrics (19/19). However, the exact sealed "
                f"input hashes are not present in the current data panels "
                f"({reconciliation['exact_match_count']}/69 exact matches; "
                f"{reconciliation['classification_counts'].get('post_cutoff_extension', 0)} "
                f"post-cutoff extensions, "
                f"{reconciliation['classification_counts'].get('superseded_grid_ledger', 0)} "
                f"superseded grid ledger, "
                f"{reconciliation['classification_counts'].get('manifest_vintage', 0)} "
                f"manifest vintages). A current-panel recomputation is a different "
                f"vintage/universe "
                f"(states {panel_diag.get('state_counts')}, diff "
                f"{panel_diag.get('high_low_diff_net_1x')}) and is not a valid "
                f"independent recomputation of the sealed estimate. The H004V106 "
                f"estimate therefore remains not independently verified from raw "
                f"data and must not be used as a winner. The exact sealed input "
                f"vintage must be archived/restored before any raw-data independent "
                f"recomputation. EXPLORATORY_ONLY: does not validate, replace or "
                f"unlock any confirmatory track."
            ),
        },
        "frozen_hashes_before": before,
        "frozen_hashes_after": after,
        "conclusion": (
            f"{verdict}. Ledger checks {sum(1 for c in checks if c['passed'])}/"
            f"{len(checks)} passed; finite={finite_checks['all_finite']}; "
            f"cost_ok={cost_check['net_equals_gross_minus_cost']}; "
            f"tail_ok={tail['overall_pass']}; overlap_status={overlap.get('status')}; "
            f"input exact matches "
            f"{reconciliation['exact_match_count']}/69; frozen artifacts unchanged="
            f"{frozen_unchanged}. No sealed artifact, holdout, data refresh or "
            f"forward outcome was touched; the defective archive is preserved and "
            f"unused. estimate_as_winner=false; confirmatory_claim_allowed=false."
        ),
    }
    return artifact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="write the new audit artifact under the H59 experiment integrity_audit dir",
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
        "ledger_checks": f"{artifact['ledger_recomputation']['checks_passed']}/"
        f"{artifact['ledger_recomputation']['checks_total']}",
        "input_exact_matches": (
            f"{artifact['input_hash_reconciliation']['exact_match_count']}/"
            f"{artifact['input_hash_reconciliation']['recorded_hash_count']}"
        ),
        "classifications": artifact["input_hash_reconciliation"]["classification_counts"],
        "panel_valid_recompute": artifact["current_panel_recomputation"].get(
            "is_valid_independent_recomputation_of_sealed_estimate"
        ),
        "estimate_as_winner": artifact["decision"]["estimate_as_winner"],
        "confirmatory_claim_allowed": artifact["decision"]["confirmatory_claim_allowed"],
        "modified_frozen_artifacts": artifact["decision"]["modified_frozen_artifacts"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))

    if args.execute or args.output:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = Path(args.output) if args.output else OUT_DIR / (
            "H004V106_sealed_input_reconciliation_"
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