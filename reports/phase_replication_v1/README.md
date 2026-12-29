# Does causal phase recalibration replicate across fresh sessions?

**Eighteen new once-only sessions in three fixed batches. Original six sessions remain a separate development reference.**

## Question and fixed comparison

The earlier six-session experiment gained 222 post-reconnect READY decisions, with 180 of that net gain coming from one session. This replication asks whether the same unchanged policy retains an advantage across three new six-session batches, without selecting a favorable batch or extending an unfavorable one.

Every new session reuses the immutable capture, workers and complete causal replay from phase_recalibration_v1. Both policies start at the same initial phase and validate the same proposal. One fixed planned reconnect occurs at +30 s. Only native-admitted new-connection receipts in the fixed two-second post-subscription window enter the minimum-eight/last-sixteen circular medoid plus 10 ms headroom. Real unexpired metadata, validation before future activation and the 250 ms activation lead are unchanged. Failed/late controls keep the old phase; source, quote and feature clocks are never refreshed by calibration.

ABBAAB launch order, alternating dispatch order and all six original baseline dithers repeat in each batch. Batches run in the predeclared order 0, 1, 2, without inspecting outcomes between them, changing durations, tuning parameters or retrying a session. They are consecutive same-host batches, not statistically independent market regimes or multi-day evidence.

There is exactly one decision in every original **50 ms bucket**. Actual start/finish lateness remains **5 ms**, receipt age **20 ms**, and metadata expiry **30 s** with renewals every twenty seconds. A single phase change has the explicitly recorded inter-poll spacing `50 ms + new_offset - old_offset`, in (0,100 ms); every other spacing stays 50 ms. Thus the fixed bucket grid is preserved, with one disclosed nonperiodic transition. Corresponding post-activation buckets are not identical-time economic opportunities.

## New-only primary endpoint and batch consistency

All **10,800 post-reconnect slots per policy** remain: every socket outage, snapshot recovery, calibration, activation lead, transition, deadline miss, fallback and unobserved slot. All **43,200 decisions / 21,600 common buckets** are retained. Earlier results are shown only as a reference and do not enter these denominators.

The replication screen requires the unchanged original READY rule to pass in **every batch**: complete equivalent sessions, six timely activations, pooled post READY above frozen, and gains in at least four of six sessions. A positive new pooled total cannot replace a failed batch. Deadline non-worsening is evaluated separately, both pooled and per batch; no weighted score trades misses against READY gains. These are descriptive engineering screens, not significance or non-inferiority tests.

| Batch | Frozen post READY / 3,600 | Candidate post READY / 3,600 | Gain | Frozen / candidate post misses | Winning sessions | Timely activations | READY screen | Deadline screen |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 0 | 1638 | 1652 | +14 | 51 / 45 | 2/6 | 6/6 | False | True |
| 1 | 1635 | 1660 | +25 | 42 / 28 | 4/6 | 6/6 | True | True |
| 2 | 1292 | 1557 | +265 | 53 / 44 | 4/6 | 6/6 | True | True |

| New full post half / 10,800 | Frozen | Recalibrated |
|---|---:|---:|
| MISSED_SLOT | 146 | 117 |
| NO_VALID_FEATURE | 475 | 477 |
| READY | 4565 | 4869 |
| STALE_FEATURE | 5614 | 5337 |

Net new post READY difference: **+304 / 10,800**. Winning / losing / tied sessions: **10 / 5 / 3**. Passing READY batches: **2/3**. Three-batch READY replication screen: **False**. Pooled deadline non-worsening: **True**; consistent deadline non-worsening in all batches: **True**.

## All eighteen sessions and concentration

