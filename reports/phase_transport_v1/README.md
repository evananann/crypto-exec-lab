# Transport-aware receipt-phase prediction study

The frozen receipt-alignment proxy beats zero-gain MAE overall and in all three batches with positive rank agreement on these fresh sessions. This is descriptive support for the mechanism under the declared model assumptions. Retain the frozen control and keep recalibration experimental. The previous three-batch replication remains failed; no production or financial conclusion follows. Deadline non-worsening does not pass in every batch; pooled miss counts do not override that inconsistency.

**18/18 sessions completed.** All **21,600 buckets / 43,200 declared decision slots** and **10,800 post slots per policy** remain. Missing sessions and future gaps are never replaced or omitted.

## Frozen protocol and transport changes

The corrected source, transport policy and unchanged predictor were committed before this capture (`c643faf`). The root plan and runtime source hashes were written before the first session. Eighteen sessions were attempted once in three fixed batches, with no mid-collection READY inspection, gain-based tuning, replacements or outcome-driven extension. This is local pre-capture evidence, not an independently timestamped registration.

A strictly shaped OKX `notice` with code `64008` is routed outside the book decoder. At worker processing it clears the cached feature and invalidates the book; it never refreshes a quote or becomes a feature. A replacement physical connection needs a new snapshot. Both workers receive the same ordered controls and rotate dispatch order. A retired physical generation cannot overwrite the new book. Late initial-era recovery cannot restore a pre-cutover generation.

Each connection open has at most three attempts, 1s/2s backoff, and bounded numeric Retry-After support. Only the declared 429/5xx codes and transport timeout/connection errors retry. HTTP 401/403/404, long or unsupported Retry-After, and exhausted time budgets stop that open. No alternate host, proxy or authorization bypass is used. Logs contain only error class, HTTP status and whitelisted retry timing; response bodies, exception strings, cookies and credentials are excluded. Initial open has a 15s budget. In-window reconnects cannot start attempts past the existing source deadline.

At most two unplanned recoveries are allowed per session. The planned +30s cutover stays fixed. Neither outage recovery nor handshake backoff moves a bucket, extends the session, widens the age gate or grants extra calibration. If the selected planned-generation two-second prefix is interrupted, the proposal fails/falls back without a new fit. Transport exhaustion retains the original worker calendar and marks the trial incomplete. A failed initial setup leaves the full 1,200-slot unknown budget.

**Timing limits remain 50 ms original buckets, 5 ms actual start/finish deadline, 20 ms receipt age and 30 s metadata expiry.** The medoid/last-16/minimum-8 fit, 10 ms headroom and >=250 ms future activation lead are unchanged. One phase transition can have spacing in (0,100ms); other scheduled spacings are 50ms. Control-routing overhead is measured in both workers. These data do not isolate performance relative to the previous implementation.

## Frozen prediction and findings

Use the same receipt-only predictor as the previous trial: circular receipt-age alignment at each poll phase, multiplied by the capped calibration update rate per bucket. Forecast zero before nominal activation and the fixed difference afterwards, summed over every original post slot. The comparator forecasts zero incremental READY. No later receipt, completion, READY, realized activation success or other fresh-session outcome enters the forecast. Forecasts are reconstructed offline from the causal prefix; they were not written by a live predictor. Stable summation changes no input, weight or gate.

Support requires complete/equivalent records and forecasts in all eighteen sessions, rank variation and positive rank agreement, and lower READY MAE than zero both pooled and in every fixed batch. Missing data or invariant ranks are inconclusive. Receipt-fresh opportunity is a separate secondary target; it never substitutes for measured READY. Deadline non-worsening is reported separately and cannot be traded against READY gains.

Predictive screen: **DESCRIPTIVE_SUPPORT**.

| Scope | Forecast MAE | Zero-gain MAE | MAE improvement | Rank correlation | Sign agreement including ties |
|---|---:|---:|---:|---:|---:|
| All 18 | 11.954665 | 67.888889 | 55.934223 | 0.783768 | 7/18 |
| Batch 0 | 10.656070 | 71.166667 | 60.510597 | 0.845154 | 3/6 |
| Batch 1 | 2.927073 | 87.833333 | 84.906260 | 0.788893 | 3/6 |
| Batch 2 | 22.280853 | 44.666667 | 22.385813 | 0.695608 | 1/6 |

Secondary receipt-opportunity MAE: **9.954665**, zero baseline **67.444444**, rank **0.795466**. No available-case summary replaces a blocked primary evaluation.

## Every planned session

