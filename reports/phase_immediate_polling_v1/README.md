# Causal phase calibration under immediate polling

**Fresh same-stream controls; unchanged immediate worker and timing limits; no orders.**

## Question and design

Does choosing the polling phase from earlier admitted receipt times improve READY coverage, without waiting at a decision or relaxing a gate? Earlier fixed-limit diagnosis identified source/calendar phase mismatch, and reducing awaiting from 4 ms to 2 ms added no pooled READY over immediate polling. This is a new scheduling experiment; old findings are unchanged.

The plan and runtime source hashes preceded six fresh legs. Every leg retains a fixed two-second warm-up followed by a ten-second evaluation window and 200 polls per policy. The last sixteen admitted APPLIED receipt phases before the warm-up cutoff determine a circular L1 medoid (numeric tie-break); fixed 10 ms processing headroom gives a target phase. A minimum of eight updates is required. Missing calibration fails visibly rather than substituting a guessed phase. No evaluation prices, statuses or future messages enter calibration.

Before evaluation, the phase is frozen. A 250 ms startup lead and six predefined baseline dithers admit the buffered warm-up stream to three independent copies of the unchanged fast immediate worker. Controls are the unshifted calendar and a fixed +25 ms shift. All launch-order permutations and rotating dispatch are retained. All use the original 50 ms cadence, +5 ms actual start/finish deadline and 20 ms receipt-age limit.

**Fairness unit: a shared 50 ms bucket, not an identical timestamp.** Each policy polls once inside each of the same 200 buckets, with the same input stream, features and elapsed observation window. Phase is the intentional treatment. These are not identical-time economic opportunities and bucket pair cells are not paired trading returns. No historical slot is shifted or relabeled. Actual source receipt, completion and selection times remain authoritative.

## All fresh results

| Leg | First launched | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |
|---|---|---:|---:|---:|
| 0 | unshifted | 0 / 0 | 99 / 0 | 99 / 0 |
| 1 | fixed_shift | 100 / 0 | 0 / 3 | 99 / 1 |
| 2 | calibrated | 2 / 0 | 0 / 1 | 95 / 0 |
| 3 | unshifted | 1 / 4 | 79 / 2 | 96 / 0 |
| 4 | calibrated | 72 / 1 | 6 / 4 | 71 / 3 |
| 5 | fixed_shift | 81 / 2 | 6 / 0 | 83 / 0 |

| Status over 1,200 buckets | Unshifted | Fixed +25 ms | Calibrated |
|---|---:|---:|---:|
| MISSED_SLOT | 7 | 10 | 4 |
| READY | 256 | 190 | 543 |
| STALE_FEATURE | 937 | 1000 | 653 |

All 717 shared computed states have 717 exact feature matches. The complete 3,600-decision budget, all stale/missing/missed slots and every launch order remain. All decisions submit NO_ORDER. Bucket cross-tabs, actual timestamps and selected event identities are retained in result.json and bucket-comparisons.jsonl.

Predefined descriptive coverage screen passed: **True**. It requires calibrated pooled READY to exceed both controls and a gain over unshifted in at least four of six legs, with complete runs and exact shared feature states. Misses are reported separately: this screen assigns no utility trade-off or production permission.

## Frozen calibration

| Leg | Admitted warm-up updates | Selected | Unshifted offset (ms) | Fixed offset (ms) | Calibrated offset (ms) |
|---|---:|---:|---:|---:|---:|
| 0 | 17 | 16 | 0.000000 | 25.000000 | 27.794243 |
| 1 | 17 | 16 | 0.000000 | 25.000000 | 47.161027 |
| 2 | 17 | 16 | 0.000000 | 25.000000 | 37.957024 |
| 3 | 17 | 16 | 0.000000 | 25.000000 | 33.667819 |
| 4 | 16 | 16 | 0.000000 | 25.000000 | 48.787828 |
| 5 | 18 | 16 | 0.000000 | 25.000000 | 5.013980 |

Admission replay uses native validation only to identify APPLIED warm-up messages. It does not compute counterfactual earlier feature availability. The exact received phases and strict cutoff are retained in calibration-updates.jsonl. Runtime feature completion in all three real workers is independently measured and replayed against the original raw frames. The warm-up stream is buffered before fanout equally for all workers; all-packet latency summaries include that intentional buffer. Evaluation-receipt latency summaries are separate.

## Limits and decision

These six short runs share host CPU/OS/IPC and uncontrolled source jitter. Calibration is causal and chronological, but the design does not identify isolated-production causality or statistical significance. At native 100 ms publication cadence, a 50 ms polling grid need not have a fresh update in every bucket. The calibrated phase is a forecast of receipt timing, not a freshness guarantee. Late or stale actual decisions still fail unchanged gates.

The warm-up, startup lead and calendar origins differ from prior studies; historical READY rates are not a causal before/after comparison. All contemporaneous controls and per-leg results remain, including unfavorable legs. No result-driven retries, headroom sweeps, post-evaluation rephasing or discarded slots are permitted. Input bindings were created after inspection; the plan and runtime method hashes were saved before capture.

NTP availability: 0/12. No UTC, always-on host, cross-venue delivery, financial holdout, forecast utility, maker fills or economic edge is qualified.

Retain unshifted immediate polling as the existing research reference and preserve the calibrated/fixed-shift calendars as measured experimental policies. Coverage alone is not production, host, forecast or economic qualification. No production policy is selected.