| Session (batch / local) | Frozen post READY | Candidate post READY | Gain | Frozen / candidate post misses | Candidate applied | Transition spacing (ms) |
|---|---:|---:|---:|---:|---|---:|
| 0 (0 / 0) | 276 | 269 | -7 | 7 / 12 | True | 45.759728 |
| 1 (0 / 1) | 273 | 272 | -1 | 9 / 8 | True | 50.278000 |
| 2 (0 / 2) | 254 | 272 | +18 | 17 / 6 | True | 55.140862 |
| 3 (0 / 3) | 281 | 281 | +0 | 7 / 10 | True | 51.001226 |
| 4 (0 / 4) | 279 | 279 | +0 | 3 / 4 | True | 54.655601 |
| 5 (0 / 5) | 275 | 279 | +4 | 8 / 5 | True | 51.191785 |
| 6 (1 / 0) | 281 | 279 | -2 | 5 / 5 | True | 46.637427 |
| 7 (1 / 1) | 276 | 284 | +8 | 5 / 3 | True | 42.050302 |
| 8 (1 / 2) | 262 | 275 | +13 | 8 / 4 | True | 5.526932 |
| 9 (1 / 3) | 268 | 268 | +0 | 10 / 8 | True | 51.004942 |
| 10 (1 / 4) | 278 | 280 | +2 | 7 / 5 | True | 50.012273 |
| 11 (1 / 5) | 270 | 274 | +4 | 7 / 3 | True | 54.054388 |
| 12 (2 / 0) | 274 | 271 | -3 | 3 / 7 | True | 49.782523 |
| 13 (2 / 1) | 275 | 278 | +3 | 3 / 7 | True | 53.894704 |
| 14 (2 / 2) | 274 | 281 | +7 | 15 / 6 | True | 3.543204 |
| 15 (2 / 3) | 4 | 206 | +202 | 4 / 5 | True | 62.974052 |
| 16 (2 / 4) | 200 | 257 | +57 | 16 / 7 | True | 57.812774 |
| 17 (2 / 5) | 265 | 264 | -1 | 12 / 12 | True | 50.132348 |

Largest positive single-session contribution: **202 READY**, 66.45% of the net gain. The fraction is not clipped at 100% if losses offset a large positive session. It is a concentration diagnostic, not an excluded-session comparison: all sessions and all gap slots stay in the primary endpoint. No session is removed to improve or reverse the result.

The original reference remains **1,342 → 1,564 READY / 3,600**, with **56 → 28 post misses**, and is never pooled into the new result. Pre/post and per-segment counts for every new session remain in the machine-readable outputs; control journals retain exact cutoff, freeze, validation, activation, lateness and fallback clocks.

## Audit, chronology and manifest

Completed sessions / planned: **18/18**; completed reconnects: **18/18**; timely candidate activations: **18/18**. Common computed frames / exact matches: **10887 / 10887**. Noncommon computations: **0**; all native admissions and disconnected skips are exposed in admissions.jsonl. Conditional feature parity is not identical decision timing and does not hide dropped computations.

All **54** used renewals preserve the original 30 s metadata expiry. All **72** clock records remain, including **36** periodic records; NTP availability: **0**. Fresh batch envelopes enclose all receipts/clock rows, occur in order without overlap, and use new connection identities disjoint from the original study and other batches. No host or UTC qualification is inferred.

A standalone explicit parent plan and runtime/source hashes are saved before the first new capture. The nested original leaf plans/code stay byte-identical, including the three already disclosed inherited narrative fields describing an earlier three-worker design. Their explicit two-worker policy fields and executable code define the reused implementation. The new parent plan documents the actual replication without rewriting earlier artifacts. This records a local pre-capture protocol, not independently timestamped registration. Input bindings and readable outputs are added after all batches, without outcome-driven edits to capture or evaluation.

An unhandled capture exception is retained as a full unknown budget, blocks the consistency screens and does not trigger a retry. A returned source with a mechanical replay error blocks publication rather than being silently reclassified as missing data. The original leaf replay checks every old connection retirement, snapshot, causal proposal, future-only activation and decision with the original bounds.

## Engineering decision

The READY advantage does not satisfy the predeclared all-three-batches replication rule. A positive pooled difference, if present, does not override failed batches or incomplete sessions. Retain both variants and do not claim a generally replicated advantage or promote production adaptation.

This tests preannounced planned reconnects on one host in one collection window. It does not establish unannounced-failure detection, repeated adaptation inside one session, cross-host portability, independent sessions, market alpha, financial significance or a deployable strategy. All old publications and variants remain unchanged, and no account credentials, orders or financial holdout are used.

```bash
uv run --frozen python -m research.marketdata.phase_replication_report verify --out reports/phase_replication_v1
```
