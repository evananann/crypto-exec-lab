# Fresh bounded-wait versus immediate-polling comparison

**Four predetermined fresh engineering legs; all timing gates unchanged; NO_ORDER throughout.**

Both independent workers use the same fast feature implementation and common raw receipts. Only the selection policy differs. Immediate polling selects once when due. Bounded waiting releases on a currently eligible completed quote, or stops awaiting at scheduled +4 ms, reserving 1 ms before the original +5 ms finish deadline. The original 50 ms cadence and 20 ms receipt freshness gate remain.

| Leg | First worker launched | Immediate READY | Bounded READY | Paired READY difference | Immediate missed | Bounded missed |
|---|---|---:|---:|---:|---:|---:|
| 0 | immediate | 1 | 1 | +0 | 0 | 41 |
| 1 | bounded_wait | 5 | 5 | +0 | 0 | 46 |
| 2 | bounded_wait | 74 | 73 | -1 | 1 | 34 |
| 3 | immediate | 43 | 65 | +22 | 3 | 29 |

| Status across all 800 paired slots | Immediate | Bounded wait |
|---|---:|---:|
| MISSED_SLOT | 4 | 150 |
| NO_VALID_FEATURE | 97 | 75 |
| READY | 123 | 144 |
| STALE_FEATURE | 576 | 431 |

Paired counts: both READY 122; immediate only 1; bounded only 22; neither 655. All 359/359 computed states match exactly. All 1,600 observer decisions remain; eligibility checks are never counted as READY outcomes.

The pooled READY gain is descriptive and not replicated across the legs: two ties, one immediate advantage, one bounded advantage. No post-hoc weighting of READY against missed deadlines is invented. The fourth leg supplies the positive net gain. Host/OS/IPC contention and source phase are not independently controlled by ABBA launch order and alternating dispatch. These are fresh recordings, not independent financial holdout evidence.

## Causality and timing audit

Every eligibility check retains its timestamp, processed input count, cached receipt/completion and release reason. Verification reconstructs the cache from the corresponding input prefix, prevents early/future views and checks that every intermediate check remains WAIT. Immediate polling has exactly one release check. The unmodified observer decision validator independently applies actual start/finish, strict-before completion, depth and age checks.

The 4 ms cap bounds intended awaiting. It cannot stop OS preemption or interrupt in-flight decoding/feature computation. Wakeups or processing can overrun it; the actual original +5 ms gate still rejects late results. Every such miss remains. The logs do not identify a unique OS/IPC cause, and a FRESH_FEATURE or WAIT_BOUND_REACHED release is not a fill or guaranteed READY. The release/status cross-tab is retained in result.json.

The receiver stays active through the final original +5 ms deadline for both policies. Worker launch order follows ABBA; frame dispatch alternates. The complete four-leg budget and methods were written before capture. All legs ran once regardless of outcomes; no success-only retry, phase shift, retrospective timestamp replacement or historical baseline substitution occurred. Bindings were made after inspection.

NTP diagnostics available: 0/8. No sustained host, absolute UTC, cross-venue, maker-fill, statistical-inference or deployment qualification is added. Source cadence is uncontrolled. This measures local software receipt to selection, not exchange send/NIC or order-to-fill latency.

Retain research status. Do not select bounded waiting for production from these four short runs: the READY gain is concentrated in one leg and missed deadlines increase. No timing cap or policy parameter is retuned after outcomes.
