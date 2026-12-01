# DISPERSION-003 grid family-wise Holm recomputation & completeness audit — 2026-12-01T025800Z

## Scope
Read-only, independent recomputation audit of the frozen 216-cell development grid ledger:
`artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/grid_result_ledger.json`
(registered grid `HARMONY-CRYPTO-EDGE-004-SENSITIVITY-GRID-003`, experiment
`HARMONY-CRYPTO-EDGE-004-DISPERSION-003`, `evaluated_utc=2026-10-24T10:46:28Z`).

This audit does NOT modify, refresh, or re-run any cell, and does NOT reuse the inspected
development grid as fresh confirmation. It is an integrity check on already-inspected
development evidence, NOT a holdout, NOT independent confirmation, and does NOT
validate/refute/unlock H1/H6/H7/H8/H9/H10/H11.

Motivation: the existing `integrity_audit/H004V106_grid_ledger_internal_consistency_*.json`
checks each cell's *internal* self-consistency, but no committed audit independently
re-derives the **family-wise Holm step-down correction** across the complete declared
multiple-testing family. The protocol requires correcting over the whole 216-cell family
and never promoting a winner from raw p-values, so this recomputation closes that gap.

## Method
From the ledger's `cells` map only (stdlib, no grid re-run):
- completeness: exact ID set == {H004V001..H004V216}; every cell status; config_id uniqueness
- p-value validity: every `pvalue_bootstrap_two_sided` finite and in [0,1]
- family balance: universe-arm counts (legacy28_comparator vs expanding_point_in_time)
- anchor identity: H004V105 / H004V106 parameters equal the registered anchor
- independent Holm step-down at `holm_alpha=0.05` over all m=216 p-values:
  sort ascending, reject p(i) <= alpha/(m-i+1) until the first non-rejection; compare the
  rejected set to each cell's recorded `holm_rejected` and to `holm_rejected_count`.

## Findings

| Check | Result |
|---|---|
| cells present | 216 |
| exact ID coverage H004V001..H004V216 | PASS (0 missing, 0 extra) |
| status counts | OK=216, BLOCKED=0, FAILED=0, INVALID=0, NOT_RUN=0 |
| config_id uniqueness | PASS (216 distinct) |
| p-values finite and in [0,1] | PASS (0 out of range) |
| universe-arm balance | legacy28_comparator=108, expanding_point_in_time=108 |
| parameter keyset consistency | 1 distinct keyset across all 216 cells |
| anchor H004V105 (legacy) params | lookback=30, horizon=30, stddev, window=365, outer_deciles — MATCH |
| anchor H004V106 (expanding) params | lookback=30, horizon=30, stddev, window=365, outer_deciles — MATCH |
| smallest p-value | 0.006 (H004V130, expanding arm) |
| first Holm threshold alpha/m | 0.05/216 = 0.00023148… |
| smallest p vs first threshold | 0.006 > 0.00023148 → first comparison fails |
| independent Holm rejected count | 0 |
| recorded `holm_rejected_count` | 0 — MATCH |
| per-cell `holm_rejected` mismatches | 0 |
| 5 smallest p-values | H004V130=0.006, H004V129=0.012, H004V126=0.016, H004V077=0.028, H004V081=0.032 (all not rejected) |
| anchor p-values | H004V105=0.032, H004V106=0.15 (both not rejected) |

## Interpretation
- The 216-cell family is complete and balanced (108 legacy + 108 expanding), every cell is
  terminal `OK`, IDs are exactly H004V001..H004V216 with unique config_ids, and all p-values
  are valid probabilities.
- Independent Holm step-down reproduces the recorded outcome exactly: 0 rejections, 0 per-cell
  mismatches. The smallest raw p (0.006) is ~26x the first Holm threshold (0.000231), so no cell
  can survive family-wise correction at alpha=0.05. No winner is promoted from raw p-values.
- Anchors H004V105/H004V106 carry the registered anchor parameters and are not rejected.
- Limitations: p-values come from a two-sided block bootstrap (block_len=21, n_boot=1000) on
  high/low net-1x series with heavy 30-day-horizon overlap, so the effective sample is well below
  216 independent formations; this audit recomputes the correction, it does not re-estimate the
  bootstrap p-values or their overlap-robustness.
- Status: PASS on grid completeness and family-wise Holm reproducibility; EXPLORATORY_ONLY /
  INCONCLUSIVE as evidence of an economic edge. Does not validate, replace, or unlock the frozen
  confirmatory H10 track. Not a winner.

## Related
- Frozen grid_result_ledger hash pinned in registry: 0184f2d3e5d63dc6fb23a45f0ddfb226a195324d153615588c6c1363a74ce04c
- Prior cell-internal audit: artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/integrity_audit/H004V106_grid_ledger_internal_consistency_2026-11-15T084959Z.json
- Forward-block integrity audit: research_state/forward_block_h004v106_integrity_audit_20261201T024500Z.md
- No frozen artifact touched; no data refreshed; no probe re-run; no sealed block run.