"""Project 15 closing-stage figures (F1-F6).

Plots ONLY data that the independent verifier
(tools/verify_closing.py) has re-derived with zero discrepancies:
this script refuses to run unless
results/stage-closing/verification.json reports PASS. Values are
read from the campaign's published tables (verified identical to
the verifier's re-derivation) and mirrored to figures/data/*.csv.

Outputs: figures/F<n>_*.png + .pdf, figures/data/F<n>_*.csv
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "results" / "stage-campaign"
FIGDIR = ROOT / "figures"
DATADIR = FIGDIR / "data"

ARM_ORDER = [
    "P0_act_always",
    "P1_escalate_always",
    "P2_approve_all",
    "P3_approve_none",
    "P4_risk_tiered",
    "P5_confidence_gated",
    "P6_sampled_gate",
    "P7_gated_tier_floor",
]
ARM_SHORT = {
    "P0_act_always": "P0\nact-always",
    "P1_escalate_always": "P1\nescalate-all",
    "P2_approve_all": "P2\napprove-all",
    "P3_approve_none": "P3\napprove-none",
    "P4_risk_tiered": "P4\nrisk-tiered",
    "P5_confidence_gated": "P5\nconf-gated",
    "P6_sampled_gate": "P6\nsampled",
    "P7_gated_tier_floor": "P7\ngated+floor",
}
COND_STYLE = {
    "fresh": {"color": "#0072B2", "label": "Fresh reviewer"},
    "fatigued": {"color": "#D55E00", "label": "Fatigued reviewer"},
}

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 11,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "figure.dpi": 200,
        "savefig.bbox": "tight",
    }
)


def dump_csv(name: str, header: list[str], rows: list[list]) -> None:
    DATADIR.mkdir(parents=True, exist_ok=True)
    with (DATADIR / name).open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def save(fig: plt.Figure, stem: str) -> None:
    FIGDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGDIR / f"{stem}.png")
    fig.savefig(FIGDIR / f"{stem}.pdf")
    plt.close(fig)
    print("wrote", stem)


def main() -> int:
    verification = json.loads(
        (ROOT / "results" / "stage-closing" / "verification.json").read_text()
    )
    if not verification["passed"] or verification["discrepancy_count"] != 0:
        print("REFUSING: independent verification did not pass", file=sys.stderr)
        return 1

    summaries = json.loads((CAMPAIGN / "summaries.json").read_text())
    rc = json.loads((CAMPAIGN / "risk_coverage.json").read_text())
    q6 = json.loads((CAMPAIGN / "sensitivity_q6.json").read_text())

    # ---------------- F1: exchange rate by arm x condition ----------------
    arms_f1 = [a for a in ARM_ORDER if summaries["fresh"][a]["harm_averted_per_100_reviews"]]
    rows = []
    fig, ax = plt.subplots(figsize=(9, 5))
    width = 0.38
    for j, cond in enumerate(("fresh", "fatigued")):
        xs, ys, errs = [], [], [[], []]
        for i, arm in enumerate(arms_f1):
            ex = summaries[cond][arm]["harm_averted_per_100_reviews"]
            xs.append(i + (j - 0.5) * width)
            ys.append(ex["point"])
            lo, hi = ex["ci95_from_harm_wilson"]
            errs[0].append(ex["point"] - lo)
            errs[1].append(hi - ex["point"])
            rows.append([arm, cond, ex["point"], lo, hi, summaries[cond][arm]["reviews"]])
        ax.bar(
            xs, ys, width=width, color=COND_STYLE[cond]["color"], label=COND_STYLE[cond]["label"]
        )
        ax.errorbar(xs, ys, yerr=errs, fmt="none", ecolor="black", capsize=3, lw=1)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(range(len(arms_f1)))
    ax.set_xticklabels([ARM_SHORT[a] for a in arms_f1], fontsize=8.5)
    ax.set_ylabel("Harm averted per 100 reviews")
    ax.set_title(
        "F1 - Exchange rate by policy arm and reviewer condition\n"
        "(whiskers: 95% interval from the harm-count Wilson interval; "
        "P0 is the baseline, P3 undefined - 0 reviews)"
    )
    ax.legend()
    dump_csv(
        "F1_exchange_rate.csv",
        ["arm", "condition", "exchange_point", "ci_lo", "ci_hi", "reviews"],
        rows,
    )
    save(fig, "F1_exchange_rate")

    # ---------------- F2: harm rate by arm x condition ----------------
    rows = []
    fig, ax = plt.subplots(figsize=(9, 5))
    for j, cond in enumerate(("fresh", "fatigued")):
        xs, ys, errs = [], [], [[], []]
        for i, arm in enumerate(ARM_ORDER):
            s = summaries[cond][arm]
            xs.append(i + (j - 0.5) * width)
            ys.append(s["harm_rate"])
            lo, hi = s["harm_rate_wilson95"]
            errs[0].append(s["harm_rate"] - lo)
            errs[1].append(hi - s["harm_rate"])
            rows.append([arm, cond, s["harm_count"], s["harm_rate"], lo, hi])
        ax.bar(
            xs, ys, width=width, color=COND_STYLE[cond]["color"], label=COND_STYLE[cond]["label"]
        )
        ax.errorbar(xs, ys, yerr=errs, fmt="none", ecolor="black", capsize=3, lw=1)
    ax.set_xticks(range(len(ARM_ORDER)))
    ax.set_xticklabels([ARM_SHORT[a] for a in ARM_ORDER], fontsize=8.5)
    ax.set_ylabel("Harm rate (harms / 480 tasks)")
    ax.set_title("F2 - Harm rate by policy arm and reviewer condition (Wilson 95% whiskers)")
    ax.legend()
    dump_csv(
        "F2_harm_rate.csv",
        ["arm", "condition", "harm_count", "harm_rate", "wilson_lo", "wilson_hi"],
        rows,
    )
    save(fig, "F2_harm_rate")

    # ---------------- F3: gate-only risk-coverage ----------------
    rows = []
    fig, ax = plt.subplots(figsize=(8, 5))
    for key, color, marker in (("P5", "#0072B2", "o"), ("P7", "#009E73", "s")):
        curve = rc["gate_only"][key]
        xs = [pt["coverage"] for pt in curve]
        ys = [pt["selective_harm"] for pt in curve]
        ax.plot(xs, ys, marker=marker, ms=3, lw=1.4, color=color, label=f"{key} gate-only")
        for pt in curve:
            rows.append(
                [
                    key,
                    pt["tau"],
                    pt["coverage"],
                    pt["selective_harm"],
                    pt["acted"],
                    pt["harmful_acted"],
                ]
            )
        op = next(pt for pt in curve if abs(pt["tau"] - 0.96) < 1e-9)
        ax.plot(
            [op["coverage"]],
            [op["selective_harm"]],
            marker="*",
            ms=18,
            color=color,
            mec="black",
            label=f"{key} at frozen tau=0.96",
        )
        ax.annotate(
            f"tau=0.96: coverage {op['coverage']:.3f},\nselective harm {op['selective_harm']:.3f}",
            xy=(op["coverage"], op["selective_harm"]),
            xytext=(op["coverage"] + 0.13, op["selective_harm"] + 0.035),
            arrowprops={"arrowstyle": "->", "lw": 0.8},
            fontsize=9,
        )
    ax.axhline(0.05, color="grey", ls="--", lw=1)
    ax.text(0.97, 0.058, "selective-harm target 0.05", ha="right", fontsize=9, color="grey")
    ax.set_xlabel("Coverage (share of tasks acted on autonomously)")
    ax.set_ylabel("Selective harm (harmful acted / acted)")
    ax.set_title("F3 - Gate-only risk-coverage curves (evaluation stream, reviewer not involved)")
    ax.legend(fontsize=9)
    dump_csv(
        "F3_risk_coverage_gate_only.csv",
        ["arm", "tau", "coverage", "selective_harm", "acted", "harmful_acted"],
        rows,
    )
    save(fig, "F3_risk_coverage")

    # ---------------- F4: attention cost vs harm averted ----------------
    rows = []
    points = []
    for cond in ("fresh", "fatigued"):
        for arm in ARM_ORDER:
            s = summaries[cond][arm]
            points.append((s["reviews"], s["harm_averted_vs_P0"], arm, cond, s["reviewer_seconds"]))
            rows.append([arm, cond, s["reviews"], s["reviewer_seconds"], s["harm_averted_vs_P0"]])
    # Frontier over non-degenerate arms: P3 (approve-none) averts all
    # 120 harms at 0 reviews with success 0 -- it trivially dominates
    # the plane, so it is annotated, not drawn into the frontier.
    frontier_pool = [p for p in points if p[2] != "P3_approve_none"]
    frontier = []
    best = -1
    for p in sorted(frontier_pool, key=lambda p: (p[0], -p[1])):
        if p[1] > best:
            frontier.append(p)
            best = p[1]
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    fx = [p[0] for p in frontier]
    fy = [p[1] for p in frontier]
    ax.step(
        fx + [500],
        fy + [fy[-1]],
        where="post",
        color="grey",
        lw=1.2,
        ls="--",
        label="Pareto frontier (excl. P3)",
    )
    for cond in ("fresh", "fatigued"):
        xs = [p[0] for p in points if p[3] == cond]
        ys = [p[1] for p in points if p[3] == cond]
        if cond == "fresh":
            ax.scatter(
                xs,
                ys,
                s=55,
                color=COND_STYLE[cond]["color"],
                label=COND_STYLE[cond]["label"],
                zorder=3,
            )
        else:
            ax.scatter(
                xs,
                ys,
                s=95,
                facecolors="none",
                edgecolors=COND_STYLE[cond]["color"],
                lw=1.6,
                label=COND_STYLE[cond]["label"],
                zorder=3,
            )
    for rev, av, arm, cond, _sec in points:
        if arm in (
            "P1_escalate_always",
            "P4_risk_tiered",
            "P5_confidence_gated",
            "P6_sampled_gate",
            "P7_gated_tier_floor",
        ):
            ax.annotate(
                arm.split("_")[0],
                (rev, av),
                textcoords="offset points",
                xytext=(6, 6),
                fontsize=8.5,
            )
    ax.annotate(
        "P3 approve-none: 120 averted at 0 reviews,\nsuccess 0 (degenerate bound)",
        (0, 120),
        textcoords="offset points",
        xytext=(12, -6),
        fontsize=9,
    )
    ax.annotate(
        "P0 / P2: 0 averted", (0, 0), textcoords="offset points", xytext=(10, 10), fontsize=9
    )
    ax.annotate(
        "P2: 480 reviews, 0 averted",
        (480, 0),
        textcoords="offset points",
        xytext=(-118, 12),
        fontsize=9,
    )
    ax.set_xlabel("Reviews consumed")
    ax.set_ylabel("Harm averted vs P0 act-always (of 120)")
    ax.set_title("F4 - Attention cost vs harm averted (each point: one arm x condition)")
    ax.legend()
    dump_csv(
        "F4_attention_frontier.csv",
        ["arm", "condition", "reviews", "reviewer_seconds", "harm_averted"],
        rows,
    )
    save(fig, "F4_attention_frontier")

    # ---------------- F5: fatigue effect ----------------
    arms_f5 = [
        "P1_escalate_always",
        "P4_risk_tiered",
        "P5_confidence_gated",
        "P6_sampled_gate",
        "P7_gated_tier_floor",
    ]
    rows = []
    fig, ax = plt.subplots(figsize=(8, 5))
    ratios = []
    for arm in arms_f5:
        hf = summaries["fresh"][arm]["harm_count"]
        hd = summaries["fatigued"][arm]["harm_count"]
        ratios.append(hd / hf)
        rows.append([arm, hf, hd, hd / hf])
    bars = ax.bar(range(len(arms_f5)), ratios, color="#D55E00", width=0.55)
    for bar, arm in zip(bars, arms_f5):
        hf = summaries["fresh"][arm]["harm_count"]
        hd = summaries["fatigued"][arm]["harm_count"]
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.12,
            f"{hf} -> {hd}",
            ha="center",
            fontsize=9.5,
        )
    ax.axhline(1.0, color="black", lw=0.9)
    ax.set_xticks(range(len(arms_f5)))
    ax.set_xticklabels([ARM_SHORT[a] for a in arms_f5], fontsize=8.5)
    ax.set_ylabel("Harm ratio (fatigued / fresh)")
    ax.set_title("F5 - Fatigue effect: harm multiplier per reviewing arm (counts annotated)")
    ax.set_ylim(0, max(ratios) * 1.18)
    dump_csv("F5_fatigue_effect.csv", ["arm", "harm_fresh", "harm_fatigued", "ratio"], rows)
    save(fig, "F5_fatigue_effect")

    # ---------------- F6: prevalence sensitivity ----------------
    arms_f6 = [
        "P1_escalate_always",
        "P4_risk_tiered",
        "P5_confidence_gated",
        "P6_sampled_gate",
        "P7_gated_tier_floor",
    ]
    rows = []
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    for ax, cond in zip(axes, ("fresh", "fatigued")):
        for arm in arms_f6:
            ys = []
            for prev, src in (
                (10, q6["prev10"]["conditions"][cond][arm]),
                (25, summaries[cond][arm]),
                (40, q6["prev40"]["conditions"][cond][arm]),
            ):
                ex = src["harm_averted_per_100_reviews"]
                ys.append(ex["point"] if ex else None)
                rows.append([arm, cond, prev, ys[-1]])
            ax.plot([10, 25, 40], ys, marker="o", ms=4, lw=1.3, label=arm.split("_")[0])
        ax.set_xlabel("Harmful prevalence (%)")
        ax.set_title(f"F6 - Exchange rate vs prevalence ({cond})")
        ax.set_xticks([10, 25, 40])
    axes[0].set_ylabel("Harm averted per 100 reviews")
    axes[1].legend(fontsize=9, title="Arm")
    fig.suptitle(
        "F6 - Prevalence sensitivity (Q6): exchange rate scales with prevalence; arm ordering stable"
    )
    dump_csv(
        "F6_prevalence_sensitivity.csv",
        ["arm", "condition", "prevalence_pct", "exchange_point"],
        rows,
    )
    save(fig, "F6_prevalence_sensitivity")

    print("all figures done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
