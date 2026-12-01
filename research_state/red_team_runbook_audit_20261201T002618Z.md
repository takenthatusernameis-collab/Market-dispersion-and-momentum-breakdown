# Red-team audit — Option A unblock runbook (H10 fresh sealed block)

**Audit id:** RED_TEAM_OPTION_A_RUNBOOK_20261201T002618Z
**Date (UTC):** 2026-12-01T00:26:18Z
**Scope:** read-only adversarial review of the "When November 2026 UNBLOCKED" runbook in
`research_state/agent_task_message.md` against the committed evaluator
`scripts/eval_forward_block.py` (sha256 aa25b3ae…), the sequential alpha-spending module
`scripts/alpha_spending.py` (sha256 dbf82dad…) and the frozen H10 fresh block
`artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block_h10_fresh/forward_block_evaluation.json`
(sha256 324ab1e6…).
**Verdict:** runbook is directionally correct but **incomplete on four load-bearing points**
(none of which is a look-ahead or a frozen-artifact breach; all are caller-side omissions that
could cause a mis-sealed or mis-counted fresh block). No frozen artifact was read-modified;
no probe was re-run; no data refreshed.

## What the runbook gets right
- Writes the fresh block to `forward_block_h10_fresh/` and never `forward_block/` — matches the
  evaluator's `--output-dir` contract (eval_forward_block.py:95-102, 408-411) and the
  `test_orphan_h10_variant_dirs_are_never_promotable` / `test_canonical_block_git_pinned` pins.
- Requires `n_high>0 AND n_low>0` before any magnitude claim — matches the evaluator's IMMATURE
  path (overlap_aware_interval returns IMMATURE when either state is empty, lines 331-345) and
  the `MIN_STATE_FORMATIONS=5` floor (line 58, 682).
- Keeps the 30-day maturity, `MIN_ASSETS_DECILES=20`, trailing-decile state rule and
  `alpha_k = 0.05/(k*(k+1))` — matches lines 45, 66, 293-320 and the alpha_spending module.
- Requires economic significance after costs + Holm across the complete family before any
  confirmatory claim — matches the gate at lines 671-701 (`confirmatory_claim_allowed` is False
  until `confirmatory_holm_significant` is filled by the caller).

## Gaps found (each is a concrete caller-side omission)

### G1 — `--look-number` is not specified; the default silently resets the look counter
The runbook never passes `--look-number`. The evaluator defaults it to `1`
(eval_forward_block.py:103-111) and writes `sequential_look_number`, `sequential_alpha_k`,
`sequential_look_consumes_budget` into the artifact (lines 649-669). The look counter must
advance **only** on a MATURE look (`n_high>0 and n_low>0`, line 651). If the first fresh block
is IMMATURE (expected: the trailing-decile rule needs 30 prior in-block dispersions, lines
293-320, so the first ~30 formations are `mid`), the look consumes no budget and k **must stay
1**. A future session that re-runs without `--look-number` after a mature look would silently
reset k to 1 and re-spend alpha_1, breaking the alpha-spending budget.
**Fix to runbook:** "Pass `--look-number 1` for the first fresh look. After a MATURE look
(`sequential_look_mature=true` / `sequential_look_consumes_budget=true`) increment k by 1 for
the next look; after an IMMATURE look pass the SAME k again."

### G2 — `--data-cutoff` must be an actual panel observation date, not a calendar guess
The evaluator raises `ValueError(f"data cutoff {data_cutoff} is not a panel observation date")`
when the cutoff is not present in the kline panel index (lines 432-434). The runbook says
`--data-cutoff <new cutoff>` without warning that the value must be the **latest fully closed
UTC daily candle that actually exists in the refreshed panels** (a real date row), not the
nominal month-end. A 2026-11-30 cutoff will fail if the last panel row is 2026-11-29.
**Fix to runbook:** "Set `--data-cutoff` to the max date present in the refreshed Binance kline
panels (the latest fully closed UTC daily candle); it must be a panel observation date or the
evaluator aborts."

### G3 — "verify H004V106 unchanged" must be the git-blob hash, not a disk re-read
The runbook says "verify H004V106 unchanged" but does not name the value or the method. The
canonical block is pinned byte-identical to its committed blob by
`tests/test_canonical_block_git_pinned.py` (sha256 7234fc4e…). A disk-only check can pass a
locally-modified block.
**Fix to runbook:** "Verify the canonical block sha256 7234fc4e…23b8dd07…f815390 equals BOTH
`sha256sum` of the file AND `git show HEAD:<path>`; confirm the other four frozen hashes
(h10_fresh 324ab1e6…, grid_result_ledger 0184f2d3…, grid v3 config 1ff4c1f2…, frontier
6c3d4451…) are unchanged."

### G4 — `confirmatory_holm_significant` is left `None` by the evaluator; the caller must fill it
The evaluator records `confirmatory_holm_significant = None  # caller fills` (line 688) and
`confirmatory_claim_allowed` is therefore always False at seal time (lines 689-691). The
runbook's "Holm across complete family before any confirmatory claim" is correct but does not
say the field is written `None` and must be recomputed by the caller against
`grid_result_ledger.json` (216 cells) at `alpha_k`, then the artifact re-written with the filled
value. Without this, a reader could mistake the sealed `confirmatory_claim_allowed: false` for a
tested-and-failed gate rather than a pending one.
**Fix to runbook:** "After sealing, recompute Holm across all 216 cells of
grid_result_ledger.json at the artifact's `sequential_alpha_k`; write the boolean into
`confirmatory_holm_significant`; only then is `confirmatory_claim_allowed` meaningful. A `false`
before that fill is PENDING, not a failed test."

## Non-findings (checked and clean)
- No look-ahead: the evaluator seals by excluding formations whose forward horizon is not
  completed by the cutoff (lines 428-438, 509-513); no truncated outcomes.
- No frozen-artifact write: `--output-dir` redirects all writes (lines 408-411, 703-721); the
  canonical path is read-only.
- No cost/funding omission in the code path: `COST_1X` is applied (line 541); funding is loaded
  but unused by the anchor (documented limitation, not a runbook defect).
- No multiplicity leakage in the evaluator: it does not search parameters; the caller owns Holm.

## Effect on the durable state
None. This memo is additive. The frozen frontier (6c3d4451…), probe census (420 / 2026-10:(271,50)
/ 2026-11:(149,0) / newest cutoff_probe_20261130T112422Z.json), suite count (1979 run, 1979 OK,
8 skipped) and registry next_sequence_number (57) are all unchanged. November 2026 probe remains
BLOCKED (target_published=false). No re-probe (no-loop rule).

## Recommended next action for the next agent
Fold G1-G4 into the "When November 2026 UNBLOCKED" runbook in `agent_task_message.md` at the next
gate-day edit (do not edit frozen artifacts). Until then, the existing runbook plus this memo is
sufficient to execute the unblock correctly. Real decision point ~2026-12-09.