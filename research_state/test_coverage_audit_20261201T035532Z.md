# Test Coverage Audit — Core Scripts (2026-12-01T03:55:32Z)

Status: EXPLORATORY_ONLY / INCONCLUSIVE. Read-only audit. No frozen artifact touched; no data refreshed; no probe re-run; no sealed block run; no commit.

Scope: `scripts/probe_cutoff_gate.py`, `scripts/eval_forward_block.py`, `scripts/refresh_free_data.py`, `scripts/fetch_binance_data.py`, `scripts/panel_normalization_plan.py`, `scripts/panel_wave_b_acquisition.py`, `scripts/panel_archive_probe.py`.

## Test-reference counts (excluding __pycache__)
- probe_cutoff_gate: 16 test modules (cutoff_probe, pre_gate_readiness*, source-integrity seams/committed, option_a_runbook_cli, task_message guards).
- eval_forward_block: 65 test modules (maturity, seams, accounting, sequential alpha, H10 confirmatory gate, output-dir, integrity).
- refresh_free_data: 10 test modules, mostly provenance/credential-hygiene; only 2 direct (`test_cutoff_probe`, `test_refresh_provenance_boundaries`).
- fetch_binance_data: 4 test modules (seams + credential hygiene); no end-to-end CLI test.
- panel_normalization_plan: 2 test modules.
- panel_wave_b_acquisition: 2 test modules.
- panel_archive_probe: 4 test modules (probe + reconciliation).

## Critical untested paths (confirmatory-relevant)
1. `refresh_free_data.py` main CLI invocation with `--binance-assets` (default only btc,eth) — G5a gap; no test exercises the 32-asset path or `--price-end`/`--cap-end` overrides.
2. `fetch_binance_data.py` hardcoded 2020-01..2024-12 range — no test asserts the range is not used for the gate-day refresh (G5).
3. `panel_normalization_plan.py` / `panel_wave_b_acquisition.py` — only 2 modules each; no branch coverage on missing-symbol or partial-window paths.
4. `panel_archive_probe.py` — no test for a probe_month with zero published archives (the currently blocked November 2026 case).

## Exploratory-only gaps
- Coverage measurement tooling (`coverage`) is not installed; line/branch percentages not computable in this environment. No new dependency added (free/no-cost constraint).

## Conclusion
Coverage is broad for `eval_forward_block` and `probe_cutoff_gate`; thin for the data-refresh and acquisition scripts that carry the G5 unblock path. Recommend adding seam tests for the 32-asset refresh path and the blocked-probe case before the 2026-12-09 decision point. Does not unlock the frozen H10 track.
