#!/usr/bin/env python3
"""H004V106 sealed-input vintage reconstruction audit (H62, EXPLORATORY_ONLY).

Bounded, read-only byte-level audit: reconcile every input hash recorded in the
canonical H004V106 forward block (`input_file_hashes`, 69 files) against the
current on-disk panels, classifying each input as exact-match,
line-prefix-truncatable (the sealed content is a leading prefix of the current
file), or unrestored (different vintage/schema, missing, or metadata-only).

If every computation-critical input (marketcap panel, all Binance klines and
funding CSVs, grid manifest/ledger) is exactly restorable, truncate them into a
temporary panel dir and recompute H004V106 via `eval_forward_block.py` on the
reconstructed vintage, comparing the estimate to the sealed estimate within
predeclared tolerances. If reconstruction is incomplete, no recomputation is run
and the verdict reports the restoration breakdown.

Writes a single artifact JSON under the experiment integrity_audit dir and never
touches frozen artifacts, panels, or the sealed block.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

EXP = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / EXP
PANEL_DIR = ART / "data" / "panels"
CANONICAL_BLOCK = ART / "forward_block" / "forward_block_evaluation.json"
CANONICAL_SHA256 = "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390"
SEALED_DIFF = 0.6165223953929935
DIFF_TOL = 1e-12
MEAN_TOL = 1e-9

VERDICT_RECONSTRUCTIBLE = "RECONSTRUCTIBLE"
VERDICT_PARTIAL = "PARTIAL_RECONSTRUCTION"
VERDICT_NOT = "NOT_RECONSTRUCTIBLE"

OUT_EXP = ROOT / "research_state" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-SEALED-VINTAGE-RECONSTRUCTION-001"


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def longest_prefix_match(sealed_hash: str, current: bytes):
    """Return (line_count, matched) for the longest line-prefix hashing to sealed_hash.

    Uses a running hash update so the scan is linear in file bytes.
    """
    sealed_digest = bytes.fromhex(sealed_hash)
    lines = current.splitlines(keepends=True)
    h = hashlib.sha256()
    matched_lines = None
    for i, line in enumerate(lines, start=1):
        h.update(line)
        if h.digest() == sealed_digest:
            matched_lines = i
            break
    return matched_lines


def classify(sealed_hash: str, current_path: Path | None):
    """Return dict with restoration classification for one input."""
    result = {"sealed_hash": sealed_hash, "current_path": str(current_path) if current_path else None}
    if current_path is None or not current_path.exists():
        result.update(status="MISSING", reason="no current file on disk", restored=False)
        return result
    current = current_path.read_bytes()
    if sha_bytes(current) == sealed_hash:
        result.update(status="RESTORED_EXACT", reason="current file byte-identical to sealed input", restored=True, current_bytes=len(current))
        return result
    hit = longest_prefix_match(sealed_hash, current)
    if hit is not None:
        result.update(status="RESTORED_PREFIX", reason=f"sealed input is leading prefix of current file ({hit} lines)", restored=True, prefix_lines=hit, current_lines=len(current.splitlines(keepends=True)))
        return result
    # Truncation at the sealed-data cutoff (last row <= 2026-09-30T00:00:00Z) is a
    # secondary restoration test; try it only for timestamped CSVs.
    cut_ts_ms = 1790899200000
    best_idx = None
    lines = current.splitlines(keepends=True)
    for i, line in enumerate(lines):
        parts = line.split(b",")
        ts = None
        for x in parts[:4]:
            try:
                v = int(x)
                if 10**12 < v < 10**14:
                    ts = v
                    break
            except ValueError:
                pass
        if ts is not None and ts <= cut_ts_ms:
            best_idx = i
    if best_idx is not None:
        trunc = b"".join(lines[: best_idx + 1])
        if sha_bytes(trunc) == sealed_hash:
            result.update(status="RESTORED_CUTOFF_TRUNCATION", reason="sealed input equals current file truncated at last row <= 2026-09-30T00:00:00Z", restored=True, cutoff_lines=best_idx + 1, current_lines=len(lines))
            return result
    result.update(status="UNRESTORED", reason="sealed input is neither byte-identical nor a line-prefix nor a cutoff-truncation of the current file", restored=False, current_bytes=len(current), current_lines=len(lines))
    return result


def computation_critical_keys(sealed_inputs: dict) -> list[str]:
    return [
        k for k in sealed_inputs
        if k.startswith("binance_klines_")
        or k.startswith("binance_funding_")
        or k == "marketcap_panel.csv"
        or k in ("grid_config_manifest.json", "grid_result_ledger.json")
    ]


def path_for_key(key: str) -> Path | None:
    if key.startswith("binance_") or key.startswith("marketcap_"):
        p = PANEL_DIR / key
        return p if p.exists() else None
    if key.startswith("grid_"):
        p = ART / key
        return p if p.exists() else None
    return None


def run_recompute(temp_panel_dir: Path, temp_out_dir: Path):
    import importlib
    sys.path.insert(0, str(ROOT / "scripts"))
    import eval_forward_block as efb  # noqa: import-not-at-top
    efb.PANEL_DIR = temp_panel_dir
    efb.OUT_DIR = temp_out_dir
    old = sys.argv
    sys.argv = ["eval_forward_block.py", "--data-cutoff", "2026-09-30", "--forward-block-start", "2025-01-01", "--output-dir", str(temp_out_dir)]
    try:
        rc = efb.main()
    finally:
        sys.argv = old
    out_path = temp_out_dir / "forward_block_evaluation.json"
    return rc, json.loads(out_path.read_text())


def main() -> int:
    canonical = json.loads(CANONICAL_BLOCK.read_text())
    canonical_sha = sha_file(CANONICAL_BLOCK)
    sealed_inputs = canonical.get("input_file_hashes", {})
    out_dir = OUT_EXP / "integrity_audit"
    out_dir.mkdir(parents=True, exist_ok=True)

    classifications = {}
    for key, sealed_hash in sealed_inputs.items():
        classifications[key] = classify(sealed_hash, path_for_key(key))

    restored = [k for k, v in classifications.items() if v.get("restored")]
    unrestored = [k for k, v in classifications.items() if not v.get("restored")]
    counts = {
        "total_inputs": len(sealed_inputs),
        "restored_count": len(restored),
        "unrestored_count": len(unrestored),
        "by_status": {},
    }
    for k, v in classifications.items():
        counts["by_status"][v["status"]] = counts["by_status"].get(v["status"], 0) + 1

    critical = computation_critical_keys(sealed_inputs)
    critical_restored = all(classifications[k].get("restored") for k in critical)

    verdict = VERDICT_NOT
    recompute = None
    if canonical_sha != CANONICAL_SHA256:
        verdict = VERDICT_NOT
        reason = "canonical block sha256 does not match pinned hash"
    elif critical_restored:
        verdict = VERDICT_RECONSTRUCTIBLE
        reason = "all computation-critical sealed inputs exactly restorable"
        # Reconstruct truncated copies into a temp panel dir.
        with tempfile.TemporaryDirectory(prefix="sealed_vintage_recon_") as td:
            temp_panel = Path(td) / "panels"
            temp_panel.mkdir()
            temp_out = Path(td) / "out"
            for k in critical:
                v = classifications[k]
                cur_path = Path(v["current_path"])
                if v["status"] == "RESTORED_EXACT":
                    shutil.copyfile(cur_path, temp_panel / cur_path.name)
                else:
                    lines = cur_path.read_bytes().splitlines(keepends=True)
                    n = v.get("prefix_lines") or v.get("cutoff_lines") or len(lines)
                    (temp_panel / cur_path.name).write_bytes(b"".join(lines[:n]))
            # also copy grid files at ART root (exact)
            for k in ("grid_config_manifest.json", "grid_result_ledger.json"):
                shutil.copyfile(ART / k, temp_panel / k)
            rc, recompute = run_recompute(temp_panel, temp_out)
            verdict = VERDICT_RECONSTRUCTIBLE if rc == 0 else VERDICT_NOT
    else:
        verdict = VERDICT_PARTIAL
        reason = "some computation-critical sealed inputs not restorable"

    result = {
        "experiment_id": "HARMONY-CRYPTO-EDGE-004-DISPERSION-003-SEALED-VINTAGE-RECONSTRUCTION-001",
        "hypothesis_id": "H62",
        "status": "EXPLORATORY_ONLY",
        "confirmatory_claim_allowed": False,
        "estimate_as_winner": False,
        "audit_utc": datetime.now(timezone.utc).isoformat(),
        "canonical_block": str(CANONICAL_BLOCK),
        "canonical_block_sha256": canonical_sha,
        "canonical_block_sha256_matches_pinned": canonical_sha == CANONICAL_SHA256,
        "sealed_high_low_diff_net_1x": SEALED_DIFF,
        "sealed_input_count": len(sealed_inputs),
        "restoration_counts": counts,
        "critical_inputs": critical,
        "critical_inputs_restored": critical_restored,
        "verdict": verdict,
        "verdict_reason": reason,
        "per_file": classifications,
    }
    if recompute is not None:
        result["recompute"] = {
            "recomputed_high_low_diff_net_1x": recompute.get("high_low_diff_net_1x"),
            "recomputed_spread_net_mean": recompute.get("spread_net_1x_mean"),
            "recomputed_spread_gross_mean": recompute.get("spread_gross_mean"),
            "recomputed_n_formations": recompute.get("n_formations"),
            "recomputed_state_counts": recompute.get("state_counts"),
            "diff_matches_sealed": abs((recompute.get("high_low_diff_net_1x") or 0) - SEALED_DIFF) <= DIFF_TOL,
        }

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"sealed_vintage_reconstruction_{ts}.json"
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"verdict": verdict, "restored": len(restored), "unrestored": len(unrestored), "critical_restored": critical_restored, "artifact": str(out_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
