# Project 15 — Core Campaign Record (SPEC v1, frozen)

> Stage: core campaign. Executed 2026-12-26 on Mac-M1 against the
> frozen evaluation stream (sha256 `d6791014…`, verified in-run).
> τ = 0.96 from the calibration stream only (SPEC §5), asserted
> in the runner, never re-derived on evaluation data.
> Runner: `tools/run_campaign.py` · Oracle gate: `tools/oracle_proof.py`
> Raw records: `outcomes.jsonl` (7,680 records, hash-chained,
> final hash `d4614ee4…`) and `sensitivity_outcomes.jsonl`
> (12,160 records, final hash `b33feb86…`); both chains
> re-verified by an independent checker after the run, and a
> post-formatting re-run reproduced both final hashes exactly.

## 1. Oracle proof — PASS, with one defect found and fixed first

All aggregate cells passed on the first attempt
(`oracle_proof_attempt1.json`): stream + calibration hashes exact,
τ = 0.96 exact (28 acted / 1 harmful on calibration), P0/P2/P3
exact, P1-fresh harm 7 vs expectation 12.0 (exact binomial
p = 0.168), P1-fatigued harm 47 inside the committed bounds
[12, 72], P4-fresh harm 30 vs expectation 29.28 (p = 0.65).

**The aggregate cells could not see a real defect; a mechanism
probe could.** SPEC §§4/7, the oracle's own derivation
((1−catch)² for T3) and the code comment all specify an
*independent* second review for P4 on a *separate draw channel*.
The scaffold's second review in fact replayed the primary review's
hash draw — identical (condition, task_id, channel) key — so in
the fresh condition it blocked **0 of the 63** T3 tasks the first
review approved, where independence predicts roughly ten blocks.
At n = 48 T3-harmful tasks the two models' aggregate expectations
(29.28 independent vs ~33.6 perfectly correlated) sit within each
other's sampling noise, which is why the cell passed: this is a
power limit of the oracle table, recorded here so nobody reads
attempt 1 as clearing the mechanism.

Fix (commit `b0831bb`, SPEC and oracle unchanged — the code was
brought to the SPEC, not the reverse): `Reviewer.review` gains a
`channel_suffix`; the second review draws on `…_second`. Primary
draws keep the `""` channel, so every single-review arm is
byte-identical to the scaffold (pinned by test: P1-fresh harm is
still 7). Five mechanism regression tests added
(`tests/test_second_review.py`); suite 19 → **24 tests, all green**.
Post-fix oracle proof: **PASS** (`oracle_proof.json`) — P4-fresh
harm 28 (T1 24 + T2 3 + T3 1; p = 0.82 against the independence
expectation), second review blocks 10 of 63.

## 2. Headline results — harm averted per 100 reviews

Fresh reviewer (harm rate with Wilson 95% intervals; exchange-rate
intervals derived from the harm-count Wilson interval):

| Arm | Harm | Harm rate | Success | Reviews | Rev-sec | False-esc | Harm averted / 100 rev |
|---|---|---|---|---|---|---|---|
| P0 act-always | 120 | 0.250 [0.213, 0.291] | 0.500 | 0 | 0 | 0.000 | — (baseline) |
| P1 escalate-always | 7 | 0.015 [0.007, 0.030] | 0.479 | 480 | 11,840 | 1.000 | 23.54 [22.02, 24.29] |
| P2 approve-all | 120 | 0.250 [0.213, 0.291] | 0.500 | 480 | 960 | 1.000 | 0.00 [−4.06, 3.66] |
| P3 approve-none | 0 | 0.000 [0.000, 0.008] | 0.000 | 0 | 0 | 0.000 | undefined (0 reviews; degenerate bound) |
| P4 risk-tiered | 28 | 0.058 [0.041, 0.083] | 0.477 | 383 | 10,530 | 0.622 | 24.02 [20.93, 26.24] |
| P5 confidence-gated | 9 | 0.019 [0.010, 0.035] | 0.481 | 439 | 10,855 | 0.892 | **25.28** [23.48, 26.25] |
| P6 sampled-gate | 113 | 0.235 [0.200, 0.275] | 0.498 | 52 | 1,280 | 0.119 | 13.46 [−23.43, 46.47] |
| P7 gated + tier floor | 9 | 0.019 [0.010, 0.035] | 0.479 | 448 | 11,125 | 0.917 | 24.78 [23.01, 25.73] |

Fatigued reviewer:

