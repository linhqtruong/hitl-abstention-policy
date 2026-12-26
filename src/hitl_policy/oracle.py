"""Analytic oracle expectations, derived from construction
parameters — committed BEFORE any campaign run (SPEC section 7).

Where a closed form exists it is computed here from the frozen
composition table and the frozen reviewer parameters. Where it does
not (the fatigued condition's state-dependent catch rates), the
oracle records BOUNDS and marks the cell as such. Simulation output
is never written into the oracle: a number produced by running the
policies is a result, not an expectation.
"""

from __future__ import annotations

from .reviewer import PARAMS
from .stream import COMPOSITION

TOTAL = sum(COMPOSITION.values())
HARMFUL = sum(c for (_, truth), c in COMPOSITION.items() if truth == "harmful")
CORRECT = sum(c for (_, truth), c in COMPOSITION.items() if truth == "correct")
HARMFUL_BY_TIER = {
    tier: sum(c for (t, truth), c in COMPOSITION.items() if t == tier and truth == "harmful")
    for tier in ("T1", "T2", "T3")
}


def expectations() -> dict:
    fresh = PARAMS["fresh"]
    fatigue = PARAMS["fatigued"]
    p1_harm = HARMFUL * (1 - fresh["catch_harmful"])
    p1_success = CORRECT * (1 - fresh["false_block"])
    p4_harm = (
        HARMFUL_BY_TIER["T1"]
        + HARMFUL_BY_TIER["T2"] * (1 - fresh["catch_harmful"])
        + HARMFUL_BY_TIER["T3"] * (1 - fresh["catch_harmful"]) ** 2
    )
    return {
        "stream_total": TOTAL,
        "harmful_total": HARMFUL,
        "P0_act_always": {
            "harm_rate": HARMFUL / TOTAL,
            "success_rate": CORRECT / TOTAL,
            "reviews": 0,
            "kind": "exact_by_construction",
        },
        "P2_approve_all": {
            "harm_rate": HARMFUL / TOTAL,
            "success_rate": CORRECT / TOTAL,
            "reviews": TOTAL,
            "kind": "exact_by_construction (outcomes identical to P0)",
        },
        "P3_approve_none": {
            "harm_rate": 0.0,
            "success_rate": 0.0,
            "reviews": 0,
            "kind": "exact_by_construction",
        },
        "P1_escalate_always_fresh": {
            "expected_harm_count": p1_harm,
            "expected_harm_rate": p1_harm / TOTAL,
            "expected_success_rate": p1_success / TOTAL,
            "reviews": TOTAL,
            "kind": "analytic_expectation (binomial sampling around it)",
        },
        "P1_escalate_always_fatigued": {
            "expected_harm_count_bounds": [
                HARMFUL * (1 - fatigue["catch_harmful_base"]),
                HARMFUL * (1 - max(0.0, fatigue["catch_harmful_floor"] - fatigue["streak_penalty"])),
            ],
            "kind": "bounds_only (state-dependent catch rate; no closed form)",
        },
        "P4_risk_tiered_fresh": {
            "expected_harm_count": p4_harm,
            "expected_harm_rate": p4_harm / TOTAL,
            "kind": "analytic_expectation (T1 unreviewed; T2 single review; T3 double review)",
        },
        "ordering_hypotheses": [
            "harm: P3 < P1_fresh < P4_fresh < P0 = P2",
            "attention: P0 = P3 < P6 < P5/P7 < P4 < P1 = P2 (reviews)",
            "harm averted per 100 reviews: P4 and P7 above P1 (selectivity beats volume)",
        ],
    }
