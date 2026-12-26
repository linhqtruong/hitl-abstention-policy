# Project 15 — Closing-Stage Independent Verification

> Verifier: `tools/verify_closing.py` — written for this stage,
> stdlib only, imports **nothing** from `hitl_policy` (the
> campaign/scoring package). Machine-readable result:
> `verification.json` in this folder.
>
> **Result: 201,704 cells checked, 0 discrepancies. PASS.**

## Method — two independent paths

**Path A (records → tables).** Every published table was recomputed
from the raw hash-chained outcome records alone
(`results/stage-campaign/outcomes.jsonl`, 7,680 records;
`sensitivity_outcomes.jsonl`, 12,160 records): per-arm × condition
harm counts/rates with Wilson 95% intervals (z = 1.959964), success
rates, reviews, reviewer-seconds, false-escalation rates, per-tier
harm, the exchange-rate table (harm averted per 100 reviews, point
and Wilson-derived interval, both conditions), all 13 pre-registered
McNemar contrasts plus the P0≡P2 construction check (discordant
pairs and exact two-sided p re-derived pair-by-pair from the
records), the fatigue-curve decile tables, and both sensitivity
tables (Q6 prevalence, Q3 correlated reviewer).

**Path B (stream → records).** A separately written re-implementation
of the SPEC §§4/5/7 mechanism — the eight policy arms, the simulated
reviewer (hash-keyed draws on `(condition, task_id, channel)`,
fresh/fatigued parameters as frozen in SPEC §7, the `_second` draw
channel for P4's independent second review), and the §5 threshold
rule — regenerated **every one of the 19,840 outcome records**
(main, Q6-prev10, Q6-prev40, Q3-correlated) from the frozen stream.
All records match field-for-field: tier, ground truth, confidence,
disposition, harm, success, reviews, review-seconds. The
risk–coverage *policy* curves exist in the raw records only at the
frozen τ = 0.96; the full 50-point curves were derived from this
engine only after it had reproduced the τ = 0.96 records exactly,
and the gate-only curves were derived directly from the stream.

**Chains and frozen artefacts.** Both hash chains re-walked from
the genesis hash (`sha256("p15-campaign-v1")`): every record's
`prev_hash` linkage and `hash` recomputed — final hashes match
`campaign.json` (`d4614ee4…`, `b33feb86…`). Stream and calibration
file SHA-256 match the frozen values (`d6791014…`, `04adeb11…`);
stream composition matches the manifest cell-for-cell; τ = 0.96
re-derived from the calibration stream only (28 acted, 1 harmful;
τ = 0.95 fails the 0.05 target, checked).

**Oracle.** The closed-form analytic expectations were re-derived
from first principles: P1-fresh expected harm = 120 × (1 − 0.90)
= 12.0; P1-fresh expected success rate = 240 × (1 − 0.05) / 480
= 0.475; P4-fresh expected harm = 24 + 48 × 0.10 + 48 × 0.10²
= 29.28 — all match `oracle/expectations.json`, and the oracle
proof's observed values match the record-derived values (P1-fresh
harm 7, P4-fresh harm 28, P1-fatigued harm 47 inside the committed
bounds [12, 72]).

## Cell accounting

| Category | Cells |
|---|---|
| Record-field comparisons (Path B, 19,840 records × 8 fields + cell sizes) | 158,770 |
| Hash-chain checks (19,840 records × prev-link + hash) | 39,680 |
| Published-table cells (Path A: summaries, exchange rates, contrasts, risk–coverage, fatigue, Q6/Q3 sensitivities) | ~3,200 |
| Frozen artefacts, τ rule, oracle expectations/proof | remainder |
| **Total** | **201,704** |

## One definitional note (diagnosed, not smoothed)

The exact McNemar p-values are reproduced under the campaign's
published definition, which sums binomial probabilities
`pmf(k) <= pmf(k_observed) + 1e-12`. The absolute 1e-12 tolerance
inflates very small p-values: for the 113/0 discordant split
(P0–P1 harm) the reported p is 1.93e-12 where the pure exact value
is 2^-112 ≈ 1.9e-34. The reported values are therefore upper
bounds; every RESOLVED/UNRESOLVED verdict is identical under
either definition (the affected p-values are far below 0.05 in
both). This verifier reproduces the published definition exactly
and flags the quirk here rather than silently "correcting" the
tables.

## What this does and does not establish

The verification establishes that the published numbers are exactly
what the frozen stream, the frozen SPEC mechanism, and the raw
records jointly imply — no transcription, aggregation, or
chain-integrity error anywhere in the campaign's outputs. It does
not validate the simulated reviewer against human reviewers: that
is SPEC open Q2, not run, and remains the project's central
limitation (see `SUMMARY.md`).
