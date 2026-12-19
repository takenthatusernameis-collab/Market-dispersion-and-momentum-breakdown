# Preregistration — H004V106 Forward Block Placebo Cluster-Exclusion v1

**Experiment ID:** HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001
**Preregistered:** 2026-12-19T07:20:00Z
**Status:** EXPLORATORY_ONLY
**Track:** Exploratory (confirmatory track untouched; H004V106 forward block remains frozen and already-inspected)

## 1. Purpose

The canonical H004V106 sealed forward block reports a positive high-minus-low
dispersion-momentum spread of +0.6165 (net 1x, 608 formations) that is not
statistically significant under Newey-West HAC (t~1.55, CI [-0.164, 1.397]).
The state-representativeness audit (H8) showed this estimate is cluster-dominated
by calendar month 2025-10: dropping 2025-10 moves high_low_diff_net_1x from
+0.617 to +0.093 (delta fraction -0.849), and high states occur in only 7
calendar months, none after 2025-11. The full-block placebo red team (H13)
showed the observed +0.617 is PLACEBO_SENSITIVE against three permutation nulls
on the full block.

This preregistration specifies a **bounded follow-up placebo red-team** on the
same frozen block: it asks whether the observed high-minus-low spread remains
distinguishable from the permutation null when the 2025-10 cluster is removed.
If the association disappears without 2025-10, the conditional
dispersion-to-spread pairing is entirely cluster-driven, not a robust property
of the block. It does **not** compute new forward outcomes, does **not** open
the holdout, and does **not** alter any frozen artifact.

## 2. Inputs (read-only)

- `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json`
  (canonical sealed block; 608 formations; state, dispersion, spread_net_1x).
- No price panels, no market-cap panels, no funding panels, no network access.
- No DISPERSION-001 or DISPERSION-002 files touched.

## 3. Sample definition (predeclared)

- Exclude all formations whose `formation_date` falls in calendar month `2025-10`
  (the H8 CLUSTER_DOMINATION driver).
- All remaining formations keep their stored `state`, `dispersion`, and
  `spread_net_1x`. Self-consistency: re-derived states (via the script's own
  re-implementation of the trailing-window outer-decile rule) must match the
  stored states on the full block before exclusion; otherwise the script exits
  non-zero and writes no artifact.

## 4. Placebo family (complete, predeclared)

Three permutation nulls, each with N=2,000 draws at a fixed seed, computed on
the cluster-excluded formation set only:

1. **State/time permutation placebo.** Permute the `state` labels (high/low/mid)
   across the remaining formations while holding the observed spread series
   fixed.
2. **Random-ranking placebo.** Permute the observed spread values across the
   remaining formations; states fixed.
3. **Dispersion-label shuffle placebo.** Permute the `dispersion` values across
   the remaining formations while holding spread fixed, then re-derive high/low
   states from the permuted dispersion using the same trailing-window outer-decile
   rule. This isolates whether the conditional effect is carried by the
   dispersion-spread *pairing* rather than by the state labels themselves.

All three are reported. No one-sided test is chosen after seeing outcomes.

## 5. Decision rule (predeclared)

- If **any** placebo family yields an empirical two-sided p < 0.05 (with the
  observed statistic outside the 95% permutation CI), label the conditional
  result `PLACEBO_SENSITIVE_WITHOUT_CLUSTER` — the association survives removal
  of the 2025-10 cluster.
- If **all** families yield p >= 0.05 (observed inside all CIs), label
  `PLACEBO_INCONCLUSIVE_WITHOUT_CLUSTER` — without 2025-10 the block is too
  small or too cluster-dominated for the permutation null to separate signal
  from noise.
- In no case does a placebo result promote, refute, or unlock the confirmatory
  track. Outcome is `EXPLORATORY_ONLY`.

## 6. Safeguards

- Fixed seed; deterministic; reproducible.
- Read-only on all frozen artifacts; byte-diff verified after the run.
- No look-ahead: the block is already sealed (last formation 2026-08-31,
  cutoff 2026-09-30); permutation is over already-completed formations only.
- No forward-fill, no fabricated fills, no truncated outcomes, no cost tuning.
- No new sealed forward block is created; this is a measurement/diagnostic only.

## 7. Output

`artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-PLACEBO-CLUSTER-EXCLUSION-001/integrity_audit/H004V106_forward_block_placebo_cluster_exclusion_20261219.json`
plus a regression test in `tests/test_forward_block_placebo_cluster_exclusion.py`.

## 8. Change log

- v1 (2026-12-19): initial preregistration before any computation.
