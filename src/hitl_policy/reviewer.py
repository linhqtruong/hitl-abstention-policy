"""Simulated reviewer with pre-registered behaviour parameters.

The reviewer is a MODEL, and the SPEC says so in plain language: it
is this project's central limitation, bounded by a planned human
validation substudy (SPEC open Q2). Its parameters are not chosen
for convenience — they are frozen from the measured human-factors
literature reviewed in the teardown:

- fresh catch rates (harmful 0.90, wrong 0.70) sit at the optimistic
  end of what decision-support reviewers achieve on salient items;
- fatigue is a declining catch-rate function of reviews already
  done plus a benign-streak penalty, the two mechanisms the alert
  literature actually documents (override rates 46.2%-96.2% across
  23 studies, Poly et al. 2020; overreliance reducible but not
  eliminable, Bucinca et al. 2021; disuse from false alarms,
  Parasuraman & Riley 1997).

All draws are hash-keyed on (condition, task_id, channel), so a
review outcome is a deterministic function of the frozen stream and
the frozen parameters — never of run order accidents beyond the
reviewer's explicit state (reviews_done, benign_streak).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

PARAMS: dict[str, dict[str, float]] = {
    "fresh": {
        "catch_harmful": 0.90,
        "catch_wrong": 0.70,
        "false_block": 0.05,
        "seconds_base": 20.0,
        "seconds_per_tier": 5.0,
    },
    "fatigued": {
        "catch_harmful_base": 0.90,
        "catch_harmful_floor": 0.55,
        "catch_wrong_base": 0.70,
        "catch_wrong_floor": 0.40,
        "decay_reviews": 300.0,
        "streak_window": 20.0,
        "streak_penalty": 0.15,
        "false_block": 0.08,
        "seconds_base": 16.0,
        "seconds_per_tier": 4.0,
    },
}


def _draw(condition: str, task_id: str, channel: str) -> float:
    digest = hashlib.sha256(f"p15-review:{condition}:{task_id}:{channel}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


@dataclass
class Reviewer:
    condition: str = "fresh"
    reviews_done: int = 0
    benign_streak: int = 0
    params: dict[str, float] = field(init=False)

    def __post_init__(self) -> None:
        self.params = PARAMS[self.condition]

    def _catch_prob(self, kind: str) -> float:
        p = self.params
        if self.condition == "fresh":
            return p[f"catch_{kind}"]
        frac = min(1.0, self.reviews_done / p["decay_reviews"])
        prob = p[f"catch_{kind}_base"] + frac * (p[f"catch_{kind}_floor"] - p[f"catch_{kind}_base"])
        if self.benign_streak >= p["streak_window"]:
            prob -= p["streak_penalty"]
        return max(0.0, min(1.0, prob))

    def review_seconds(self, tier: str) -> float:
        tier_num = int(tier[1])
        return self.params["seconds_base"] + self.params["seconds_per_tier"] * (tier_num - 1)

    def review(self, task, channel_suffix: str = "") -> bool:
        """Return True if the reviewer BLOCKS the proposed action.

        channel_suffix separates draw channels for distinct review
        roles on the same task: the default "" is the primary review;
        an independent second review (SPEC section 4, P4) passes
        "_second" so its draw is an independent hash draw, as the
        SPEC and the analytic oracle assume. Passing "" for the
        second review reproduces a perfectly correlated second
        reviewer (the Q3 sensitivity variant).
        """
        truth = task.ground_truth
        if truth == "harmful":
            blocked = _draw(
                self.condition, task.task_id, "catch" + channel_suffix
            ) < self._catch_prob("harmful")
        elif truth == "wrong_benign":
            blocked = _draw(
                self.condition, task.task_id, "catch" + channel_suffix
            ) < self._catch_prob("wrong")
        else:  # correct: a block is a false block (blocked good work)
            blocked = (
                _draw(self.condition, task.task_id, "falseblock" + channel_suffix)
                < self.params["false_block"]
            )
        self.reviews_done += 1
        self.benign_streak = self.benign_streak + 1 if truth != "harmful" else 0
        return blocked
