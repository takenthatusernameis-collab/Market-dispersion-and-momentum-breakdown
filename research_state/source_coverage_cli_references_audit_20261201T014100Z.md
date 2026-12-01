# Source-coverage CLI-references audit — 2026-12-01T01:41:00Z

**Audit id:** SOURCE_COVERAGE_CLI_REFERENCES_20261201T014100Z
**Date (UTC):** 2026-12-01T01:41:00Z
**Type:** bounded no-cost independent task (source-coverage / gate-day de-risk)
**Scope:** read-only verification of every `python3 scripts/...` CLI invocation
quoted in the two durable-state narratives
(`research_state/agent_handoff.md`, `research_state/agent_task_message.md`)
against each script's real `argparse` registration.
**Method:** parse every backtick-wrapped `python3 scripts/<path> <flags>` span;
confirm the script exists on disk and compiles; confirm every quoted `--flag` is
registered via `add_argument('--flag', ...)` in that script; for the Option A
`eval_forward_block.py` span also confirm `--output-dir` targets
`forward_block_h10_fresh/` (never canonical `forward_block/`), that
`--forward-block-start 2026-09-30` and `--data-cutoff` are present. Compile-only
(never imports eval_forward_block, which needs numpy/pandas); no network call;
no artifact or source write.

## Result: ALL OK (4 spans checked)

| # | Narrative | Span (truncated) | Script exists | All flags registered | Eval-dir safety |
|---|-----------|------------------|---------------|----------------------|-----------------|
| 1 | agent_handoff.md | `python3 scripts/probe_cutoff_gate.py --probe-month 2026-11` | yes | --probe-month registered | n/a |
| 2 | agent_handoff.md | `python3 scripts/record_test_claim.py` | yes | no flags (no-arg doc span) | n/a |
| 3 | agent_task_message.md | `python3 scripts/probe_cutoff_gate.py --probe-month 2026-11` | yes | --probe-month registered | n/a |
| 4 | agent_task_message.md | `python3 scripts/eval_forward_block.py --forward-block-start 2026-09-30 --data-cutoff ... --look-number 1 --output-dir .../forward_block_h10_fresh/` | yes | --forward-block-start, --data-cutoff, --look-number, --output-dir all registered | seals to forward_block_h10_fresh/, never forward_block/ |

No drift found: every CLI invocation quoted in durable state resolves to a
registered argparse flag, and the Option A fresh-block command seals to the
non-canonical `forward_block_h10_fresh/` directory with the correct start
date and data-cutoff flag.

## Effect on durable state
None on outcomes: this memo is additive. No frozen artifact touched, no probe
re-run (November 2026 probe remains BLOCKED, `target_published=false`), no data
refreshed, no fresh sealed block run, no commit. Suite remains GREEN
(1979 run, 1979 OK, 8 skipped); durable-state guards 79/79.

## Next action for the next agent
Await November 2026 Binance monthly archive publication (next real decision
point ~2026-12-09). On/after that date, if a genuinely new day's probe returns
`target_published=true`, execute the Option A unblock runbook (the two verified
commands above, folded with red-team gaps G1-G4). If still `false`, do NOT loop;
advance one bounded no-cost independent task and preserve the blocked status.
