# Why are phase-recalibration gains concentrated?

**Retrospective diagnosis of all eighteen original sessions. No new captures, tuned thresholds, omitted slots or changed policies.**

## Scope and the unchanged finding

The original three-batch comparison remains unchanged: 4,565 → 4,869 READY / 10,800 post-reconnect slots per arm, with 146 → 117 deadline misses. Only two of three batches pass the original consistency rule. Session 15 contributes +202 and session 16 +57 of the net +304. This diagnosis explains recorded mechanics; it is not an independent confirmation, financial holdout or license to filter those sessions into a new strategy.

All 21,600 paired buckets / 43,200 decisions are reconciled to the original source-bound publication. The 50 ms bucket grid, 5 ms actual start/finish deadline, 20 ms receipt-age gate, 30 s metadata expiry, reconnect boundary and one allowed phase update remain fixed. All 10,800 post slots include outage, snapshot, calibration, activation lead, transition, stale and missed opportunities. The original failed replication decision is preserved.

## Exact full-post timing account

Each stage uses the policy's own recorded timestamp and the same complete bucket population. Receipt freshness is a necessary input-only condition: native admission is reconstructed at receipt using genuinely available unchanged metadata and connection retirement. It never computes feature values or substitutes receipt for actual feature-completion time. Recorded-completion screens use actual worker history; no faster worker or retimed execution is simulated.

| Stage / 10,800 post slots | Frozen | Recalibrated | Difference |
|---|---:|---:|---:|
| receipt_scheduled | 4686 | 4950 | +264 |
| cache_scheduled | 4262 | 4754 | +492 |
| cache_started | 4632 | 4911 | +279 |
| candidate_finished | 4630 | 4910 | +280 |
| depth_qualified | 4630 | 4910 | +280 |
| ready | 4565 | 4869 | +304 |

| Ordered accounting term | Contribution to READY difference |
|---|---:|
| scheduled_receipt_opportunity | +264 |
| recorded_completion_gap | +228 |
| start_clock_drift | -213 |
| decision_age_erosion | +1 |
| depth_qualification | +0 |
| deadline_qualification | +24 |
| **Sum** | **+304** |

The terms telescope exactly, but their ordering matters. Scheduled completion gaps and actual start-clock drift can offset: a delayed start may catch a feature completed after the nominal schedule, yet still remain inside the original 5 ms gate. Calling either large intermediate term an independent causal benefit would be misleading. The final deadline term counts otherwise-eligible READY opportunities lost to lateness; it is not the count of every MISSED_SLOT, which can also lack a fresh feature.

![Ordered full-post accounting](figures/gain-accounting.svg)

## All sessions: phase placement and source cadence

A phase update's magnitude alone does not predict benefit. Its direction, the existing phase's position relative to actual incoming receipts, timing variability and already-available completion headroom all matter. The full table retains winners, losers and ties; the two plot labels are a retrospective rank annotation, not a selected denominator or predictive threshold.

| Session | Signed phase update (ms) | Post receipt-gap p50 (ms) | Frozen / candidate receipt-fresh slots | Frozen / candidate READY | READY gain |
|---|---:|---:|---:|---:|---:|
| 0 | -4.240272 | 100.041009 | 277 / 274 | 276 / 269 | -7 |
| 1 | 0.278000 | 100.005390 | 280 / 280 | 273 / 272 | -1 |
| 2 | 5.140862 | 99.961659 | 270 / 277 | 254 / 272 | +18 |
| 3 | 1.001226 | 99.968151 | 287 / 287 | 281 / 281 | +0 |
| 4 | 4.655601 | 100.006547 | 281 / 283 | 279 / 279 | +0 |
| 5 | 1.191785 | 99.993633 | 284 / 284 | 275 / 279 | +4 |
| 6 | -3.362573 | 100.012597 | 284 / 283 | 281 / 279 | -2 |
| 7 | -7.949698 | 99.971416 | 285 / 285 | 276 / 284 | +8 |
| 8 | 5.526932 | 99.955464 | 275 / 279 | 262 / 275 | +13 |
| 9 | 1.004942 | 100.022065 | 274 / 274 | 268 / 268 | +0 |
| 10 | 0.012273 | 99.971131 | 281 / 281 | 278 / 280 | +2 |
| 11 | 4.054388 | 99.918029 | 273 / 274 | 270 / 274 | +4 |
| 12 | -0.217477 | 99.898162 | 278 / 278 | 274 / 271 | -3 |
| 13 | 3.894704 | 99.972469 | 279 / 284 | 275 / 278 | +3 |
| 14 | 3.543204 | 99.914917 | 285 / 286 | 274 / 281 | +7 |
| 15 | 12.974052 | 99.886828 | 5 / 210 | 4 / 206 | +202 |
| 16 | 7.812774 | 99.954632 | 215 / 258 | 200 / 257 | +57 |
| 17 | 0.132348 | 99.947760 | 273 / 273 | 265 / 264 | -1 |

![All-session phase and coverage diagnosis](figures/phase-vs-coverage.svg)

