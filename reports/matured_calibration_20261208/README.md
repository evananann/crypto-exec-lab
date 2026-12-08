# Can matured past errors improve the next forecast?

**Retrospective nominal-maturity replay. Decision: DO_NOT_DEPLOY.** Original benchmark failures remain closed; these are new experimental adaptive policies on the same inspected data.

All-control screen: 0/3 dates pass the descriptive point comparison. Failed dates: 2026-12-02, 2026-12-03, 2026-12-04. No policy is promoted.

The correction is the expanding median of previously admitted (target - original forecast) residuals. A label enters only when its original decision + horizon + 1ms is no later than the current decision. State resets each date. Startup predictions stay in the scored denominator. Actual label delivery and executable eligibility are not authenticated.

| Retained date | Policy | Points | MAE bps | Mean error bps |
|---|---|---:|---:|---:|
| 2026-12-02 | zero | 130 | 0.982956 | +0.246391 |
| 2026-12-02 | baseline | 130 | 0.999015 | +0.424106 |
| 2026-12-02 | candidate | 130 | 1.009088 | +0.420122 |
| 2026-12-02 | matured target median | 130 | 1.042427 | +0.186275 |
| 2026-12-02 | baseline residual median | 130 | 1.044181 | +0.306903 |
| 2026-12-02 | candidate residual median | 130 | 1.054120 | +0.310882 |
| 2026-12-03 | zero | 130 | 1.024563 | -0.164183 |
| 2026-12-03 | baseline | 130 | 1.120530 | -0.427597 |
| 2026-12-03 | candidate | 130 | 1.111496 | -0.428977 |
| 2026-12-03 | matured target median | 130 | 1.081152 | -0.039144 |
| 2026-12-03 | baseline residual median | 130 | 1.138715 | -0.114937 |
| 2026-12-03 | candidate residual median | 130 | 1.130803 | -0.119398 |
| 2026-12-04 | zero | 130 | 3.223192 | +1.122185 |
| 2026-12-04 | baseline | 130 | 6.650802 | +6.500847 |
| 2026-12-04 | candidate | 130 | 6.589971 | +6.485802 |
| 2026-12-04 | matured target median | 130 | 3.310759 | +0.485496 |
| 2026-12-04 | baseline residual median | 130 | 3.726073 | +2.351479 |
| 2026-12-04 | candidate residual median | 130 | 3.643481 | +2.286914 |

## Candidate residual correction versus all fixed controls

| Date | Control | MAE reduction bps (positive helps corrected candidate) |
|---|---|---:|
| 2026-12-02 | zero | -0.071163 |
| 2026-12-02 | baseline residual median | -0.009938 |
| 2026-12-02 | matured target median | -0.011693 |
| 2026-12-03 | zero | -0.106239 |
| 2026-12-03 | baseline residual median | +0.007912 |
| 2026-12-03 | matured target median | -0.049650 |
| 2026-12-04 | zero | -0.420289 |
| 2026-12-04 | baseline residual median | +0.082592 |
| 2026-12-04 | matured target median | -0.332723 |

2026-12-02: 6 startup points retained; 124 adaptive points; 124 labels admitted by the last decision.


2026-12-03: 6 startup points retained; 124 adaptive points; 124 labels admitted by the last decision.


2026-12-04: 6 startup points retained; 124 adaptive points; 124 labels admitted by the last decision.


All-date descriptive control screen passed: False. This is an exact point comparison, not an inferential admission or model promotion.

## Reproduction and limits

Each dated trace retains the full original calendar, nominal label availability, admitted-label count, corrections, all six predictions and target as exact rational strings. These audit CSVs are not fixed-holdout forecast-intake ledgers. Recompute them from the original released ledgers; no report-only metric input is accepted.

- Retrospective policy development on already-inspected December 2–4 recordings, motivated by prior forecast failures. No fresh observations, untouched holdout or independent replication.
- A historical label is admitted only when its declared decision time + target horizon + 1ms is no later than the current decision. This nominal availability contract is not authenticated label delivery or independent UTC accuracy.
- The source common eligibility set is retrospective and requires future target availability. Missing rows remain excluded for every policy; their absent forecasts are not reconstructed. The replay does not establish executable online eligibility.
- Corrections estimate an expanding median of past residuals against original unadjusted forecasts. They learn from matured evaluation-stream labels; base models are not refitted, but this is not a fixed held-out forecast comparison.
- All six policies, three dates and startup observations remain. State resets each session. No window, scale, candidate ranking or winner selection is performed; the same admitted labels feed both residual corrections and the adaptive target-median control.
- Exact rational replay arithmetic concerns retained decimal values. It does not remove source/measurement uncertainty. Forecast MAE is not execution utility, returns or trading profit.
- No inference or calibration-estimation uncertainty is computed. Overlapping targets and adaptive parameter estimation prevent these point results from establishing population advantage or deployment readiness.
- The original campaign stays closed at OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. Qualified acquisition, target execution evidence and genuinely new evaluation remain separate gates.
