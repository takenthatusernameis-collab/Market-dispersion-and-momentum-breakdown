# DISPERSION-003 panel observation-date / data-cutoff discipline audit — 2026-12-01T032637Z

## Scope
Read-only, independent audit of the CURRENT on-disk DISPERSION-003 price/funding/market-cap
panels under `artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/data/panels/`, to determine the
exact **data-cutoff** the gate-day fresh-block runbook must pass to
`scripts/eval_forward_block.py` (red-team gap **G2**: `--data-cutoff` must be a real panel
observation date, else the evaluator aborts).

This audit does NOT modify, refresh, or re-run any panel, cell or block; does NOT reuse the
inspected development grid or the inspected forward block as fresh confirmation; and does NOT
validate/refute/unlock the frozen confirmatory H10 track. It is an integrity/operational check
on already-frozen inputs, NOT a holdout and NOT independent confirmation.

Motivation: the prior panel-coverage lineage audit
(`research_state/DISP_003_PANEL_COVERAGE_LINEAGE_AUDIT_20261112T162052Z.json`, 2026-11-12)
predates the most recent data refresh (panels now extend to 2026-10-31), and no committed audit
pins the *exact* `--data-cutoff` value the gate-day runbook must use or the price-vs-marketcap
max-date distinction that G2 depends on. This closes that gap.

## Method
Mirrors `scripts/eval_forward_block.py` loaders exactly (`load_binance_panel` for klines/funding,
`derive_data_cutoff` = max kline `date` across all panels, `build_price_wide_all` index = union of
klines dates). Stdlib + pandas only; no network, no repo writes. SHA-256 of every panel input
recorded for provenance (65 files: 32 klines + 32 funding + 1 marketcap).

## Findings

| Check | Result |
|---|---|
| klines panels / funding panels | 32 / 32 |
| symbol set agreement (klines vs funding) | PASS (0 klines-only, 0 funding-only) |
| klines overall min → max UTC date | 2023-01-01 → 2026-10-31 |
| distinct panel dates (klines union) | 1399 |
| evaluator `derive_data_cutoff` (max kline date) | **2026-10-31** |
| derived cutoff is a panel observation date (G2) | PASS (member of px_wide index) |
| last BTC kline candle close_time | 2026-10-31T23:59:59.999Z → fully closed before now (2026-12-01) |
| marketcap_panel max date | 2026-11-03 (32 assets, 43996 rows) |
| marketcap max vs klines max | marketcap extends **3 days beyond** klines |
| klines laggards vs global max | EOSUSDT (max 2025-05-21, 872 rows), MATICUSDT (max 2024-09-11, 620 rows) |
| funding laggards vs global max | none (32/32 reach 2026-10-31) |
| max-date distribution (klines) | 2026-10-31 ×30, 2025-05-21 ×1 (EOS), 2024-09-11 ×1 (MATIC) |
| input files hashed | 65 |

Per-asset klines max = 2026-10-31 for 30/32 assets; the two laggards are EOSUSDT (2025-05-21)
and MATICUSDT (2024-09-11), consistent with EOS delisting/renaming and the MATIC→POL migration.
Their funding panels still run to 2026-10-31, but their price series stop earlier; the no-forward-fill
rule correctly excludes them from late formations rather than carrying stale prices.

## Key refinement of gap G2 (gate-day `--data-cutoff`)
- The price index (`px_wide`) is built from **klines only**, so the only admissible `--data-cutoff`
  values are klines observation dates. The current klines max is **2026-10-31**.
- The marketcap panel legitimately extends to **2026-11-03**; passing `--data-cutoff 2026-11-03`
  (the marketcap max) would raise `ValueError: data cutoff 2026-11-03 is not a panel observation
  date` and abort the run. The gate-day cutoff must be the **klines-derived max**, not the
  marketcap max.
- Safest gate-day invocation: OMIT `--data-cutoff` and let `derive_data_cutoff` compute it from the
  refreshed klines, OR pass the refreshed klines max explicitly. After a gate-day
  `refresh_free_data.py` run, recompute the klines max and use that date.
- The last kline candle (2026-10-31) is fully closed (close_time 2026-10-31T23:59:59.999Z), so the
  "latest fully closed UTC daily candle" requirement is satisfied for the current panels.

## Interpretation
- The current panels are internally consistent for a forward block: 32/32 klines and funding symbols
  agree, the derived cutoff (2026-10-31) is a genuine fully-closed panel observation date, and the
  two price laggards (EOS, MATIC) are correctly handled by the no-forward-fill rule.
- The one actionable correction to the existing G2 guidance: the binding cutoff is the **klines**
  max (2026-10-31), which currently trails the marketcap max (2026-11-03) by 3 days; using the
  marketcap max as `--data-cutoff` would abort the evaluator.
- Limitations: this audit reads the CURRENT on-disk panels only; it does not re-derive eligibility,
  re-estimate any outcome, or re-run the evaluator. The gate-day refresh will change these dates;
  the runbook must recompute the klines max after refresh.
- Status: PASS on panel cutoff discipline for the current inputs; EXPLORATORY_ONLY / INCONCLUSIVE as
  evidence of an economic edge. Does not validate, replace, or unlock the frozen confirmatory H10
  track. Not a winner.

## Related
- Evaluator G2 enforcement: `scripts/eval_forward_block.py:433-434` (`data cutoff ... is not a panel
  observation date`), `derive_data_cutoff` at `:115-125`.
- Red-team gap source: `research_state/red_team_runbook_audit_20261201T002618Z.md` (G2).
- Prior panel lineage audit (pre-refresh): `research_state/DISP_003_PANEL_COVERAGE_LINEAGE_AUDIT_20261112T162052Z.json`.
- Frozen canonical block hash (unchanged): 7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390.
- No frozen artifact touched; no data refreshed; no probe re-run; no sealed block run.