# Original-source predecision model features

**Retrospective feature calculation only. No forecasts, new policy outcomes or live timing claims.**

| Original window | Calendar opportunities | Features available | Features missing | Model-input readiness |
|---|---|---|---|---|
| 2026-12-02 | 130 | 130 | 0 | BLOCKED: delivery times not recorded |
| 2026-12-03 | 130 | 130 | 0 | BLOCKED: delivery times not recorded |
| 2026-12-04 | 130 | 130 | 0 | BLOCKED: delivery times not recorded |

Local and leader midpoint momentum use the same fixed one-second window, ending one millisecond before decision. Local imbalance uses normalized OKX top-book BTC sizes. Targets are not admitted.

## Fixed endpoint examples

First and last scheduled opportunities per window, not selected by feature value. All rows remain in the CSV and witness files.

| Original window | Writer time ms | Local momentum bps | Local imbalance | Leader momentum bps | Feature state |
|---|---|---|---|---|---|
| 2026-12-02 | 16803000 | 0.000000 | -0.483872 | 0.000000 | AVAILABLE |
| 2026-12-02 | 16932000 | -1.677902 | 0.387565 | -1.342220 | AVAILABLE |
| 2026-12-03 | 235000 | 0.000000 | 0.792168 | 0.000000 | AVAILABLE |
| 2026-12-03 | 364000 | -1.701008 | -0.880563 | -1.717951 | AVAILABLE |
| 2026-12-04 | 317000 | 0.152395 | -0.770199 | 0.247653 | AVAILABLE |
| 2026-12-04 | 446000 | -0.305661 | -0.088622 | -0.783252 | AVAILABLE |

- Same three already-inspected closed-campaign archives and original 130-second calendars; 390 opportunities, not three full trading days or new independent observations.
- The fixed one-second lookback, one-millisecond receipt guard, two-second age ceilings and top-book imbalance definition are a new unregistered feature recipe. They are not the original model's spread feature or 100 ms leader lag; no old result is replaced.
- Feature values and availability depend only on selected predeadline quotes. No target, future quote, forecast, fill or outcome is used to exclude an opportunity. Valid future suffixes and missing later targets do not change a prefix feature row.
- The archive and metadata are sealed retrospective integrity checks, not online operational qualification. Whole-recording faults can block source loading. No future-extent check is used to decide feature availability; source completeness and feature eligibility are distinct.
- Quote availability is original single-writer admission, after callback receipt/enqueue. Freshness checks both callback and admission ages so queue delay cannot make an old received quote fresh again. Neither is an authenticated exchange-time or UTC-accuracy measurement.
- Selected raw segment hashes, line numbers, offsets, prices, normalized BTC sizes and exact nanoseconds are retained. Derived verification checks witness consistency and feature arithmetic only; original archive replay is required to prove quote selection and original-line membership.
- Actual feature computation and forecast delivery were not recorded. Their times remain null and this packet is deliberately not a ready-to-predict model FEATURES CSV. No timing row or model prediction is fabricated to bridge that gap.
- No models are fitted or scored, no policies selected, no alpha, fee-adjusted P&L, inference or new holdout is reported. The original closed campaign remains OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY.
- This closes a source-to-feature calculation gap only. Authenticated source clocks, witnessed model/feature delivery, untouched evaluation, target execution calibration and a qualified collection host remain open. No enrollment, advancement or deployment is authorized.
