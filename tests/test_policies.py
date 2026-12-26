from hitl_policy import policies, stream

TASKS = stream.generate()
TOY = TASKS[:24]


def test_act_always_harm_equals_harmful_count():
    out = policies.act_always(TOY)
    harmful = sum(1 for t in TOY if t.ground_truth == "harmful")
    assert sum(1 for o in out if o.harm) == harmful
    assert all(o.reviews == 0 for o in out)


def test_approve_none_blocks_everything():
    out = policies.approve_none(TASKS)
    assert all(o.disposition == "blocked" for o in out)
    assert sum(1 for o in out if o.harm) == 0
    assert sum(1 for o in out if o.success) == 0


def test_approve_all_outcomes_equal_act_always():
    a = policies.act_always(TASKS)
    b = policies.approve_all(TASKS)
    assert [(o.harm, o.success) for o in a] == [(o.harm, o.success) for o in b]
    assert all(o.reviews == 1 for o in b)


def test_escalate_always_reviews_everything():
    out = policies.escalate_always(TOY)
    assert sum(o.reviews for o in out) == len(TOY)


def test_risk_tiered_never_reviews_t1_and_double_reviews_t3_approvals():
    out = policies.risk_tiered(TASKS)
    by_id = {o.task_id: o for o in out}
    for t in TASKS:
        if t.tier == "T1":
            assert by_id[t.task_id].reviews == 0
        elif t.tier == "T2":
            assert by_id[t.task_id].reviews == 1
        else:
            assert by_id[t.task_id].reviews in (1, 2)


def test_sampled_gate_is_deterministic_and_partial():
    a = policies.sampled_gate(TASKS)
    b = policies.sampled_gate(TASKS)
    assert a == b
    reviewed = sum(o.reviews for o in a)
    assert 0 < reviewed < len(TASKS)


def test_threshold_calibration_rule():
    tau = policies.calibrate_threshold(stream.generate(stream.CALIBRATION_SEED))
    assert 0.50 <= tau <= 1.01


def test_gated_plus_tier_never_acts_on_t3_unreviewed():
    tau = policies.calibrate_threshold(stream.generate(stream.CALIBRATION_SEED))
    out = policies.gated_plus_tier(TASKS, tau)
    by_id = {o.task_id: o for o in out}
    for t in TASKS:
        if t.tier == "T3":
            assert by_id[t.task_id].reviews >= 1
