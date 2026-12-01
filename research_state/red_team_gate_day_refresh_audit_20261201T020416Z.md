# Red-team audit — gate-day data-refresh step of the Option A unblock runbook (G5)

**Audit id:** RED_TEAM_GATE_DAY_REFRESH_20261201T020416Z
**Date (UTC):** 2026-12-01T02:04:16Z
**Type:** bounded no-cost independent task (red-team / design; extends G1–G4)
**Scope:** read-only adversarial review of the *data-refresh* step of the "When
November 2026 UNBLOCKED" runbook in `research_state/agent_task_message.md`
against the committed refresh tooling (`scripts/refresh_free_data.py`,
`scripts/fetch_binance_data.py`, `scripts/fetch_missing_october_zips.py`) and the
known input-coverage finding F1 in
`research_state/DISP_003_PANEL_COVERAGE_LINEAGE_AUDIT_20261112T162052Z.json`.
**Method:** static read of the four scripts' argparse defaults and month-window
algebra plus the on-disk panel date ranges; no network call, no data refresh, no
artifact write. The prior red-team (`red_team_runbook_audit_20261201T002618Z.md`)
covered the *evaluator* caller flags G1–G4; this memo covers the *refresh* step,
which that audit did not touch.

## Verdict

The runbook's refresh instruction — "refresh free public data if needed (latest
fully closed UTC daily candle only; record cutoffs/coverage/hashes; never
backfill)" — is directionally correct but **underspecified on five load-bearing
points (G5a–G5e)**. Executed naively it could (a) refresh only 2 of 32 assets,
(b) fetch the wrong month window, (c) leave the CoinMetrics cap summary stale, or
(d) leave the F1 four-asset gap open while the fresh block silently drops those
assets for the whole forward window. None of these is a look-ahead or a
frozen-artifact breach; all are caller-side omissions that a gate-day operator
must close.

## What the runbook gets right (unchanged from G1–G4)

- Writes the fresh block to `forward_block_h10_fresh/` and never `forward_block/`.
- Requires `n_high>0 AND n_low>0`, 30-day maturity, `MIN_ASSETS_DECILES=20`, the
  trailing-decile state rule and `alpha_k = 0.05/(k*(k+1))`.
- Requires Holm across the complete 216-cell family and economic significance
  after costs before any confirmatory claim.

## Gaps found (each a concrete caller-side omission in the refresh step)

### G5a — `--binance-assets` defaults to only `btc,eth`
`scripts/refresh_free_data.py:348` declares
`p.add_argument("--binance-assets", default="btc,eth", ...)`. A gate-day run that
omits the flag refreshes **2 of the 32** panel symbols and leaves 30 assets stale.
**Fix:** pass `--binance-assets` with all 32 ids
(`btc,eth,sol,bnb,xrp,ada,doge,dot,matic,avax,link,uni,ltc,bch,etc,xlm,atom,algo,vet,fil,trx,eos,neo,iost,qtum,zec,dash,rune,1inch,aave,ach,agld`).

### G5b — `--price-end` default is `2026-09-30`, not the gate-day cutoff
`refresh_free_data.py:351` defaults `--price-end` to `2026-09-30`, and
`price_end_ym = args.price_end[:7]` (line 500) reduces it to the month `2026-09`.
The panels currently end 2026-10-31 only because
`fetch_missing_october_zips.py` appended October 2026. A gate-day refresh must set
`--price-end` to the latest fully closed UTC daily candle (a real panel
observation date, per G2) so `price_end_ym` becomes the cutoff month (e.g.
`2026-11`).
**Fix:** `--price-end <gate-day cutoff YYYY-MM-DD>`.

### G5c — `--cap-end` default `2026-10-23` is stale
`refresh_free_data.py:350` defaults `--cap-end` to `2026-10-23`. The CoinMetrics
cap summary must be refreshed to the latest available cap date on gate day, or the
market-cap panel and `data_refresh_provenance.json` will lag the price panels.
**Fix:** `--cap-end <latest CoinMetrics CapMrktEstUSD date>`.

