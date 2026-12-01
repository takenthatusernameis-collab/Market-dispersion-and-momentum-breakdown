# Durable-State Regression Repair — 2026-12-01T12:14:02Z

Status: EXPLORATORY_ONLY / INCONCLUSIVE (operational repair). Read-only w.r.t. frozen artifacts. No data refreshed; no probe re-run; no sealed block run; no commit.

## Trigger

The durable handoff's prior task was: hold the confirmatory H10 track, do NOT re-probe the known-blocked November 2026 endpoint (no-loop rule; next real decision point ~2026-12-09), and advance one bounded no-cost independent task. On arrival the working tree was clean, but the durable state the 2026-12-01T05:01:25Z session left was RED: `python3 -m unittest` over the 15 durable-state guard modules reported **27 failures / 79 tests**, contradicting the handoff's "79/79" claim. Repairing this regression is the highest-priority unblocked action and a prerequisite for any clean handoff.

## Root cause

Commit `17790dc3` (2026-12-01T05:01:25Z) rewrote `research_state/agent_task_message.md` from its prior GREEN structure into free prose, dropping every guard-required literal:

1. the `durable-state guards \`tests.<module>\` + ... -> N/N OK` module-list clause (replaced with a bare `durable-state guards 79/79 OK.`);
2. the `full suite <N> run, <N> OK (<S> skipped)` quote (the count no longer directly followed `full suite`, so `SUITE_COUNT_RE` failed);
3. the `frontier catalog exhausted ... (2026-11-25 -003 re-audit ...)` reference (the `-003 re-audit` anchor was removed);
4. the `date gate 2026-11-30` quote;
5. the `newest verified session \`session_verify_*.json\`` and `\`session_record_latest\` -> \`session_record_verify_*\`` pointers;
6. the `Recompute probe counts from disk` rule line;
7. the entire `## When November 2026 UNBLOCKED` runbook.

It also appended a stray `"` to the task message, and the handoff carried a malformed duplicate `2026-12-01T04:30:00Z` entry (an empty `## Previous session — 2026-12-01T04:30:00Z` heading followed by a second `## Session summary — 2026-12-01T04:30:00Z (this session)` heading holding the real body) plus a stray `"` after the `04:58:32Z` heading.

## Repair

- Restored `research_state/agent_task_message.md` from the last GREEN structure (2026-12-01T04:58:32Z, commit `620fecb7`) with **unchanged ground-truth values** (suite 2001/2001/0 8 skipped; guards 79/79 over the same 15 modules; probe census 420 = 2026-10:(271,50) + 2026-11:(149,0), newest `cutoff_probe_20261130T112422Z.json`; frontier 220 verified / 6127 blocked / 6347 walked / 0 newly discovered, 2026-11-25 -003 re-audit PASS; date gate 2026-11-30; newest session `session_verify_20261130T120800Z.json` / `session_record_latest` -> `session_record_verify_20261130T120800Z`; next_sequence_number 57), updated the header timestamp and the "Initial task" narrative to record this repair, and removed the stray `"`.
- Repaired `research_state/agent_handoff.md`: added this session's `(this session)` entry at the top, re-marked the 05:01:25Z entry as `## Previous session`, merged the empty `04:30:00Z` heading into the single real body block, and removed the stray `"`.
- Reworded the repair note to avoid the literal `frontier catalog exhausted` anchor (which `_claim_line` would otherwise match before the real claim line).

## Verification (exact commands / outcomes)

- `python3 -m unittest tests.test_task_message_artifact_counts tests.test_task_message_frozen_hashes tests.test_task_message_gate_date tests.test_task_message_guard_count tests.test_task_message_hard_constraint_literals tests.test_task_message_manifest_latest tests.test_task_message_next_sequence_number tests.test_task_message_next_task_concrete tests.test_task_message_newest_session tests.test_task_message_probe_evidence tests.test_task_message_suite_count tests.test_task_message_frontier_exhaustion tests.test_handoff_session_entries tests.test_verified_test_claim_guard tests.test_frozen_tree_integrity_audit_committed` -> **Ran 79 tests, OK**.
- `python3 -m unittest discover -s tests` -> **Ran 2001 tests, OK (skipped=8)**.
- Frozen hashes byte-unchanged (sha256): canonical `7234fc4e…`, h10_fresh `324ab1e6…`, grid_result_ledger `0184f2d3…`, grid v3 config `1ff4c1f2…`, frontier `6c3d4451…`.
- `git status --short` -> only `research_state/agent_handoff.md` and `research_state/agent_task_message.md` modified (+ this memo). No frozen artifact touched.

## Conclusion

Internal/operational integrity repair PASS. Not confirmatory evidence; does not unlock the frozen H10 track. November 2026 probe remains BLOCKED (`target_published=false`); H10 cutoff gate UNBLOCKED via the published 2026-10 archive. Next real decision point ~2026-12-09.