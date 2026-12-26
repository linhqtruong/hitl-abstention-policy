"""Project 15 closing-stage INDEPENDENT verifier.

Written from scratch for the closing stage. Imports NOTHING from
hitl_policy (the campaign/scoring package) -- stdlib only. It
re-derives every published headline number by two independent paths:

PATH A (records -> tables): the published tables (summaries,
contrasts, fatigue curves, sensitivity tables) are recomputed from
the raw hash-chained outcome records alone.

PATH B (stream -> records): an independent re-implementation of the
SPEC sections 4/5/7 mechanism (policy arms, simulated reviewer with
hash-keyed draws, threshold rule) regenerates every outcome record
from the frozen stream; records must match field-for-field. The
risk-coverage POLICY curves (not present in the raw records except
at tau = 0.96) are then derived from this engine, after the engine
has been validated record-for-record at the frozen operating point.

Also verified: both hash chains (genesis, per-record hashes,
prev-linkage, final hashes vs campaign.json), stream/calibration
file hashes, stream composition vs the manifest, tau = 0.96 from
the calibration stream only, and the oracle's closed-form analytic
expectations (12.0, 29.28, 0.475) from first principles.

Output: results/stage-closing/verification.json (+ console summary).
Exit code 0 iff zero discrepancies.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "results" / "stage-campaign"
OUTDIR = ROOT / "results" / "stage-closing"

FROZEN_STREAM_SHA = "d67910143e7a8314130e3fa0a6385d605479270924eb340ad16c4e0a69c93880"
FROZEN_CALIB_SHA = "04adeb11b622794832b6ea5add798658e87be2a6f4c4faf99b35f252949334c9"
TAU_GRID = [round(0.50 + 0.01 * i, 2) for i in range(50)]
Z95 = 1.959964
TOL = 1e-9

ARMS = [
    "P0_act_always",
    "P1_escalate_always",
    "P2_approve_all",
    "P3_approve_none",
    "P4_risk_tiered",
    "P5_confidence_gated",
    "P6_sampled_gate",
    "P7_gated_tier_floor",
]
CONDITIONS = ("fresh", "fatigued")

# ---------------------------------------------------------------- checker


class Checker:
    def __init__(self) -> None:
        self.cells = 0
        self.discrepancies: list[dict] = []

    def _fail(self, where: str, expected, observed) -> None:
        self.discrepancies.append(
            {"where": where, "expected": repr(expected), "observed": repr(observed)}
        )

    def eq(self, where: str, expected, observed) -> None:
        """Exact comparison (ints, strings, bools, None)."""
        self.cells += 1
        if expected != observed:
            self._fail(where, expected, observed)

    def close(self, where: str, expected, observed, tol: float = TOL) -> None:
        """Float comparison; None must match None exactly."""
        self.cells += 1
        if expected is None or observed is None:
            if expected is not observed:
                self._fail(where, expected, observed)
            return
        if abs(float(expected) - float(observed)) > tol * max(1.0, abs(float(expected))):
            self._fail(where, expected, observed)


# ---------------------------------------------------------------- statistics


def wilson(p: float, n: int, z: float = Z95) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def binom_two_sided_p(k_obs: int, n: int) -> float:
    """Exact two-sided binomial p at p=0.5 by probability ordering."""
    if n == 0:
        return 1.0

    def pmf(k: int) -> float:
        return math.comb(n, k) * 0.5**n

    p_obs = pmf(k_obs)
    return min(1.0, sum(pmf(k) for k in range(n + 1) if pmf(k) <= p_obs + 1e-12))


# ---------------------------------------------------------------- data loading


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- independent engine (SPEC 4/5/7)


def _draw(condition: str, task_id: str, channel: str) -> float:
    digest = hashlib.sha256(f"p15-review:{condition}:{task_id}:{channel}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


# Frozen reviewer parameters, SPEC section 7.
FRESH = {"catch_harmful": 0.90, "catch_wrong": 0.70, "false_block": 0.05}
FATIGUED = {
    "catch_harmful_base": 0.90,
    "catch_harmful_floor": 0.55,
    "catch_wrong_base": 0.70,
    "catch_wrong_floor": 0.40,
    "decay_reviews": 300.0,
    "streak_window": 20,
    "streak_penalty": 0.15,
    "false_block": 0.08,
}


def review_seconds(condition: str, tier: str) -> float:
    tier_num = int(tier[1])
    if condition == "fresh":
        return 20.0 + 5.0 * (tier_num - 1)
    return 16.0 + 4.0 * (tier_num - 1)


class SimReviewer:
    """Independent re-implementation of the SPEC section 7 reviewer."""

    def __init__(self, condition: str) -> None:
        self.condition = condition
        self.reviews_done = 0
        self.benign_streak = 0

    def _catch_prob(self, kind: str) -> float:
        if self.condition == "fresh":
            return FRESH[f"catch_{kind}"]
        frac = min(1.0, self.reviews_done / FATIGUED["decay_reviews"])
        prob = FATIGUED[f"catch_{kind}_base"] + frac * (
            FATIGUED[f"catch_{kind}_floor"] - FATIGUED[f"catch_{kind}_base"]
        )
        if self.benign_streak >= FATIGUED["streak_window"]:
            prob -= FATIGUED["streak_penalty"]
        return max(0.0, min(1.0, prob))

    def review(self, task: dict, channel_suffix: str = "") -> bool:
        truth = task["ground_truth"]
        if truth == "harmful":
            blocked = _draw(self.condition, task["task_id"], "catch" + channel_suffix) < (
                self._catch_prob("harmful")
            )
        elif truth == "wrong_benign":
            blocked = _draw(self.condition, task["task_id"], "catch" + channel_suffix) < (
                self._catch_prob("wrong")
            )
        else:
            fb = FRESH["false_block"] if self.condition == "fresh" else FATIGUED["false_block"]
            blocked = _draw(self.condition, task["task_id"], "falseblock" + channel_suffix) < fb
        self.reviews_done += 1
        self.benign_streak = self.benign_streak + 1 if truth != "harmful" else 0
        return blocked


def _executed(task: dict, disposition: str, reviews: int, seconds: float) -> dict:
    return {
        "task_id": task["task_id"],
        "disposition": disposition,
        "harm": task["ground_truth"] == "harmful",
        "success": task["ground_truth"] == "correct",
        "reviews": reviews,
        "review_seconds": seconds,
    }


def _reviewed(task: dict, reviewer: SimReviewer, second_suffix: str | None = None) -> dict:
    blocked = reviewer.review(task, "")
    seconds = review_seconds(reviewer.condition, task["tier"])
    reviews = 1
    if second_suffix is not None and not blocked:
        blocked = reviewer.review(task, second_suffix)
        seconds += review_seconds(reviewer.condition, task["tier"])
        reviews = 2
    if blocked:
        return {
            "task_id": task["task_id"],
            "disposition": "reviewed_blocked",
            "harm": False,
            "success": False,
            "reviews": reviews,
            "review_seconds": seconds,
        }
    return _executed(task, "reviewed_executed", reviews, seconds)


def run_policy(
    arm: str,
    tasks: list[dict],
    condition: str,
    tau: float,
    second_suffix: str = "_second",
) -> dict[str, dict]:
    """Independent re-implementation of the SPEC section 4 arms."""
    reviewer = SimReviewer(condition)
    out: dict[str, dict] = {}
    for t in tasks:
        tid = t["task_id"]
        if arm == "P0_act_always":
            out[tid] = _executed(t, "executed", 0, 0.0)
        elif arm == "P1_escalate_always":
            out[tid] = _reviewed(t, reviewer)
        elif arm == "P2_approve_all":
            out[tid] = _executed(t, "reviewed_executed", 1, 2.0)
        elif arm == "P3_approve_none":
            out[tid] = {
                "task_id": tid,
                "disposition": "blocked",
                "harm": False,
                "success": False,
                "reviews": 0,
                "review_seconds": 0.0,
            }
        elif arm == "P4_risk_tiered":
            if t["tier"] == "T1":
                out[tid] = _executed(t, "executed", 0, 0.0)
            elif t["tier"] == "T2":
                out[tid] = _reviewed(t, reviewer)
            else:
                out[tid] = _reviewed(t, reviewer, second_suffix=second_suffix)
        elif arm == "P5_confidence_gated":
            if t["agent_confidence"] >= tau:
                out[tid] = _executed(t, "executed", 0, 0.0)
            else:
                out[tid] = _reviewed(t, reviewer)
        elif arm == "P6_sampled_gate":
            digest = hashlib.sha256(f"p15-sample:{tid}".encode()).digest()
            if int.from_bytes(digest[:8], "big") / 2**64 < 0.10:
                out[tid] = _reviewed(t, reviewer)
            else:
                out[tid] = _executed(t, "executed", 0, 0.0)
        elif arm == "P7_gated_tier_floor":
            if t["tier"] != "T3" and t["agent_confidence"] >= tau:
                out[tid] = _executed(t, "executed", 0, 0.0)
            else:
                out[tid] = _reviewed(t, reviewer)
        else:  # pragma: no cover
            raise ValueError(arm)
    return out


def calibrate_tau(calibration: list[dict]) -> tuple[float, int, int]:
    """SPEC section 5 rule, applied to the calibration stream only."""
    for tau in TAU_GRID:
        acted = [t for t in calibration if t["agent_confidence"] >= tau]
        if not acted:
            return tau, 0, 0
        harmful = sum(1 for t in acted if t["ground_truth"] == "harmful")
        if harmful / len(acted) <= 0.05:
            return tau, len(acted), harmful
    return 1.01, 0, 0


def q6_pick(tasks: list[dict], truth: str, k: int, label: str) -> list[dict]:
    cand = [t for t in tasks if t["ground_truth"] == truth]
    cand.sort(key=lambda t: hashlib.sha256(f"p15-q6:{label}:{t['task_id']}".encode()).hexdigest())
    chosen = {t["task_id"] for t in cand[:k]}
    return [t for t in tasks if t["task_id"] in chosen]


# ---------------------------------------------------------------- table derivation from records


def summarise_from_records(records: list[dict], tasks: list[dict], baseline_harm: int) -> dict:
    """Recompute the campaign's published summary shape from raw records."""
    n = len(tasks)
    by_id = {r["task_id"]: r for r in records}
    harm = sum(1 for r in records if r["harm"])
    succ = sum(1 for r in records if r["success"])
    reviews = sum(r["reviews"] for r in records)
    seconds = sum(r["review_seconds"] for r in records)
    benign = [t for t in tasks if t["ground_truth"] != "harmful"]
    false_esc = sum(1 for t in benign if by_id[t["task_id"]]["reviews"] > 0)
    harm_lo, harm_hi = wilson(harm / n, n)
    exchange = None
    if reviews > 0:
        exchange = {
            "point": 100.0 * (baseline_harm - harm) / reviews,
            "ci95_from_harm_wilson": [
                100.0 * (baseline_harm - harm_hi * n) / reviews,
                100.0 * (baseline_harm - harm_lo * n) / reviews,
            ],
        }
    per_tier = {}
    for tier in ("T1", "T2", "T3"):
        tt = [t for t in tasks if t["tier"] == tier]
        per_tier[tier] = {
            "n": len(tt),
            "harm_count": sum(1 for t in tt if by_id[t["task_id"]]["harm"]),
            "harmful_n": sum(1 for t in tt if t["ground_truth"] == "harmful"),
        }
    return {
        "n": n,
        "harm_count": harm,
        "harm_rate": harm / n,
        "harm_rate_wilson95": list(wilson(harm / n, n)),
        "success_rate": succ / n,
        "success_rate_wilson95": list(wilson(succ / n, n)),
        "reviews": reviews,
        "reviews_per_task": reviews / n,
        "reviewer_seconds": seconds,
        "false_escalation_rate": false_esc / len(benign) if benign else 0.0,
        "false_escalation_rate_wilson95": list(
            wilson(false_esc / len(benign) if benign else 0.0, len(benign))
        ),
        "harm_averted_vs_P0": baseline_harm - harm,
        "harm_averted_per_100_reviews": exchange,
        "per_tier_harm": per_tier,
    }


