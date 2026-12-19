# Preregistration — H004V106 Forward-Block Cost-Sensitivity Audit v1

**Experiment ID:** HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001
**Hypothesis ID:** H60
**Preregistered:** 2026-12-19T20:45:00Z
**Status:** EXPLORATORY_ONLY
**Track:** Exploratory (confirmatory track untouched; H004V106 forward block remains frozen and already-inspected)

## 1. Purpose and gap

`AGENTS.md` (repository-specific default: market dispersion × momentum) requires
that cost treatment be audited on the canonical H004V106 sealed forward block and
that the block never be used as a winner until independently recomputed from the
exact sealed input hashes and formation ledger. H59 (sealed-input reconciliation
audit) established that cost treatment `net = gross - 0.001` is consistent for
every formation (0 violations) and that `high_low_diff_net` cancels per-formation
cost in the difference of state means. What remains unbounded is a declared
cost-sensitivity sweep: how do the state-level means and the high-low contrast
behave across a range of per-formation costs, and is cost cancellation confirmed
at every tested cost?

This audit closes that gap with a bounded, read-only, predeclared sweep over
costs {0.000, 0.0005, 0.001 (canonical 1x), 0.002, 0.005} per formation,
computed purely from the sealed formation ledger. No market data is re-fetched,
no new forward outcomes are computed, no sealed holdout is opened, and no frozen
artifact is modified.

Expected result: `COST_CANCELLATION_CONFIRMED`. `high_low_diff_net` is invariant
to per-formation cost (identical to `high_low_diff_gross` at every cost); the
individual high/low state means shift one-for-one with per-formation cost. This
is a measurement diagnostic on already-inspected development evidence, NOT a
fresh confirmatory result and NOT independent confirmation.

## 2. Inputs (read-only)

