# Diagnosing low READY coverage with fixed limits

The paired run's result remains reference **0/400 READY**, candidate **2/400**.
This post-hoc diagnosis uses its original tapes. It changes neither the 50 ms
calendar, 5 ms lateness limit nor 20 ms freshness limit, and substitutes no faster
timestamps. There is no new capture, policy, financial result or statistical test.

## What the tapes show

Publisher book timestamp differences are 100 ms for all 180 adjacent update pairs.
Observed receipt gaps have a 99.973444 ms median, including network, receiver/producer
work and host scheduling. The timestamps do not identify one-way network latency.

| Necessary input-window condition across 400 shared slots | Count |
|---|---:|
| No book receipt yet by the latest allowed finish | 42 |
| No fresh logged receipt anywhere in the complete allowed window | 185 |
| A logged receipt meets the necessary window condition | 171 |
| Final window is right-censored | 2 |

The window runs from the scheduled time to the unchanged +5 ms latest finish. A
receipt must permit some strictly later selection at no more than 20 ms age. This
is a retrospective, source-only necessary condition. Validation may occur later;
the bound does **not** make the feature available earlier, predict a READY count,
or assert that a zero-cost pipeline is realizable. A recorded qualifying receipt
is useful evidence even in a truncated window; absence after the guaranteed capture
horizon is unknown. No terminal-window gaps are imputed.

Among input-feasible windows, a fresh receipt arrived after actual selection had
already started in **169 reference** and **162 candidate** decisions. Immediate
polling saw the older state. That is a source/calendar phase observation, distinct
from late execution. A bounded wait, phase shift or quote-triggered schedule would
be a different policy experiment, not an action taken in these runs.

In otherwise feasible, on-time cases the candidate also has three producer-dispatch
pending decisions and two dispatch-to-worker pending decisions. It has two READY
slots. There are two late-selection cases per variant within source-feasible
windows. Across the full calendar, lateness affects four reference and three
candidate slots; those flags overlap with source conditions. The ordered partition
is accounting, not mutually exclusive causal effects.

## Pipeline and scheduling components

For each of 182 computed packets per variant, measured intervals are:

```text
receipt → dispatch → worker processing → view/feature phase → feature completion
```

| Packet stage p50 | Reference | Candidate |
|---|---:|---:|
| Receipt to dispatch | 0.097971 ms | 0.093492 ms |
| Dispatch to processing | 0.311313 ms | 0.306595 ms |
| Decode and reconstruction | 0.999401 ms | 1.030116 ms |
| View and feature work | 3.017127 ms | 0.563791 ms |
| Total receipt to feature completion | 4.641465 ms | 2.283039 ms |

Stage medians are **not additive**. Per-packet integer durations do sum exactly.
For all 358 cached-feature decisions per variant, the first four stages plus
completed-feature waiting plus selection service equal the original age at finish.
These calendar-weighted cached-age totals repeat earlier components when a packet
is reused; they are audit quantities, not CPU utilization or elapsed execution time.

Decision-start lateness and selection service are measured separately. Overlap of
waiting intervals with recorded worker operations and the remaining elapsed time
are exported. Operation intervals include preemption and measure elapsed time,
not CPU use. **Pure IPC queue delay versus OS scheduling delay is not identifiable**
from these logs: dispatch-to-processing also includes worker deserialization and
journal I/O. More detailed instrumentation would be required for that split.

## Interpretation

Computation is faster, but lower compute time does not repair a polling phase that
precedes fresh source receipts. The evidence points first to source/calendar
compatibility, while preserving measured queue, producer and scheduling delays
rather than labeling all stale decisions a queue problem. No causal intervention,
independent replication, sustained-host qualification or trading edge is established.

Keep research status. A separately specified experiment could test a causal
scheduling policy under the same limits on fresh traces; do not shift these slots,
relax freshness or count future receipts as successful historical decisions.

## Reproduce the complete audit

```bash
uv run --frozen python -m research.marketdata.delivery_diagnosis_report verify --out reports/delivery_timing_diagnosis_v1
uv run --frozen python -m research.marketdata.delivery_diagnosis
uv run --frozen python -m unittest tests.test_delivery_diagnosis -q
```

Offline verification rebuilds 400 shared source windows, 800 original decisions
and 364 packet decompositions from the immutable upstream publication. Every slot
retains its leg/variant/slot identity, actual status, original timestamps and exact
age components. Reindexed changes to witnesses or claims still fail recomputation.

[Generated tables and witnesses](../reports/delivery_timing_diagnosis_v1/README.md) ·
[Original paired comparison](PAIRED_FEATURE_DELIVERY.md)