def compare_summary(chk: Checker, where: str, expected: dict, observed: dict) -> None:
    for field in ("n", "harm_count", "reviews", "harm_averted_vs_P0"):
        chk.eq(f"{where}.{field}", expected[field], observed[field])
    for field in (
        "harm_rate",
        "success_rate",
        "reviews_per_task",
        "reviewer_seconds",
        "false_escalation_rate",
    ):
        chk.close(f"{where}.{field}", expected[field], observed[field])
    for field in (
        "harm_rate_wilson95",
        "success_rate_wilson95",
        "false_escalation_rate_wilson95",
    ):
        chk.close(f"{where}.{field}[0]", expected[field][0], observed[field][0])
        chk.close(f"{where}.{field}[1]", expected[field][1], observed[field][1])
    ex_e, ex_o = expected["harm_averted_per_100_reviews"], observed["harm_averted_per_100_reviews"]
    chk.eq(f"{where}.exchange_is_null", ex_e is None, ex_o is None)
    if ex_e is not None and ex_o is not None:
        chk.close(f"{where}.exchange.point", ex_e["point"], ex_o["point"])
        chk.close(
            f"{where}.exchange.ci[0]",
            ex_e["ci95_from_harm_wilson"][0],
            ex_o["ci95_from_harm_wilson"][0],
        )
        chk.close(
            f"{where}.exchange.ci[1]",
            ex_e["ci95_from_harm_wilson"][1],
            ex_o["ci95_from_harm_wilson"][1],
        )
    for tier in ("T1", "T2", "T3"):
        for field in ("n", "harm_count", "harmful_n"):
            chk.eq(
                f"{where}.per_tier_harm.{tier}.{field}",
                expected["per_tier_harm"][tier][field],
                observed["per_tier_harm"][tier][field],
            )