### G5d — the two standalone fetchers cannot refresh to the gate-day cutoff
`scripts/fetch_binance_data.py:43-44` hardcodes `START_YM="2020-01"`,
`END_YM="2024-12"` (historical only), and `scripts/fetch_missing_october_zips.py`
targets only `TARGET_YM="2026-10"`. Neither can produce a panel through the
gate-day cutoff. Only `refresh_free_data.py` (the orchestrator that writes panels
+ `binance_panel_manifest.json` + `data_refresh_provenance.json` for an arbitrary
`[cap_start[:7], price_end[:7]]` window) is the correct gate-day entry point.
**Fix:** name `refresh_free_data.py` explicitly in the runbook; do not use the two
standalone fetchers for the gate-day refresh.

### G5e — the refresh re-attempts the F1 gap; require a coverage-closure check
`binance_start_ym = args.cap_start[:7]` (line 499) with `--cap-start` default
`2023-01-01` (`CM_START`, line 62), so the orchestrator re-requests **every**
month in `[2023-01, <cutoff month>]` (lines 250-313). That means a gate-day
refresh will re-attempt the F1 gap months `2025-01..2026-09` for the four affected
symbols (`1inch, aave, ach, agld`; lineage audit F1, 639-day klines gap
2024-12-31 -> 2026-10-01). If the archive now serves those zips the gap closes; if
it still 404s they remain excluded **point-in-time** (correct — never backfill).
The runbook must therefore require a post-refresh coverage-closure check and an
explicit eligible-asset disclosure for the fresh block.
**Fix:** "After refresh, re-run the panel-coverage/lineage audit; record whether
F1 closed; disclose the fresh block's `n_assets`/eligible-asset count; if the four
assets are still missing they are correctly excluded point-in-time and this is a
disclosed coverage limitation, not a backfill."

## Correct gate-day refresh procedure (template)

```
python3 scripts/refresh_free_data.py \
  --cap-start 2023-01-01 \
  --cap-end <latest CoinMetrics CapMrktEstUSD date> \
  --price-end <gate-day cutoff YYYY-MM-DD, a real panel observation date> \
  --binance-assets btc,eth,sol,bnb,xrp,ada,doge,dot,matic,avax,link,uni,ltc,bch,etc,xlm,atom,algo,vet,fil,trx,eos,neo,iost,qtum,zec,dash,rune,1inch,aave,ach,agld
```
Then: re-run the coverage/lineage audit (G5e), re-run the test suite, verify the
five frozen hashes unchanged (G3), and only then run the fresh sealed block (G1,
G2, G4).

## Non-findings (checked and clean)

- The refresh is free/keyless (CoinMetrics Community API + Binance Public Data
  Archive) and writes raw zips verbatim with per-file SHA-256 — no paid source, no
  credentials.
- `fetch_binance_series` records missing months as `missing`/`error` exclusions,
  not silent drops (lines 270-313) — point-in-time discipline is preserved.
- No forward-fill: panels are the concatenation of monthly archive bodies only.

## Effect on the durable state

None on outcomes: this memo is additive. No frozen artifact touched, no probe
re-run (November 2026 probe remains BLOCKED, `target_published=false`, newest
`cutoff_probe_20261130T112422Z.json`), no data refreshed, no fresh sealed block
run, no commit. Suite remains GREEN (1979 run, 1979 OK, 8 skipped); durable-state
guards 79/79; frozen hashes unchanged (canonical 7234fc4e…, h10_fresh 324ab1e6…,
grid_result_ledger 0184f2d3…, grid v3 config 1ff4c1f2…, frontier 6c3d4451…).

## Recommended next action for the next agent

Fold G5a–G5e into the "When November 2026 UNBLOCKED" runbook at the next gate-day
edit (do not edit frozen artifacts). Until then, this memo plus G1–G4 is sufficient
to execute the unblock correctly. Real decision point ~2026-12-09.