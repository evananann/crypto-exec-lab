# Five-comparison bootstrap operating characteristics

**Synthetic method validation experiment; no market edge or coverage qualification.**

| Scenario | Persistence | Block seconds | Any false claim | All-five screen | Joint coverage when all issued | No full interval family |
|---|---:|---:|---|---|---|---:|
| global_null | 0 | 10 | 5/100 | 0/100 | 93/100 | 0 |
| global_null | 0 | 30 | 7/100 | 0/100 | 90/100 | 0 |
| global_null | 0 | 60 | 8/100 | 0/100 | 88/100 | 0 |
| global_null | 0.8 | 10 | 60/100 | 0/100 | 15/100 | 0 |
| global_null | 0.8 | 30 | 36/100 | 0/100 | 33/100 | 0 |
| global_null | 0.8 | 60 | 24/100 | 0/100 | 55/100 | 0 |
| partial_null | 0 | 10 | 0/100 | 0/100 | 93/100 | 0 |
| partial_null | 0 | 30 | 0/100 | 0/100 | 90/100 | 0 |
| partial_null | 0 | 60 | 1/100 | 0/100 | 89/100 | 0 |
| partial_null | 0.8 | 10 | 15/100 | 4/100 | 15/100 | 0 |
| partial_null | 0.8 | 30 | 9/100 | 2/100 | 32/100 | 0 |
| partial_null | 0.8 | 60 | 6/100 | 1/100 | 55/100 | 0 |
| positive | 0 | 10 | N/A | 84/100 | 93/100 | 0 |
| positive | 0 | 30 | N/A | 87/100 | 90/100 | 0 |
| positive | 0 | 60 | N/A | 86/100 | 90/100 | 0 |
| positive | 0.8 | 10 | N/A | 35/100 | 15/100 | 0 |
| positive | 0.8 | 30 | N/A | 14/100 | 32/100 | 0 |
| positive | 0.8 | 60 | N/A | 3/100 | 55/100 | 0 |

![Known-truth method stress](operating-characteristics.svg)

All 18 cells and 1,800 trace rows remain. Rate uncertainty is pointwise Monte Carlo precision. Intervals issued on synthetic utilities do not validate market inference, acquisition or execution.

- Known-truth synthetic method diagnostic, not new market observations, a trading strategy, execution calibration, market power or validation of real-data interval coverage. No account or collector is contacted.
- Four synthetic policy-utility series share one common and four idiosyncratic stationary Rademacher refresh chains. Their contrast identities match the actual five-comparison family. These utilities are not simulated quotes, generated strategy actions, calibrated fills or an inventory-constrained portfolio.
- The unchanged case resampling engine and actual memo screen are exercised. Fixed persistence 0 and 0.8 challenge block assumptions; 20 blocks and Bonferroni nominal allocation do not establish calibrated coverage under residual serial dependence.
- All eighteen fixed cells and every trial are retained. Common innovations and bootstrap seeds pair scenarios and blocks; the 1,800 trace rows are not independent market datasets, and cell estimates must not be pooled or used to select a favorable block length.
- False-positive rates use trials in scenarios containing true-null comparisons. The all-positive scenario has no null and reports that rate as not applicable. A claim requires a positive observed mean and an issued lower endpoint above zero for at least one true-null contrast.
- No-interval and partially supported trials remain in full-family screen and issued-and-covered denominators. Conditional joint coverage uses only trials issuing all five intervals and has its own denominator. Missing intervals are never counted as covered.
- Wilson intervals describe pointwise Monte Carlo sampling precision within a cell, not simultaneous grid inference, market confidence intervals, validated power or proof that the nominal family error budget is met. One hundred trials give limited precision even when zero false claims occur.
- No settings, case plans, frozen engines, original conclusions or deployment gates are modified. Further method and empirical validation remain required; this diagnostic never authorizes formal conclusions, advancement or deployment.
