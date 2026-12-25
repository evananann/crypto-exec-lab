# Longer-run stability of frozen phase calibration

**Six fresh continuous one-minute runs; no rephasing; original timing gates and metadata TTL.**

## Design fixed before collection

Each leg has the same two-second warm-up, last-16 admitted receipt-phase medoid, fixed 10 ms headroom, minimum eight updates, 250 ms startup lead and phase controls as the earlier short experiment. The phase is frozen once for all sixty evaluation seconds. There is no segment reset of the book, feature cache, connection, phase or native sequence.

Three independent continuous workers observe a common source stream and 1,200 polls each, retaining all six launch-order permutations, dispatch rotation and predefined baseline dithers. Every policy polls once in each common 50 ms bucket; their actual scheduled timestamps differ. These are not paired identical-time economic opportunities. The unchanged decision method is called with a local slot index modulo 200; explicit global_slot and segment fields retain every calendar identity without resetting state.

The interval, actual start/finish deadline and receipt-age gates remain **50 ms / 5 ms / 20 ms**. The original metadata age budget remains **30 seconds**. A new continuous runner and bounded gzip journals apply symmetrically to all controls; historical short/long runtime comparisons are not causal effects.

Metadata GETs run separately from source reception every twenty seconds. Observed completion must precede worker application, all validated contract terms must be unchanged, and book/quote/feature timestamps cannot refresh. Changed terms invalidate the cache and abort the worker; missing required metadata eventually fails the original age gate. All GET attempts, including unused terminal results, are retained. No expiry budget is extended and the source connection is not restarted to renew metadata.

The plan/runtime hashes precede all six once-only captures. Input bindings were made after inspection. No outcome-driven retries, duration changes, rolling recalibration, headroom tuning or dropped slots are permitted.

## Entire legs

| Leg | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |
|---|---:|---:|---:|
| 0 | 13 / 3 | 28 / 9 | 541 / 2 |
| 1 | 13 / 14 | 531 / 24 | 552 / 13 |
| 2 | 23 / 9 | 520 / 11 | 520 / 6 |
| 3 | 32 / 9 | 509 / 9 | 509 / 8 |
| 4 | 534 / 11 | 24 / 8 | 536 / 12 |
| 5 | 16 / 10 | 502 / 9 | 514 / 5 |

| Status over 7,200 shared buckets | Unshifted | Fixed +25 ms | Calibrated |
|---|---:|---:|---:|
| MISSED_SLOT | 56 | 70 | 46 |
| READY | 631 | 2114 | 3172 |
| STALE_FEATURE | 6513 | 5016 | 3982 |

## Time segments pooled across the six legs

Each cell has a fixed denominator of 1,200. These time slices are dependent views of six runs, not 36 independent trials.

| Seconds since evaluation start | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |
|---|---:|---:|---:|
| 0–10 | 89 / 11 | 356 / 12 | 510 / 7 |
| 10–20 | 111 / 7 | 340 / 8 | 546 / 5 |
| 20–30 | 130 / 7 | 325 / 9 | 487 / 6 |
| 30–40 | 104 / 12 | 370 / 13 | 559 / 8 |
| 40–50 | 95 / 11 | 358 / 16 | 530 / 12 |
| 50–60 | 102 / 8 | 365 / 12 | 540 / 8 |

| First-to-last ten-second READY change | Count / 1,200 | Percentage points |
|---|---:|---:|
| unshifted | +13 | +1.0833 |
| fixed_shift | +9 | +0.7500 |
| calibrated | +30 | +2.5000 |

Predefined descriptive persistence screen passed: **True**. It requires complete/equivalent runs, calibrated pooled READY exceeding both controls in every one of the six time segments, and a full-run gain over unshifted in at least four legs. Every miss remains a separate endpoint; no utility weights, non-inferiority margin, bootstrap significance or stationarity claim is fitted after collection.

All 3711 shared computed book/feature states have 3711 exact matches. The full 21,600-decision budget remains. All actions are NO_ORDER. Original indexed compressed worker traces retain every actual start, completion, selection, quote age, global slot, segment and selected event.

## Receipt-phase drift and metadata

