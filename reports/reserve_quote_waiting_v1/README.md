# Diagnosing misses and testing reserve-aware waiting

**Timing limits fixed; fresh three-policy controls; no orders or production promotion.**

## Development diagnosis: the earlier 4 ms trial

Every one of the earlier 1,600 decisions remains in prior-decisions.jsonl. Of the 150 bounded-wait misses:

| Observed interval category | Misses |
|---|---:|
| AFTER_FINAL_CHECK_CROSSES_DEADLINE | 12 |
| IN_FLIGHT_WORK_CROSSES_DEADLINE | 34 |
| LATE_AT_FIRST_CHECK | 9 |
| NO_NEW_FRAME_RESUME_AFTER_DEADLINE | 91 |
| POST_WORK_OR_RESUME_GAP | 4 |

These are priority interval categories, not exclusive causal effects. The old logs have no inbox call/return stamps, so the 91 no-new-frame late resumptions do not prove a particular timeout or OS mechanism. Thirty-four in-flight crossings also show why a wait cap cannot guarantee a hard finish deadline.

The candidate therefore targets 2 ms of awaiting, leaving 3 ms before the original +5 ms finish deadline. The 4 ms control leaves 1 ms. Six new ten-second legs, all launch-order permutations, balanced dispatch and the descriptive safety screen were fixed before the fresh capture. The 50 ms calendar, 5 ms actual-start/finish and 20 ms receipt-age gates remain unchanged.

## Every fresh leg

| Leg | First launched | Immediate READY / missed | 4 ms READY / missed | 2 ms READY / missed |
|---|---|---:|---:|---:|
| 0 | immediate | 1 / 1 | 0 / 31 | 1 / 0 |
| 1 | bounded_wait | 4 / 4 | 4 / 33 | 4 / 1 |
| 2 | reserve_wait | 85 / 1 | 86 / 20 | 86 / 2 |
| 3 | immediate | 4 / 4 | 4 / 34 | 4 / 8 |
| 4 | reserve_wait | 3 / 2 | 4 / 29 | 3 / 4 |
| 5 | bounded_wait | 1 / 1 | 0 / 50 | 0 / 1 |

| Pooled status over 1,200 common slots | Immediate | 4 ms | 2 ms |
|---|---:|---:|---:|
| MISSED_SLOT | 13 | 197 | 16 |
| NO_VALID_FEATURE | 146 | 123 | 148 |
| READY | 98 | 98 | 98 |
| STALE_FEATURE | 943 | 782 | 938 |

All 536/536 shared computed states match across all three workers. All 3,600 decisions are NO_ORDER. All six legs completed; no run was repeated for a favorable outcome.

Predefined descriptive deadline screen passed: **True**. It requires no more 2 ms misses than 4 ms in every leg and strictly fewer pooled. This is an engineering count screen, not statistical significance or a reliability guarantee. READY remains a separate endpoint and no post-hoc score weights are assigned.

The fresh totals are 13, 197 and 16 misses for immediate, 4 ms and 2 ms; all have 98 READY. Equal totals do not mean identical opportunities: pairwise READY and miss cells remain in result.json. The 2 ms candidate reduces misses relative to 4 ms on these tapes, but shows no pooled READY advantage over immediate. Do not compare the prior 150/800 count causally with fresh 197/1,200; source phase, workload and instrumentation differ.

## Newly measured inbox returns

| Policy | Timeout returns | Return offset p50 (ms) | Return offset p95 (ms) | Timeout returned past original deadline |
|---|---:|---:|---:|---:|
| immediate | 0 | — | — | 0 |
| bounded_wait | 1088 | 0.616494 | 1.091654 | 155 |
| reserve_wait | 1079 | 0.611058 | 1.078918 | 1 |

Timeout offset is observed return minus call time minus requested timeout. Signed early returns are retained; no clipping or imputation is applied. The interval includes call overhead, IPC polling and OS wakeup/return effects, and is not pure OS run-queue time. Wire returns are separately checked against common receipt, dispatch and processing start. Every recorded await operation links adjacent causal eligibility checks.

A smaller target supplies more headroom; it does not preempt in-flight work or guarantee the OS returns on time. Every actual overrun still fails the unchanged +5 ms gate. All features and eligibility rules are identical except the await target. Added call/return instrumentation applies to all three fresh controls; comparing against immediate and 4 ms on the same new inputs avoids a historical-data timing comparison.

Six launch-balanced runs share one host, CPU/OS/IPC and uncontrolled source phase. They are not independent financial samples or isolated-production causal proof. No bootstrap significance, trading P&L or fill probability is inferred. NTP availability is 0/12. No UTC, sustained-host, cross-venue or execution qualification is added.

Input bindings were made after inspection. The development evidence identity, plan and runtime method hashes were written before all fresh runs. Every input, failed slot, waiting variant and pairwise comparison remains.

The 2ms policy passes the predefined descriptive miss-reduction screen against 4ms waiting, but does not increase pooled READY over immediate polling. Retain immediate as the research reference and both waiting variants as unpromoted experiments. No production or financial policy is selected.
