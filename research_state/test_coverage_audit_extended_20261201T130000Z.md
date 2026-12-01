# Test Coverage Audit — Extended Data Acquisition & Panel Processing Scripts (2026-12-01T13:00:00Z)

Status: EXPLORATORY_ONLY / INCONCLUSIVE. Read-only audit. No frozen artifact touched; no data refreshed; no probe re-run; no sealed block run; no commit.

Scope: `scripts/fetch_coinmetrics_marketcap.py`, `scripts/fetch_missing_october_zips.py`, `scripts/panel_wave_a_acquisition.py`, `scripts/panel_wave_a_normalization.py`, `scripts/panel_wave_b_normalization.py`, `scripts/normalize_binance_panels.py`, `scripts/rebuild_binance_panels.py`. These are the data acquisition and panel processing scripts not covered in the prior core-scripts audit (`research_state/test_coverage_audit_20261201T035532Z.md`).

## Test-reference counts (excluding __pycache__)

- fetch_coinmetrics_marketcap: 1 test module (`test_fetch_coinmetrics_marketcap_seams.py`) — seam/mock tests only.
- fetch_missing_october_zips: 1 test module (`test_fetch_missing_october_zips_seams.py`) — seam/mock tests only.
- panel_wave_a_acquisition: 1 test module (`test_panel_wave_a_acquisition.py`) — seam tests.
- panel_wave_a_normalization: 1 test module (`test_panel_wave_a_normalization.py`) — seam tests.
- panel_wave_b_normalization: 1 test module (`test_panel_wave_b_normalization.py`) — seam tests.
- normalize_binance_panels: 1 test module (`test_normalize_binance_panels.py`) — seam tests.
- rebuild_binance_panels: 0 test modules — **no test coverage**.

## Critical untested paths (confirmatory-relevant)

1. **`rebuild_binance_panels.py` — zero test coverage**. This script rebuilds the Binance klines/funding panels from raw zips; it is the canonical reconstruction path for the panels that feed `eval_forward_block.py` and the H10 confirmatory track. No seam tests, no CLI tests, no end-to-end tests.

2. **`fetch_coinmetrics_marketcap.py` — only 1 seam test module**. The script fetches the CoinMetrics market-cap data that drives the point-in-time eligibility universe (the expanding-universe arm of DISPERSION-003). No test exercises the full CLI with `--cap-start`/`--cap-end` overrides used in the gate-day refresh (G5), and no test asserts the CoinMetrics URL construction for all 32 assets.

3. **`fetch_missing_october_zips.py` — only 1 seam test module**. This script is explicitly flagged in the G5 red-team audit (`research_state/red_team_gate_day_refresh_audit_20261201T020416Z.md`) as the wrong tool for the gate-day refresh (it only fetches October 2024). No test asserts it is not invoked by the refresh path.

4. **`panel_wave_a_acquisition.py` / `panel_wave_a_normalization.py` / `panel_wave_b_normalization.py` — only 1 seam test module each**. These scripts implement the panel acquisition and normalization pipeline (Wave A and Wave B). No branch coverage on missing-symbol, partial-window, or provenance-boundary paths. No test for the `--binance-assets` all-32 path.

5. **`normalize_binance_panels.py` — only 1 seam test module**. This script merges klines, funding, and marketcap into the final panels. No test for the eligibility-rule branch (MIN_ASSETS_DECILES=20, trailing-decile state rule) or the no-forward-fill exclusion logic (EOSUSDT, MATICUSDT).

## Exploratory-only gaps

- Coverage measurement tooling (`coverage`) is not installed; line/branch percentages not computable in this environment. No new dependency added (free/no-cost constraint).
- The audit is read-only and compile-only; it does not execute the test suites.

## Conclusion

Coverage is thin (1 seam module each) for the CoinMetrics fetch, October-only fetch, and panel Wave A/B normalization scripts, and **absent** for `rebuild_binance_panels.py` which is the canonical panel reconstruction path. The prior audit (`test_coverage_audit_20261201T035532Z.md`) already flagged the G5a gap in `refresh_free_data.py` (now closed by `tests/test_refresh_free_data_seams.py`, 22 tests). The gaps here are in the upstream data-acquisition and panel-reconstruction layer that feeds the confirmatory H10 track. Recommend adding seam tests for `rebuild_binance_panels.py` and CLI-override tests for `fetch_coinmetrics_marketcap.py` before the 2026-12-09 decision point. Does not unlock the frozen H10 track.

## Effect on durable state

None on outcomes: this memo is additive. No frozen artifact touched, no probe re-run (November 2026 probe remains BLOCKED, `target_published=false`), no data refreshed, no fresh sealed block run, no commit. Suite remains GREEN (2001 run, 2001 OK, 8 skipped); durable-state guards 79/79.