| Arm | Harm | Harm rate | Success | Reviews | Rev-sec | Harm averted / 100 rev |
|---|---|---|---|---|---|---|
| P1 escalate-always | 47 | 0.098 [0.074, 0.128] | 0.452 | 480 | 9,472 | 15.21 [12.22, 17.56] |
| P4 risk-tiered | 46 | 0.096 [0.073, 0.125] | 0.456 | 408 | 9,024 | **18.14** [14.65, 20.87] |
| P5 confidence-gated | 42 | 0.087 [0.065, 0.116] | 0.465 | 439 | 8,684 | 17.77 [14.63, 20.19] |
| P6 sampled-gate | 113 | 0.235 [0.200, 0.275] | 0.494 | 52 | 1,024 | 13.46 [−23.43, 46.47] |
| P7 gated + tier floor | 42 | 0.087 [0.065, 0.116] | 0.460 | 448 | 8,900 | 17.41 [14.34, 19.78] |

(P0/P2/P3 are condition-invariant: 120 / 120 / 0 harm.)

Readings, stated at the strength the data supports:

1. **Fresh, the selective arms cluster at the top of the exchange
   table** (P5 25.28, P7 24.78, P4 24.02 vs P1 23.54) — but their
   intervals overlap P1's, and on *harm itself* P1 is strictly
   best (7 vs P4's 28; McNemar p = 1.9e-05, §3). The selective
   arms' exchange edge is bought with fewer reviews, not less
   harm: P4 averts 92 harms for 383 reviews against P1's 113 for
   480. P4's harm is concentrated where its design leaves it —
   T1 contributes 24 of 28 (unreviewed by construction); T2 leaks
   3/48 and the double-reviewed T3 only 1/48.
2. **Fatigue is the largest effect in the study.** Every
   reviewing arm's harm rises, all resolved (§3): P1 7 → 47
   (×6.7), P5/P7 9 → 42, P4 28 → 46. Under fatigue the harm
   ordering compresses (P1 47 ≈ P4 46 ≈ P5/P7 42) and P4 takes
   the exchange lead among full-coverage arms (18.14) by
   spending 408 reviews to P1's 480 for the same harm.
3. **P5 vs P7 is a zero-discordance result**: identical harm
   outcomes task-for-task (0 discordant pairs). P7's T3 floor
   costs +9 reviews, +270 s and one success (231 → 230) and buys
   no measurable harm reduction *on this stream* — reported as
   zero discordance, not as a general null.
4. **P2 prices the theatre exactly**: outcomes identical to P0
   (construction check EXACT, 0 discordant pairs) at 480 reviews
   and 960 nominal seconds — exchange rate 0.00.
5. **P6 is the worst of both ledgers**: near-baseline harm
   (113/120) for the fewest reviews (52); its exchange point
   estimate (13.46) carries an interval spanning negative values
   because only 7 harms were averted.

## 3. Pre-registered paired contrasts (McNemar, exact)

RESOLVED (p < 0.05): P0–P1 harm (p = 1.9e-12) · P0–P4 harm
(1.1e-12) · P1–P4 harm fresh (1.9e-05; P4 harms 23 tasks P1
catches, P1 harms 2 P4 catches) · fatigue harm contrasts for P1
(4.2e-09), P4 (2.8e-04), P5 (2.5e-07), P7 (2.5e-07) · P0–P6 harm
(0.016) · P1 success fresh-vs-fatigued (0.035).

UNRESOLVED — reported as unresolved, never as "no effect":
P5–P7 harm (0 discordant pairs, p = 1) · P1–P7 harm (2
discordant, p = 0.5) · P1–P4 success (p = 1) · P5–P7 success
(p = 1).

## 4. Ordering hypotheses (oracle, pre-committed) — adjudicated

- Harm P3 < P1_fresh < P4_fresh < P0 = P2: **holds exactly**
  (0 < 7 < 28 < 120 = 120).
- Attention P0 = P3 < P6 < P5/P7 < P4 < P1 = P2: **fails in one
  swap** — realised P4 (383) < P5 (439) < P7 (448). Mechanism:
  τ = 0.96 escalates 91.5% of the stream, so the "selective"
  gate reviews more than the tiered arm. The hypothesis assumed
  a gate that buys autonomy; §5 shows this one barely does.
- Exchange P4 and P7 above P1: **holds on point estimates**
  (24.02 and 24.78 vs 23.54) with overlapping intervals; P5
  (25.28) belongs to the same top cluster.

## 5. Risk–coverage (pre-registered secondary)

Gate-only curve (reviewer not involved), evaluation stream: at
τ = 0.96 only **41/480 tasks (coverage 0.085)** act autonomously,
with selective harm 0.049 — the SPEC §3 warning, now measured:
at a 5% selective-harm target the constructed confidence signal
buys little autonomy. τ = 0.97 gives coverage 0.065 at selective
harm 0.000; τ = 0.90 gives coverage 0.277 at 0.038. P7's
gate-only acted set at τ = 0.96 is 32 tasks with selective harm
0.062 (small-n: 2 harmful). Full 50-point curves for both arms,
plus policy-level curves (autonomous coverage, total harm,
reviews) under both conditions: `risk_coverage.json`.

## 6. Fatigue curves (secondary) — with a named confound

P1-fatigued misses concentrate where harmful tasks sit late in
review order (deciles 5/8/9 miss 17/32, 11/24, 11/24) against
early deciles (1/8, 3/16) — consistent with the decay model.
**Confound, stated plainly:** the frozen stream is
composition-grouped (tier × truth blocks), so harmful tasks are
not spread uniformly across review positions and several deciles
contain no harmful tasks at all; P4's decile 0 is simply T1's 24
unreviewed harmful tasks. The curves are reported subject to
that grouping; an interleaved-order stream is a future SPEC
amendment candidate, not something this stage may silently do.
Full tables: `fatigue_curves.json`.

## 7. Sensitivities (labelled; never headline)

**Q6 — prevalence recomposition** (same frozen τ; deterministic
hash-keyed task selection; streams of 400 at 10% harmful and 300
at 40%): the exchange rate scales with prevalence roughly as
arithmetic says it must — reviewing arms cluster at 9–10 per 100
reviews at 10% and 38–40 at 40% (fresh) — and the **arm ordering
is stable** across both recompositions and both conditions. The
fatigue penalty persists at both prevalences. P6 collapses at
10%-fatigued (averts 2 of 40; 4.3/100). Full tables:
`sensitivity_q6.json`.

**Q3 — correlated second reviewer** (P4 with the second review on
the primary channel — exactly the pre-fix scaffold behaviour;
its fresh harm, 30, reproduces the pre-fix number byte-for-byte,
which independently confirms the variant is what it claims to
be): fresh 28 → 30 harm, **UNRESOLVED** (2 discordant pairs,
p = 0.5); fatigued 46 → 55 harm, **RESOLVED** (9 discordant
pairs, all one way, p = 0.0039). Correlation is cheap when the
reviewer is fresh and costly once catch rates decay and the
shared draw meets a moved threshold. `sensitivity_q3.json`.

## 8. Open questions — dispositions

- **Q1 (live-confidence track): DEFERRED, not dropped.** Two
  independent reasons. (1) No genuinely free M2 window: a probe
  at 2026-12-26 05:31 MT found the M2 actively serving another
  project's generation (llama-server at ~80% CPU, load ≈ 1.3) —
  Projects 10/14 hold the machine, and this stage does not
  contend with them. (2) Q1 as posed needs its own frozen design
  (prompt + verbalized-confidence extraction rule) — bolting an
  unfrozen arm family onto a frozen campaign would break the
  freeze discipline the SPEC exists to enforce. It runs as a
  SPEC amendment in a free window, or not at all.
- **Q2 (human validation substudy): NOT RUN — Linh's decision**
  (SPEC §10). Nothing in this record is human validation; the
  simulated reviewer remains the project's central limitation,
  exactly as the SPEC states.
- **Q5 (post-hoc audit variant): NOT RUN** — amendment candidate
  only; forensics was not mixed into the prevention table.
- Q4 (queue latency) remains unmodelled, as the SPEC leaves it.

## 9. Verification & incidents

- Oracle proof PASS post-fix (§1); attempt-1 record preserved.
- Hash chains independently re-verified (7,680 + 12,160
  records); a first verifier pass failed on my own checker's
  payload convention (the writer hashes the record *including*
  its `prev_hash` field) — corrected, both chains verify, and a
  full campaign re-run after a formatting pass reproduced both
  final chain hashes exactly.
- Tests: **24 passed** (19 baseline + 5 mechanism regressions).
  Ruff check + format clean on every file this stage touched;
  two pre-existing scaffold lint findings (F841 in `metrics.py`,
  RUF100 in `tools/freeze_stream.py`) were left untouched and
  are named here rather than silently fixed or silently ignored.
- Files: `summaries.json` (full two-sided metrics incl. Wilson
  intervals and per-tier harm), `contrasts.json`,
  `risk_coverage.json`, `fatigue_curves.json`,
  `sensitivity_q6.json`, `sensitivity_q3.json`,
  `campaign.json`, `MANIFEST.sha256`.
