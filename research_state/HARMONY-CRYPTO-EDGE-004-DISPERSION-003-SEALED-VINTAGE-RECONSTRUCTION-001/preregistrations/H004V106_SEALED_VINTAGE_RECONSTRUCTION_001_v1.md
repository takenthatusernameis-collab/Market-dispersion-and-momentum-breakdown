# Preregistration — H004V106 Sealed-Input Vintage Reconstruction v1

**Experiment ID:** HARMONY-CRYPTO-EDGE-004-DISPERSION-003-SEALED-VINTAGE-RECONSTRUCTION-001
**Hypothesis ID:** H62
**Preregistered:** 2026-12-20T14:05:00Z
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
`high_low_diff_net_1x=+0.6165223953929935`, data cutoff 2026-09-30).

H59 (`SEALED_LEDGER_CONSISTENT_INPUT_VINTAGE_NOT_REPRODUCIBLE`) established that
the sealed ledger is internally consistent (19/19 checks) but that the exact
sealed input vintage is not present as-is in the current data panels; its
current-panel recomputation produced a different vintage/universe
(`diff 0.5397762360511249` vs sealed `0.6165223953929935`). What remains open is
whether the sealed vintage is reconstructible at all by truncating post-cutoff
rows from the current panels, and if so whether recomputing H004V106 on the
reconstructed vintage reproduces the sealed estimate.

This audit closes that gap with a bounded, read-only byte-level reconstruction:

1. Verify the canonical block sha256 is unchanged.
2. Reconcile all 69 recorded `input_file_hashes` against current files under
   `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/data/panels/`, classifying
   every input as exact-match, line-prefix-truncatable (the sealed content is a
   leading prefix of the current file), or unrestored (different vintage/schema,
   missing, or manifest/ledger metadata).
3. For every restorable time-series input, produce a truncated copy whose sha256
   equals the recorded sealed hash (longest line-prefix match).
4. If all inputs required by `eval_forward_block.py` are exactly restorable,
   recompute H004V106 on the reconstructed vintage and compare the estimate
   (within predeclared tolerances) to the sealed estimate. If reconstruction is
   incomplete, do **not** run a recomputation; report the restoration breakdown
   as the finding instead.
5. Label the verdict one of: `RECONSTRUCTIBLE` (all inputs restored, recomputed
   estimate matches sealed within tolerance), `PARTIAL_RECONSTRUCTION` (some but
   not all inputs restored), or `NOT_RECONSTRUCTIBLE` (no/insufficient inputs
   restored).

## 2. Predeclared tolerances and decision rules

- File-level: sha256 exact match required; no silent exclusions.
- Estimate equality (only if recomputation runs): `abs(diff_net_1x - 0.6165223953929935) <= 1e-12`, means within `1e-9`, `n_formations`, `state_counts`, `n_high`, `n_low`, `n_mid` exact.
- Reconstruction is NOT an override: if the recomputed estimate differs from sealed, the sealed ledger remains authoritative and the result is classified exploratory; no confirmatory claim, `confirmatory_claim_allowed=false`, `estimate_as_winner=false`.
- No data refresh, no network, no sealed holdout opened, no frozen artifact modified.

## 3. Inputs (read-only)

- Canonical sealed block: `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json` (sha256 pinned above).
- Current read-only panels: `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/data/panels/`.

## 4. Outputs

- A single artifact under
  `research_state/HARMONY-CRYPTO-EDGE-004-DISPERSION-003-SEALED-VINTAGE-RECONSTRUCTION-001/integrity_audit/` with: verdict, restoration counts by category, per-file status (restored exact / restored prefix / unrestored + reason), and — only if full reconstruction — the recomputed estimate and tolerance comparison.
- Regression test `tests/test_sealed_vintage_reconstruction.py`.
- Registry entry H62, status `EXPLORATORY_ONLY`, `confirmatory_claim_allowed=false`.

## 5. What this is NOT

Not a fresh forward block, not a new grid cell, not a holdout re-use, not a
parameter/cost search, not a confirmatory claim. It is an input-reproducibility
audit on already-inspected development data.

EOF