| Leg | Segment (s) | Admitted receipts | Signed medoid shift (ms) | Absolute residual p95 (ms) | Medoid outside 10 ms headroom |
|---|---|---:|---:|---:|---|
| 0 | 0–10 | 99 | -0.177891 | 19.849510 | False |
| 0 | 10–20 | 100 | +0.043671 | 1.793551 | False |
| 0 | 20–30 | 99 | -0.138160 | 19.469035 | False |
| 0 | 30–40 | 100 | -0.146142 | 4.367658 | False |
| 0 | 40–50 | 100 | -0.102283 | 17.251293 | False |
| 0 | 50–60 | 100 | -0.015871 | 17.792449 | False |
| 1 | 0–10 | 100 | +0.158559 | 7.969983 | False |
| 1 | 10–20 | 100 | +0.339689 | 4.686149 | False |
| 1 | 20–30 | 100 | +0.207532 | 19.268225 | False |
| 1 | 30–40 | 99 | +0.156235 | 4.555291 | False |
| 1 | 40–50 | 100 | +0.401151 | 14.589839 | False |
| 1 | 50–60 | 99 | -0.023035 | 9.557515 | False |
| 2 | 0–10 | 100 | +0.416242 | 16.585206 | False |
| 2 | 10–20 | 100 | +0.275618 | 19.923837 | False |
| 2 | 20–30 | 100 | +0.076916 | 15.133404 | False |
| 2 | 30–40 | 100 | +0.112787 | 13.826528 | False |
| 2 | 40–50 | 100 | +0.370548 | 15.940900 | False |
| 2 | 50–60 | 99 | +0.132517 | 18.445082 | False |
| 3 | 0–10 | 100 | +0.051596 | 14.966681 | False |
| 3 | 10–20 | 99 | +0.204655 | 16.750963 | False |
| 3 | 20–30 | 101 | +0.144341 | 17.562936 | False |
| 3 | 30–40 | 99 | +0.046388 | 16.647839 | False |
| 3 | 40–50 | 100 | +0.376458 | 7.485713 | False |
| 3 | 50–60 | 100 | -0.014163 | 7.345362 | False |
| 4 | 0–10 | 101 | -0.005164 | 24.020143 | False |
| 4 | 10–20 | 100 | -0.337214 | 1.152583 | False |
| 4 | 20–30 | 100 | -0.265349 | 14.122462 | False |
| 4 | 30–40 | 100 | -0.304827 | 2.286942 | False |
| 4 | 40–50 | 100 | -0.346674 | 23.088768 | False |
| 4 | 50–60 | 97 | -0.447025 | 20.953909 | False |
| 5 | 0–10 | 100 | +0.238428 | 19.110713 | False |
| 5 | 10–20 | 99 | -0.235621 | 15.159284 | False |
| 5 | 20–30 | 99 | -0.106146 | 18.747053 | False |
| 5 | 30–40 | 100 | +0.062291 | 3.333636 | False |
| 5 | 40–50 | 100 | -0.025321 | 15.869368 | False |
| 5 | 50–60 | 100 | +0.352149 | 17.360373 | False |

The diagnostic observes 36 segment medoids; 0 exceed the fixed 10 ms planning headroom. This retrospective phase analysis never changes a schedule. Signed displacement is circular modulo 50 ms in [-25 ms,25 ms); it is neither cumulative clock drift nor one-way network latency. Medoids can hide tail jitter; actual READY and missed decisions remain authoritative.

Metadata attempts retained: 18; used in the common worker stream: 18. Every raw response, observed availability, dispatch and worker application is replayed, preserving the 30 s expiry limit. Renewals preserve the current book and cannot supply a newly received quote or repair a stale feature.

## Clock-replay correction

All original start/periodic/end samples are retained and checked. The frozen collector completed six captures, then its original CLI post-capture replay failed because it assumed only two clock records. capture-cli.json retains that outcome. A separately versioned offline auditor corrects only clock-row validation/counting; frozen capture code, data, phases, deadlines and all other reconstruction checks remain. No capture was rerun or sample cropped.

## Conclusion and limits

The predefined descriptive persistence screen passes on these six one-minute runs. This is conditional engineering evidence only; preserve all controls and repeat on a qualified host before any promotion.

Six one-minute same-host runs are longer engineering observations, not multi-day host qualification, independent statistical samples or production reliability evidence. Source phase/jitter and shared CPU/OS/IPC effects are uncontrolled. Software compression/control instrumentation changed for all new policies, so old short-run totals are not a causal before/after control. Native cadence and clock diagnostics remain limitations.

NTP availability: 0/24. No UTC, always-on host, cross-venue timing, financial holdout, forecast utility, fills or economic edge is qualified. No production policy is selected.
