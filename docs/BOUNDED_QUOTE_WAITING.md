# Fresh bounded-wait versus immediate-polling trial

This V2 experiment tests a causal response to the observed source/calendar phase
mismatch. It compares selection policies on fresh public OKX runs, using the same
fast features, raw frames, receipt times and full calendar in independent processes.

## Frozen design

Before collection, the plan and runtime method hashes fix four ten-second legs,
200 paired slots per leg, ABBA worker launch order and alternating frame dispatch.
Every leg runs once regardless of outcome. There is no success-only retry or sweep.

The original 50 ms cadence, 5 ms start/finish lateness and 20 ms source-receipt
freshness gates remain unchanged. Immediate polling selects once when due. Bounded
waiting releases as soon as its current completed feature is eligible, or stops
awaiting at scheduled +4 ms, reserving 1 ms for selection before the original +5 ms
finish deadline. Both use the unchanged observer validator for the actual result.

The 4 ms cap bounds intended waiting, not OS preemption, queue wakeup or in-flight
computation. Those can overrun; late finishes remain MISSED_SLOT. No timestamp is
backdated and no eligibility flag substitutes for READY. The source stays active
through the final slot's original +5 ms deadline for both policies.

## All fresh results

| Leg | First launched | Immediate READY | Bounded READY | Difference | Immediate missed | Bounded missed |
|---|---|---:|---:|---:|---:|---:|
| 0 | Immediate | 1 | 1 | 0 | 0 | 41 |
| 1 | Bounded | 5 | 5 | 0 | 0 | 46 |
| 2 | Bounded | 74 | 73 | −1 | 1 | 34 |
| 3 | Immediate | 43 | 65 | +22 | 3 | 29 |
| Total | — | 123 | 144 | +21 | 4 | 150 |

Across all 800 paired opportunities, 122 are READY for both, one for immediate
only, 22 for waiting only and 655 for neither. All 359 computed states match
exactly. All 1,600 consumer decisions are NO_ORDER. Stale, missing and late slots
remain in the denominator; no warm-up interval is silently removed.

The pooled gain is descriptive and concentrated in the fourth leg. It is not
repeated across the four runs, and comes with substantially more deadline misses.
The full release/status cross-tab is retained, including READY after a bound
release and non-READY after eligibility checks. No post-hoc utility weighting of
READY versus missed deadlines is invented.

**Decision: keep research status and do not select bounded waiting for production
from these runs.** The fixed limits expose the cost of waiting on this software
path; they are not loosened to make the result look better. The waiting cap is not
retuned after observing the misses.

## Causality, fairness and limitations

Each eligibility check records its time, processed-frame count, cached receipt
and completion, depth availability and release reason. Offline replay reconstructs
that exact input prefix. It rejects future or early cache views, changed eligibility,
missing final releases and altered deadlines. Every intermediate check must remain
WAIT; immediate polling has exactly one release check. Original decision start,
finish, freshness, depth and strict-before completion rules are then reapplied.

This changes the policy only; both workers use the fast feature implementation.
Separate processes remove a sequential barrier, but share host CPU, OS and IPC.
Four launch-balanced legs do not independently control source phase or establish
isolated-production causality. Poll/check instrumentation and journal writes also
consume resources. Source cadence remains uncontrolled. The 123/800 baseline is
from these fresh runs; do not compare it causally with earlier 0/400 recordings.

NTP diagnostics were available in zero of eight samples. Local same-host monotonic
timing does not establish UTC accuracy, NIC or exchange-send timestamps, one-way
transport delay, sustained-host qualification, maker fills or trading profitability.
These are fresh engineering observations, not an independent financial holdout or
validated statistical inference. Input bindings were created after inspection;
the trial plan and method files were written before the four runs.

## Reproduce

```bash
uv run --frozen python -m research.marketdata.bounded_waiting_report verify --out reports/bounded_quote_waiting_v1
uv run --frozen python -m research.marketdata.bounded_waiting inspect --source reports/bounded_quote_waiting_v1/source
uv run --frozen python -m unittest tests.test_bounded_waiting -q
```

Verification runs without network access. It retains every raw frame, dispatch,
worker operation, check, slot and method binding. Failed waits retain aborted
checks and an unobserved suffix. Unstarted preflight legs retain their whole
declared budget. Oversized or incomplete artifacts block successful verification.

For an optional new fixed-budget run on Linux, use a fresh output directory:

```bash
uv run --frozen python -m research.marketdata.bounded_waiting capture --source /tmp/bounded-wait-fresh
```

The command uses public metadata and one public book connection per leg. It needs
no keys, places no orders and cleans up only its own workers. It does not retry a
leg based on results or promote a policy automatically.

[Full original evidence](../reports/bounded_quote_waiting_v1/README.md) ·
[Prior timing diagnosis](DELIVERY_TIMING_DIAGNOSIS.md)
