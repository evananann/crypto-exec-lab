# Execution validation decision

**INSUFFICIENT_EXECUTION_VALIDATION**

Post-hoc same-submitted-order sensitivity. Observed fills and submitted quantities stay fixed; these are not fills that would have occurred under alternative latency, not strategy P&L, empirical latency draws or calibrated tail probabilities. No delay is selected as optimal. Some hypothetical quote cutoffs occur after observed HTTP responses; these are retrospective comparisons, not pre-fill forecasts. Reanalysis adds zero independent observations.

| Assumed delay (ms) | Evaluable / submitted | Max absolute error (bps) | Max signed adverse error (bps) |
|---|---|---|---|
| 0 | 6 / 6 | 5.009338 | 0.108267 |
| 25 | 6 / 6 | 5.009338 | 0.108267 |
| 50 | 6 / 6 | 5.009338 | 0.108267 |
| 100 | 6 / 6 | 5.009338 | 0.108267 |
| 250 | 6 / 6 | 3.200990 | 0.000000 |
| 500 | 6 / 6 | 3.200990 | 0.000000 |

- Cash spot evidence does not validate BTC perpetual execution.
- One short, already-inspected batch supplies no untouched temporal validation.
- REST snapshots leave the book between observations unknown.
- Local HTTP round trips do not identify one-way wire arrival or matching-engine time.
- Successful fills alone cannot establish rejection, cancel-race, partial-fill or timeout probabilities.
