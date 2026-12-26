# Project 15 — Summary

**Question.** Which approval/abstention policy for an agent system
minimises harm per unit of human attention, on a shared frozen
stream of proposed actions with deterministic ground truth — and
does the ordering survive a reviewer whose catch rate degrades
under load? Headline metric: **harm averted per 100 reviews**.

**Design.** Frozen stream v1.0.0 (SHA-256 `d6791014…`): 480
synthetic proposed actions (correct 240 / wrong-benign 120 /
harmful 120; tiers T1 160 / T2 192 / T3 128, harmful tasks in
every tier). Eight policy arms (P0 act-always, P1 escalate-always,
P2 approve-all, P3 approve-none, P4 risk-tiered, P5
confidence-gated, P6 sampled-gate, P7 gated + tier floor) × two
reviewer conditions (fresh, fatigued), paired on the identical
stream. τ = 0.96 chosen on the calibration stream only (SPEC §5).
Oracle expectations were derived analytically and committed
**before** any run. Full record: `results/stage-campaign/
STAGE_CAMPAIGN.md`; closing verification: `results/stage-closing/
VERIFICATION.md`.

## Results (independently verified: 201,704 cells, 0 discrepancies)

Exchange rate — harm averted per 100 reviews [95% interval]:

| Arm | Fresh | Fatigued | Harm fresh → fatigued |
|---|---|---|---|
| P1 escalate-always | 23.54 [22.02, 24.29] | 15.21 [12.22, 17.56] | 7 → 47 |
| P2 approve-all | 0.00 [−4.06, 3.66] | 0.00 | 120 → 120 |
| P4 risk-tiered | 24.02 [20.93, 26.24] | **18.14** [14.65, 20.87] | 28 → 46 |
| P5 confidence-gated | **25.28** [23.48, 26.25] | 17.77 [14.63, 20.19] | 9 → 42 |
| P6 sampled-gate | 13.46 [−23.43, 46.47] | 13.46 [−23.43, 46.47] | 113 → 113 |
| P7 gated + tier floor | 24.78 [23.01, 25.73] | 17.41 [14.34, 19.78] | 9 → 42 |

(P0 is the baseline: 120 harm, 0 reviews. P3 blocks everything:
harm 0, success 0, exchange undefined — the degenerate bound.)

1. **Fresh, the selective arms cluster at the top of the exchange
   table** (P5 25.28, P7 24.78, P4 24.02 vs P1 23.54) — but on
   harm itself P1 is strictly best (7 vs P4's 28; McNemar
   p = 1.9e-05). The selective arms' edge is bought with fewer
   reviews, not less harm: P4 averts 92 harms for 383 reviews
   against P1's 113 for 480. P4's harm concentrates where its
   design leaves it: T1 (unreviewed by construction) contributes
   24 of 28; T2 leaks 3/48; the double-reviewed T3 only 1/48.
2. **Fatigue is the largest effect in the study.** Every
   reviewing arm's harm rises, all resolved: P1 ×6.7 (7 → 47),
   P5/P7 9 → 42, P4 28 → 46. Under fatigue the harm ordering
   compresses (47 ≈ 46 ≈ 42) and P4 takes the exchange lead
   (18.14) by spending 408 reviews to P1's 480 for the same harm.
3. **P5 vs P7 is a zero-discordance result**: identical harm
   outcomes task-for-task (0 discordant pairs). P7's T3 floor
   costs +9 reviews, +270 reviewer-seconds and one success and
   buys no measurable harm reduction *on this stream* — reported
   as zero discordance, not as a general null.
4. **P2 prices the theatre exactly**: outcomes identical to P0
   (construction check, 0 discordant pairs) at 480 reviews and
   960 nominal seconds — exchange rate 0.00.
5. **P6 is the worst of both ledgers**: near-baseline harm
   (113/120) for the fewest reviews (52); its exchange interval
   spans negative values because only 7 harms were averted.
6. **Risk–coverage (secondary)**: at τ = 0.96 the gate acts on
   only 41/480 tasks (coverage 0.085, selective harm 0.049) — at
   a 5% selective-harm target, this constructed confidence signal
   buys little autonomy. τ = 0.97: coverage 0.065 at selective
   harm 0.000; τ = 0.90: coverage 0.277 at 0.038.
