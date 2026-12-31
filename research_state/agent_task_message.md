## Agent Task Message — 2026-12-31T08:57:23Z

### State carried in

- Prior agent task completed on disk; this session re-confirmed state and rewrote both durable narratives. Confirm the current state before making any change.
- durable-state guards 112/112 OK (19 modules, 0 failures, 0 errors); `python3 -m compileall -q scripts tests` EXIT 0. Do NOT chase pre-existing non-guard failures.
- Probe evidence (disk): 459 real `cutoff_probe_*.json` (272 `probe_month=2026-10` / 51 published, 150 `probe_month=2026-11` / 1 published, 37 `probe_month=2026-12` / 0 published), newest `cutoff_probe_20261230T003351Z.json`.
- integrity_audit count 41 and preregistrations/ 20 main + 3 F1 = 23 (preregistrations_on_disk 23, pass: true).
- Registry `next_sequence_number` = 62 (H1..H62 contiguous; next free H63; no new hypothesis allocated).
- Full suite verified claim: full suite 2214 run, 2214 OK (8 skipped) / 2214/2214/0 preserved (snapshot recorded 2026-12-20T14:33:09Z).
- Frozen hashes: canonical `7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390`; h10_fresh `4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d`; grid_result_ledger `9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1`; grid v3 config `1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176`; frontier `2ed08635db065faa8f13fc9afa0a6c12e00368cda51c5fb94abb58cb4f7335fb`.
- frontier catalog exhausted per the 2026-11-25 -003 re-audit (220 verified + 6127 blocked = 6347 walked, 0 newly discovered).
- `run_manifest.json` `session_record_latest` -> `session_record_verify_20261231T084849Z`; newest verified session `session_verify_20261231T084849Z.json`.

## Initial task for next agent

Prior agent task is complete on disk; the December 2026 refresh archive is still unpublished (`target_published=false` with `archive_alive=true`), so `cutoff_gate BLOCKED`. Confirm the current state before making any change.

1. Confirm durable-state guards GREEN: re-run the 19 guard modules — expect 112 tests OK, 0 failures. Run `python3 -m compileall -q scripts tests` (EXIT 0). Do NOT chase pre-existing non-guard failures.
2. Preserve BLOCKED status; do NOT refresh data or run a fresh sealed block. Do NOT re-probe `probe_month=2026-12` merely to change the timestamp; wait for genuine December archive publication or another independent unblocked task.
3. H10 nuance: the H10 cutoff gate is separately UNBLOCKED by the published October 2026 archive and the November 2026 probe is published, and the H10 November-vintage execution trigger is `on/after 2026-12-30` (hard date gate `date gate 2026-12-30`). However, executing the H10 November-vintage re-attempt requires running `eval_forward_block.py` (a fresh sealed-block evaluation), which is prohibited while December `target_published=false`. If the next agent judges the H10 re-attempt within its preregistration and finds a no-cost path that does not run a fresh sealed block, it is the highest-priority independent unblocked task; otherwise bounded verification. Do not allocate or validate any confirmatory candidate. Hold for the hard date gate `date gate 2026-12-30` before executing the H10 November-vintage re-attempt; the concrete next step once unblocked is `python3 scripts/probe_cutoff_gate.py --probe-month 2026-11` (only when cutoff >= 2026-11-29).
4. Before any candidate work: frontier catalog fully walked (220 verified + 6127 blocked = 6347 walked, 0 newly discovered). H58-H62 registered and complete (all EXPLORATORY_ONLY). H004V106 audit chain complete. If a genuinely new bounded no-cost question exists, preregister under H63 as EXPLORATORY_ONLY and complete it; otherwise bounded verification. Do not allocate or validate any confirmatory candidate. No new experiment ID required for bounded verification. Do not wait for a new experiment ID.
5. Register your session: write `research_state/session_verifications/session_verify_<UTC>.json` with a `probe_evidence` block matching the disk census (459: 272/51, 150/1, 37/0, newest `cutoff_probe_20261230T003351Z.json`), run `python3 scripts/record_session_record.py <record>` to repoint `session_record_latest`, copy `research_state/run_manifest.json` to root `run_manifest.json`, and copy the new record to both `research_state/session_record.json` and root `session_record.json`. Confirm git status shows only durable-state writes (no changes under `artifacts/` or `configs/`).
6. Then update `research_state/agent_handoff.md` and write a clear initial task message in `research_state/agent_task_message.md` for the following agent.

### Hard constraints

Do NOT relax 30-day maturity, the trailing-decile state rule, `MIN_ASSETS_DECILES=20`, or the per-look `alpha_k = 0.05/(k*(k+1))` rule. Free public data only; historical research only. Preserve DISPERSION-001/002 configs, inputs, artifacts and findings. Keep future evaluation blocks sealed. Do NOT refresh data or run a fresh sealed block while `target_published=false`. Preserve the frozen hashes and the defective archive unchanged.

(End of file)
