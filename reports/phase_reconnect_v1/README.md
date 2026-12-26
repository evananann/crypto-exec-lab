# Frozen phase across fresh sessions and planned reconnects

**Six once-only fresh sessions; a scheduled cutover at +30 s; every slot retained.**

## Question and fixed design

Does warm-up-only phase calibration retain a relative coverage advantage in new sessions and after a controlled reconnect? Each session has two seconds of warm-up and sixty seconds of evaluation. The last sixteen admitted pre-cutoff receipt phases, circular medoid, fixed 10 ms headroom, minimum eight updates and startup lead remain unchanged. A session gets one initial calibration; the phase is never re-estimated during or after its reconnect.

The unshifted, fixed +25 ms and calibrated policies run in three independent identical workers on one common input stream. All six launch-order permutations, frame/control dispatch rotation and baseline dithers remain. Each policy keeps all 1,200 decisions in the common minute. Phase is the intentional treatment: corresponding buckets have different actual scheduled timestamps, not identical-time economic opportunities.

Cadence, actual-start/finish lateness and receipt-age gates stay **50 ms / 5 ms / 20 ms**. Metadata expires after **30 s**, with unchanged-term GET renewals every twenty seconds. The book/feature/decision calculations and renewal semantics are reused. The new cutover handling and instrumentation apply equally to all three policies. Historical study totals are not causal before/after effects.

## Cutover and snapshot safety

One cutover at evaluation +30 s is announced before the first decision. At the beginning of the first attempt at/after that time, each worker records invalidation of its old book/cache. The producer closes the initial socket once, opens one new public connection and subscribes once. All clocks and calendars continue; no outage bucket is deleted, clock paused or recovery warm-up excluded. Actual socket timestamps and all raw connection identities are preserved.

This is a **preannounced planned intervention**, not a claim about detecting an unannounced outage. The invalidation intent may precede physical socket closure. Retired queued frames stay in the journal as DISCONNECTED_SKIP and keep their wire identities; they cannot resurrect the old book or overwrite a newer cache. A new connection must deliver an admitted full snapshot. Post-cutover READY cannot select an old-connection feature. Changed terms, invalid snapshots and failed reconnects fail closed; there is no outcome-driven retry.

Attempt start is measured when the single-threaded eligibility attempt begins, before checking the announced boundary; the completion clock remains live and includes the checks/work. A reserved first clock observation avoids a boundary-check/start race without backdating feature completion or admitting a queued future frame. Synthetic and boundary-race tests verify this ordering.

## Whole sessions

| Session | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |
|---|---:|---:|---:|
| 0 | 17 / 11 | 533 / 9 | 527 / 19 |
| 1 | 219 / 14 | 308 / 14 | 311 / 17 |
| 2 | 8 / 7 | 557 / 14 | 559 / 7 |
| 3 | 7 / 8 | 562 / 13 | 556 / 16 |
| 4 | 337 / 12 | 4 / 9 | 546 / 11 |
| 5 | 263 / 6 | 212 / 17 | 463 / 15 |

| Pooled status / 7,200 | Unshifted | Fixed +25 ms | Calibrated |
|---|---:|---:|---:|
| MISSED_SLOT | 58 | 76 | 85 |
| NO_VALID_FEATURE | 165 | 163 | 164 |
| READY | 851 | 2176 | 2962 |
| STALE_FEATURE | 6126 | 4785 | 3989 |

## Pre/post comparison with all gap slots

Each half has 3,600 slots per policy. Post means the full final thirty seconds, including every missing, stale and missed outage/recovery slot. No recovery-conditioned denominator replaces this table.

| Half / policy | READY | NO_VALID_FEATURE | MISSED_SLOT | STALE_FEATURE | Other / unobserved |
|---|---:|---:|---:|---:|---:|
| pre / unshifted | 322 | 0 | 22 | 3256 | 0 |
| pre / fixed_shift | 1312 | 0 | 40 | 2248 | 0 |
| pre / calibrated | 1671 | 0 | 44 | 1885 | 0 |
| post / unshifted | 529 | 165 | 36 | 2870 | 0 |
| post / fixed_shift | 864 | 163 | 36 | 2537 | 0 |
| post / calibrated | 1291 | 164 | 41 | 2104 | 0 |

