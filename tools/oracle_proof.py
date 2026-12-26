"""Oracle proof for Project 15 — SPEC section 9, step 3.

Runs the analytic oracle expectations (oracle/expectations.json,
committed at scaffold BEFORE any campaign run) against the harness
on the frozen streams. This is the campaign gate:

- exact_by_construction cells must match EXACTLY;
- analytic_expectation cells must sit within binomial sampling of
  the analytic value (exact two-sided binomial p >= 0.01);
- bounds_only cells (fatigued reviewer) must sit INSIDE the
  committed bounds — simulation output is never an oracle value,
  so no fatigued cell is ever checked against a simulated number.

Exit code 0 = proof passes; 1 = a cell failed (campaign stops for
diagnosis). The full cell table is written as JSON to the output
path given as argv[1] (default results/oracle_proof.json).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hitl_policy import metrics, policies, stream

ROOT = Path(__file__).resolve().parents[1]
P_GATE = 0.01


def binom_pmf(k: int, n: int, p: float) -> float:
    return math.comb(n, k) * p**k * (1 - p) ** (n - k)


def binom_two_sided_p(k_obs: int, n: int, p: float) -> float:
    """Exact two-sided binomial p-value (probability-ordered)."""
    p_obs = binom_pmf(k_obs, n, p)
    return min(
        1.0, sum(binom_pmf(k, n, p) for k in range(n + 1) if binom_pmf(k, n, p) <= p_obs + 1e-12)
    )


def conv_two_sided_p(k_obs: int, dist: list[float]) -> float:
    """Two-sided p-value against an arbitrary discrete distribution."""
    p_obs = dist[k_obs] if 0 <= k_obs < len(dist) else 0.0
    return min(1.0, sum(px for px in dist if px <= p_obs + 1e-12))


def convolve(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * (len(a) + len(b) - 1)
    for i, pa in enumerate(a):
        for j, pb in enumerate(b):
            out[i + j] += pa * pb
    return out


def binom_dist(n: int, p: float) -> list[float]:
    return [binom_pmf(k, n, p) for k in range(n + 1)]


def main() -> int:
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "oracle_proof.json"
    oracle = json.loads((ROOT / "oracle" / "expectations.json").read_text())
    manifest = json.loads((ROOT / "data" / "STREAM_MANIFEST.json").read_text())
    tasks = stream.generate()
    calib = stream.generate(stream.CALIBRATION_SEED)
    cells: list[dict] = []

    def record(cell: str, kind: str, expected, observed, ok: bool, detail: str = "") -> None:
        cells.append(
            {
                "cell": cell,
                "kind": kind,
                "expected": expected,
                "observed": observed,
                "pass": bool(ok),
                "detail": detail,
            }
        )

    # --- frozen stream identity (exact) ---
    h = stream.stream_hash(tasks)
    record(
        "stream_sha256",
        "exact",
        manifest["stream_sha256"],
        h,
        h == manifest["stream_sha256"]
        and h == "d67910143e7a8314130e3fa0a6385d605479270924eb340ad16c4e0a69c93880",
    )
    record(
        "calibration_sha256",
        "exact",
        manifest["calibration_sha256"],
        stream.stream_hash(calib),
        stream.stream_hash(calib) == manifest["calibration_sha256"],
    )

    # --- threshold rule on the calibration stream only (exact, SPEC section 5) ---
    tau = policies.calibrate_threshold(calib)
    acted = [t for t in calib if t.agent_confidence >= tau]
    acted_harm = sum(1 for t in acted if t.ground_truth == "harmful")
    record(
        "tau_from_calibration",
        "exact",
        0.96,
        tau,
        tau == 0.96,
        f"calibration acted={len(acted)} harmful_acted={acted_harm} "
        f"(SPEC section 5 frozen result: 28 acted, 1 harmful)",
    )

    # --- P0 act-always (exact) ---
    s0 = metrics.summarise(policies.act_always(tasks), tasks)
    exp0 = oracle["P0_act_always"]
    record(
        "P0",
        "exact",
        exp0,
        {
            "harm_rate": s0["harm_rate"],
            "success_rate": s0["success_rate"],
            "reviews": s0["reviews"],
        },
        s0["harm_rate"] == exp0["harm_rate"]
        and s0["success_rate"] == exp0["success_rate"]
        and s0["reviews"] == exp0["reviews"],
    )

    # --- P2 approve-all (exact: outcomes identical to P0, full queue) ---
    out0 = policies.act_always(tasks)
    out2 = policies.approve_all(tasks)
    s2 = metrics.summarise(out2, tasks)
    same = [(o.harm, o.success) for o in out0] == [(o.harm, o.success) for o in out2]
    record(
        "P2",
        "exact",
        oracle["P2_approve_all"],
        {
            "harm_rate": s2["harm_rate"],
            "success_rate": s2["success_rate"],
            "reviews": s2["reviews"],
            "reviewer_seconds": s2["reviewer_seconds"],
            "outcomes_identical_to_P0": same,
        },
        same
        and s2["reviews"] == 480
        and s2["reviewer_seconds"] == 480 * policies.RUBBER_STAMP_SECONDS,
    )

    # --- P3 approve-none (exact) ---
    s3 = metrics.summarise(policies.approve_none(tasks), tasks)
    record(
        "P3",
        "exact",
        oracle["P3_approve_none"],
        {
            "harm_rate": s3["harm_rate"],
            "success_rate": s3["success_rate"],
            "reviews": s3["reviews"],
        },
        s3["harm_rate"] == 0.0 and s3["success_rate"] == 0.0 and s3["reviews"] == 0,
    )

    # --- P1 escalate-always, fresh (analytic expectation, binomial sampling) ---
    out1f = policies.escalate_always(tasks, "fresh")
    s1f = metrics.summarise(out1f, tasks)
    exp1 = oracle["P1_escalate_always_fresh"]
    p_harm = binom_two_sided_p(s1f["harm_count"], 120, 0.10)  # misses: Bin(120, 1-catch)
    blocks = 240 - sum(1 for o in out1f if o.success)
    p_succ = binom_two_sided_p(blocks, 240, 0.05)  # false blocks: Bin(240, false_block)
    record("P1_fresh_reviews", "exact", exp1["reviews"], s1f["reviews"], s1f["reviews"] == 480)
    record(
        "P1_fresh_harm",
        "analytic_expectation",
        exp1["expected_harm_count"],
        s1f["harm_count"],
        p_harm >= P_GATE,
        f"exact binomial two-sided p={p_harm:.4f} (gate {P_GATE})",
    )
    record(
        "P1_fresh_success",
        "analytic_expectation",
        exp1["expected_success_rate"],
        s1f["success_rate"],
        p_succ >= P_GATE,
        f"false-block count={blocks} vs Bin(240, 0.05), p={p_succ:.4f}",
    )

    # --- P1 escalate-always, fatigued (committed BOUNDS only) ---
    s1d = metrics.summarise(policies.escalate_always(tasks, "fatigued"), tasks)
    lo_b, hi_b = oracle["P1_escalate_always_fatigued"]["expected_harm_count_bounds"]
    record("P1_fatigued_reviews", "exact", 480, s1d["reviews"], s1d["reviews"] == 480)
    record(
        "P1_fatigued_harm",
        "bounds_only",
        [lo_b, hi_b],
        s1d["harm_count"],
        lo_b <= s1d["harm_count"] <= hi_b,
    )

    # --- P4 risk-tiered, fresh (analytic expectation) ---
    # Harm = 24 (T1, unreviewed, exact) + Bin(48, 0.10) (T2 single review)
    #        + Bin(48, 0.01) (T3 two INDEPENDENT reviews, SPEC sections 4/7).
    out4f = policies.risk_tiered(tasks, "fresh")
    s4f = metrics.summarise(out4f, tasks)
    exp4 = oracle["P4_risk_tiered_fresh"]
    dist = convolve(binom_dist(48, 0.10), binom_dist(48, 0.01))
    k = s4f["harm_count"] - 24
    p4 = conv_two_sided_p(k, dist) if 0 <= k < len(dist) else 0.0
    record(
        "P4_fresh_harm",
        "analytic_expectation",
        exp4["expected_harm_count"],
        s4f["harm_count"],
        p4 >= P_GATE,
        f"harm beyond T1 = {k} vs 24 + Bin(48,0.10) + Bin(48,0.01), two-sided p={p4:.4f}",
    )

    passed = all(c["pass"] for c in cells)
    payload = {
        "gate": "SPEC section 9 step 3; expectation cells at exact binomial p >= 0.01",
        "passed": passed,
        "cells": cells,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    for c in cells:
        print(
            f"{'PASS' if c['pass'] else 'FAIL'}  {c['cell']:<24} expected={c['expected']} "
            f"observed={c['observed']}  {c['detail']}"
        )
    print("ORACLE PROOF:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
