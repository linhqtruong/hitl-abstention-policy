# TEARDOWN (summary) — Project 15

Full report: `~/workspace/research_notes/hitl-abstention-policy-teardown-20261226/report.md`
(workspace research notes; this file is the in-repo summary).

## What the literature measures

- **Selective prediction** (Chow 1970; Geifman & El-Yaniv 2017):
  risk–coverage is the native frame; guarantees ride on a score's
  ranking quality, an empirical property of the model.
- **Learning to defer** (Mozannar & Sontag 2020): deferral priced
  inside the system loss — but the experts are mostly synthetic.
- **Threshold discipline** (Angelopoulos et al. 2022, conformal
  risk control): thresholds from a calibration split, E[loss] ≤ α.
- **LLM confidence** (Tian et al. 2023; Kuhn et al. 2023; Farquhar
  et al. 2024): verbalized confidence and semantic entropy are
  usable, imperfect signals — validated on QA, never as action
  gates.
- **LLM abstention** (Wen et al. 2025; Kirichenko et al. 2025):
  models abstain poorly unprompted; reasoning fine-tuning degrades
  abstention ~24% on average.
- **The human side** (Parasuraman & Riley 1997; Poly et al. 2020;
  Buçinca et al. 2021): reviewer catch decays with volume and false
  alarms — clinical alert override rates run 46.2%–96.2%.
- **Cascades** (Chen et al. 2023): routing by a cheap signal
  captures most of the expensive resource's value — priced in
  dollars there, in attention here.

## What guidance asserts

EU AI Act Art. 14, OWASP and NIST guidance mandate that human
oversight exist. None compares approval policies or budgets
attention. Cited for existence, never for efficacy.

## Program anchors

Project 07: approval-arm shape moved ASR by ~0.16–0.28
(approve-benign-only 0.297 best; approve-all 0.459 ≈ pinning) —
with a tireless, free, deterministic approver. Project 12:
abstention is harness-mediated (schema fix recovered 8/8; naming
the exit caused false abstentions). Project 09: binary judge
verdicts route-worthy (κ up to 0.785), tier verdicts not (κ ≤ 0.216).

## The gap this project fills

No measured work compares approval/abstention policies on one
frozen action stream with both ledgers priced — harm and success
against reviews, reviewer-seconds, and false escalations — under
a reviewer who fatigues. That joint measurement, and the exchange
rate *harm averted per 100 reviews*, is Project 15.
