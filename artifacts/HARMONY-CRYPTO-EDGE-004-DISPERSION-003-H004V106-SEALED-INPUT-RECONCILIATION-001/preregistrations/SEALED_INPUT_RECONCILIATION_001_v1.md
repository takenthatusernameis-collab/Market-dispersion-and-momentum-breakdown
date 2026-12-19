# Preregistration — H004V106 Sealed-Input Reconciliation and Ledger Audit v1

**Experiment ID:** HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001
**Hypothesis ID:** H59
**Preregistered:** 2026-12-19T17:55:00Z
**Status:** EXPLORATORY_ONLY
**Track:** Exploratory (confirmatory track untouched; H004V106 forward block remains frozen and already-inspected)

## 1. Purpose and gap

`AGENTS.md` (repository-specific default: market dispersion × momentum) forbids using
the unusual H004V106 forward-block estimate as a winner until it has been
independently recomputed from the exact sealed input hashes and formation ledger.
The canonical artifact is
`artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json`
(sha256 `7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390`,
608 formations, states high=61/low=90/mid=457,
`high_low_diff_net_1x=+0.6165223953929935`, evaluated 2026-10-24T12:42:16Z,
data cutoff 2026-09-30).

Prior H37 independently recomputed the metrics **from the sealed formation ledger**
and passed 19/19 checks. It did not, however, reconcile the block's recorded
`input_file_hashes` against the current data panels, classify why any hashes
differ, or test whether the current panels are the exact sealed inputs. As a
result it is not yet established that the sealed estimate can be reproduced from
raw data at all. This audit closes that gap with a bounded, read-only
reconciliation:

1. verify the canonical block and the preserved defective archive by sha256;
2. reconcile all 69 recorded input hashes against current files and classify
   every mismatch (exact match, post-cutoff extension, superseded grid ledger,
   manifest vintage, other) without silent exclusions;
3. independently recompute every metric from the sealed formation ledger and
   require 19/19 checks to pass;
4. run finite-value, cost-treatment, tail-influence and overlap-aware
   uncertainty checks on the sealed ledger;
5. run a diagnostic current-panel recomputation and explicitly classify it as a
   valid independent recomputation of the sealed estimate only if the panel
   vintage and universe match the sealed inputs; otherwise label it a different
   vintage/universe and do not let it override the sealed ledger.

The expected audit result is `SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE`:
the sealed ledger is internally consistent, but the exact sealed input vintage is
not present in the current data panels (a later fetch through 2026-12-03 with a
larger eligible universe), so the H004V106 estimate remains **not independently
verified from raw data** and must not be used as a winner. This is a data-gate
finding, not a fresh confirmatory result.

## 2. Inputs (read-only)

- Canonical sealed block:
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json`
  (sha256 pinned to `7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390`).
- Preserved defective archive:
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/archive_defective_momentum_20261024/forward_block_evaluation.json`
  (sha256 pinned to `37a781541daffb56d0828296036e1cc4a4ce4bf4279b75d4b6e05bc6f27571b1`;
  unsealed, 637 formations, first dispersion `1.09e149`, cutoff 2026-10-23).
