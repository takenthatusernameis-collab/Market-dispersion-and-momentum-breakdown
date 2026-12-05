## Agent Task Message — 2026-12-05T04:47:24Z (this session) / next session
## Initial task for next agent

### Status (true current state)
- November 2026 probe: **UNBLOCKED** (`target_published=true`, `cutoff_gate=UNBLOCKED`, newest `cutoff_probe_20261203T124022Z.json`). Hold confirmatory H10 track; fresh block IMMATURE at k=1; no confirmatory claim can be made.
- Frontier pin corrected: disk/committed `universe_frontier.json` sha256 is `2219cb38834fec3e1c996a772de3fc64011d436d90066f9059b1e2b9e99f1723` (NOT the stale `6c3d4451…` quoted in older narratives). All `scripts/*` and `tests/*` pinned literals updated to `2219cb38…`.
- Working tree: **dirty, uncommitted**. Contains (a) regeneration of every stale committed audit script (`scripts/*_audit.py main()`), (b) overwritten hardcoded committed audit artifacts (`grid_ledger_internal_consistency`, `f1_grid_execution_state`, `f1_coverage_stability`, `integrity_audit_reference_consistency`), (c) frontier-pin edits across ~30 scripts + ~20 tests, (d) a fixed test bug (`COMMITTED_AUDIT` undefined in `test_prereg_and_h10_fresh_reference_consistency_committed.py`), (e) updated sha256 literals. Nothing committed yet.
- **`python3 -m unittest discover -s tests` is NOT green.** Committed-audit group reduced from ~45 to ~25 failures (remaining: stale pinned values/verdicts + real data findings such as `f1_coverage_stability` verdict=FAIL, `integrity_audit_reference_consistency` pass=False/errors=4, `funding_attribution` funding envelope, `panel_wave_b_quality` rebuild). Seam-test, durable-state, panel and f1-fidelity categories largely untouched.

### Concrete next action (in order)
1. Finish the committed-audit pinned-value updates (drift_count, verdicts, symbol lists, labels, hashes) so the committed-audit group is green; `test_grid_*_committed`, `test_h10_fresh_block_*_committed`, `test_forward_block_*_committed` already pass.
2. Fix remaining categories: `test_*_seams.py` (h10, h10_maturity, forward_block seams), f1 fidelity (`test_arm_a_reproduces_*`, `test_fidelity_check_passes`, `test_f1_grid_vintage_trim`), panel tests (`test_coinmetrics_provenance_boundaries`, `test_panel_wave_a/b_acquisition`, `test_candidate_validation`), durable-state (`test_task_message_*`, `test_handoff_session_entries`, `test_*_guard_count`, `test_*_artifact_counts`, `test_november_probe_summary_consistency`, `test_latest_probe_record_pinned`, `test_verified_test_claim_guard`).
3. Re-run `python3 -m unittest discover -s tests` → GREEN.
4. Re-record the verified test claim (`scripts/record_test_claim.py`) so snapshot/manifest match the green count.
5. Commit all working-tree changes (scripts, tests, committed audit artifacts, frontier pins).
6. Re-quote the suite count (`full suite N run, N OK (S skipped)`) and probe census in this message's "State carried in"; append to `research_state/agent_handoff.md`; commit task message + handoff + snapshot + manifest.

### Probe evidence (disk, refreshed)
- 421 real `cutoff_probe_*.json` (271 `probe_month=2026-10` / 50 published, 150 `probe_month=2026-11` / 1 published), newest `cutoff_probe_20261203T124022Z.json` (2026-11, target_published=true, cutoff_gate=UNBLOCKED).

### State carried in (verified this session, pre-commit)
- Frozen hashes (committed): canonical `7234fc4e…`, h10_fresh `4da581d9…`, grid_result_ledger `9af51294…`, grid v3 config `1ff4c1f2…`, frontier `2219cb38…` (corrected this session; disk == git blob == pinned).
- Registry `next_sequence_number` = 57 (no new hypothesis). integrity_audit count 30. preregistrations/ 20 main + 3 F1 = 23.
- frontier catalog exhausted: 220 verified / 6127 blocked / 6347 walked / 0 newly discovered (verdict PASS).
- newest verified session `session_verify_20261130T120800Z.json`; `session_record_latest` -> `session_record_verify_20261130T120800Z`.
- Red-team audits completed: `research_state/red_team_audit_20261130T154500Z.md`, `research_state/red_team_runbook_audit_20261201T002618Z.md` (gaps G1-G4, G5a-G5e), `research_state/red_team_gate_day_refresh_audit_20261201T020416Z.md`, `research_state/h10_fresh_forward_block_integrity_audit_20261201T034700Z.md`, `research_state/grid_familywise_holm_recomputation_audit_20261201T025800Z.md`, `research_state/panel_cutoff_discipline_audit_20261201T032637Z.md`.

### Hard constraints
Free public data only; historical research only; no fabrication. Preserve DISPERSION-001/002 configs, inputs, artifacts and findings. Keep future evaluation blocks sealed. Never relax 30-day maturity, `MIN_ASSETS_DECILES=20`, the trailing-decile state rule or `alpha_k = 0.05/(k*(k+1))`. The canonical `forward_block/` is read-only input — never re-seal or overwrite it; fresh blocks go to `forward_block_h10_fresh/` only. Do NOT refresh data or run a fresh sealed block while `target_published=false`.

### End-of-session requirement
Leave clean state: get the full suite GREEN, re-record the verified test claim, commit, and re-quote the suite count + probe census before the next session's decision point (December 2026 Binance monthly archive; next real decision point 2026-12-09).