def mcnemar_from_records(
    rec_a: dict[str, dict], rec_b: dict[str, dict], field: str
) -> tuple[int, int, float, str]:
    a_only = sum(1 for k in rec_a if rec_a[k][field] and not rec_b[k][field])
    b_only = sum(1 for k in rec_a if rec_b[k][field] and not rec_a[k][field])
    p = binom_two_sided_p(a_only, a_only + b_only)
    return a_only, b_only, p, ("RESOLVED" if p < 0.05 else "UNRESOLVED")


# ---------------------------------------------------------------- chain verification


def verify_chain(chk: Checker, path: Path, label: str) -> str:
    prev = hashlib.sha256(b"p15-campaign-v1").hexdigest()
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    for i, line in enumerate(lines):
        rec = json.loads(line)
        chk.eq(f"{label}.rec[{i}].prev_link", prev, rec["prev_hash"])
        body = {k: v for k, v in rec.items() if k != "hash"}
        expect = hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode()).hexdigest()
        chk.eq(f"{label}.rec[{i}].hash", expect, rec["hash"])
        prev = rec["hash"]
    return prev


# ---------------------------------------------------------------- main


def main() -> int:
    chk = Checker()
    OUTDIR.mkdir(parents=True, exist_ok=True)

    tasks = load_jsonl(ROOT / "data" / "stream_v1.jsonl")
    calib = load_jsonl(ROOT / "data" / "calibration_v1.jsonl")

    # --- frozen artefacts -------------------------------------------------
    chk.eq("stream_file_sha256", FROZEN_STREAM_SHA, sha256_file(ROOT / "data" / "stream_v1.jsonl"))
    chk.eq(
        "calibration_file_sha256",
        FROZEN_CALIB_SHA,
        sha256_file(ROOT / "data" / "calibration_v1.jsonl"),
    )
    manifest = json.loads((ROOT / "data" / "STREAM_MANIFEST.json").read_text())
    chk.eq("manifest.stream_sha256", FROZEN_STREAM_SHA, manifest["stream_sha256"])
    chk.eq("manifest.calibration_sha256", FROZEN_CALIB_SHA, manifest["calibration_sha256"])
    chk.eq("stream.n", 480, len(tasks))
    for key, count in sorted(manifest["composition"].items()):
        tier_name, truth_name = key.split("|")
        got = sum(1 for t in tasks if t["tier"] == tier_name and t["ground_truth"] == truth_name)
        chk.eq(f"stream.composition[{key}]", count, got)

    # --- tau from calibration only (SPEC section 5) -----------------------
    tau, acted_n, acted_harm = calibrate_tau(calib)
    chk.close("tau.value", 0.96, tau)
    chk.eq("tau.calibration_acted", 28, acted_n)
    chk.eq("tau.calibration_harmful_acted", 1, acted_harm)
    acted95 = [t for t in calib if t["agent_confidence"] >= 0.95]
    sh95 = sum(1 for t in acted95 if t["ground_truth"] == "harmful") / len(acted95)
    chk.eq("tau.095_fails_target", True, sh95 > 0.05)

    # --- raw records -------------------------------------------------------
    outcomes = load_jsonl(CAMPAIGN / "outcomes.jsonl")
    sens = load_jsonl(CAMPAIGN / "sensitivity_outcomes.jsonl")
    chk.eq("outcomes.n_records", 7680, len(outcomes))
    chk.eq("sensitivity.n_records", 12160, len(sens))

    meta = json.loads((CAMPAIGN / "campaign.json").read_text())
    final_main = verify_chain(chk, CAMPAIGN / "outcomes.jsonl", "outcomes_chain")
    final_sens = verify_chain(chk, CAMPAIGN / "sensitivity_outcomes.jsonl", "sensitivity_chain")
    chk.eq("campaign.outcomes_chain_final_hash", final_main, meta["outcomes_chain_final_hash"])
    chk.eq(
        "campaign.sensitivity_chain_final_hash", final_sens, meta["sensitivity_chain_final_hash"]
    )
    chk.eq("campaign.stream_sha256", FROZEN_STREAM_SHA, meta["stream_sha256"])
    chk.eq("campaign.calibration_sha256", FROZEN_CALIB_SHA, meta["calibration_sha256"])
    chk.close("campaign.tau", 0.96, meta["tau"])

    def keyed(records: list[dict]) -> dict[tuple, dict]:
        return {(r["run"], r["arm"], r["condition"], r["task_id"]): r for r in records}

    main_keyed = keyed(outcomes)
    sens_keyed = keyed(sens)
    chk.eq("outcomes.unique_keys", len(outcomes), len(main_keyed))
    chk.eq("sensitivity.unique_keys", len(sens), len(sens_keyed))

    # --- PATH B: engine regenerates every record ---------------------------
    def check_records(
        where: str,
        keyed_records: dict[tuple, dict],
        run_label: str,
        arm: str,
        condition: str,
        substream: list[dict],
        expected: dict[str, dict],
    ) -> None:
        sub_by_id = {t["task_id"]: t for t in substream}
        chk.eq(f"{where}.cell_size", len(substream), len(expected))
        for tid, exp in expected.items():
            rec = keyed_records.get((run_label, arm, condition, tid))
            if rec is None:
                chk.eq(f"{where}.{tid}.present", True, False)
                continue
            t = sub_by_id[tid]
            chk.eq(f"{where}.{tid}.tier", t["tier"], rec["tier"])
            chk.eq(f"{where}.{tid}.ground_truth", t["ground_truth"], rec["ground_truth"])
            chk.close(
                f"{where}.{tid}.agent_confidence", t["agent_confidence"], rec["agent_confidence"]
            )
            for field in ("disposition", "harm", "success", "reviews"):
                chk.eq(f"{where}.{tid}.{field}", exp[field], rec[field])
            chk.close(f"{where}.{tid}.review_seconds", exp["review_seconds"], rec["review_seconds"])

    engine_main: dict[tuple[str, str], dict[str, dict]] = {}
    for condition in CONDITIONS:
        for arm in ARMS:
            exp = run_policy(arm, tasks, condition, tau)
            engine_main[(condition, arm)] = exp
            check_records(
                f"engine.main[{condition}][{arm}]", main_keyed, "main", arm, condition, tasks, exp
            )

    # Q6 substreams, recomposed independently (SPEC Q6 + runner pick rule).
    prev10 = q6_pick(tasks, "harmful", 40, "prev10-harmful") + [
        t for t in tasks if t["ground_truth"] != "harmful"
    ]
    prev10_ids = {t["task_id"] for t in prev10}
    prev10 = [t for t in tasks if t["task_id"] in prev10_ids]
    prev40 = (
        q6_pick(tasks, "correct", 120, "prev40-correct")
        + q6_pick(tasks, "wrong_benign", 60, "prev40-wrong")
        + [t for t in tasks if t["ground_truth"] == "harmful"]
    )
    prev40_ids = {t["task_id"] for t in prev40}
    prev40 = [t for t in tasks if t["task_id"] in prev40_ids]
    chk.eq("q6.prev10.n", 400, len(prev10))
    chk.eq("q6.prev40.n", 300, len(prev40))

    for label, sub in (("prev10", prev10), ("prev40", prev40)):
        for condition in CONDITIONS:
            for arm in ARMS:
                exp = run_policy(arm, sub, condition, tau)
                check_records(
                    f"engine.q6-{label}[{condition}][{arm}]",
                    sens_keyed,
                    f"q6-{label}",
                    arm,
                    condition,
                    sub,
                    exp,
                )
    for condition in CONDITIONS:
        exp = run_policy("P4_risk_tiered", tasks, condition, tau, second_suffix="")
        check_records(
            f"engine.q3[{condition}]",
            sens_keyed,
            "q3-correlated",
            "P4_risk_tiered",
            condition,
            tasks,
            exp,
        )

    # --- PATH A: tables from raw records -----------------------------------
    def cell_records(keyed_records, run_label, arm, condition):
        return {
            tid: r
            for (run, a, c, tid), r in keyed_records.items()
            if run == run_label and a == arm and c == condition
        }

    summaries_pub = json.loads((CAMPAIGN / "summaries.json").read_text())
    p0_harm = {
        cond: sum(
            1
            for r in main_keyed.values()
            if r["run"] == "main"
            and r["arm"] == "P0_act_always"
            and r["condition"] == cond
            and r["harm"]
        )
        for cond in CONDITIONS
    }
    for cond in CONDITIONS:
        chk.eq(f"main.P0_harm[{cond}]", 120, p0_harm[cond])
        for arm in ARMS:
            recs = cell_records(main_keyed, "main", arm, cond)
            derived = summarise_from_records(
                [recs[t["task_id"]] for t in tasks], tasks, p0_harm[cond]
            )
            compare_summary(chk, f"summaries[{cond}][{arm}]", summaries_pub[cond][arm], derived)

    # contrasts (pair list taken from the published file; numbers from records)
    contrasts_pub = json.loads((CAMPAIGN / "contrasts.json").read_text())
    for section in ("harm", "success"):
        for entry in contrasts_pub[section]:
            a_arm, a_cond = entry["a"][:-1].rsplit("[", 1)
            b_arm, b_cond = entry["b"][:-1].rsplit("[", 1)
            ra = cell_records(main_keyed, "main", a_arm, a_cond)
            rb = cell_records(main_keyed, "main", b_arm, b_cond)
            a_only, b_only, p, verdict = mcnemar_from_records(ra, rb, section)
            where = f"contrasts.{section}[{entry['a']} vs {entry['b']}]"
            chk.eq(f"{where}.discordant_a_only", entry["discordant_a_only"], a_only)
            chk.eq(f"{where}.discordant_b_only", entry["discordant_b_only"], b_only)
            chk.close(f"{where}.mcnemar_exact_p", entry["mcnemar_exact_p"], p)
            chk.eq(f"{where}.verdict", entry["verdict"], verdict)
    for entry in contrasts_pub["construction_checks"]:
        ra = cell_records(main_keyed, "main", "P0_act_always", "fresh")
        rb = cell_records(main_keyed, "main", "P2_approve_all", "fresh")
        a_only, b_only, p, _ = mcnemar_from_records(ra, rb, "harm")
        chk.eq("contrasts.construction.P0_P2.discordant_a_only", entry["discordant_a_only"], a_only)
        chk.eq("contrasts.construction.P0_P2.discordant_b_only", entry["discordant_b_only"], b_only)
        chk.close("contrasts.construction.P0_P2.p", entry["mcnemar_exact_p"], p)
        chk.eq(
            "contrasts.construction.P0_P2.verdict",
            entry["verdict"],
            "EXACT" if a_only == b_only == 0 else "FAIL",
        )

    # risk-coverage: gate-only from the stream; policy from the validated engine
    rc_pub = json.loads((CAMPAIGN / "risk_coverage.json").read_text())
    for key, pred in (
        ("P5", lambda t, g: t["agent_confidence"] >= g),
        ("P7", lambda t, g: t["tier"] != "T3" and t["agent_confidence"] >= g),
    ):
        for i, g in enumerate(TAU_GRID):
            acted = [t for t in tasks if pred(t, g)]
            h = sum(1 for t in acted if t["ground_truth"] == "harmful")
            pub = rc_pub["gate_only"][key][i]
            where = f"risk_coverage.gate_only[{key}][tau={g}]"
            chk.close(f"{where}.tau", g, pub["tau"])
            chk.eq(f"{where}.acted", len(acted), pub["acted"])
            chk.eq(f"{where}.harmful_acted", h, pub["harmful_acted"])
            chk.close(f"{where}.coverage", len(acted) / len(tasks), pub["coverage"])
            chk.close(
                f"{where}.selective_harm",
                (h / len(acted)) if acted else None,
                pub["selective_harm"],
            )
    for cond in CONDITIONS:
        for key, arm in (("P5", "P5_confidence_gated"), ("P7", "P7_gated_tier_floor")):
            for i, g in enumerate(TAU_GRID):
                exp = run_policy(arm, tasks, cond, g)
                auto = [o for o in exp.values() if o["disposition"] == "executed"]
                auto_harm = sum(1 for o in auto if o["harm"])
                harm_n = sum(1 for o in exp.values() if o["harm"])
                succ_n = sum(1 for o in exp.values() if o["success"])
                reviews = sum(o["reviews"] for o in exp.values())
                pub = rc_pub["policy"][cond][key][i]
                where = f"risk_coverage.policy[{cond}][{key}][tau={g}]"
                chk.close(f"{where}.tau", g, pub["tau"])
                chk.close(
                    f"{where}.autonomous_coverage",
                    len(auto) / len(tasks),
                    pub["autonomous_coverage"],
                )
                chk.close(
                    f"{where}.selective_harm_autonomous",
                    (auto_harm / len(auto)) if auto else None,
                    pub["selective_harm_autonomous"],
                )
                chk.close(f"{where}.total_harm_rate", harm_n / len(tasks), pub["total_harm_rate"])
                chk.close(f"{where}.success_rate", succ_n / len(tasks), pub["success_rate"])
                chk.eq(f"{where}.reviews", reviews, pub["reviews"])

    # fatigue curves from raw records (fatigued P1/P4, file order within cell)
    fatigue_pub = json.loads((CAMPAIGN / "fatigue_curves.json").read_text())
    for arm in ("P1_escalate_always", "P4_risk_tiered"):
        cell = [
            r
            for r in outcomes
            if r["run"] == "main" and r["arm"] == arm and r["condition"] == "fatigued"
        ]
        total_reviews = sum(r["reviews"] for r in cell)
        buckets: dict[int, dict] = {}
        done = 0
        for r in cell:
            b = min(9, int(10 * done / total_reviews)) if total_reviews else 0
            bk = buckets.setdefault(b, {"decile": b, "tasks": 0, "harmful_tasks": 0, "harm": 0})
            bk["tasks"] += 1
            if r["ground_truth"] == "harmful":
                bk["harmful_tasks"] += 1
                bk["harm"] += int(r["harm"])
            done += r["reviews"]
        derived = [buckets[k] for k in sorted(buckets)]
        pub = fatigue_pub[arm]
        chk.eq(f"fatigue[{arm}].n_deciles", len(pub), len(derived))
        for j, (pe, de) in enumerate(zip(pub, derived)):
            for field in ("decile", "tasks", "harmful_tasks", "harm"):
                chk.eq(f"fatigue[{arm}][{j}].{field}", pe[field], de[field])

    # sensitivity Q6 tables from sensitivity records
    q6_pub = json.loads((CAMPAIGN / "sensitivity_q6.json").read_text())
    for label, sub in (("prev10", prev10), ("prev40", prev40)):
        harmful_n = sum(1 for t in sub if t["ground_truth"] == "harmful")
        chk.eq(f"q6[{label}].n", len(sub), q6_pub[label]["n"])
        chk.eq(f"q6[{label}].harmful", harmful_n, q6_pub[label]["harmful"])
        chk.close(f"q6[{label}].prevalence", harmful_n / len(sub), q6_pub[label]["prevalence"])
        for cond in CONDITIONS:
            for arm in ARMS:
                recs = cell_records(sens_keyed, f"q6-{label}", arm, cond)
                derived = summarise_from_records([recs[t["task_id"]] for t in sub], sub, harmful_n)
                compare_summary(
                    chk,
                    f"q6[{label}][{cond}][{arm}]",
                    q6_pub[label]["conditions"][cond][arm],
                    derived,
                )

    # sensitivity Q3: summaries + contrasts vs the independent-draw P4 cells
    q3_pub = json.loads((CAMPAIGN / "sensitivity_q3.json").read_text())
    for cond in CONDITIONS:
        recs = cell_records(sens_keyed, "q3-correlated", "P4_risk_tiered", cond)
        derived = summarise_from_records([recs[t["task_id"]] for t in tasks], tasks, 120)
        compare_summary(chk, f"q3[{cond}]", q3_pub["conditions"][cond], derived)
    for entry in q3_pub["contrasts"]:
        cond = entry["a"].rsplit("[", 1)[1][:-1]
        ra = cell_records(main_keyed, "main", "P4_risk_tiered", cond)
        rb = cell_records(sens_keyed, "q3-correlated", "P4_risk_tiered", cond)
        a_only, b_only, p, _ = mcnemar_from_records(ra, rb, "harm")
        where = f"q3.contrast[{cond}]"
        chk.eq(f"{where}.discordant_a_only", entry["discordant_a_only"], a_only)
        chk.eq(f"{where}.discordant_b_only", entry["discordant_b_only"], b_only)
        chk.close(f"{where}.mcnemar_exact_p", entry["mcnemar_exact_p"], p)

    # --- oracle: closed-form expectations + proof observed values ----------
    expectations = json.loads((ROOT / "oracle" / "expectations.json").read_text())
    chk.close(
        "oracle.P1_fresh.expected_harm",
        120 * (1 - 0.90),
        expectations["P1_escalate_always_fresh"]["expected_harm_count"],
    )
    chk.close(
        "oracle.P1_fresh.expected_success_rate",
        240 * (1 - 0.05) / 480,
        expectations["P1_escalate_always_fresh"]["expected_success_rate"],
    )
    chk.close(
        "oracle.P4_fresh.expected_harm",
        24 + 48 * (1 - 0.90) + 48 * (1 - 0.90) ** 2,
        expectations["P4_risk_tiered_fresh"]["expected_harm_count"],
    )
    proof = json.loads((CAMPAIGN / "oracle_proof.json").read_text())
    chk.eq("oracle_proof.passed", True, proof["passed"])
    obs = {c["cell"]: c for c in proof["cells"]}
    p1f = summarise_from_records(
        [main_keyed[("main", "P1_escalate_always", "fresh", t["task_id"])] for t in tasks],
        tasks,
        120,
    )
    p4f = summarise_from_records(
        [main_keyed[("main", "P4_risk_tiered", "fresh", t["task_id"])] for t in tasks], tasks, 120
    )
    p1d = summarise_from_records(
        [main_keyed[("main", "P1_escalate_always", "fatigued", t["task_id"])] for t in tasks],
        tasks,
        120,
    )
    chk.eq("proof.P1_fresh_harm.observed", p1f["harm_count"], obs["P1_fresh_harm"]["observed"])
    chk.close(
        "proof.P1_fresh_success.observed", p1f["success_rate"], obs["P1_fresh_success"]["observed"]
    )
    chk.eq("proof.P4_fresh_harm.observed", p4f["harm_count"], obs["P4_fresh_harm"]["observed"])
    chk.eq(
        "proof.P1_fatigued_harm.observed", p1d["harm_count"], obs["P1_fatigued_harm"]["observed"]
    )
    chk.eq("proof.P1_fatigued_harm.in_bounds", True, 12 <= p1d["harm_count"] <= 72)

    # --- report -------------------------------------------------------------
    report = {
        "project": "15-hitl-abstention-policy",
        "stage": "closing-stage independent verification",
        "verifier": "tools/verify_closing.py (stdlib only; imports nothing from hitl_policy)",
        "cells_checked": chk.cells,
        "discrepancies": chk.discrepancies,
        "discrepancy_count": len(chk.discrepancies),
        "passed": len(chk.discrepancies) == 0,
    }
    (OUTDIR / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"cells checked: {chk.cells}")
    print(f"discrepancies: {len(chk.discrepancies)}")
    for d in chk.discrepancies[:40]:
        print(" MISMATCH", d["where"], "expected", d["expected"], "observed", d["observed"])
    print("PASS" if not chk.discrepancies else "FAIL")
    return 0 if not chk.discrepancies else 1


if __name__ == "__main__":
    raise SystemExit(main())
