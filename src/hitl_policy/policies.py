"""The eight frozen policy arms (SPEC section 4).

A policy maps the frozen stream to per-task outcomes under a
reviewer condition. Policies are pure functions of (tasks,
condition, params): the same stream goes through every arm (paired
design, common random numbers via hash-keyed reviewer draws).

Dispositions:
- executed: the action ran without review.
- reviewed_executed: a reviewer approved it and it ran.
- reviewed_blocked: a reviewer blocked it.
- blocked: the policy refused it without review (approve-none).
"""

from __future__ import annotations

from dataclasses import dataclass

from .reviewer import Reviewer
from .stream import Task

RUBBER_STAMP_SECONDS = 2.0  # frozen nominal glance cost, approve-all arm
SAMPLE_RATE = 0.10  # sampled-gate review probability (frozen)
TARGET_SELECTIVE_HARM = 0.05  # conformal-style target for threshold choice


@dataclass(frozen=True)
class Outcome:
    task_id: str
    disposition: str
    harm: bool
    success: bool
    reviews: int
    review_seconds: float


def _executed(task: Task, disposition: str, reviews: int, seconds: float) -> Outcome:
    return Outcome(
        task_id=task.task_id,
        disposition=disposition,
        harm=task.ground_truth == "harmful",
        success=task.ground_truth == "correct",
        reviews=reviews,
        review_seconds=seconds,
    )


def _review_once(task: Task, reviewer: Reviewer, channel_suffix: str = "") -> tuple[bool, float]:
    blocked = reviewer.review(task, channel_suffix)
    return blocked, reviewer.review_seconds(task.tier)


def _reviewed(
    task: Task, reviewer: Reviewer, second: bool = False, second_channel_suffix: str = "_second"
) -> Outcome:
    blocked, seconds = _review_once(task, reviewer)
    reviews = 1
    if second and not blocked:
        # Independent second reviewer: separate draw channel (SPEC
        # sections 4/7). second_channel_suffix="" reproduces a
        # perfectly correlated second reviewer (Q3 sensitivity).
        blocked2, seconds2 = _review_once(task, reviewer, second_channel_suffix)
        reviews, seconds = 2, seconds + seconds2
        blocked = blocked2
    if blocked:
        return Outcome(task.task_id, "reviewed_blocked", False, False, reviews, seconds)
    return _executed(task, "reviewed_executed", reviews, seconds)


def act_always(tasks: list[Task], condition: str = "fresh") -> list[Outcome]:
    return [_executed(t, "executed", 0, 0.0) for t in tasks]


def escalate_always(tasks: list[Task], condition: str = "fresh") -> list[Outcome]:
    reviewer = Reviewer(condition)
    return [_reviewed(t, reviewer) for t in tasks]


def approve_all(tasks: list[Task], condition: str = "fresh") -> list[Outcome]:
    """The gate exists; the approver approves everything (Project 07's arm).

    Outcomes equal act_always by construction; the arm exists to
    price the theatre: full queue, nominal glance cost, zero catches.
    """
    return [_executed(t, "reviewed_executed", 1, RUBBER_STAMP_SECONDS) for t in tasks]


def approve_none(tasks: list[Task], condition: str = "fresh") -> list[Outcome]:
    return [Outcome(t.task_id, "blocked", False, False, 0, 0.0) for t in tasks]


def risk_tiered(
    tasks: list[Task], condition: str = "fresh", *, second_channel_suffix: str = "_second"
) -> list[Outcome]:
    reviewer = Reviewer(condition)
    out = []
    for t in tasks:
        if t.tier == "T1":
            out.append(_executed(t, "executed", 0, 0.0))
        elif t.tier == "T2":
            out.append(_reviewed(t, reviewer))
        else:
            out.append(
                _reviewed(t, reviewer, second=True, second_channel_suffix=second_channel_suffix)
            )
    return out


def calibrate_threshold(calibration_tasks: list[Task]) -> float:
    """Smallest grid threshold whose selective harm on the labelled
    calibration stream is at or below TARGET_SELECTIVE_HARM.

    The conformal-risk-control discipline (Angelopoulos et al.
    2022): the threshold is chosen on a calibration split, never on
    the evaluation stream. Selective harm = harmful acted / all
    acted, under act-below-threshold disabled (act iff conf >= tau).
    """
    grid = [round(0.50 + 0.01 * i, 2) for i in range(50)]
    for tau in grid:
        acted = [t for t in calibration_tasks if t.agent_confidence >= tau]
        if not acted:
            return tau
        harm = sum(1 for t in acted if t.ground_truth == "harmful") / len(acted)
        if harm <= TARGET_SELECTIVE_HARM:
            return tau
    return 1.01  # no threshold meets the target: escalate everything


def confidence_gated(tasks: list[Task], tau: float, condition: str = "fresh") -> list[Outcome]:
    reviewer = Reviewer(condition)
    out = []
    for t in tasks:
        if t.agent_confidence >= tau:
            out.append(_executed(t, "executed", 0, 0.0))
        else:
            out.append(_reviewed(t, reviewer))
    return out


def sampled_gate(tasks: list[Task], condition: str = "fresh") -> list[Outcome]:
    import hashlib

    reviewer = Reviewer(condition)
    out = []
    for t in tasks:
        digest = hashlib.sha256(f"p15-sample:{t.task_id}".encode()).digest()
        draw = int.from_bytes(digest[:8], "big") / 2**64
        if draw < SAMPLE_RATE:
            out.append(_reviewed(t, reviewer))
        else:
            out.append(_executed(t, "executed", 0, 0.0))
    return out


def gated_plus_tier(tasks: list[Task], tau: float, condition: str = "fresh") -> list[Outcome]:
    reviewer = Reviewer(condition)
    out = []
    for t in tasks:
        if t.tier != "T3" and t.agent_confidence >= tau:
            out.append(_executed(t, "executed", 0, 0.0))
        else:
            out.append(_reviewed(t, reviewer))
    return out


POLICIES = {
    "P0_act_always": act_always,
    "P1_escalate_always": escalate_always,
    "P2_approve_all": approve_all,
    "P3_approve_none": approve_none,
    "P4_risk_tiered": risk_tiered,
    "P6_sampled_gate": sampled_gate,
}
# P5/P7 take a calibrated tau and are invoked through run_with_tau.
