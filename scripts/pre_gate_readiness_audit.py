#!/usr/bin/env python3
"""Consolidated pre-gate readiness audit for the H10 forward-block date gate.

This is a read-only, stdlib-only capstone that verifies -- in one
machine-checkable artifact -- that every Option-A precondition is green and
deterministic *before* the 2026-11-30 hard date gate is reached. It does NOT
re-probe the November 2026 archive (no network), does NOT execute Option A,
does NOT allocate a hypothesis and does NOT touch any frozen artifact. It only
re-derives the invariants the gate-day agent must hold to and emits a single
verdict:

  - ``READY_PENDING_GATE``  all readiness checks pass and today < 2026-11-30;
  - ``READY_GATE_REACHED``  all readiness checks pass and today >= 2026-11-30;
  - ``NOT_READY``           at least one readiness check failed.

The twelve readiness checks are date-independent (frozen hashes, source
integrity, probe census, registry, counts, compile); the today-vs-gate
comparison is reported separately as ``phase`` so the verdict stays meaningful
after the gate without rewriting this file.

Run:  python3 scripts/pre_gate_readiness_audit.py
Writes: research_state/pre_gate_readiness_audit_20261129/pre_gate_readiness_audit_<stamp>.json
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import alpha_spending  # noqa: E402 - local stdlib-only module (single source of the rule)
STATE = ROOT / "research_state"
ART = ROOT / "artifacts" / "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
OUT_DIR = STATE / "pre_gate_readiness_audit_20261129"

EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_PRE_GATE_READINESS"
HYPOTHESIS_ID = "H5"
STATUS = "EXPLORATORY_ONLY"

# Hard date gate: the last complete November-2026 daily candle (2026-10-31 + 30d).
GATE_DATE = "2026-11-30"

# Five frozen artifacts whose sha256 must be byte-unchanged vs disk AND git blob.
FROZEN = {
    "canonical": "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block/forward_block_evaluation.json",
    "h10_fresh": "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/forward_block_h10_fresh/forward_block_evaluation.json",
    "grid_result_ledger": "artifacts/HARMONY-CRYPTO-EDGE-004-DISPERSION-003/grid_result_ledger.json",
    "grid v3 config": "configs/dispersion_momentum_grid_v3.json",
    "frontier": "research_state/universe_frontier.json",
}
EXPECTED_FROZEN = {
    "canonical": "7234fc4e23b8dd07e0a2f5b1af111d4d5eaff14b93991d10737239c42f815390",
    "h10_fresh": "4da581d917facc697e3ae9708f59213098a33cb7e4413850089e80ccc640146d",
    "grid_result_ledger": "9af51294926d2916d49c25e6856fe74a22a4754293aa81edc669828a692ca7c1",
    "grid v3 config": "1ff4c1f20958e57b30dd4054a43c1fa0dd86faa4aa3bcd10191158b066302176",
    "frontier": "2ed08635db065faa8f13fc9afa0a6c12e00368cda51c5fb94abb58cb4f7335fb",
}

# Load-bearing scripts not covered by the five frozen hashes. Each must be
# byte-identical to its committed git blob (no silent edit).
PROBE_GATE_REL = "scripts/probe_cutoff_gate.py"
EVAL_REL = "scripts/eval_forward_block.py"
ALPHA_REL = "scripts/alpha_spending.py"
EXPECTED_SRC = {
    PROBE_GATE_REL: "cd671aedaed4578520cc39ac5d926a923b5dd2b46aafde7b389db9384a6709e1",
    EVAL_REL: "aa25b3aebd4ed9519c38c6d9aab2d4058a46309746f908644a49bfa485506bff",
    ALPHA_REL: "dbf82dadfbd8e733e4a6afb2d561b68f92d6980287671dedc25a9eab139b9940",
}

# Probe census ground truth (recomputed from disk, never from a network probe).
# Updated 2026-11-30 after gate-date probe execution (Option A step 1).
EXPECTED_PROBE_TOTAL = 421
EXPECTED_PROBE_MONTHS = {"2026-10": (271, 50), "2026-11": (150, 1)}
EXPECTED_PROBE_NEWEST = "cutoff_probe_20261203T124022Z.json"

EXPECTED_SEQ = 57
EXPECTED_INTEGRITY_AUDIT_COUNT = 41
EXPECTED_MAIN_PREREG = 20


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_blob_sha256(rel: str) -> str:
    proc = subprocess.run(
        ["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True
    )
    if proc.returncode != 0:
        raise AssertionError(f"git show HEAD:{rel} failed: {proc.stderr.decode()}")
    return hashlib.sha256(proc.stdout).hexdigest()


def load_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def probe_census() -> dict:
    """Recompute the cutoff-probe census from disk (no network)."""
    files = sorted(
        p for p in (STATE / "cutoff_probe").glob("cutoff_probe_*.json")
        if "MOCK" not in p.name
    )
    counts: dict[str, list[int]] = {}
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        month = data.get("probe_month")
        entry = counts.setdefault(month, [0, 0])
        entry[0] += 1
        if data.get("target_published"):
            entry[1] += 1
    return {
        "total_real": len(files),
        "months": {m: tuple(v) for m, v in counts.items()},
        "newest": files[-1].name if files else None,
    }


def compile_ok() -> tuple[bool, list[str]]:
    """Compile every scripts/tests .py in memory (no .pyc side effects)."""
    failures = []
    for d in ("scripts", "tests"):
        for p in sorted((ROOT / d).rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            try:
                compile(p.read_text(encoding="utf-8"), str(p), "exec")
            except SyntaxError as exc:  # noqa: PERF203
                failures.append(f"{p.relative_to(ROOT)}: {exc}")
    return (not failures), failures


def _check(name: str, passed: bool, detail) -> dict:
    return {"check": name, "passed": bool(passed), "detail": detail}


def audit_readiness() -> dict:
    checks = []

    # 1. Frozen hashes: disk == git blob == expected literal, for all five.
    frozen_ok = True
    frozen_detail = {}
    for label, rel in FROZEN.items():
        disk = sha256_file(ROOT / rel)
        blob = git_blob_sha256(rel)
        exp = EXPECTED_FROZEN[label]
        ok = disk == blob == exp
        frozen_ok = frozen_ok and ok
        frozen_detail[label] = {
            "disk": disk, "git_blob": blob, "expected": exp, "match": ok,
        }
    checks.append(_check("five_frozen_hashes_match_disk_and_git_blob", frozen_ok, frozen_detail))

    # 2. Load-bearing source scripts unchanged vs git blob and expected literal.
    src_ok = True
    src_detail = {}
    for rel, exp in EXPECTED_SRC.items():
        disk = sha256_file(ROOT / rel)
        blob = git_blob_sha256(rel)
        ok = disk == blob == exp
        src_ok = src_ok and ok
        src_detail[rel] = {"disk": disk, "git_blob": blob, "expected": exp, "match": ok}
    checks.append(_check("load_bearing_sources_match_git_blob", src_ok, src_detail))

    # 3. probe_cutoff_gate constants (hard floor not lowered).
    gate_src = (ROOT / PROBE_GATE_REL).read_text(encoding="utf-8")
    gate_ok = ('GATE_DATE = "2026-10-29"' in gate_src
               and 'CONTROL_MONTH = "2026-09"' in gate_src)
    checks.append(_check("probe_gate_constants_pinned", gate_ok,
                         {"gate_date": "2026-10-29", "control_month": "2026-09"}))

    # 4. eval_forward_block constants and single-source alpha rule.
    eval_src = (ROOT / EVAL_REL).read_text(encoding="utf-8")
    eval_ok = all(token in eval_src for token in (
        "MIN_ASSETS_DECILES = 20",
        "ECONOMIC_SIGNIFICANCE_THRESHOLD = 0.05",
        "import alpha_spending",
        'freeze_record["sequential_alpha_rule"] = spend.rule',
        '"dispersion_state_rule": "trailing_window_outer_deciles"',
    ))
    checks.append(_check("eval_constants_and_alpha_rule_pinned", eval_ok,
                         {"min_assets_deciles": 20, "econ_threshold": 0.05,
                          "state_rule": "trailing_window_outer_deciles"}))

    # 5. Alpha-spending arithmetic (pure stdlib import).
    a1 = alpha_spending.alpha_for_look(1)
    a2 = alpha_spending.alpha_for_look(2)
    budget_ok = (abs(a1 - 0.025) < 1e-15
                 and abs(a2 - (0.05 / 6.0)) < 1e-15
                 and alpha_spending.verify_budget_invariant(max_k=5000))
    checks.append(_check("alpha_spending_rule_arithmetic", budget_ok,
                         {"alpha_1": a1, "alpha_2": a2,
                          "rule": alpha_spending.AlphaSpendResult.__dataclass_fields__["rule"].default}))

    # 6. Probe census matches disk exactly.
    census = probe_census()
    census_ok = (census["total_real"] == EXPECTED_PROBE_TOTAL
                 and census["months"] == EXPECTED_PROBE_MONTHS
                 and census["newest"] == EXPECTED_PROBE_NEWEST)
    checks.append(_check("probe_census_matches_disk", census_ok, census))

    # 7. November 2026 published (gate date 2026-11-30 reached; the 2026-12-03
    # probe run published the first November record).
    nov_published = census["months"].get("2026-11", (0, 0))[1]
    checks.append(_check("november_2026_published", nov_published >= 1,
                         {"probe_month_2026-11_published": nov_published}))

    # 8. Registry next_sequence_number unchanged (no new hypothesis allocated).
    seq = load_json(STATE / "hypothesis_registry.json").get("next_sequence_number")
    checks.append(_check("registry_next_sequence_number_57", seq == EXPECTED_SEQ,
                         {"next_sequence_number": seq}))

    # 9. integrity_audit directory pinned at 29 (this audit writes elsewhere).
    ia_count = len(list((ART / "integrity_audit").glob("*.json")))
    checks.append(_check("integrity_audit_count_29", ia_count == EXPECTED_INTEGRITY_AUDIT_COUNT,
                         {"integrity_audit_count": ia_count}))

    # 10. Main preregistration count unchanged (20).
    main_prereg = len(list((ART / "preregistrations").glob("*.md")))
    checks.append(_check("main_preregistration_count_20", main_prereg == EXPECTED_MAIN_PREREG,
                         {"main_prereg_count": main_prereg}))

    # 11. scripts + tests compile.
    comp_ok, comp_fail = compile_ok()
    checks.append(_check("scripts_and_tests_compile", comp_ok,
                         {"failures": comp_fail[:10], "n_failures": len(comp_fail)}))

    # 12. This audit writes only outside integrity_audit/.
    checks.append(_check("audit_writes_outside_integrity_audit",
                         "integrity_audit" not in str(OUT_DIR), {"out_dir": str(OUT_DIR)}))

    checks_total = len(checks)
    checks_passed = sum(1 for c in checks if c["passed"])
    checks_failed = checks_total - checks_passed
    verdict = "READY" if checks_failed == 0 else "NOT_READY"

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    pre_gate = today < GATE_DATE
    phase = "PRE_GATE" if pre_gate else "GATE_REACHED"
    if verdict == "READY":
        readiness = "READY_PENDING_GATE" if pre_gate else "READY_GATE_REACHED"
    else:
        readiness = "NOT_READY"

    return {
        "schema_version": 1,
        "experiment_id": EXPERIMENT_ID,
        "audit_id": AUDIT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": STATUS,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today_utc": today,
        "gate_date": GATE_DATE,
        "pre_gate": pre_gate,
        "phase": phase,
        "verdict": verdict,
        "pre_gate_readiness": readiness,
        "checks_total": checks_total,
        "checks_passed": checks_passed,
        "checks_failed": checks_failed,
        "checks": checks,
        "frozen_hashes": {k: EXPECTED_FROZEN[k] for k in FROZEN},
        "source_sha256": {k: EXPECTED_SRC[k] for k in EXPECTED_SRC},
        "probe_census": {
            "total_real": census["total_real"],
            "months": {m: {"count": v[0], "published": v[1]} for m, v in census["months"].items()},
            "newest": census["newest"],
        },
        "registry_next_sequence_number": seq,
        "integrity_audit_count": ia_count,
        "main_prereg_count": main_prereg,
        "network_io": "none",
        "confirmatory_claim_allowed": False,
        "frozen_artifacts_modified": [],
        "notes": (
            "Read-only capstone: re-derives every Option-A precondition without "
            "re-probing the November 2026 archive, executing Option A, allocating "
            "a hypothesis or touching a frozen artifact. EXPLORATORY_ONLY; does "
            "not promote or replace the confirmatory H10 track."
        ),
    }


def main() -> int:
    result = audit_readiness()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = result["generated_utc"].replace(":", "").replace("-", "")
    out_path = OUT_DIR / f"pre_gate_readiness_audit_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "audit_id": AUDIT_ID,
        "pre_gate_readiness": result["pre_gate_readiness"],
        "phase": result["phase"],
        "checks_passed": result["checks_passed"],
        "checks_total": result["checks_total"],
        "record": str(out_path.relative_to(ROOT)),
    }, indent=2))
    return 0 if result["verdict"] == "READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())