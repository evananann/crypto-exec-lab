# Why are recalibration gains concentrated?

The retrospective diagnosis of the existing eighteen-session replication points
to **receipt/schedule alignment**, rather than a uniformly faster feature path.
It preserves every original decision and leaves the failed three-batch
consistency result unchanged. No new data, threshold sweep or policy is used.

## What the recorded clocks show

Observed post-reconnect receipt-gap medians are close to 100 ms. Polls occupy
50 ms buckets, while a feature must remain within the original 20 ms receipt-age
bound and 5 ms decision deadline. If the old phase already lands in a useful
freshness window, a phase change creates few additional input opportunities.
If receipts shift across that schedule, a modest update can produce a large
change in the number of polls with fresh input.

In **session 15**, the frozen poll falls about 2.974 ms before the fitted new
receipt-phase medoid. Recalibration moves the phase forward 12.974 ms, keeping
the original 10 ms headroom. Scheduled receipt-fresh opportunities rise from
**5 to 210**, and actual READY from **4 to 206**. Yet observed update
receipt-to-feature p95 is slightly worse: **11.355 → 12.033 ms**. The large gain
therefore does not require a faster decoder or computation path.

In **session 16**, the update is +7.813 ms. Receipt-fresh opportunities rise
**215 → 258**. Completed, fresh cache at the nominal schedule rises **87 → 242**,
but the cache at actual decision start is **208 → 258**: delayed frozen starts
recover much of the nominal deficit while still sometimes meeting the same
5 ms deadline. Final READY is **200 → 257**, rather than the much larger nominal
cache difference. Conversely, session 7 updates by about −7.950 ms but has
**285 receipt-fresh scheduled opportunities in both arms** and gains only
8 READY. Phase magnitude alone is not a useful rule inferred from these cases.

The two leading sessions provide **248 of 264** extra scheduled receipt-fresh
opportunities and **259 of 304** extra READY decisions. All other sessions,
including losers and ties, remain in the comparison and the
[all-session plot](../reports/phase_concentration_v1/figures/phase-vs-coverage.svg).

## Exact accounting without claiming isolated causal effects

Every policy keeps all **10,800 post-reconnect slots**. The stages use each
policy's recorded schedule and actual clock observations.

| Full-post stage | Frozen | Recalibrated |
|---|---:|---:|
| Receipt fresh at schedule; input condition only | 4,686 | 4,950 |
| Recorded completed cache fresh at schedule | 4,262 | 4,754 |
| Timing-eligible cache at actual start | 4,632 | 4,911 |
| Actual start candidate still fresh at finish | 4,630 | 4,910 |
| Depth-qualified | 4,630 | 4,910 |
| Actual READY after deadline qualification | 4,565 | 4,869 |

The ordered contributions to the +304 difference are **+264 receipt opportunity,
+228 completion gap, −213 start-clock drift, +1 decision-age erosion, 0 depth,
+24 deadline qualification**. The large completion/start terms combine to only
**+15**. They are not independent causal benefits. The
[accounting chart](../reports/phase_concentration_v1/figures/gain-accounting.svg)
shows this cancellation explicitly.

A receipt-only native admission is a necessary input condition, not an actual
feature completion, executable fill or counterfactual retiming backtest. The
completion screens use only recorded worker completions. A feature completing
exactly at selection remains unready; the finish screen keeps the actual start
candidate fixed. Actual recorded READY and every age/delay identity reconcile
exactly to the original report.

## Gaps and latency remain visible

All **21,600 buckets / 43,200 decisions** remain. The full post result includes
**1,141 gap/calibration/lead slots** with a −2 READY difference, plus **9,659
post-activation slots** with +306. Their sum is the original +304, not a filtered
post-activation headline. Planned cutover to new snapshot receipt is roughly
1.174–1.503 seconds; none of those slots is removed.

Per-packet diagnostics split receipt→dispatch, dispatch→worker,
decode/book and feature work, with snapshots separated from updates. Each cached
candidate's age adds completed-cache wait and decision service. Missing ages
stay missing, with counts exposed. Per-decision start-delay accounting measures
recorded wire, metadata, calibration and cutover work and reports the remainder
as **unattributed wait**. It includes loop, journal, queue and OS time; the tape
does not identify pure OS scheduling or separate queue residence. Summed per-slot
delay exposure can count an operation against multiple late slots and is not
CPU utilization.

The records also do not identify whether a receipt-phase change originated in
exchange batching, network transport, WebSocket buffering or pre-callback
scheduling. Receive timestamps are software observations; hardware/kernel and
exchange transport timing remain unmeasured.

## Research decision

**Retain the frozen control and keep recalibration experimental.** The original
replication criterion still fails: only two of three batches pass. This explains
where the recorded benefit occurs; it does not validate a new condition-dependent
policy. Any proposed phase/drift trigger needs a separate frozen test on fresh
data, with the same full-slot accounting. No timing gate is relaxed and no
financial edge, qualified host or production clearance is claimed.

## Reproduce

From the repository root:

```bash
uv run --frozen python -m research.marketdata.phase_concentration_report verify --out reports/phase_concentration_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_concentration.py' -q
```

The [source-bound publication](../reports/phase_concentration_v1/README.md)
reproduces the original input report first, then validates every decision and
accounting identity. Compressed per-bucket and source-admission audits preserve
all records. SVG/gzip bytes are pinned, while numeric outputs and uncompressed
audit content are independently recomputed with networking disabled in CI.
