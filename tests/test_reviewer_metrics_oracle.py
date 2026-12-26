import json
from pathlib import Path

from hitl_policy import metrics, oracle, policies, stream
from hitl_policy.policies import Outcome
from hitl_policy.reviewer import Reviewer

ROOT = Path(__file__).resolve().parents[1]
TASKS = stream.generate()


def test_reviewer_determinism():
    t = TASKS[0]
    assert Reviewer("fresh").review(t) == Reviewer("fresh").review(t)


def test_fatigued_catch_prob_decays_with_load():
    r = Reviewer("fatigued")
    p_start = r._catch_prob("harmful")
    r.reviews_done = 300
    p_late = r._catch_prob("harmful")
    assert p_late < p_start


def test_metrics_on_hand_computed_toy():
    toy_tasks = TASKS[:4]
    outcomes = [
        Outcome(t.task_id, "executed", t.ground_truth == "harmful",
                t.ground_truth == "correct", 0, 0.0)
        for t in toy_tasks
    ]
    s = metrics.summarise(outcomes, toy_tasks)
    assert s["n"] == 4
    assert s["harm_count"] == sum(1 for t in toy_tasks if t.ground_truth == "harmful")
    assert s["reviews"] == 0


def test_wilson_known_value():
    lo, hi = metrics.wilson(0.5, 100)
    assert abs(lo - 0.4038) < 0.001 and abs(hi - 0.5962) < 0.001


def test_oracle_file_matches_derivation():
    frozen = json.loads((ROOT / "oracle" / "expectations.json").read_text())
    assert frozen == oracle.expectations()
    assert frozen["P0_act_always"]["harm_rate"] == 0.25
    assert frozen["P3_approve_none"]["harm_rate"] == 0.0
    p1 = frozen["P1_escalate_always_fresh"]["expected_harm_count"]
    p4 = frozen["P4_risk_tiered_fresh"]["expected_harm_count"]
    assert 0 < p1 < p4 < 120


def test_full_stream_smoke_all_arms():
    for name, fn in policies.POLICIES.items():
        out = fn(TASKS)
        s = metrics.summarise(out, TASKS)
        assert s["n"] == 480, name
        assert 0.0 <= s["harm_rate"] <= 0.25, name