| Session | Batch | Outcome | Forecast READY difference | Observed READY difference | Receipt-opportunity difference |
|---|---:|---|---:|---:|---:|
| 0 | 0 | COMPLETED | 0.000000 | -1 | 0 |
| 1 | 0 | COMPLETED | 0.000000 | +4 | 2 |
| 2 | 0 | COMPLETED | 280.862665 | +260 | 262 |
| 3 | 0 | COMPLETED | 0.000000 | +0 | 0 |
| 4 | 0 | COMPLETED | 190.073754 | +157 | 165 |
| 5 | 0 | COMPLETED | 0.000000 | -5 | -1 |
| 6 | 1 | COMPLETED | 0.000000 | -1 | -1 |
| 7 | 1 | COMPLETED | 267.996490 | +256 | 260 |
| 8 | 1 | COMPLETED | 0.000000 | +2 | 1 |
| 9 | 1 | COMPLETED | 265.434052 | +267 | 267 |
| 10 | 1 | COMPLETED | 0.000000 | +0 | 0 |
| 11 | 1 | COMPLETED | 0.000000 | -1 | 0 |
| 12 | 2 | COMPLETED | 0.000000 | -2 | -2 |
| 13 | 2 | COMPLETED | 0.000000 | -2 | -2 |
| 14 | 2 | COMPLETED | 0.000000 | +8 | 0 |
| 15 | 2 | COMPLETED | 0.000000 | -2 | 0 |
| 16 | 2 | COMPLETED | 0.000000 | +4 | 1 |
| 17 | 2 | COMPLETED | 134.314880 | +250 | 250 |

An observed count in an incomplete session does not estimate its missing outcomes. Missing forecasts remain unavailable, with no available-case pooled score.

## Complete post budget and execution checks

| Status / 10,800 slots per arm | Frozen | Recalibrated |
|---|---:|---:|
| MISSED_SLOT | 107 | 102 |
| NO_VALID_FEATURE | 498 | 497 |
| READY | 3644 | 4838 |
| STALE_FEATURE | 6551 | 5363 |

Observed READY difference in the declared budget: **+1194**. Pooled deadline non-worsening: **True**; this is a descriptive count check, not a non-inferiority test or permission to ignore incomplete sessions.

Common computed frames / exact matches / noncommon: **10892 / 10892 / 0**. Source native admission, worker feature values, every candidate selection/status and causal proposal are recomputed from genuine recorded clocks. Handshake/lifecycle intervals bind generation changes. The exact transport control is observed identically in both worker journals, bounded by source lifecycle, handshake completion and dispatch clocks; a separate parent copy of the control timestamp is not claimed. All actual decision gates are replayed exactly.

| Batch | Complete comparison | Frozen post misses | Candidate post misses | Non-worsening |
|---|---|---:|---:|---|
| 0 | True | 40 | 44 | False |
| 1 | True | 33 | 32 | True |
| 2 | True | 34 | 26 | True |

Clock records: **72**; periodic: **36**; NTP available: **0**. These remain software diagnostics, with no qualified clock/host claim.

## Transport observations

Handshake attempts: **36**; retry attempts: **0**; HTTP failure-status counts: **{}**; upgrade recoveries attempted: **0**. Synthetic regression tests exercise upgrade invalidation, recovery, handshake retries, denial handling and all-slot replay. Live recovery is evidenced only when the recorded lifecycle actually contains that event; absence of a notice is not live validation of its recovery path.

## Retained engineering abort and scope

The earlier `de62b38` engineering capture was stopped after a code-review finding: planned cutover reserved the future connection ID, then DISCONNECT could retire that unestablished ID. No READY/model outcomes were inspected to make this decision. Its original raw files, plan, method hashes, original source and abort receipt remain under `engineering-abort/`, including unattempted/missing budget. It is mechanically invalid and excluded from the separately frozen corrected endpoint, without empirical performance claims. A regression test now covers that exact order.

The previous incomplete prediction trial and earlier failed replication remain unchanged and are not pooled into this endpoint. Consecutive same-host development sessions are dependent; software clocks are not hardware/NTP qualification. This is an engineering prediction test, not financial alpha, a financial holdout, economic P&L or production clearance. Recalibration remains experimental regardless of the descriptive screen. No account action or order is submitted.

The frozen receipt-alignment proxy beats zero-gain MAE overall and in all three batches with positive rank agreement on these fresh sessions. This is descriptive support for the mechanism under the declared model assumptions. Retain the frozen control and keep recalibration experimental. The previous three-batch replication remains failed; no production or financial conclusion follows. Deadline non-worsening does not pass in every batch; pooled miss counts do not override that inconsistency.

![Available forecast pairs; missing sessions remain in the table](figures/prediction-vs-observed.svg)

```bash
uv run --frozen python -m research.marketdata.phase_transport_report verify --out reports/phase_transport_v1
uv run --frozen python -m unittest discover -s tests -p 'test_*transport*.py' -q
```
