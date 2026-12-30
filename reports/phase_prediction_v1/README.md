# Does receipt-phase alignment predict fresh recalibration gains?

**A fixed formula evaluated over 18 planned fresh sessions. Every original bucket, gap and missing slot retained.**

The fresh-session test is inconclusive under the frozen completeness/variation gate. Do not claim validated prediction or replace unavailable forecasts with zero. Retain the frozen control and keep recalibration experimental. The previous three-batch replication remains failed; no production or financial conclusion follows.

## Capture disposition and blocked primary evaluation

**9/18 sessions completed; 9/18 forecasts are available.** Unobserved decision slots per arm: **{'frozen': 10712, 'recalibrated': 10712}**; unobserved post slots per arm: **{'frozen': 5400, 'recalibrated': 5400}**. No missing forecast is replaced with zero and no available-case MAE is substituted for the primary screen.

The source notice below is retained exactly as captured. The original decoder and workers were not changed to admit it or reconnect again. Later handshake failures retain their exception classes; the tape does not record their HTTP status/reason, so no more specific cause is asserted.

| Session | Outcome | Parent failure | Captured source notice |
|---|---|---|---|
| 9 | RETAINED_FAILURE | ValueError | {"code": "64008", "event": "notice", "msg": "The connection will soon be closed for a service upgrade. Please reconnect."} |
| 10 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 11 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 12 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 13 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 14 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 15 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 16 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |
| 17 | CALIBRATION_OR_SETUP_FAILED | WebSocketBadStatusException | null |

Original replication wrapper status: **BLOCKED_EARLY_TERMINATION_ENVELOPE**. Its unchanged batch-envelope guard rejects a configured early termination whose planned deadline lies after batch completion. This failed original verification is not represented as a pass.

Failure-aware diagnostic accounting was added **after capture**. It invokes the exact original leaf replay for every batch, validates actual recorded receipt/worker/clock timestamps inside the real capture envelopes, and preserves the full future NOT_OBSERVED suffix. For complete sessions it still requires the entire planned interval inside the capture envelope. A partial session's future scheduled deadline is not mislabeled an observed timestamp. This supports an auditable failure publication only; it does not rescue the blocked experiment or change any freshness/deadline/calibration gate.

## What was frozen before capture

The predictor and protocol were committed before capture (`febab83`); runtime method hashes and the explicit parent plan were saved before the first session. All three batches were collected once without mid-collection outcome inspection, retries, tuning or extension. The original capture and both workers remain byte-identical; partial failure accounting is explicitly identified above as post-capture diagnostic work. Old nested plans retain their disclosed inherited prose; this new parent plan specifies the actual prediction test.

For each session, use only the original proposal’s two-second new-connection calibration prefix (last 16/minimum 8 admitted receipts). At each arm’s poll phase, score receipt ages strictly greater than zero and at most 20 ms. Multiply the difference in mean hits by the capped mean calibration update rate per 50 ms bucket. Before nominal activation the forecast is zero; afterwards it is this fixed difference per original bucket. Sum over **all 600 post slots**, including the outage/calibration/lead region. The comparator forecasts zero incremental READY throughout. No coefficient is fitted. Publication totals use stable `math.fsum` over the original weights across Python versions.

**Forecasts are reconstructed offline from the causal prefix. They were not written by a live prediction process.** No later receipt, observed feature completion, READY outcome, actual activation success or other fresh-session outcome enters the formula. Native admission and the proposal are independently replayed first. This is local pre-capture protocol evidence, not independently timestamped preregistration.

The score deliberately treats receipt opportunities as an optimistic proxy for READY. It assumes representative cadence and stable receipt phase; processing, queuing, start drift, depth and actual deadline feasibility are unmodeled. The rate is capped at one update per bucket during bursts. Receipt time never substitutes for actual completion in the measured outcome.

## Frozen scoring and fresh results

Support requires complete/equivalent data and forecasts in all 18 sessions, variation in both forecast and outcome ranks, positive average-tie Spearman correlation, and lower READY mean absolute error (MAE) than zero both pooled and separately in every fixed batch. Unavailable or invariant ranks are inconclusive. This is a descriptive engineering screen with no significance claim, fitted slope or policy-selection authority.

Predictive screen: **INCONCLUSIVE_INCOMPLETE**.

| Scope | Forecast MAE (READY slots) | Zero-gain MAE | MAE improvement | Rank correlation | Sign agreement (ties included) |
|---|---:|---:|---:|---:|---:|
| All 18: blocked by incomplete data | unavailable | unavailable | unavailable | unavailable | unavailable |

