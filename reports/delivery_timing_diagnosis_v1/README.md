# Why fixed-limit READY coverage is low

**Post-hoc engineering diagnosis; original timing limits and READY results are unchanged.**

Recorded publisher book timestamps advance by 100 ms for every adjacent update pair. The median observed book-receipt gap is 99.973444 ms. Observed receipt gaps also include network, receiver/producer work and host scheduling; no one-way transport latency is inferred.

## Input timing across all 400 paired slots

| Necessary receipt-window condition | Slots |
|---|---:|
| No book receipt yet (startup) | 42 |
| No fresh receipt in the complete allowed window | 185 |
| At least one logged receipt meets the necessary window condition | 171 |
| Last window not fully observed | 2 |

A receipt window spans the scheduled time through the original +5 ms latest finish. A logged receipt must permit some strictly later selection while still at most 20 ms old. This is a retrospective necessary condition, not feature availability, an attainable counterfactual READY count or a policy result. Future-to-selection receipts are never inserted into the original observer. Two terminal windows are censored rather than counted as proven source failures.

## Accounting partition of observed decisions

| Diagnostic category | Reference | Candidate |
|---|---:|---:|
| DISPATCH_TO_WORKER_PENDING | 0 | 2 |
| FRESH_RECEIPT_AFTER_SELECTION_START | 169 | 162 |
| NO_BOOK_RECEIPT_BY_WINDOW_END | 42 | 42 |
| NO_FRESH_RECEIPT_IN_WINDOW | 185 | 185 |
| PRODUCER_DISPATCH_PENDING | 0 | 3 |
| READY | 0 | 2 |
| RIGHT_CENSORED_SOURCE_WINDOW | 2 | 2 |
| SELECTION_LATE_WITH_RECEIPT_WINDOW | 2 | 2 |

Priority: preserve actual READY; classify missing/censored source windows; then lateness within feasible windows; then receipts arriving after actual selection or expiring; then the pending producer/worker/decode/feature stage. These are accounting categories, not exclusive causal effects. Independently, selection finished late in 4 reference and 3 candidate slots, including overlap with source-infeasible cases.

The largest timing-phase category is a fresh receipt after actual selection had already started, even though it arrived inside the unchanged grace window. Immediate polling therefore saw older cached features. A bounded wait, different phase or quote-triggered policy would be a new experiment; none is applied here.

## Measured pipeline stages

Per computed packet; medians in milliseconds. These medians must not be added.

| Stage | Reference p50 | Candidate p50 |
|---|---:|---:|
| Receipt to dispatch (producer/fanout) | 0.097971 | 0.093492 |
| Dispatch to processing (IPC/queue/worker wait) | 0.311313 | 0.306595 |
| Decode and reconstruction | 0.999401 | 1.030116 |
| View and feature computation | 3.017127 | 0.563791 |
| Total receipt to feature completion | 4.641465 | 2.283039 |

Every packet's measured stage durations sum exactly to receipt-to-completion. For each of 358 cached-feature decisions per variant, producer + dispatch/worker wait + decode + feature + completed-feature wait + selection service equals the original cached age at finish. Those cached-age totals are calendar-weighted audit quantities, not elapsed runtime or CPU utilization; reusing a packet repeats its earlier components.

Dispatch-to-processing cannot be uniquely split into IPC, queue depth, worker deserialization, journal I/O and OS run-queue delay from these logs. Overlap with recorded worker-operation intervals and its residual are retained separately. An operation interval is elapsed time, not CPU time; the residual is not pure OS delay. Selection lateness is independently observed, without asserting an OS cause.

## Decision and limits

The 8.8× component improvement did not resolve the source/calendar phase mismatch. Faster feature work is real in these tapes, but dispatch/compute optimization alone does not explain or fix the low READY coverage. Keep research status and investigate scheduling/source compatibility in a separately specified experiment under unchanged economic and timing requirements. Do not reinterpret the original 0/400 versus 2/400 READY counts, alter timestamps or claim that waiting for a later receipt was an action actually taken.

- Receipt-window feasibility is a retrospective necessary condition using validated logged receipts through the original latest finish. It is not an actual READY result, a future feature, or a recommended policy change.
- No feasible logged receipt after the guaranteed source horizon is censored rather than attributed to cadence. No data is imputed and no timing limit is moved.
- Observed receipt gaps include publisher cadence, network, receiver polling, producer work and host scheduling. Publisher timestamp differences do not identify exchange-to-receiver one-way latency.
- Dispatch-to-processing includes IPC, queue wait, worker deserialization, journaling and OS scheduling. Operation-interval overlap is measured elapsed time, not CPU time; the residual cannot be assigned exclusively to the OS or queue.
- Diagnostic partition priority is explicit; late-selection flags and source conditions overlap. The partition is an accounting classification, not mutually exclusive causal effects. Stage medians are not additive; per-record durations and cached-age totals are.
- Two short same-host runs remain unqualified for sustained operation, independent inference, cross-venue execution or trading profitability.
