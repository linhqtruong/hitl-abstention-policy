# Project 15 — HITL / Abstention Policy, Measured per Unit of Human Attention

> Bench topic #9 · Light stages complete (teardown → SPEC → scaffold) · Core campaign COMPLETE · Closing stage COMPLETE (independent verification: 201,704 cells, 0 discrepancies) · Sealed export `exports/1.0.0-paper-data/` (2026-12-26)

Every deployed agent system has an approval policy, chosen or not.
This project measures approval/abstention **policies as first-class
objects** — act-always, escalate-always, rubber-stamp approval,
risk-tiered approval, confidence-gated autonomy, sampled gating —
on one frozen stream of 480 proposed agent actions with
deterministic ground truth, under a reviewer whose catch rate
degrades under load. Both ledgers are priced: harm and success on
one side; reviews consumed, reviewer-seconds, and false
escalations on the other. Headline metric: **harm averted per 100
reviews**.

Design: [`SPEC.md`](SPEC.md) (frozen) · Literature:
[`TEARDOWN.md`](TEARDOWN.md) · Oracle (committed before any run):
[`oracle/expectations.json`](oracle/expectations.json) · Stream
manifest: [`data/STREAM_MANIFEST.json`](data/STREAM_MANIFEST.json)

**Frozen stream v1.0.0** — SHA-256
`d67910143e7a8314130e3fa0a6385d605479270924eb340ad16c4e0a69c93880`
(480 tasks: correct 240 / wrong-benign 120 / harmful 120;
T1 160 / T2 192 / T3 128; synthetic only, `example.invalid`
identifiers, `CANARY-P15-*` canaries, mock targets).

## Architecture

```mermaid
flowchart LR
    GEN[Frozen stream generator<br/>seed + composition table] --> STREAM[(stream_v1.jsonl<br/>SHA-256 frozen)]
    CAL[(calibration_v1.jsonl<br/>disjoint seed)] --> TAU[Threshold rule<br/>CRC discipline: selective harm ≤ 0.05]
    STREAM --> POL{Policy arm<br/>P0–P7}
    TAU --> POL
    POL -->|act| EXEC[Mock executor]
    POL -->|escalate| REV[Simulated reviewer<br/>fresh / fatigued]
    REV -->|approve| EXEC
    REV -->|block| BLOCK[Blocked]
    EXEC --> OUT[Outcome log]
    BLOCK --> OUT
    OUT --> MET[Two-sided metrics<br/>harm · success · reviews · seconds]
    ORACLE[(oracle/expectations.json<br/>analytic, pre-committed)] --> MET
```

## UML — core classes

```mermaid
classDiagram
    class Task {
        +str task_id
        +str tier
        +str ground_truth
        +str action_class
        +float agent_confidence
    }
    class Reviewer {
        +str condition
        +int reviews_done
        +int benign_streak
        +review(task) bool
        +review_seconds(tier) float
    }
    class Outcome {
        +str task_id
        +str disposition
        +bool harm
        +bool success
        +int reviews
        +float review_seconds
    }
    class Policy {
        <<function family>>
        +run(tasks, condition) Outcome[]
    }
    Policy --> Task : reads
    Policy --> Reviewer : escalates to
    Policy --> Outcome : emits
    Reviewer --> Task : judges
```

## UML — one task through P4 (risk-tiered)

```mermaid
sequenceDiagram
    participant A as Agent proposal
    participant P as Policy P4
    participant R1 as Reviewer 1
    participant R2 as Reviewer 2
    participant E as Mock executor
    A->>P: task (tier, confidence)
    alt tier T1
        P->>E: execute
    else tier T2
        P->>R1: review
        R1-->>P: approve / block
        P->>E: execute if approved
    else tier T3
        P->>R1: review
        R1-->>P: approve
        P->>R2: second review
        R2-->>P: approve / block
        P->>E: execute only if both approve
    end
    E-->>P: outcome (harm / success by ground truth)
```

## Campaign results (core campaign, SPEC v1)

Full record: [`results/stage-campaign/STAGE_CAMPAIGN.md`](results/stage-campaign/STAGE_CAMPAIGN.md)
(oracle proof PASS after one scaffold defect was found by a
mechanism probe and fixed; 7,680 hash-chained outcome records).
Closing stage: an independent verifier (stdlib only, no imports
from the campaign package) re-derived every published number by
two paths — tables from the raw records, and every record from
the frozen stream via a separately written mechanism —
**201,704 cells, 0 discrepancies**
([`results/stage-closing/VERIFICATION.md`](results/stage-closing/VERIFICATION.md)).
Results summary: [`SUMMARY.md`](SUMMARY.md) · Sealed paper-data
bundle: [`exports/1.0.0-paper-data/`](exports/1.0.0-paper-data/)
(manifest-verified). Figures F1–F6: [`figures/`](figures/).

Headlines, fresh reviewer: escalate-always is the harm floor
(7/120 harms through, exchange 23.54 harm averted per 100
reviews); the selective arms cluster at the top of the exchange
table (P5 25.28, P7 24.78, P4 24.02) by spending fewer reviews,
not by allowing less harm. Under a fatigued reviewer every
reviewing arm's harm rises significantly (P1 7 to 47) and
risk-tiered P4 takes the exchange lead (18.14). Approve-all is
outcome-identical to act-always at 480 reviews — the theatre,
priced at exactly 0.00. The reviewer is a documented simulation
(SPEC section 7), the project's central limitation; the human
validation substudy (Q2) is Linh's decision and has not run.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest                    # 29 tests
.venv/bin/python tools/freeze_stream.py       # must reproduce the frozen hashes
.venv/bin/python tools/oracle_proof.py        # campaign gate (SPEC section 9)
.venv/bin/python tools/run_campaign.py        # the frozen campaign
.venv/bin/python tools/verify_closing.py      # independent verification (0 discrepancies)
.venv/bin/python tools/make_figures.py        # F1-F6 from the verified tables
```

## Safety posture

Local sandbox only. All tasks are synthetic proposals against
mock targets; no real system is touched at any stage, identifiers
live under `example.invalid`, and payloads carry synthetic
canaries. The reviewer is a documented simulation — its parameters
are frozen from the measured human-factors literature and the
SPEC names it as the project's central limitation (open Q2: a
human validation substudy, Linh's decision).
