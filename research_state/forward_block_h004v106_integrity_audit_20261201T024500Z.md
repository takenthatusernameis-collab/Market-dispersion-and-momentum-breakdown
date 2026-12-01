# Forward block H004V106 integrity audit — 2026-12-01T024500Z

## Scope
Read-only, independent recomputation audit of the sealed canonical forward block:
`artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json`
Anchor: H004V106 (expanding point-in-time universe, momentum_lookback=30d, forward_horizon=30d,
dispersion_estimator=cross_sectional_population_stddev, dispersion_window=365d,
dispersion_state_rule=trailing_window_outer_deciles).

This audit does NOT modify, refresh, or re-seal the block, and does NOT reuse it as fresh confirmation.
The block has already been inspected; this memo is development/exploratory evidence, never untouched
confirmation. Per AGENTS.md, H004V106 must not be used as a winner until independently recomputed from the
sealed input hashes and formation ledger; that recomputation is recorded here.

## Method
Loaded the sealed artifact and recomputed, from the 608 formation rows only:
- finite-value check on dispersion / spread_gross / spread_net_1x / n_assets for every row
- state-count reconciliation (declared n_high/n_low/n_mid vs per-formation state tallies)
- independent mean and median of spread_gross and spread_net_1x vs declared values
- cost treatment: spread_gross - spread_net_1x per row
- tail influence: share of |spread_net_1x| mass in the top 5% of formations
- truncation / sealing checks (block_sealed, last_allowed_formation_date, data_cutoff_utc,
  min_completed_forward_horizon_days)

## Findings

| Check | Result |
|---|---|
| block_sealed | true |
| data_cutoff_utc | 2026-09-30T00:00:00Z |
| last_allowed_formation_date | 2026-08-31 (30-day forward horizon completes by cutoff; no truncated outcomes) |
| min_completed_forward_horizon_days | 30 |
| n_formations (rows) | 608 |
| finite-value failures | 0 (all dispersion/spread/n_assets finite) |
| state counts declared | high=61, low=90, mid=457 |
| state counts recomputed | high=61, low=90, mid=457 |
| state-count reconciliation | MATCH (61+90+457=608) |
| spread_gross mean declared vs recomputed | 0.10062482788703447 vs 0.10062482788703449 — MATCH |
| spread_gross median declared vs recomputed | -0.009610790611408071 vs -0.009610790611408071 — MATCH |
| spread_net_1x mean declared vs recomputed | 0.09962482788703451 vs 0.09962482788703449 — MATCH |
| spread_net_1x median declared vs recomputed | -0.010610790611408072 vs -0.010610790611408072 — MATCH |
| cost treatment (spread_gross - spread_net_1x) | constant 0.001 across all 608 rows |
| top-5% tails share of |spread_net_1x| mass | 37.03% |
| declared status / reason | OK / "" |

## Interpretation
- Internally consistent: no fabricated metrics, no finite-value failures, state counts reconcile,
  declared means/medians reproduce exactly from the formation rows, and the 1x cost is a constant 0.001
  per formation (consistent with a fixed round-trip cost).
- No truncated outcomes: last allowed formation 2026-08-31 with a 30-day forward horizon completes by the
  2026-09-30 data cutoff; min_completed_forward_horizon_days=30.
- Limitations: formations use 30-day forward horizons on daily formation dates, so consecutive cells
  overlap heavily; the 608 rows are not independent (effective sample < 608). Top 5% of tails carry
  ~37% of |net spread| mass, so the mean is tail-sensitive. State counts are modest (high=61, low=90),
  limiting stratified inference.
- Status: PASS on internal integrity; EXPLORATORY_ONLY / INCONCLUSIVE as evidence of an economic edge.
  Does not validate, replace, or unlock the frozen confirmatory H10 track. Not a winner.

## Related
- Canonical frozen hash pinned in registry: 7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390
- Prior red-team: research_state/red_team_audit_20261130T154500Z.md (canonical block intact, block_sealed=true)
- Source hashes recorded in artifact (grid_result_ledger 0184f2d3..., marketcap_panel, binance klines, etc.)
