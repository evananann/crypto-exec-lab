# Fixed-limit end-to-end feature comparison

This V2 experiment compares the optional faster feature path with the existing
observer's decoder, reference features and selection rules. Two independent worker
processes receive the same public OKX frame, original library receipt timestamp
and calendar. Queue waiting is counted in freshness; inputs are not re-stamped on
worker admission. No orders or economic outcomes are generated.

## Fixed design and observed result

The plan and source-method hashes were written before two predetermined ten-second
legs. Each leg declares 200 paired opportunities. The original 50 ms cadence,
5 ms start/finish lateness and 20 ms source-receipt freshness limits remain fixed.
Worker launch order reverses between legs and frame dispatch order alternates.
Both workers finish each leg and reconcile every one of its 92 shared frames.

| Result across 400 paired slots | Reference | Candidate |
|---|---:|---:|
| READY | 0 | 2 |
| Stale | 354 | 353 |
| Late | 4 | 3 |
| Initially unavailable | 42 | 42 |

Two pairs were candidate-only READY; 398 were READY for neither. Every pair remains
in the denominator. All 182 computed book states match exactly; subscription
acknowledgments do not create feature states. All 800 consumer actions are NO_ORDER.

| Leg | Reference receipt-to-feature p50 | Candidate p50 |
|---|---:|---:|
| Reference launched first | 4.272226 ms | 2.119404 ms |
| Candidate launched first | 4.889306 ms | 2.485157 ms |

The faster component lowers the observed median local receipt-to-feature delay in
both legs. The eightfold component benchmark does **not** translate into eightfold
end-to-end improvement. Most decisions remain stale under the fixed limits. The
candidate's 2/400 coverage is not evidence that the configuration is operationally
qualified. The descriptive difference is not a statistically validated causal effect.

**Decision: retain research status; do not advance this configuration to fast
cross-venue execution.** This answers the engineering question without changing a
limit after seeing the result or inventing hypothetical faster delivery times.

## Scope and fairness

Each process independently normalizes, reconstructs, computes and selects. The
producer journals original bytes before fanout, preserving frames even if a queue
rejects a dispatch. Queue acceptance and worker processing are separately reconciled.
A slow reference process does not impose a sequential processing barrier on the
candidate. Both still contend for a shared host, CPU, OS and IPC, with no core
isolation. Two short legs do not establish independent market replication or an
isolated-production speed effect. The 100 ms source publication cadence, receipt
phase and scheduling constrain this calendar; their separate effects are not
identified here.

The queued reference engine extends admission ordering so a source receipt can
precede prior worker work. Processing must still start after prior work finishes,
and source receipts must stay ordered. No-queue tests reproduce every record of
the existing observer exactly for both feature functions. The original observer,
its immutable evidence and the earlier 6/200 READY result remain unchanged. Do not
compare that historical fraction causally with these different runs and architecture.

Same-host Linux monotonic-clock implementations are checked before execution.
Receiver, dispatch, compute and selection times are software observations, not
NIC timestamps, exchange send time or order-to-fill latency. NTP diagnostics were
available in zero of four samples. No absolute UTC, sustained-host, cross-venue,
queue/fill, financial holdout or inference qualification follows. Source bindings
were made after inspection, not as a preregistered financial trial.

## Reproduce

```bash
uv run --frozen python -m research.marketdata.paired_delivery_report verify --out reports/paired_feature_delivery_v1
uv run --frozen python -m research.marketdata.paired_delivery inspect --source reports/paired_feature_delivery_v1/source
uv run --frozen python -m unittest tests.test_paired_delivery -q
```

CI disables network access and reconstructs both workers from every original
payload. It recomputes features, queue-age checks, strict-before eligibility,
deadlines, full calendars and paired counts. It does not re-time historical events.
Modified limits, missing slots, mismatched clocks, future dispatch, altered values
and changed source artifacts block validation. Interrupted workers retain their
unobserved suffix; metadata failure retains its declared but unstarted slot budget.
Oversized or incomplete artifacts cannot become successful evidence by dropping rows.

Optional new public-data comparison (Linux; fresh directory; fixed two legs):

```bash
uv run --frozen python -m research.marketdata.paired_delivery capture --source /tmp/paired-delivery-fresh
```

The command needs no keys and places no orders. It runs one public source connection
per leg with bounded queues and cleanup of only its own worker processes. An old
output path is rejected. There are no outcome-driven retries, parameter searches
or automatic promotions.

[Recomputed evidence](../reports/paired_feature_delivery_v1/README.md) ·
[Component benchmark](L2_FEATURE_PERFORMANCE.md) ·
[Original observer](L2_FEATURE_DELIVERY.md)