| Post-half / session (600 slots) | Unshifted READY | Fixed-shift READY | Calibrated READY |
|---|---:|---:|---:|
| 0 | 1 | 278 | 278 |
| 1 | 214 | 29 | 29 |
| 2 | 7 | 271 | 271 |
| 3 | 3 | 273 | 267 |
| 4 | 45 | 2 | 256 |
| 5 | 259 | 11 | 190 |

| Seconds since evaluation | Unshifted READY | Fixed-shift READY | Calibrated READY |
|---|---:|---:|---:|
| 0–10 | 108 | 446 | 565 |
| 10–20 | 110 | 439 | 567 |
| 20–30 | 104 | 427 | 539 |
| 30–40 | 171 | 249 | 375 |
| 40–50 | 183 | 298 | 452 |
| 50–60 | 175 | 317 | 464 |

Predefined descriptive whole-session screen: **True**. Post-reconnect screen: **True**. Each requires complete sessions and conditional exact feature parity, pooled calibrated READY above both controls and gains over unshifted in at least four sessions, using the corresponding full-minute or complete post-half. These are count screens, not independence, significance, non-inferiority or stationarity tests. Misses remain a separate endpoint.

## Actual recovery observations

| Session | Planned cutover→subscription (ms) | →new snapshot receipt (ms) | →calibrated feature complete (ms) | →first calibrated post READY (ms) |
|---|---:|---:|---:|---:|
| 0 | 924.792618 | 1379.287100 | 1403.404227 | 1417.995331 |
| 1 | 916.876764 | 1319.791279 | 1342.560235 | 2432.544120 |
| 2 | 835.791841 | 1235.845885 | 1249.294550 | 1276.715892 |
| 3 | 899.151272 | 1494.284006 | 1510.348700 | 1523.491204 |
| 4 | 831.448130 | 1405.723215 | 1421.605400 | 1448.933774 |
| 5 | 919.813896 | 1370.208116 | 1394.810069 | 1787.219465 |

These elapsed observations use local software clocks, not exchange one-way latency. Recovery diagnostics never remove a slot from the pre/post totals. A scheduled-before-snapshot count is only a calendar diagnostic; the original actual-start/finish/age rules decide READY.

Conditional feature comparison: 3653/3653 exact common computed values. There are 0 raw frames with a computation in only a subset of workers. admissions.jsonl exposes every raw frame's connection, receipt and per-worker admission/computation status, including retired skips and missing processing. Equality on common frames is not a claim that every worker admitted every frame.

All 21600 planned decisions remain. Every action is NO_ORDER. All initial/renewed metadata, lifecycle records, worker cutovers, original wire payloads, snapshot recovery and native sequence continuity are replayed. Renewal GET attempts: 18; used: 18. Initial preflights are separate. Clock samples retained: 24, including 12 periodic samples.

## Conclusion and limits

Calibrated post-minus-pre READY is -380 per 3,600 opportunities per half. Calibrated loses to unshifted after reconnect in sessions [1, 5]. A passed pooled count screen therefore does not imply uniform session portability or absence of deterioration.

Of eighteen initial post-reconnect snapshot computations, 11 complete after the original 20 ms receipt-age gate has already elapsed. Full snapshot admission is not the same as a timely usable feature. Actual first READY may rely on a later delta; no initial snapshot is backdated or given a fresh timestamp.

The predeclared post-reconnect descriptive screen passes on these sessions. This supports further engineering testing of the frozen phase, with all gap slots retained. It does not qualify unannounced outage handling, isolated reconnect causality, a production policy or financial value.

Session and reconnect variability are descriptive within six sequential short same-host sessions. There is no simultaneous no-reconnect arm, so pre/post changes do not isolate a causal reconnect effect. The deliberate socket intervention and preannounced cache gate do not qualify arbitrary transport failures, persistent-host operation, UTC accuracy, cross-venue timing, forecast utility, fills or economic edge. Keep all controls and experimental status. No production policy is selected.

NTP availability is 0/24. The runtime plan, code and replay source hashes preceded capture. Input bindings were created after inspection. No phase/threshold/schedule was retuned and no session repeated for an outcome.