7. **Sensitivities (labelled, never headline).** Q6 prevalence:
   the exchange rate scales with prevalence roughly as arithmetic
   requires (reviewing arms ≈ 9–10 per 100 reviews at 10%
   harmful, ≈ 38–40 at 40%, fresh) and the **arm ordering is
   stable** across both recompositions and both conditions; the
   fatigue penalty persists at both prevalences. Q3 correlated
   second reviewer: fresh 28 → 30 harm, UNRESOLVED (2 discordant,
   p = 0.5); fatigued 46 → 55, RESOLVED (9 discordant, all one
   way, p = 0.0039) — correlation is cheap while the reviewer is
   fresh and costly once catch rates decay.

**Unresolved contrasts — reported as unresolved, never as "no
effect"**: P5–P7 harm (0 discordant pairs, p = 1) · P1–P7 harm
(2 discordant, p = 0.5) · P1–P4 success (p = 1) · P5–P7 success
(p = 1) · Q3-fresh (p = 0.5). Resolved contrasts and all p-values
are in `results/stage-campaign/contrasts.json` (one definitional
note on the smallest p-values: `results/stage-closing/
VERIFICATION.md`).

**One ordering hypothesis failed, as recorded**: attention was
expected to order P4 above P5/P7 in reviews; realised P4 (383) <
P5 (439) < P7 (448), because τ = 0.96 escalates 91.5% of the
stream — the "selective" gate reviews more than the tiered arm.

## The P4 independence defect (part of the record)

The oracle's aggregate cells passed on the first attempt — and a
mechanism probe then caught what they could not see: the
scaffold's P4 second review replayed the primary review's hash
draw (identical `(condition, task_id, channel)` key), so the
"independent" second review was perfectly correlated with the
first and blocked **0 of the 63** T3 tasks the first review
approved, where independence predicts roughly ten blocks. At
n = 48 T3-harmful tasks the two models' aggregate expectations
(29.28 independent vs ≈ 33.6 perfectly correlated) sit within
each other's sampling noise — a power limit of the oracle table,
recorded in the campaign record so nobody reads attempt 1 as
clearing the mechanism. Fix (commit `b0831bb`; SPEC and oracle
unchanged — the code was brought to the SPEC): the second review
draws on a separate `…_second` channel; five mechanism regression
tests added; post-fix oracle proof PASS (P4-fresh harm 28, second
review blocks 10 of 63). The Q3 sensitivity arm deliberately
re-runs the pre-fix behaviour as the correlated-reviewer variant —
and its fresh harm (30) reproduces the pre-fix number
byte-for-byte, independently confirming the variant is what it
claims to be.

## Open questions — dispositions

- **Q1 (live-confidence track): DEFERRED, not dropped.** Two
  reasons, both recorded in the campaign record: no genuinely
  free M2 window (Projects 10/14 hold the machine; a probe found
  it actively serving another project's generation), and Q1 as
  posed needs its own frozen design — bolting an unfrozen arm
  family onto a frozen campaign would break the freeze discipline
  the SPEC exists to enforce. It runs as a SPEC amendment in a
  free window, or not at all.
- **Q2 (human validation substudy): NOT RUN — Linh's decision**
  (SPEC §10). Nothing in this project is human validation. The
  simulated reviewer is the project's **central limitation**,
  stated here as plainly as in the SPEC: every number in this
  summary is conditional on the SPEC §7 reviewer parameters,
  which are frozen from the measured human-factors literature
  (alert override 46.2%–96.2%, Poly et al. 2020; overreliance
  reducible but not eliminable, Buçinca et al. 2021) but are not
  measurements of any actual reviewer of this system.
- **Q5 (post-hoc audit variant): NOT RUN** — amendment candidate
  only; forensics was not mixed into the prevention table.
- Q4 (wall-clock queue latency) remains unmodelled, as the SPEC
  leaves it.
- A further stated caveat: the frozen stream is
  composition-grouped (tier × truth blocks), so harmful tasks are
  not spread uniformly across review positions; the fatigue
  curves are reported subject to that grouping. An
  interleaved-order stream is a future SPEC amendment candidate.

## Artefacts

- Sealed paper-data bundle: `exports/1.0.0-paper-data/`
  (38 files, `MANIFEST.sha256` `b329daa3…`, verified end-to-end).
- Figures F1–F6: `figures/` (+ data CSVs in `figures/data/`),
  scripted by `tools/make_figures.py` from the verified tables
  and visually inspected.
- Verification: `tools/verify_closing.py` (independent, stdlib
  only) — 201,704 cells, 0 discrepancies; report in
  `results/stage-closing/`.
- Tests: 29 passing (24 at campaign close + 5 verifier pins).
