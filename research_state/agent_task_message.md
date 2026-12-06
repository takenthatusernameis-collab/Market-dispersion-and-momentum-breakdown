## Agent Task Message — 2026-12-05T22:05:00Z (this session) / next session
## Initial task for next agent

### Status (true current state)
- November 2026 probe: **UNBLOCKED** (`target_published=true`, `cutoff_gate=UNBLOCKED`, newest `cutoff_probe_20261203T124022Z.json`; 421 real records: 2026-10 271/50, 2026-11 150/1). Hold confirmatory H10 track; fresh block IMMATURE at k=1 (32 formations, high=0/low=2/mid=30); no confirmatory claim can be made. Next real decision point 2026-12-09.
- Working tree: **clean**; this session's changes are committed (`4d72c759`, `d58a1f1c`, `31325266`, `993785bd`, `dd002c48`). Frozen tree clean under artifacts/ and configs/.
- **`python3 -m unittest discover -s tests` is NOT green:** 2214 run, **55 failures**, 7 skipped (down from 60 at prior session start).
- **Committed-audit group is GREEN** for: integrity_audit_reference_consistency, preregistration_coverage, f1_grid_execution_state, pointintime_eligibility, panel_wave_b_quality, rank_breadth_reproducibility, funding_attribution, expanding_universe, pre_gate_readiness (+ seams + gate_flip).

### BLOCKER to resolve first (real data-composition finding — do NOT weaken)
The 2026-12-03 data refresh extended the **marketcap panel to 32 assets** (added the 4 F1-repaired assets 1INCH/AAVE/ACH/AGLD). In `f1_coverage_outcome_sensitivity` and `f1_coverage_stability`, the `evaluate()` "committed" arm now reproduces the 32-asset spread `0.5397…` instead of the frozen 28-asset canonical block `0.6165…`, so the fidelity check correctly FAILS. The committed artifacts for `f1_coverage_outcome_sensitivity`, `f1_coverage_stability`, and `panel_breadth_arity_diagnostic` were intentionally NOT regenerated (left as historical records) — their tests stay RED (~10 tests). Decide and document one:
  (a) keep/restore a 28-asset historical marketcap panel so the canonical block reproduces (preferred if the canonical reproduction must hold), OR
  (b) accept the fidelity FAIL as a real finding: regenerate the three committed artifacts to the honest FAIL state and update the committed + static test literals to expect FAIL.
Do not silently rewrite the frozen canonical block or backfill ranks.

### Concrete next action (in order)
1. Resolve the BLOCKER above (~10 f1 tests).
2. Fix remaining categories:
   - seam (6): `test_h10_maturity_timeline_audit_seams` (2), `test_h10_fresh_block_prereg_compliance_audit_seams` (2), `test_forward_block_independent_recomputation_audit_seams` (1), `test_forward_block_hac_recomputation_audit_seams` (1).
   - f1_grid_vintage_trim (2): `test_representative_cells_reproduce_committed_ledger`, `test_h004v002_tail_formation_matches_ledger_zero_spread`.
   - panel (4): `test_candidate_validation`, `test_panel_wave_a_acquisition`, `test_panel_wave_b_acquisition`, `test_refresh_provenance_boundaries`.
   - rank_breadth non-committed (2): `test_rank_breadth_reproducibility_audit.CommittedArtifactTests`.
3. Re-run `python3 -m unittest discover -s tests` → GREEN.
4. Re-record the verified test claim (`scripts/record_test_claim.py`) so snapshot/manifest = 2214/2214/0.
5. Refresh durable narratives to the true state: suite count 2214, probe census 421 (2026-11 150/1, newest `cutoff_probe_20261203T124022Z.json`), integrity_audit count **41** (after archiving 4 superseded audits to `integrity_audit/superseded/`), gate date 2026-11-30, frontier `2219cb38…`; commit task message + handoff + snapshot + manifest.
6. Re-quote the suite count + probe census in this message's "State carried in"; append to `research_state/agent_handoff.md`.

### Probe evidence (disk, current)
- 421 real `cutoff_probe_*.json` (271 `probe_month=2026-10` / 50 published, 150 `probe_month=2026-11` / 1 published), newest `cutoff_probe_20261203T124022Z.json` (2026-11, target_published=true, cutoff_gate=UNBLOCKED).

### State carried in (verified this session)
- Frozen hashes (committed): canonical `7234fc4e…`, h10_fresh `4da581d9…`, grid_result_ledger `9af51294…`, grid v3 config `1ff4c1f2…`, frontier `2219cb38…` (disk == git blob == pinned).
- Registry `next_sequence_number` = 57 (no new hypothesis). integrity_audit count **41** (main; 4 superseded moved to `integrity_audit/superseded/`). preregistrations/ 20 main + 3 F1 = 23.
- frontier catalog exhausted: 220 verified / 6127 blocked / 6347 walked / 0 newly discovered (verdict PASS).
- newest verified session `session_verify_20261130T120800Z.json`; `session_record_latest` -> `session_record_verify_20261130T120800Z`.

### Hard constraints
Free public data only; historical research only; no fabrication. Preserve DISPERSION-001/002 configs, inputs, artifacts and findings. Keep future evaluation blocks sealed. Never relax 30-day maturity, `MIN_ASSETS_DECILES=20`, the trailing-decile state rule or `alpha_k = 0.05/(k*(k+1))`. The canonical `forward_block/` is read-only input — never re-seal or overwrite it; fresh blocks go to `forward_block_h10_fresh/` only. Do NOT refresh data or run a fresh sealed block while `target_published=false`.

### End-of-session requirement
Leave clean state: get the full suite GREEN, re-record the verified test claim, commit, and re-quote the suite count + probe census before the next session's decision point (December 2026 Binance monthly archive; next real decision point 2026-12-09).