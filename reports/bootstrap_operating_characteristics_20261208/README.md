# How does the actual bootstrap screen behave under known synthetic truths?

**Synthetic method diagnostic. No market validation or block-size qualification.** All twelve cells and all trials remain. Brackets are pointwise 95% Wilson Monte Carlo intervals, not market confidence intervals.

Targets are ±1 bps. The baseline always predicts −0.5 bps, candidate +0.5 bps and zero predicts zero. True MAE gains are (2p−1) against baseline and (2p−1)/2 against zero. At p=0.5 both null means are exactly zero; at p=0.65 gains are 0.30 and 0.15 bps. The target chain starts in its stationary distribution and retains its prior value with probability ρ, otherwise refreshing a Bernoulli(p) sign.

![Known-null false claims and interval coverage](operating-characteristics.svg)

| p | Persistence | Block ms | Blocks | Issued / trials | Any false positive claim under null | Both-control screen clears | Conditional simultaneous coverage when issued |
|---|---|---:|---:|---:|---|---|---|
| 0.5 | 0.0 | 1000 | 120 | 100/100 | 0/100 = 0.000 [0.000, 0.037] | 0/100 = 0.000 [0.000, 0.037] | 99/100 = 0.990 [0.946, 0.998] |
| 0.5 | 0.0 | 3000 | 40 | 100/100 | 1/100 = 0.010 [0.002, 0.054] | 1/100 = 0.010 [0.002, 0.054] | 97/100 = 0.970 [0.915, 0.990] |
| 0.5 | 0.0 | 6000 | 20 | 100/100 | 3/100 = 0.030 [0.010, 0.085] | 3/100 = 0.030 [0.010, 0.085] | 95/100 = 0.950 [0.888, 0.978] |
| 0.5 | 0.8 | 1000 | 120 | 100/100 | 25/100 = 0.250 [0.175, 0.343] | 25/100 = 0.250 [0.175, 0.343] | 51/100 = 0.510 [0.413, 0.606] |
| 0.5 | 0.8 | 3000 | 40 | 100/100 | 18/100 = 0.180 [0.117, 0.267] | 18/100 = 0.180 [0.117, 0.267] | 66/100 = 0.660 [0.563, 0.745] |
| 0.5 | 0.8 | 6000 | 20 | 100/100 | 11/100 = 0.110 [0.063, 0.186] | 11/100 = 0.110 [0.063, 0.186] | 80/100 = 0.800 [0.711, 0.867] |
| 0.65 | 0.0 | 1000 | 120 | 100/100 | Not applicable | 92/100 = 0.920 [0.850, 0.959] | 96/100 = 0.960 [0.902, 0.984] |
| 0.65 | 0.0 | 3000 | 40 | 100/100 | Not applicable | 91/100 = 0.910 [0.838, 0.952] | 96/100 = 0.960 [0.902, 0.984] |
| 0.65 | 0.0 | 6000 | 20 | 100/100 | Not applicable | 92/100 = 0.920 [0.850, 0.959] | 95/100 = 0.950 [0.888, 0.978] |
| 0.65 | 0.8 | 1000 | 120 | 100/100 | Not applicable | 65/100 = 0.650 [0.553, 0.736] | 46/100 = 0.460 [0.366, 0.557] |
| 0.65 | 0.8 | 3000 | 40 | 100/100 | Not applicable | 48/100 = 0.480 [0.385, 0.577] | 70/100 = 0.700 [0.604, 0.781] |
| 0.65 | 0.8 | 6000 | 20 | 100/100 | Not applicable | 40/100 = 0.400 [0.309, 0.498] | 83/100 = 0.830 [0.745, 0.891] |

The JSON also reports issued-and-covered frequency over all trials and every no-interval status. The trace CSV retains all 1,200 scenario/trial decisions, source CSV hashes, seeds, means and both intervals. Common innovations pair cells; do not pool their rates.

## Research decision

Keep the original intervals exploratory. A reporting floor is not evidence that chosen blocks remove dependence. Do not choose a block size from this diagnostic or substitute these synthetic rates for a new-data design and justified dependence analysis. No forecast or study is advanced.

## Limits

- Synthetic method diagnostic, not market evidence, cross-venue alpha, execution validation, independent holdout evaluation or a power guarantee for real observations.
- Targets are stationary binary refresh chains with known marginal probability and persistence. Baseline and candidate forecasts are constants, so every forecast is available before its label. This stylized process is not a fitted trading model.
- The null case gives both controls zero true expected MAE reduction; the alternative gives positive reductions. Persistent targets deliberately challenge the independent-block approximation. A failure under that stress is not proof of an implementation bug.
- The paired gain series against the two controls are exactly proportional in this construction. This exercises the two-control code path, not calibration across diverse candidates or arbitrary cross-comparison dependence.
- All twelve fixed cells and every trial remain. Neither a block length nor a candidate is selected or qualified. Common random numbers pair cells; their estimates must not be treated as independent replications or pooled observations.
- Each rate has a pointwise 95% Wilson Monte Carlo interval across independent seeded synthetic trials within that cell. These intervals describe simulation sampling precision, not market uncertainty or simultaneous coverage across the diagnostic grid.
- No-interval trials stay in screen/false-claim denominators. Issued-and-covered frequency uses all trials; interval coverage conditional on issuance has its own explicit denominator. Missing intervals are never counted as covered.
- The fixed 500 bootstrap draws are the existing supported reporting minimum, not proof of tail accuracy. The 20-block floor does not establish independence, coverage or power.
- The experiment exercises unchanged CSV validation, descriptive loss evaluation and the actual benchmark assessment/paired bootstrap. It does not run or enroll a market campaign, authenticate source timing or validate the normal-model design planner.
- All original publications and closed campaign verdicts remain unchanged. New market observations: zero; research advancement and deployment remain unauthorized.
