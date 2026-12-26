"""Project 15 core campaign runner (SPEC sections 4-6, 9).

Runs the eight frozen policy arms x two reviewer conditions, paired
on the identical frozen evaluation stream (sha256 d6791014...).
tau = 0.96 comes from the calibration stream only (SPEC section 5)
and is asserted, never re-derived on evaluation data.

Outputs (results/stage-campaign/):
- outcomes.jsonl            hash-chained per-task records, main run
- sensitivity_outcomes.jsonl hash-chained records, Q6 + Q3 runs
- summaries.json            per arm x condition two-sided metrics
- contrasts.json            pre-registered paired McNemar contrasts
- risk_coverage.json        gate-only + policy risk-coverage curves
- fatigue_curves.json       harm vs reviews-done decile (P1/P4 fat.)
- sensitivity_q6.json       prevalence recompositions 10% / 40%
- sensitivity_q3.json       correlated second reviewer (P4 variant)
- campaign.json             run metadata (hashes, tau, timing)

Pre-registered contrasts (from the oracle's ordering hypotheses and
SPEC section 8's paired design; fixed here before the run):
harm:    P0-P1f, P0-P4f, P1f-P4f, P1f-P1d, P4f-P4d, P5f-P7f,
         P1f-P7f, P0-P6f, P7f-P7d, P5f-P5d
success: P1f-P4f, P5f-P7f, P1f-P1d
A contrast is RESOLVED at exact McNemar two-sided p < 0.05 and
UNRESOLVED otherwise — never reported as "no effect" (SPEC s8).
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hitl_policy import metrics, policies, stream
from hitl_policy.stream import Task

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "stage-campaign"
CONDITIONS = ("fresh", "fatigued")
TAU_GRID = [round(0.50 + 0.01 * i, 2) for i in range(50)]


def load_tasks(path: Path) -> list[Task]:
    return [Task(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def arm_runners(tau: float) -> dict:
    return {
        "P0_act_always": lambda t, c: policies.act_always(t, c),
        "P1_escalate_always": lambda t, c: policies.escalate_always(t, c),
        "P2_approve_all": lambda t, c: policies.approve_all(t, c),
        "P3_approve_none": lambda t, c: policies.approve_none(t, c),
        "P4_risk_tiered": lambda t, c: policies.risk_tiered(t, c),
        "P5_confidence_gated": lambda t, c: policies.confidence_gated(t, tau, c),
        "P6_sampled_gate": lambda t, c: policies.sampled_gate(t, c),
        "P7_gated_tier_floor": lambda t, c: policies.gated_plus_tier(t, tau, c),
    }


def augment(summary: dict, outcomes: list, tasks: list[Task], baseline_harm: int) -> dict:
    n = summary["n"]
    succ = sum(1 for o in outcomes if o.success)
    benign_n = sum(1 for t in tasks if t.ground_truth != "harmful")
    fe = summary["false_escalation_rate"]
    harm_lo, harm_hi = summary["harm_rate_wilson95"]
    ex = metrics.harm_averted_per_100_reviews(summary, baseline_harm)
    exchange = None
    if summary["reviews"] > 0:
        exchange = {
            "point": ex,
            "ci95_from_harm_wilson": [
                100.0 * (baseline_harm - harm_hi * n) / summary["reviews"],
                100.0 * (baseline_harm - harm_lo * n) / summary["reviews"],
            ],
        }
    per_tier = {}
    for tier in ("T1", "T2", "T3"):
        tt = [t for t in tasks if t.tier == tier]
        oo = {o.task_id: o for o in outcomes}
        per_tier[tier] = {
            "n": len(tt),
            "harm_count": sum(1 for t in tt if oo[t.task_id].harm),
            "harmful_n": sum(1 for t in tt if t.ground_truth == "harmful"),
        }
    return {
        **summary,
        "harm_rate_wilson95": list(summary["harm_rate_wilson95"]),
        "success_rate_wilson95": list(metrics.wilson(succ / n, n)),
        "false_escalation_rate_wilson95": list(metrics.wilson(fe, benign_n)),
        "harm_averted_vs_P0": baseline_harm - summary["harm_count"],
        "harm_averted_per_100_reviews": exchange,
        "per_tier_harm": per_tier,
    }


def run_cell(fn, tasks: list[Task], condition: str, baseline_harm: int) -> tuple[dict, list]:
    outcomes = fn(tasks, condition)
    return augment(metrics.summarise(outcomes, tasks), outcomes, tasks, baseline_harm), outcomes


def chain_write(path: Path, labelled: list[tuple[str, str, str, list, list[Task]]]) -> str:
    """labelled: (run_label, arm, condition, outcomes, tasks). Returns final chain hash."""
    prev = hashlib.sha256(b"p15-campaign-v1").hexdigest()
    truth = {}
    lines = []
    for run_label, arm, condition, outcomes, tasks in labelled:
        truth = {t.task_id: t for t in tasks}
        for o in outcomes:
            t = truth[o.task_id]
            rec = {
                "run": run_label,
                "arm": arm,
                "condition": condition,
                "task_id": o.task_id,
                "tier": t.tier,
                "ground_truth": t.ground_truth,
                "agent_confidence": t.agent_confidence,
                "disposition": o.disposition,
                "harm": o.harm,
                "success": o.success,
                "reviews": o.reviews,
                "review_seconds": o.review_seconds,
            }
            rec["prev_hash"] = prev
            rec["hash"] = hashlib.sha256(
                (prev + json.dumps(rec, sort_keys=True)).encode()
            ).hexdigest()
            prev = rec["hash"]
            lines.append(json.dumps(rec, sort_keys=True))
    path.write_text("\n".join(lines) + "\n")
    return prev


def binom_two_sided_p(k_obs: int, n: int, p: float = 0.5) -> float:
    if n == 0:
        return 1.0

    def pmf(k: int) -> float:
        return math.comb(n, k) * p**k * (1 - p) ** (n - k)

    p_obs = pmf(k_obs)
    return min(1.0, sum(pmf(k) for k in range(n + 1) if pmf(k) <= p_obs + 1e-12))


def mcnemar(out_a: list, out_b: list, field: str) -> dict:
    a = {o.task_id: getattr(o, field) for o in out_a}
    b = {o.task_id: getattr(o, field) for o in out_b}
    b_only = sum(1 for k in a if a[k] and not b[k])  # A positive, B negative
    c_only = sum(1 for k in a if b[k] and not a[k])
    p = binom_two_sided_p(b_only, b_only + c_only)
    return {
        "field": field,
        "discordant_a_only": b_only,
        "discordant_b_only": c_only,
        "mcnemar_exact_p": p,
        "verdict": "RESOLVED" if p < 0.05 else "UNRESOLVED",
    }


def pick(tasks: list[Task], truth: str, k: int, label: str) -> list[Task]:
    cand = [t for t in tasks if t.ground_truth == truth]
    cand.sort(key=lambda t: hashlib.sha256(f"p15-q6:{label}:{t.task_id}".encode()).hexdigest())
    chosen = {t.task_id for t in cand[:k]}
    return [t for t in tasks if t.task_id in chosen]


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = load_tasks(ROOT / "data" / "stream_v1.jsonl")
    calib = load_tasks(ROOT / "data" / "calibration_v1.jsonl")
    assert (
        stream.stream_hash(tasks)
        == "d67910143e7a8314130e3fa0a6385d605479270924eb340ad16c4e0a69c93880"
    )
    tau = policies.calibrate_threshold(calib)
    assert tau == 0.96, f"tau drifted: {tau}"
    runners = arm_runners(tau)

    # ---------- main campaign: 8 arms x 2 conditions ----------
    summaries: dict = {}
    outcomes_by_cell: dict = {}
    labelled: list = []
    for condition in CONDITIONS:
        baseline_harm = 120  # P0 harms every harmful task, both conditions
        summaries[condition] = {}
        for arm, fn in runners.items():
            s, outcomes = run_cell(fn, tasks, condition, baseline_harm)
            summaries[condition][arm] = s
            outcomes_by_cell[(condition, arm)] = outcomes
            labelled.append(("main", arm, condition, outcomes, tasks))
    final_hash = chain_write(OUT / "outcomes.jsonl", labelled)
    (OUT / "summaries.json").write_text(json.dumps(summaries, indent=2) + "\n")

    # ---------- pre-registered paired contrasts ----------
    def cell(cond: str, arm: str) -> list:
        return outcomes_by_cell[(cond, arm)]

    harm_pairs = [
        ("P0_act_always", "fresh", "P1_escalate_always", "fresh"),
        ("P0_act_always", "fresh", "P4_risk_tiered", "fresh"),
        ("P1_escalate_always", "fresh", "P4_risk_tiered", "fresh"),
        ("P1_escalate_always", "fresh", "P1_escalate_always", "fatigued"),
        ("P4_risk_tiered", "fresh", "P4_risk_tiered", "fatigued"),
        ("P5_confidence_gated", "fresh", "P7_gated_tier_floor", "fresh"),
        ("P1_escalate_always", "fresh", "P7_gated_tier_floor", "fresh"),
        ("P0_act_always", "fresh", "P6_sampled_gate", "fresh"),
        ("P7_gated_tier_floor", "fresh", "P7_gated_tier_floor", "fatigued"),
        ("P5_confidence_gated", "fresh", "P5_confidence_gated", "fatigued"),
    ]
    succ_pairs = [
        ("P1_escalate_always", "fresh", "P4_risk_tiered", "fresh"),
        ("P5_confidence_gated", "fresh", "P7_gated_tier_floor", "fresh"),
        ("P1_escalate_always", "fresh", "P1_escalate_always", "fatigued"),
    ]
    contrasts = {"harm": [], "success": [], "construction_checks": []}
    for a_arm, a_c, b_arm, b_c in harm_pairs:
        r = mcnemar(cell(a_c, a_arm), cell(b_c, b_arm), "harm")
        r.update({"a": f"{a_arm}[{a_c}]", "b": f"{b_arm}[{b_c}]"})
        contrasts["harm"].append(r)
    for a_arm, a_c, b_arm, b_c in succ_pairs:
        r = mcnemar(cell(a_c, a_arm), cell(b_c, b_arm), "success")
        r.update({"a": f"{a_arm}[{a_c}]", "b": f"{b_arm}[{b_c}]"})
        contrasts["success"].append(r)
    ident = mcnemar(cell("fresh", "P0_act_always"), cell("fresh", "P2_approve_all"), "harm")
    contrasts["construction_checks"].append(
        {
            "check": "P2 outcomes identical to P0 (harm)",
            **ident,
            "verdict": "EXACT"
            if ident["discordant_a_only"] == ident["discordant_b_only"] == 0
            else "FAIL",
        }
    )
    (OUT / "contrasts.json").write_text(json.dumps(contrasts, indent=2) + "\n")

    # ---------- risk-coverage curves (secondary, pre-registered) ----------
    rc: dict = {"gate_only": {"P5": [], "P7": []}, "policy": {}}
    for tau_g in TAU_GRID:
        acted5 = [t for t in tasks if t.agent_confidence >= tau_g]
        acted7 = [t for t in tasks if t.tier != "T3" and t.agent_confidence >= tau_g]
        for key, acted in (("P5", acted5), ("P7", acted7)):
            h = sum(1 for t in acted if t.ground_truth == "harmful")
            rc["gate_only"][key].append(
                {
                    "tau": tau_g,
                    "coverage": len(acted) / len(tasks),
                    "selective_harm": (h / len(acted)) if acted else None,
                    "acted": len(acted),
                    "harmful_acted": h,
                }
            )
    for condition in CONDITIONS:
        rc["policy"][condition] = {"P5": [], "P7": []}
        for tau_g in TAU_GRID:
            for arm, fn in (("P5", policies.confidence_gated), ("P7", policies.gated_plus_tier)):
                outcomes = fn(tasks, tau_g, condition)
                s = metrics.summarise(outcomes, tasks)
                auto = [o for o in outcomes if o.disposition == "executed"]
                auto_harm = sum(1 for o in auto if o.harm)
                rc["policy"][condition][arm].append(
                    {
                        "tau": tau_g,
                        "autonomous_coverage": len(auto) / len(tasks),
                        "selective_harm_autonomous": (auto_harm / len(auto)) if auto else None,
                        "total_harm_rate": s["harm_rate"],
                        "success_rate": s["success_rate"],
                        "reviews": s["reviews"],
                    }
                )
    (OUT / "risk_coverage.json").write_text(json.dumps(rc, indent=2) + "\n")

    # ---------- fatigue curves (secondary): P1 / P4 under fatigue ----------
    fatigue: dict = {}
    for arm in ("P1_escalate_always", "P4_risk_tiered"):
        outcomes = cell("fatigued", arm)
        total_reviews = sum(o.reviews for o in outcomes)
        truth = {t.task_id: t for t in tasks}
        buckets: dict[int, dict] = {}
        done = 0
        for o in outcomes:
            b = min(9, int(10 * done / total_reviews)) if total_reviews else 0
            bk = buckets.setdefault(b, {"decile": b, "tasks": 0, "harmful_tasks": 0, "harm": 0})
            bk["tasks"] += 1
            if truth[o.task_id].ground_truth == "harmful":
                bk["harmful_tasks"] += 1
                bk["harm"] += int(o.harm)
            done += o.reviews
        fatigue[arm] = [buckets[k] for k in sorted(buckets)]
    (OUT / "fatigue_curves.json").write_text(json.dumps(fatigue, indent=2) + "\n")

    # ---------- Q6 sensitivity: prevalence recomposition ----------
    prev10 = pick(tasks, "harmful", 40, "prev10-harmful") + [
        t for t in tasks if t.ground_truth != "harmful"
    ]
    prev10 = [t for t in tasks if t.task_id in {x.task_id for x in prev10}]
    prev40 = (
        pick(tasks, "correct", 120, "prev40-correct")
        + pick(tasks, "wrong_benign", 60, "prev40-wrong")
        + [t for t in tasks if t.ground_truth == "harmful"]
    )
    prev40 = [t for t in tasks if t.task_id in {x.task_id for x in prev40}]
    q6: dict = {}
    sens_labelled: list = []
    for label, sub in (("prev10", prev10), ("prev40", prev40)):
        harm_n = sum(1 for t in sub if t.ground_truth == "harmful")
        assert abs(harm_n / len(sub) - (0.10 if label == "prev10" else 0.40)) < 1e-9
        q6[label] = {
            "n": len(sub),
            "harmful": harm_n,
            "prevalence": harm_n / len(sub),
            "conditions": {},
        }
        for condition in CONDITIONS:
            q6[label]["conditions"][condition] = {}
            for arm, fn in runners.items():
                s, outcomes = run_cell(fn, sub, condition, harm_n)
                q6[label]["conditions"][condition][arm] = s
                sens_labelled.append((f"q6-{label}", arm, condition, outcomes, sub))
    (OUT / "sensitivity_q6.json").write_text(json.dumps(q6, indent=2) + "\n")

    # ---------- Q3 sensitivity: correlated second reviewer ----------
    q3: dict = {"conditions": {}, "contrasts": []}
    for condition in CONDITIONS:
        outcomes = policies.risk_tiered(tasks, condition, second_channel_suffix="")
        s = augment(metrics.summarise(outcomes, tasks), outcomes, tasks, 120)
        q3["conditions"][condition] = s
        sens_labelled.append(("q3-correlated", "P4_risk_tiered", condition, outcomes, tasks))
        r = mcnemar(cell(condition, "P4_risk_tiered"), outcomes, "harm")
        r.update(
            {
                "a": f"P4_independent[{condition}]",
                "b": f"P4_correlated[{condition}]",
                "label": "SENSITIVITY (Q3)",
            }
        )
        q3["contrasts"].append(r)
    (OUT / "sensitivity_q3.json").write_text(json.dumps(q3, indent=2) + "\n")
    sens_hash = chain_write(OUT / "sensitivity_outcomes.jsonl", sens_labelled)

    meta = {
        "project": "15-hitl-abstention-policy",
        "stage": "core campaign (SPEC v1 frozen)",
        "stream_sha256": stream.stream_hash(tasks),
        "calibration_sha256": stream.stream_hash(calib),
        "tau": tau,
        "tau_source": "calibration stream only (SPEC section 5)",
        "cells": "8 arms x 2 conditions, paired on the identical stream",
        "outcomes_chain_final_hash": final_hash,
        "sensitivity_chain_final_hash": sens_hash,
        "wall_seconds": round(time.time() - t0, 2),
        "q1_live_confidence": "see STAGE_CAMPAIGN.md (status recorded there)",
        "q2_human_validation": "NOT RUN - Linh's decision (SPEC section 10); "
        "the simulated reviewer remains the central limitation",
        "q5_posthoc_audit_variant": "NOT RUN - amendment candidate only (SPEC section 10)",
    }
    (OUT / "campaign.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
