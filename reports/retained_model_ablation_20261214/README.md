# Retained-data model ablation

**Development only · DO_NOT_DEPLOY**

Fit on December 2 only; evaluate both fixed models on every December 3–4 opportunity. Already-inspected data: retrospective development, not an untouched holdout. Positive reduction means lower descriptive error.

| Evaluation session | N | Zero MAE (bps) | Local MAE (bps) | Cross-venue MAE (bps) | Reduction vs local (bps) | Reduction vs zero (bps) |
|---|---|---|---|---|---|---|
| 2026-12-03 | 130 | 1.024563347216 | 0.945285562507 | 0.950218775644 | -0.004933213137 | 0.074344571572 |
| 2026-12-04 | 130 | 3.223192046192 | 3.197511317024 | 3.183501106288 | 0.014010210736 | 0.039690939904 |
| Combined (descriptive) | 260 | 2.123877696704 | 2.071398439765 | 2.066859940966 | 0.004538498800 | 0.057017755738 |

Finding: `DESCRIPTIVE_BENCHMARK_FAILURE`. This is a descriptive comparison, not statistical significance or profitability.

- Retrospective development on the same three already-inspected 130-second calendars. All dates, including evaluation dates, were inspected before this recipe was introduced; chronological separation does not make them an untouched holdout.
- One fixed local ridge model and one fixed augmented ridge model are fitted on December 2 only. Both use identical training targets, intercept treatment, physical scaling and ridge=1; only the candidate adds Binance momentum. No parameter search, evaluation refit, clipping or favorable-date selection.
- The 130 training rows and 260 later-date evaluation rows are overlapping five-second labels on one-second grids. They are not independent trades, full trading days or independent replications. No p-values, confidence intervals, Sharpe, drawdown or population conclusion are supplied.
- Original source-feature witnesses and archived labels are verified through their parent artifacts. This report recomputes their derived arithmetic; proving raw-line membership and selection requires the separate original-archive CI replay.
- Original writer clocks reset by session. Date order defines the declared development split; no cross-session monotonic-clock comparison or independently authenticated UTC chronology is claimed. No historical model-ready, feature-delivery or forecast-delivery timestamps are invented.
- These forecasts are calculated offline now, not recovered live predictions. Model fitting and descriptive forecast errors do not establish fill quality or fee-adjusted profitability. No new-policy P&L is calculated from these inspected data.
- A descriptive win over local-only can coexist with losing to zero. Both comparisons and both evaluation sessions remain visible; neither a favorable mean nor this report can authorize advancement.
- The original campaign remains OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. This new, unregistered feature/model recipe does not replace its original models or verdict. Fresh evaluation, target execution calibration and a qualified collection host remain required.
