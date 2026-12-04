# Closed-campaign forecast loss diagnosis

Separate post-outcome loss descriptions on the closed campaign; no pooling, causal regime attribution, fitted correction or new hypothesis test.

## 2026-12-02

Original verdict: **OBSERVED_BENCHMARK_FAILURE**; coverage 130/130.

| Model | Mean forecast (bps) | Mean error (bps) | MAE | MSE | Forecast squared size | Twice alignment |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 0.177716 | 0.424106 | 0.999015 | 1.774603 | 0.103816 | 0.028791 |
| candidate | 0.173731 | 0.420122 | 1.009088 | 1.837137 | 0.132320 | -0.005239 |
| zero | 0.000000 | 0.246391 | 0.982956 | 1.699578 | 0.000000 | 0.000000 |

Candidate MAE excess versus zero, partitioned over **all** eligible points:

| Category | Points | Contribution (bps/opportunity) |
|---|---:|---:|
| zero_forecast | 0 | +0.000000 |
| zero_target_nonzero_forecast | 15 | +0.033358 |
| opposite_direction | 50 | +0.094703 |
| same_direction_overshoot | 2 | +0.003224 |
| same_direction_other | 63 | -0.105154 |
## 2026-12-03

Original verdict: **OBSERVED_BENCHMARK_FAILURE**; coverage 130/130.

| Model | Mean forecast (bps) | Mean error (bps) | MAE | MSE | Forecast squared size | Twice alignment |
|---|---:|---:|---:|---:|---:|---:|
| baseline | -0.263414 | -0.427597 | 1.120530 | 2.101889 | 0.157323 | 0.073196 |
| candidate | -0.264794 | -0.428977 | 1.111496 | 2.082909 | 0.164406 | 0.099261 |
| zero | 0.000000 | -0.164183 | 1.024563 | 2.017763 | 0.000000 | 0.000000 |

Candidate MAE excess versus zero, partitioned over **all** eligible points:

| Category | Points | Contribution (bps/opportunity) |
|---|---:|---:|
| zero_forecast | 0 | +0.000000 |
| zero_target_nonzero_forecast | 19 | +0.018284 |
| opposite_direction | 60 | +0.166304 |
| same_direction_overshoot | 3 | +0.000618 |
| same_direction_other | 48 | -0.098273 |
## 2026-12-04

Original verdict: **OBSERVED_BENCHMARK_FAILURE**; coverage 130/130.

| Model | Mean forecast (bps) | Mean error (bps) | MAE | MSE | Forecast squared size | Twice alignment |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 5.378663 | 6.500847 | 6.650802 | 60.911743 | 34.723732 | -8.876644 |
| candidate | 5.363617 | 6.485802 | 6.589971 | 60.023280 | 34.116502 | -8.595411 |
| zero | 0.000000 | 1.122185 | 3.223192 | 17.311368 | 0.000000 | 0.000000 |

Candidate MAE excess versus zero, partitioned over **all** eligible points:

| Category | Points | Contribution (bps/opportunity) |
|---|---:|---:|
| zero_forecast | 0 | +0.000000 |
| zero_target_nonzero_forecast | 1 | +0.050380 |
| opposite_direction | 68 | +2.826068 |
| same_direction_overshoot | 38 | +0.909587 |
| same_direction_other | 23 | -0.419256 |

MAE excess contributions sum to candidate MAE minus zero MAE. Same-direction overshoot means |forecast| > 2|target|, the exact point where a correctly signed forecast becomes worse than zero under absolute loss; it is not a tuned trading threshold. Same-direction-other includes improvement and boundary ties. No eligible point is discarded.

MSE = E[y²] + E[f²] − 2E[fy]; raw second moments are in bps², not centered covariance. Positive excess means worse loss. Directional counts exclude zero forecasts/targets and do not establish net economic value. These identities describe errors, not the cause of market changes.

- Post-outcome descriptive attribution on already inspected data; no new observations or independent replication.
- The exact MSE identity does not decompose MAE, the frozen campaign's primary loss. No test or campaign verdict is changed.
- Cross-moments and directional hit rates are sample summaries, not proof of predictive skill, miscalibration or a profitable trade.
- No fitted calibration slope, optimal shrinkage, threshold search, model ranking, pooling or deployment is performed.