Interarrival quantiles describe adjacent observed native-admitted post-reconnect book receipts, including bursts and stalls; the initial no-book interval is reported separately as planned-cutover → new-snapshot receipt. Neither conditional statistic replaces the full-slot denominator. A missing source/candidate age stays missing in its auxiliary distribution, with the missing count exposed; it is never imputed fresh.

## Outage, calibration and activation remain inside the result

| Region | Buckets per arm | READY difference |
|---|---:|---:|
| pre | 10800 | -9 |
| gap_calibration_lead | 1141 | -2 |
| post_activation | 9659 | +306 |
| post | 10800 | +304 |

Post is the sum of gap/calibration/lead and post-activation buckets. The latter is only a supplementary region; it does not replace the all-gap primary endpoint. Before activation both arms have the same scheduled phase. Residual pre-activation and pre-reconnect differences expose worker/scheduling variation even with identical schedules.

## Queueing, computation and scheduling: observed, not invented

Every cached candidate's age at finish is split exactly into receipt→dispatch, dispatch→worker, decode/book work, feature work, completed-cache wait and decision service. Packet latency distributions in result.json distinguish snapshots and updates and count each computed packet once. The decision distributions retain missing candidate mass. Producer delay excludes unobserved exchange→host transport; receipt is a software/library observation, not a hardware timestamp.

For every decision, disjoint recorded wire, metadata, phase-validation and cutover operations intersecting scheduled→actual-start time are measured. The remaining start wait contains loop, journaling, inbox/queue and OS time; the logs do not identify pure OS scheduling or queue residence separately. These components plus decision service equal finish lateness exactly.

| Post MISSED_SLOT delay exposure (ms) | Frozen | Recalibrated |
|---|---:|---:|
| wire_ns | 680.319726 | 601.889028 |
| metadata_ns | 0.000000 | 0.000000 |
| calibration_ns | 213.913114 | 300.140550 |
| cutover_ns | 0.057762 | 0.000000 |
| unattributed_start_wait_ns | 1422.429888 | 1235.476042 |
| decision_service_ns | 41.703281 | 21.124131 |

These are summed per-slot delay exposures, not CPU utilization or elapsed service totals: overlapping lateness windows can count the same operation for more than one delayed slot. No quote, feature or decision timestamp is refreshed. Missing/unobserved or unreconciled decisions block this diagnosis instead of being dropped.

## Interpretation and research decision

Session 15: the circular phase update is +12.974052 ms. The frozen poll is -2.974052 ms relative to the fitted new receipt-phase medoid; the recalibrated target adds the unchanged 10 ms headroom. Scheduled receipt-fresh counts are 5 → 210; completion-qualified scheduled cache counts 4 → 196; timing-eligible cache at actual start 5 → 209; final READY 4 → 206. Observed post-update receipt→feature p95 is 11.354532 → 12.032732 ms. These are stored clocks, not a faster-computation counterfactual.

Session 16: the circular phase update is +7.812774 ms. The frozen poll is +2.187226 ms relative to the fitted new receipt-phase medoid; the recalibrated target adds the unchanged 10 ms headroom. Scheduled receipt-fresh counts are 215 → 258; completion-qualified scheduled cache counts 87 → 242; timing-eligible cache at actual start 208 → 258; final READY 200 → 257. Observed post-update receipt→feature p95 is 9.765286 → 9.041929 ms. These are stored clocks, not a faster-computation counterfactual.

The two leading gain sessions [15, 16] supply 259 of the net 304 READY gain and 248 of the 264 additional scheduled receipt-fresh opportunities. Across all sessions, the large recorded-completion term (+228) and start-clock drift (-213) combine to only +15. Their cancellation is why scheduled cache availability alone would overstate realized benefit.

The tapes identify relative receipt/schedule alignment, not whether a phase change originated in exchange batching, network transport, WebSocket buffering or scheduling before the callback. No NIC/kernel/exchange transport clock is available. Receipt opportunity is not an executable fill or independent forecast advantage.

Read the exact accounting and all-session table together. A large gain associated with new receipt opportunities is evidence of schedule alignment in this recorded trace, not proof of faster decoding, an independent causal effect or profitable information. Signed phase changes need not translate to new receipt opportunities; quote cadence, phase placement and processing completion interact. The intermediate completion and start-drift terms must be considered together.

Keep the frozen control and leave recalibration experimental. The original three-batch consistency screen remains failed. No threshold, subset, delay limit or policy is selected from this retrospective diagnosis. A proposed condition-dependent update would require a separate frozen experiment on new data. These software-clock, same-host, preannounced-reconnect observations do not qualify a production host, unannounced outage response or financial edge.

## Reproduce

```bash
uv run --frozen python -m research.marketdata.phase_concentration_report verify --out reports/phase_concentration_v1
```

Verification first reproduces the bound original 18-session report with no network calls needed, then reconciles every decision and accounting identity. Numeric outputs and uncompressed audit content are reproduced exactly. Stored SVG/gzip artifacts are pinned to code-owned bindings and to the recomputed plot-data hash; verification does not depend on identical renderer/compressor versions. Plot regeneration is optional with `render --out NEW_DIRECTORY` and does not mutate the authoritative publication.