- Canonical sealed block:
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json`
  (sha256 pinned to `7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390`,
  608 formations, states high=61/mid=457/low=90,
  `high_low_diff_net_1x=+0.6165223953929935`, data cutoff 2026-09-30).
- Frozen grid artifacts: `grid_result_ledger.json` (sha256
  `9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1`) and
  `grid_v3_config` (sha256 `1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176`).
- Universe frontier (sha256 `2ed08635db065faa8f13fc9afa0a6c12e00368cda51c5fb94abb58cb4f7335fb`).
- H10 fresh block (sha256 `4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d`).
- No network access, no data refresh, no fresh sealed forward-block run, no
  DISPERSION-001/002 file touched, no sealed holdout opened.

## 3. Sample and definitions (predeclared)

- **Ledger recomputation:** all 608 sealed formation records
  `{dispersion, formation_date, n_assets, spread_gross, spread_net_1x, state}`.
  n_formations and state_counts must match exactly (high=61, mid=457, low=90);
  all spreads must be finite.
- **Cost grid:** per-formation costs c in {0.000, 0.0005, 0.001, 0.002, 0.005}.
  At each cost: `spread_net_c = spread_gross - c` per formation; record
  `high_net_mean_c`, `low_net_mean_c`, `high_low_diff_net_c`,
  `high_low_diff_gross_c`, `spread_net_mean_c`, `spread_gross_mean_c`.
- **Cost cancellation (predeclared):** at every cost c,
  `high_low_diff_net_c == high_low_diff_gross_c` within 1e-12 (per-formation cost
  cancels in the difference of state means).
- **Linearity (predeclared):** at every cost c,
  `high_net_mean_c == high_net_mean_0 - c` within 1e-9 and
  `low_net_mean_c == low_net_mean_0 - c` within 1e-9 (each state mean shifts
  one-for-one with per-formation cost).
- **Canonical cost (1x = 0.001):** `high_net_mean_0.001` must match the sealed
  block's reported `high_net_1x_mean` within 1e-9; `low_net_mean_0.001` must match
  `low_net_1x_mean` within 1e-9; `high_low_diff_net_0.001` must match the sealed
  `high_low_diff_net_1x = 0.6165223953929935` within 1e-12.

## 4. Method (frozen before computation)

1. Load the canonical block and verify its sha256 equals the pinned value;
   verify `block_sealed=true`, `data_cutoff_utc=2026-09-30T00:00:00Z`,
   `date_first=2025-01-01`, `date_last=2026-08-31`, `n_formations=608`,
   `n_high=61`, `n_low=90`, `n_mid=457`.
2. For each cost c in {0.000, 0.0005, 0.001, 0.002, 0.005}: recompute
   `spread_net_c = spread_gross - c` per formation; record state counts,
   finite flags, high/net/gross means and the high-low diff at each cost.
3. Check cost cancellation: `high_low_diff_net_c == high_low_diff_gross_c`
   within 1e-12 at every cost c.
4. Check linearity: `high_net_mean_c == high_net_mean_0 - c` within 1e-9 and
   `low_net_mean_c == low_net_mean_0 - c` within 1e-9 at every cost c.
5. Check canonical cost: at c=0.001, `high_net_mean` matches `high_net_1x_mean`,
   `low_net_mean` matches `low_net_1x_mean`, `high_low_diff_net` matches
   `0.6165223953929935` (within stated tolerances).
6. Verify the five frozen hashes (canonical block, h10_fresh block,
   grid_result_ledger, grid v3 config, universe frontier) before and after the
   run; require `modified_frozen_artifacts=[]` and
   `frozen_artifacts_unchanged_after_run=true`.

## 5. Decision rule (predeclared)

- `COST_CANCELLATION_CONFIRMED` (expected): all cost-sensitivity checks pass;
  cost cancellation holds at every tested cost; linearity holds at every tested
  cost; canonical 1x cost reproduces the sealed block's reported state means;
  all five frozen hashes pinned and unchanged; `estimate_as_winner=false`;
  `confirmatory_claim_allowed=false`; `modified_frozen_artifacts=[]`.
- `COST_CANCELLATION_NOT_CONFIRMED`: any cost-sensitivity check fails (cost
  cancellation violated, linearity violated, canonical cost mismatch, or frozen
  hash changed).
- In every case the status is `EXPLORATORY_ONLY`. The audit neither validates,
  replaces, nor unlocks any confirmatory track; it never computes new forward
  outcomes and never opens the holdout. A favorable result does not promote
  H004V106 to a winner.

## 6. Safeguards (not relaxed)

- Read-only on all frozen artifacts, configs, inputs, frontier, registry and the
  sealed holdout. The only writes are the new preregistration, new script, new
  test, new audit artifact, new registry/manifest/session entries.
- No look-ahead, fabricated or forward-filled observations, invented fills,
  silent sample exclusions, outcome-informed parameters/costs, hidden
  multiple-testing, or reuse of an inspected holdout as fresh confirmation.
- No data refresh; current market data is never labeled historical point-in-time
  truth; synthetic fixtures are software tests, never market evidence.
- The 30-day maturity rule, trailing-decile state rule, `MIN_ASSETS_DECILES=20`
  and per-look `alpha_k = 0.05/(k*(k+1))` are not relaxed.
- No live/paper trading; historical research only; free public data only.

## 7. Expected output

- Preregistration: this file.
- Script: `scripts/h004v106_cost_sensitivity_audit.py` (stdlib-only,
  import-safe; `--execute` writes only the new audit artifact).
- Audit artifact:
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-COST-SENSITIVITY-001/integrity_audit/H004V106_cost_sensitivity_audit_<utc>.json`
  containing canonical identity, cost grid, per-cost sensitivity table,
  cost-sensitivity checks (cancellation + linearity + canonical cost), decision,
  and byte-identical frozen-hash before/after check.
- Regression test: `tests/test_h004v106_cost_sensitivity_audit.py`.
- Registry entry H60 (next free 59 -> 60), manifest allocation key, and a new
  session verification record.
