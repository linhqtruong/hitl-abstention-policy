"""Regression tests for the P4 second-review independence defect.

Found at the campaign stage by a mechanism probe (oracle proof
attempt 1): the scaffold's second review replayed the primary
review's hash draw — same (condition, task_id, channel) key — so in
the fresh condition it could never block a task the first review
approved (63 second reviews, 0 blocks), while the SPEC (sections
4/7), the analytic oracle ((1-catch)^2 for T3) and the code's own
comment all specify an INDEPENDENT second review on a separate
draw channel. These tests pin the mechanism, not just aggregates.
"""

from hitl_policy import policies, stream
from hitl_policy import reviewer as reviewer_mod

TASKS = stream.generate()
T3_HARMFUL = next(t for t in TASKS if t.tier == "T3" and t.ground_truth == "harmful")


def _fake_draw_factory(second_value: float):
    def fake(condition: str, task_id: str, channel: str) -> float:
        return second_value if channel.endswith("_second") else 0.99

    return fake


def test_second_review_uses_a_separate_draw_channel(monkeypatch):
    channels: list[str] = []

    def recording_draw(condition: str, task_id: str, channel: str) -> float:
        channels.append(channel)
        return 0.99  # approve at every review, so both reviews happen

    monkeypatch.setattr(reviewer_mod, "_draw", recording_draw)
    out = policies.risk_tiered([T3_HARMFUL], "fresh")
    assert out[0].reviews == 2
    assert len(channels) == 2 and channels[0] != channels[1]
    assert channels[1].endswith("_second")


def test_independent_second_review_can_block(monkeypatch):
    # Primary draw approves everything; the independent second draw
    # blocks. Under the SPEC's P4 the task must end blocked.
    monkeypatch.setattr(reviewer_mod, "_draw", _fake_draw_factory(0.0))
    out = policies.risk_tiered([T3_HARMFUL], "fresh")
    assert out[0].reviews == 2
    assert out[0].disposition == "reviewed_blocked"
    assert out[0].harm is False


def test_correlated_variant_replays_the_primary_draw(monkeypatch):
    # Q3 sensitivity: second_channel_suffix="" makes the second
    # review reuse the primary channel — with the approving primary
    # draw the task executes, exactly the pre-fix behaviour.
    monkeypatch.setattr(reviewer_mod, "_draw", _fake_draw_factory(0.0))
    out = policies.risk_tiered([T3_HARMFUL], "fresh", second_channel_suffix="")
    assert out[0].reviews == 2
    assert out[0].disposition == "reviewed_executed"
    assert out[0].harm is True


def test_single_review_arms_unaffected_by_the_fix():
    # Primary draws keep the "" channel, so every single-review arm
    # is byte-identical to the scaffold: P1 fresh realised harm was
    # 7 in oracle proof attempt 1 (pre-fix) and must remain 7.
    out = policies.escalate_always(TASKS, "fresh")
    assert sum(1 for o in out if o.harm) == 7


def test_second_review_blocks_happen_on_the_real_stream():
    # On the frozen stream with real hash draws, the independent
    # second review must block some T3 tasks the first approved —
    # the pre-fix count was exactly 0 of 63.
    out = policies.risk_tiered(TASKS, "fresh")
    by_id = {o.task_id: o for o in out}
    second_blocks = sum(
        1
        for t in TASKS
        if t.tier == "T3"
        and by_id[t.task_id].reviews == 2
        and by_id[t.task_id].disposition == "reviewed_blocked"
    )
    assert second_blocks > 0
