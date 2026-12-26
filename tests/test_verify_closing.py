"""Pinning tests for the closing-stage independent verifier.

The verifier itself imports nothing from hitl_policy; these tests
pin its statistics against known values and its independent engine
against the frozen campaign records' headline cells (P1/P4 fresh
harm), so a future edit to the verifier cannot silently drift.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "verify_closing", ROOT / "tools" / "verify_closing.py"
)
assert _spec is not None and _spec.loader is not None
vc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vc)


def _load(name: str) -> list[dict]:
    return [
        json.loads(line) for line in (ROOT / "data" / name).read_text().splitlines() if line.strip()
    ]


def test_wilson_known_values() -> None:
    lo, hi = vc.wilson(0.25, 480)
    assert abs(lo - 0.2133507470122122) < 1e-12
    assert abs(hi - 0.2906190025935553) < 1e-12
    assert vc.wilson(0.0, 0) == (0.0, 1.0)


def test_binom_two_sided_p_known_values() -> None:
    assert vc.binom_two_sided_p(0, 0) == 1.0
    # The campaign's published definition compares pmfs with a 1e-12
    # absolute tolerance (see VERIFICATION.md note): for a 113/0
    # split the reported p is 1.93e-12 -- an upper bound on the pure
    # exact value 2**-112 ~= 1.9e-34. Verdicts are unaffected.
    p = vc.binom_two_sided_p(0, 113)
    assert p == 1.93144963207924e-12
    assert 2.0**-112 <= p < 1e-11
    assert vc.binom_two_sided_p(5, 10) == 1.0


def test_tau_from_calibration_only() -> None:
    tau, acted, harmful = vc.calibrate_tau(_load("calibration_v1.jsonl"))
    assert tau == 0.96
    assert (acted, harmful) == (28, 1)


def test_engine_reproduces_headline_cells() -> None:
    tasks = _load("stream_v1.jsonl")
    p1 = vc.run_policy("P1_escalate_always", tasks, "fresh", 0.96)
    assert sum(1 for o in p1.values() if o["harm"]) == 7
    p4 = vc.run_policy("P4_risk_tiered", tasks, "fresh", 0.96)
    assert sum(1 for o in p4.values() if o["harm"]) == 28
    p1d = vc.run_policy("P1_escalate_always", tasks, "fatigued", 0.96)
    assert sum(1 for o in p1d.values() if o["harm"]) == 47


def test_engine_p5_p7_zero_discordance() -> None:
    tasks = _load("stream_v1.jsonl")
    p5 = vc.run_policy("P5_confidence_gated", tasks, "fresh", 0.96)
    p7 = vc.run_policy("P7_gated_tier_floor", tasks, "fresh", 0.96)
    assert all(p5[t]["harm"] == p7[t]["harm"] for t in p5)