## Every session, without removing large gains

| Session | Batch | Outcome / forecast | Forecast READY difference | Observed READY difference | Receipt-opportunity difference | Forecast error |
|---|---:|---|---:|---:|---:|---:|
| 0 | 0 | COMPLETED / AVAILABLE | 0.000000 | -4 | -3 | 4.000000 |
| 1 | 0 | COMPLETED / AVAILABLE | 0.000000 | +14 | -4 | -14.000000 |
| 2 | 0 | COMPLETED / AVAILABLE | 0.000000 | -2 | 0 | 2.000000 |
| 3 | 0 | COMPLETED / AVAILABLE | 0.000000 | +4 | 3 | -4.000000 |
| 4 | 0 | COMPLETED / AVAILABLE | -17.542852 | -4 | -3 | -13.542852 |
| 5 | 0 | COMPLETED / AVAILABLE | 0.000000 | -2 | 0 | 2.000000 |
| 6 | 1 | COMPLETED / AVAILABLE | 0.000000 | +1 | -1 | -1.000000 |
| 7 | 1 | COMPLETED / AVAILABLE | 0.000000 | -4 | -2 | 4.000000 |
| 8 | 1 | COMPLETED / AVAILABLE | 16.753164 | +30 | 17 | -13.246836 |
| 9 | 1 | RETAINED_FAILURE / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 10 | 1 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 11 | 1 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 12 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 13 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 14 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 15 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 16 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |
| 17 | 2 | CALIBRATION_OR_SETUP_FAILED / UNAVAILABLE | unavailable | +0 | None | unavailable |

An incomplete session's observed READY difference does not estimate its unobserved decisions. NOT_OBSERVED remains a separate status in the full budget. No available-case pooled score is substituted for the blocked all-session predictive screen.

## Original execution gates and complete budgets

| Full post status / 10,800 per arm | Frozen | Recalibrated |
|---|---:|---:|
| MISSED_SLOT | 104 | 92 |
| NOT_OBSERVED | 5400 | 5400 |
| NO_VALID_FEATURE | 247 | 248 |
| READY | 2317 | 2350 |
| STALE_FEATURE | 2732 | 2710 |

All **21,600 buckets / 43,200 declared decision slots** remain, including all **10,800 post slots per arm**. Full per-bucket predictions, both statuses, scheduled timestamps and native receipt opportunities are preserved in `slot-audit.jsonl.gz`. Missing predictions stay unavailable and block the screen. Pre-period, outage, snapshot, calibration, lead, transition, stale, missed, fallback and unobserved slots cannot be removed.

Limits stay **50 ms original buckets, 5 ms actual start/finish deadline, 20 ms receipt age and 30 s metadata expiry**. One phase transition can have spacing strictly between 0 and 100 ms; other scheduled spacings stay 50 ms. The unchanged offline worker replay validates all causal controls, future-only activation, snapshots, book/features and actual decision timestamps. Both arms validate the proposal, so this does not estimate the cost of introducing calibration into a baseline that does no calibration work.

Completed sessions / reconnects / timely activations: **9 / 9 / 9**. Common computed frames / exact feature matches / noncommon: **5525 / 5525 / 0**. Metadata renewals: **27**; clock rows: **38**, periodic **18**, NTP available **0**.

Fresh READY consistency screen: **False** (0/3 batches). Pooled deadline non-worsening: **False**; all-batch deadline screen: **False**. These are separate from prediction performance. READY gains never offset deadline misses. The earlier failed replication remains failed and is not pooled into this test.

## Limits and research decision

The fresh-session test is inconclusive under the frozen completeness/variation gate. Do not claim validated prediction or replace unavailable forecasts with zero. Retain the frozen control and keep recalibration experimental. The previous three-batch replication remains failed; no production or financial conclusion follows.

Consecutive same-host sessions are not independent market regimes, multi-day validation or proof of transfer. Software receipt clocks do not locate transport or pre-callback delays. There is no hardware/NTP host qualification, financial holdout, economic P&L result, production deployment, account access or order submission. Fresh data are development-only engineering observations. The original diagnosis remains retrospective.

![Available forecast pairs; all missing sessions retained in the table](figures/prediction-vs-observed.svg)

```bash
uv run --frozen python -m research.marketdata.phase_prediction_report verify --out reports/phase_prediction_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_prediction*.py' -q
```

Checksums and code-owned bindings protect every source and publication artifact. Numeric outputs and uncompressed slot content are recomputed offline. SVG/gzip bytes are pinned rather than requiring identical Matplotlib/zlib output across platforms. The SVG embeds the recomputed plot-data digest.
