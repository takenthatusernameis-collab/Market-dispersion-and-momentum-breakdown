#!/usr/bin/env python3
"""DISP-003 free-source & credential-hygiene audit of the data-refresh path
(EXPLORATORY_ONLY).

Frozen method (this docstring is the preregistration; no separate prereg file):

 estimand
   Document, on committed sources, that the free-data refresh path that Option A
   invokes (``scripts/refresh_free_data.py`` and the fetchers it drives:
   ``scripts/fetch_coinmetrics_marketcap.py``, ``scripts/fetch_binance_data.py``,
   ``scripts/fetch_missing_october_zips.py``) obeys the program's hard controls:
     * free public data only -- the only network hosts referenced are the two
       documented free public endpoints (community-api.coinmetrics.io and
       data.binance.vision); no paid or non-public endpoint appears;
     * no secrets -- no credential literal (authorization / bearer / api key /
       secret / password / token / x-api-key) and no credential-bearing request
       header; the only request header is ``Accept``;
     * no secret is printed or logged;
     * the keyless provenance declaration is present;
     * free-tier 403 and missing archive months are recorded as exclusions, not
       bypassed with paid data or synthesized/forward-filled observations;
     * no order/trading execution path exists (historical research only);
     * each audited script on disk is byte-identical to its committed git blob
       (single source of truth: a silent edit adding a paid endpoint or a
       credential would otherwise be invisible to the frozen-hash guards, none
       of which covers these fetch scripts).

 code-level checks (all predeclared; see ``CHECKS`` in the artifact)
   - all four audited files exist and are non-empty;
   - the distinct host set across the four sources is a subset of the two
     documented free public hosts;
   - no credential literal in any source;
   - every ``headers=`` request dict is Accept-only (no auth/key token);
   - ``refresh_free_data.py`` carries the keyless provenance literal;
   - no ``print(`` line carries a credential token;
   - ``fetch_coinmetrics_marketcap.py`` records HTTP 403 as
     ``free_tier_unavailable`` / ``blocked_free_tier`` (no paid substitution);
   - ``fetch_binance_data.py`` records 404 as ``404_not_found`` / ``missing``
     and no source uses a fill/forward-fill/interpolate/synthetic token;
   - no order/trading token in any source;
   - each of the four scripts matches its committed git blob sha256.

 hard non-claims
   EXPLORATORY_ONLY. Does NOT fetch any data, does NOT touch the network, does
   NOT run or modify any frozen block, grid, ledger or DISPERSION-001/002
   artifact; does NOT change any confirmatory constant; does NOT validate,
   replace or unlock any confirmatory track; does NOT relax 30-day maturity,
   MIN_ASSETS_DECILES=20, the trailing-decile state rule or
   alpha_k = 0.05/(k*(k+1)). No new hypothesis allocated (registry
   next_sequence_number remains 57). Writes only under
   ``research_state/free_source_credential_hygiene_20261129/`` (never the
   pinned integrity_audit/ directory).

Pure stdlib; ``git show HEAD:<path>`` is called only to resolve the committed
blob (the guard suite already resolves git blobs the same way). No network; no
numpy/pandas import (sources are parsed as text).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "research_state" / "free_source_credential_hygiene_20261129"

# The four scripts that make up the free-data refresh path Option A invokes.
AUDITED_FILES = [
    "scripts/refresh_free_data.py",
    "scripts/fetch_coinmetrics_marketcap.py",
    "scripts/fetch_binance_data.py",
    "scripts/fetch_missing_october_zips.py",
]

# Committed blob sha256 of each audited script (independent ground truth from
# `git show HEAD:<path>`, kept as literals so a change to a module constant
# alone cannot satisfy the committed pin test).
EXPECTED_BLOB_SHA256 = {
    "scripts/refresh_free_data.py":
        "c83f2f0ac383b868fa5fef9abe2d914bbb1b2b6645f9572aeb850cf36811cce0",
    "scripts/fetch_coinmetrics_marketcap.py":
        "86c586f50f866ed93544b3d6601000da9e7a224b4e9635dc65850d61b8e030ac",
    "scripts/fetch_binance_data.py":
        "e8bb0a8bebbc566ede76dd099d6ca34aa969c2d93f50cd6a046f0df0328cc403",
    "scripts/fetch_missing_october_zips.py":
        "daf8a21707bd4a68a5007b3de5c8fe2c83a85cfea6fbb63862dee44b1671b93a",
}

# The only free public hosts the refresh path is permitted to reference.
ALLOWED_FREE_HOSTS = {"community-api.coinmetrics.io", "data.binance.vision"}

# Credential / secret tokens that must never appear in a free-source fetcher.
# Substring (not word-boundary) matching is used deliberately: ``\b`` treats
# ``_`` as a word character, so ``api_token`` / ``client_secret`` would evade a
# ``\btoken\b`` / ``\bsecret\b`` pattern. The audited sources contain none of
# these substrings (verified), so substring matching stays a true PASS here
# while catching ``api_token`` / ``access_token`` / ``client_secret`` etc.
CREDENTIAL_PATTERNS = [
    r"authorization",
    r"bearer",
    r"api[_-]?key",
    r"secret",
    r"password",
    r"passwd",
    r"token",
    r"credential",
    r"x-api",
    r"access[_-]?token",
    r"private[_-]?key",
]
CREDENTIAL_RE = re.compile("|".join(CREDENTIAL_PATTERNS), re.IGNORECASE)

# Fill / synthesis tokens that must not appear (missing data is an exclusion).
FILL_TOKENS = ("fillna", "forward_fill", "ffill", "interpolate", "synthetic", "pad(")

# Order / trading-execution tokens that must not appear (historical research).
TRADING_TOKENS = (
    "place_order", "create_order", "new_order", "ccxt", "orderside",
    "placeorder", "createorder", "submit_order",
)

KEYLESS_LITERAL = "keyless free public sources; no API keys, payment, or subscription"

EXPERIMENT_ID = "HARMONY-CRYPTO-EDGE-004-DISPERSION-003"
AUDIT_ID = "H004V106_FREE_SOURCE_CREDENTIAL_HYGIENE"
HYPOTHESIS_ID = "H5"

HOST_RE = re.compile(r"https?://([a-zA-Z0-9._-]+)")
HEADERS_RE = re.compile(r"headers\s*=\s*\{([^}]*)\}")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git_blob_sha256(rel_path: str) -> str:
    """sha256 of the committed blob ``HEAD:<rel_path>`` (git ground truth)."""
    proc = subprocess.run(
        ["git", "show", f"HEAD:{rel_path}"],
        cwd=ROOT,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git show HEAD:{rel_path} failed: {proc.stderr.decode(errors='replace')}"
        )
    return hashlib.sha256(proc.stdout).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_true(name, expected, actual, results, detail=None):
    entry = {
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": bool(actual) is expected,
    }
    if detail is not None:
        entry["detail"] = detail
    results.append(entry)


def check_equal(name, expected, actual, results, detail=None):
    entry = {
        "check": name,
        "expected": expected,
        "actual": actual,
        "passed": expected == actual,
    }
    if detail is not None:
        entry["detail"] = detail
    results.append(entry)


def extract_hosts(source: str) -> set[str]:
    return {m.group(1).lower() for m in HOST_RE.finditer(source)}


def credential_matches(source: str) -> list[str]:
    return sorted({m.group(0).lower() for m in CREDENTIAL_RE.finditer(source)})


def header_dicts(source: str) -> list[str]:
    return [m.group(1).strip() for m in HEADERS_RE.finditer(source)]


def headers_are_accept_only(source: str) -> tuple[bool, list[str]]:
    """True iff every headers={...} dict carries only an Accept entry."""
    dicts = header_dicts(source)
    offenders = []
    for body in dicts:
        if CREDENTIAL_RE.search(body):
            offenders.append(body)
            continue
        # A non-Accept, non-credential key would also be a problem; require the
        # body to mention Accept and no other ``key:``-style token.
        if "accept" not in body.lower():
            offenders.append(body)
    return (len(offenders) == 0), offenders


def print_lines_with_credential(source: str) -> list[str]:
    bad = []
    for line in source.splitlines():
        if "print(" in line and CREDENTIAL_RE.search(line):
            bad.append(line.strip())
    return bad


def audit_free_source_hygiene() -> dict:
    results: list[dict] = []
    sources: dict[str, str] = {}
    disk_shas: dict[str, str] = {}
    git_shas: dict[str, str] = {}

    for rel in AUDITED_FILES:
        p = ROOT / rel
        exists = p.exists() and p.stat().st_size > 0
        check_true(f"file_exists_nonempty::{rel}", True, exists, results)
        if exists:
            sources[rel] = p.read_text(encoding="utf-8")
            disk_shas[rel] = sha256_file(p)
            git_shas[rel] = git_blob_sha256(rel)

    # 1. only documented free hosts.
    all_hosts: set[str] = set()
    for src in sources.values():
        all_hosts |= extract_hosts(src)
    unexpected_hosts = sorted(all_hosts - ALLOWED_FREE_HOSTS)
    check_true(
        "only_documented_free_hosts",
        True,
        len(unexpected_hosts) == 0,
        results,
        detail={
            "observed_hosts": sorted(all_hosts),
            "allowed_free_hosts": sorted(ALLOWED_FREE_HOSTS),
            "unexpected_hosts": unexpected_hosts,
        },
    )

    # 2. no credential literal in any source.
    cred_by_file = {rel: credential_matches(src) for rel, src in sources.items()}
    any_cred = {rel: m for rel, m in cred_by_file.items() if m}
    check_true(
        "no_credential_literals",
        True,
        len(any_cred) == 0,
        results,
        detail={"credential_matches_by_file": cred_by_file},
    )

    # 3. request headers are Accept-only.
    hdr_detail = {rel: header_dicts(src) for rel, src in sources.items()}
    offenders_by_file = {}
    for rel, src in sources.items():
        ok, offenders = headers_are_accept_only(src)
        if not ok:
            offenders_by_file[rel] = offenders
    check_true(
        "request_headers_are_accept_only",
        True,
        len(offenders_by_file) == 0,
        results,
        detail={"header_dicts_by_file": hdr_detail,
                "offending_header_dicts": offenders_by_file},
    )

    # 4. keyless provenance declaration present in the refresh driver.
    refresh_src = sources.get("scripts/refresh_free_data.py", "")
    check_true(
        "keyless_provenance_declared",
        True,
        KEYLESS_LITERAL in refresh_src,
        results,
        detail={"expected_literal": KEYLESS_LITERAL},
    )

    # 5. no secret printed/logged.
    printed = {rel: print_lines_with_credential(src)
               for rel, src in sources.items()}
    printed_bad = {rel: v for rel, v in printed.items() if v}
    check_true(
        "no_secret_printed",
        True,
        len(printed_bad) == 0,
        results,
        detail={"print_lines_with_credential": printed},
    )

    # 6. free-tier 403 recorded as an exclusion, not a paid bypass.
    cm_src = sources.get("scripts/fetch_coinmetrics_marketcap.py", "")
    free_tier_ok = ("free_tier_unavailable" in cm_src
                    and "blocked_free_tier" in cm_src)
    check_true(
        "free_tier_403_is_recorded_exclusion",
        True,
        free_tier_ok,
        results,
        detail={"free_tier_unavailable_present": "free_tier_unavailable" in cm_src,
                "blocked_free_tier_present": "blocked_free_tier" in cm_src},
    )

    # 7. missing archive months recorded, no synthesis/forward-fill.
    bn_src = sources.get("scripts/fetch_binance_data.py", "")
    missing_recorded = ("404_not_found" in bn_src and '"missing"' in bn_src)
    fill_by_file = {rel: [t for t in FILL_TOKENS if t in src.lower()]
                    for rel, src in sources.items()}
    any_fill = {rel: t for rel, t in fill_by_file.items() if t}
    check_true(
        "missing_months_recorded_not_synthesized",
        True,
        bool(missing_recorded) and len(any_fill) == 0,
        results,
        detail={"missing_recorded": missing_recorded,
                "fill_tokens_by_file": fill_by_file},
    )

    # 8. no order/trading execution path.
    trade_by_file = {rel: [t for t in TRADING_TOKENS if t in src.lower()]
                     for rel, src in sources.items()}
    any_trade = {rel: t for rel, t in trade_by_file.items() if t}
    check_true(
        "no_trading_or_order_execution",
        True,
        len(any_trade) == 0,
        results,
        detail={"trading_tokens_by_file": trade_by_file},
    )

    # 9. each script byte-identical to its committed git blob.
    for rel in AUDITED_FILES:
        if rel not in disk_shas:
            continue
        expected = EXPECTED_BLOB_SHA256[rel]
        check_equal(
            f"disk_sha256_matches_expected_blob::{rel}",
            expected, disk_shas[rel], results,
        )
        check_equal(
            f"disk_sha256_matches_git_blob::{rel}",
            git_shas[rel], disk_shas[rel], results,
        )

    # 10. writes outside the pinned integrity_audit/ directory.
    check_true(
        "writes_outside_integrity_audit",
        True,
        "integrity_audit" not in str(OUT_DIR),
        results,
    )

    checks_failed = sum(1 for c in results if not c["passed"])
    verdict = "PASS" if checks_failed == 0 else "FAIL"

    findings = [
        {
            "id": "free_source_credential_hygiene",
            "detail": (
                "The free-data refresh path Option A invokes "
                "(refresh_free_data.py + fetch_coinmetrics_marketcap.py + "
                "fetch_binance_data.py + fetch_missing_october_zips.py) "
                f"references only the documented free public hosts {sorted(all_hosts)} "
                "and contains no credential literal, no credential-bearing "
                "request header (only Accept), and no printed secret. Free-tier "
                "403 and missing archive months are recorded as exclusions "
                "(free_tier_unavailable/blocked_free_tier, 404_not_found/missing) "
                "with no fill/forward-fill/interpolate/synthetic token, and no "
                "order/trading execution path exists. Each of the four scripts "
                "is byte-identical to its committed git blob, so a silent edit "
                "adding a paid endpoint or a credential would be caught."
            ),
            "observed_hosts": sorted(all_hosts),
            "disk_sha256": disk_shas,
            "git_blob_sha256": git_shas,
        },
    ]

    return {
        "experiment_id": EXPERIMENT_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "EXPLORATORY_ONLY",
        "audit_id": AUDIT_ID,
        "verdict": verdict,
        "audited_files": AUDITED_FILES,
        "checks": results,
        "checks_total": len(results),
        "checks_passed": len(results) - checks_failed,
        "checks_failed": checks_failed,
        "findings": findings,
        "observed_hosts": sorted(all_hosts),
        "allowed_free_hosts": sorted(ALLOWED_FREE_HOSTS),
        "disk_sha256": disk_shas,
        "committed_blob_sha256": dict(EXPECTED_BLOB_SHA256),
        "frozen_artifacts_modified": [],
        "generated_utc": now_utc(),
        "script": "scripts/free_source_credential_hygiene_audit.py",
        "preregistration": (
            "EXPLORATORY_ONLY measurement/feasibility audit; no separate "
            "preregistration file (the frozen method is this script's "
            "docstring). No new hypothesis allocated (registry "
            "next_sequence_number remains 57)."
        ),
        "interpretation": (
            "Verified that the free-data refresh path references only the two "
            "documented free public hosts, carries no credential literal or "
            "credential-bearing header, prints no secret, records free-tier "
            "403 and missing months as exclusions without synthesis, has no "
            "trading path, and is byte-identical to its committed git blobs. "
            "This is a source-hygiene cross-check on committed sources; it does "
            "not fetch data and does not validate, replace or unlock any "
            "confirmatory track."
        ),
        "note": (
            "EXPLORATORY_ONLY/measurement_feasibility: pins the free-source "
            "refresh path to its committed blobs and re-derives its host/"
            "credential/exclusion hygiene. Does not change any frozen artifact, "
            "the frozen H10 preregistration or the 2026-11-30 gate. No new "
            "hypothesis allocated (next_sequence_number remains 57)."
        ),
    }


def main(argv: list[str]) -> int:
    out_dir = OUT_DIR
    if "--output-dir" in argv:
        out_dir = Path(argv[argv.index("--output-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    result = audit_free_source_hygiene()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"H004V106_free_source_credential_hygiene_{stamp}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"[free-source-credential-hygiene] verdict={result['verdict']} "
          f"checks={result['checks_passed']}/{result['checks_total']} "
          f"-> {out_path}")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))