- Current read-only panels under
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/data/panels/` (69 files; the
  block records 69 input hashes).
- Frozen grid artifacts: `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/grid_config_manifest.json`
  (sha256 `64364226ecaca6cb84db95ac43880d25d56b58599253ee0a7aafee25fad0b6d4`)
  and `grid_result_ledger.json` (sha256 `9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1`).
- No network access, no data refresh, no fresh sealed forward-block run, no
  DISPERSION-001/002 file touched, no sealed holdout opened.

## 3. Sample and definitions (predeclared)

- **Ledger recomputation:** all 608 sealed formation records
  `{dispersion, formation_date, n_assets, spread_gross, spread_net_1x, state}`.
  n_formations and state_counts must match exactly; finite checks must pass;
  means/medians and high/low means must match within 1e-9 absolute;
  `high_low_diff_net`/`high_low_diff_gross` and the reference
  `high_low_diff_net_1x=0.6165223953929935` within 1e-12.
- **Input reconciliation:** the block's 69 recorded hashes vs the 69 current files
  (the two grid files are read from the experiment root, the rest from
  `data/panels/`). Every one of the 69 must receive exactly one classification.
  Expected classification mix: 3 exact matches
  (`binance_klines_EOSUSDT.csv`, `binance_klines_MATICUSDT.csv`,
  `grid_config_manifest.json`), 63 post-cutoff extensions (current data run past
  the 2026-09-30 cutoff: klines through 2026-11-30, marketcap through 2026-12-02,
  funding through 2026-12-03), 1 superseded grid ledger
  (recorded `0184f2d3e5d63dc6...` vs current/frozen `9af51294926d2916...`), and
  2 manifest vintages (`binance_panel_manifest.json`,
  `marketcap_panel_manifest.json`, both fetched 2026-12-03T12:45:42Z).
- **Current-panel diagnostic recomputation:** recompute the anchor from the
  current panels using `scripts/eval_forward_block.py` primitives (30-day lookback,
  30-day horizon, population stddev, 365-day trailing window, outer-decile state,
  expanding point-in-time universe, 1x cost). Report n_formations, state counts,
  `high_low_diff_net_1x`, n_assets min/max, max absolute dispersion/spread deltas
  versus the sealed ledger, and the number of state disagreements. This is a
  diagnostic of the current vintage, **not** a replacement for the sealed ledger.
  It is a valid independent recomputation of the sealed estimate only if the
  current panels reproduce the sealed inputs (all 69 hashes exact and the
  recomputed metrics match within tolerance). Otherwise it is labeled
  `is_valid_independent_recomputation_of_sealed_estimate=false`.

## 4. Method (frozen before computation)

1. Load the canonical block and verify its sha256 equals the pinned value; verify
   `block_sealed=true`, `data_cutoff_utc=2026-09-30T00:00:00Z`,
   `date_first=2025-01-01`, `date_last=2026-08-31`, `n_formations=608`,
   `n_high=61`, `n_low=90`, `n_mid=457`.
2. Load the defective archive and verify its sha256 equals the pinned value; record
   that it is unsealed (`block_sealed` absent/false), 637 formations,
   113/163/361 states, `high_low_diff_net_1x=-0.009684087712605649`, first
   dispersion `1.09e149`, and that it is not used in any recomputation.
3. Reconcile all 69 recorded input hashes; classify each; require
   `all_files_classified=true` and no missing/extra unclassified file.
4. Recompute from the sealed formations array: n_formations, state_counts,
   finite flags, `spread_net_1x_mean/median`, `spread_gross_mean/median`,
   `high_net_1x_mean`, `low_net_1x_mean`, `high_low_diff_net`, `high_low_diff_gross`,
   and the reference value. Use tolerances 1e-9 for means and 1e-12 for
   differences; exact match for n_formations and state_counts. Record PASS/FAIL
   per check with expected vs actual.
5. Finite-value checks on every ledger formation: `dispersion`, `spread_gross`,
   `spread_net_1x` must be finite and non-null.
6. Cost treatment: for every formation, `spread_net_1x == spread_gross - 0.001`
   within 1e-12; report violations.
7. Tail influence on the ledger: leave-one-out max fractional delta < 0.10,
   trimmed mean k=3 delta < 0.20, winsorize p=0.10 delta < 0.20. Baseline is the
   ledger high-minus-low net difference (expected 0.6165223953929937).
8. Overlap-aware uncertainty: formation-month cluster bootstrap on the ledger
   (N=2000, seed 20261219), status OK, both states present, CI reported and
   `ci_includes_zero` recorded.
9. Current-panel diagnostic recomputation as described in section 3; compare to
   the sealed ledger by date; report max deltas, state disagreements, n_assets
   ranges, and the validity flag.
10. Verify the five frozen hashes (canonical block, h10_fresh block,
    grid_result_ledger, grid v3 config, universe frontier) and the defective
    archive before and after the run; require `modified_frozen_artifacts=[]` and
    `frozen_artifacts_unchanged_after_run=true`.

## 5. Decision rule (predeclared)

- `SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE` (expected): all 19
  ledger checks pass; finite/cost/tail/overlap checks pass; all 69 inputs are
  classified with the expected mix (3 exact, 63 post-cutoff, 1 superseded grid
  ledger, 2 manifest vintage); the current-panel diagnostic is explicitly marked
  not a valid independent recomputation of the sealed estimate with material
  deltas; `estimate_as_winner=false`; `confirmatory_claim_allowed=false`;
  `modified_frozen_artifacts=[]`; frozen artifacts unchanged.
- `SEALED_LEDGER_INCONSISTENT`: any ledger check, finite check, cost check, tail
  check or overlap check fails.
- `INPUT_VINTAGE_REPRODUCIBLE`: all 69 recorded input hashes match current files
  and the current-panel recomputation matches the sealed ledger within tolerance
  (not expected; would still be EXPLORATORY_ONLY unless a future preregistered
  confirmatory protocol is followed).
- In every case the status is `EXPLORATORY_ONLY`. The audit neither validates,
  replaces, nor unlocks any confirmatory track; it never computes new forward
  outcomes and never opens the holdout. A favorable data-gate result does not
  promote H004V106 to a winner.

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
- Script: `scripts/h004v106_sealed_input_reconciliation_audit.py` (stdlib-only
  core; optional pandas/numpy panel diagnostic; import-safe; `--execute` writes
  only the new audit artifact).
- Audit artifact:
  `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-H004V106-SEALED-INPUT-RECONCILIATION-001/integrity_audit/H004V106_sealed_input_reconciliation_<utc>.json`
  containing canonical identity, defective-archive preservation, input-hash
  reconciliation with per-file classification, 19-check ledger recomputation,
  finite/cost/tail/overlap sections, current-panel diagnostic, decision, and a
  byte-identical frozen-hash before/after check.
- Regression test: `tests/test_h004v106_sealed_input_reconciliation_audit.py`.
- Registry entry H59 (next free 59 -> 60), manifest allocation key, and a new
  session verification record.