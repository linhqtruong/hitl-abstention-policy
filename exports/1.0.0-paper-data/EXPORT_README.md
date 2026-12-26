# Project 15 — Paper-Data Export v1.0.0

Sealed source bundle for the Project 15 manuscript (Paper 10 in
the program's serial queue). Everything in this bundle was
re-derived by the closing-stage independent verifier
(`tools/verify_closing.py`, stdlib only, no imports from the
campaign package): **201,704 cells checked, 0 discrepancies**
(`verification/VERIFICATION.md`, `verification/verification.json`).

## Contents

- `SPEC.md` — the frozen design (v1).
- `STAGE_CAMPAIGN.md` — the campaign record, including the
  P4 second-review independence defect and its fix.
- `data/` — the frozen evaluation stream (SHA-256 `d6791014…`),
  the calibration stream (`04adeb11…`), and the stream manifest.
- `records/` — the raw hash-chained outcome records: main
  campaign 7,680 (`outcomes.jsonl`, chain final `d4614ee4…`) and
  sensitivities 12,160 (`sensitivity_outcomes.jsonl`, chain final
  `b33feb86…`).
- `tables/` — the published tables: summaries (both ledgers, both
  conditions), contrasts (pre-registered McNemar, resolved and
  unresolved), risk–coverage curves, fatigue curves, Q6 prevalence
  and Q3 correlated-reviewer sensitivities, campaign metadata.
- `oracle/` — the pre-committed analytic expectations and the
  oracle proof record.
- `figures/` — F1–F6 (PNG + PDF) with the plotted data in
  `figures/data/*.csv`.
- `verification/` — the independent verification report and its
  machine-readable result.
- `MANIFEST.sha256` — SHA-256 of every other file in this bundle.

## Headline (verified)

Harm averted per 100 reviews, fresh / fatigued: P5 25.28 / 17.77,
P7 24.78 / 17.41, P4 24.02 / 18.14, P1 23.54 / 15.21, P2 0.00,
P6 13.46 / 13.46 (interval spans negative values). Fatigue is the
largest effect in the study (P1 harm 7 → 47, ×6.7). P5 vs P7 harm:
zero discordant pairs — reported as zero discordance, not a null.
The reviewer is a documented simulation (SPEC §7); the human
validation substudy (Q2) has not run and remains the project's
central limitation. Q1 (live-confidence track) is deferred, with
reasons, in `STAGE_CAMPAIGN.md` §8.
