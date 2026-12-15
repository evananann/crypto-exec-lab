# Conditional covariance-bound method experiment

**Synthetic method development; population assumptions remain unvalidated for market data.**

For every comparison: variance <= 0.5 bps squared and absolute lag-k covariance <= 0.5*0.8^k. All five comparisons share family alpha 0.05. These are analytic truths of the chosen simulator, not estimated market properties.

| Scenario | Actual persistence | Points | Synthetic opportunity hours | Radius (bps) | Any false claim | Joint coverage | All lower bounds positive |
|---|---:|---:|---:|---:|---|---|---|
| global_null | 0 | 120 | 0.333 | 1.936492 | 0/100 | 100/100 | 0/100 |
| global_null | 0 | 16200 | 45.000 | 0.166667 | 0/100 | 100/100 | 0/100 |
| global_null | 0.8 | 120 | 0.333 | 1.936492 | 0/100 | 100/100 | 0/100 |
| global_null | 0.8 | 16200 | 45.000 | 0.166667 | 0/100 | 100/100 | 0/100 |
| partial_null | 0 | 120 | 0.333 | 1.936492 | 0/100 | 100/100 | 0/100 |
| partial_null | 0 | 16200 | 45.000 | 0.166667 | 0/100 | 100/100 | 0/100 |
| partial_null | 0.8 | 120 | 0.333 | 1.936492 | 0/100 | 100/100 | 0/100 |
| partial_null | 0.8 | 16200 | 45.000 | 0.166667 | 0/100 | 100/100 | 0/100 |
| positive | 0 | 120 | 0.333 | 1.936492 | N/A | 100/100 | 0/100 |
| positive | 0 | 16200 | 45.000 | 0.166667 | N/A | 100/100 | 100/100 |
| positive | 0.8 | 120 | 0.333 | 1.936492 | N/A | 100/100 | 0/100 |
| positive | 0.8 | 16200 | 45.000 | 0.166667 | N/A | 100/100 | 100/100 |

## Conditional evidence budget

The hypothetical 0.25 bps minimum anticipated improvement, 0.5 bps-squared variance bound and covariance-decay bound 0.8 require 16,200 opportunities for the conservative 80% all-five detection lower bound. A ten-second grid represents 45 hours of complete opportunities, not observed uptime or a finish date. Variance stresses 2x and 4x require 32,400 and 64,800 points. Existing private-case protocol caps are not changed.

- New method development after inspecting the bootstrap failure, not an untouched market holdout. The fixed seed stream is separate from the earlier diagnostic; this does not authenticate independent financial evidence.
- The covariance assumptions are true by construction for these synthetic policy utilities: each contrast has variance 0.5 and lag-k covariance 0.5*rho^k. The bound supplied to the method remains 0.8 for both actual persistence values; no oracle setting is chosen per cell.
- The confidence and design bounds are mathematical implications of declared population assumptions. Their validity for real quotes, returns or strategy utilities is not established by this simulation, observed sample variance or a plausible-looking autocorrelation.
- Both fixed sample counts, all three truth scenarios and both persistence levels remain. Larger samples are complete computer-generated synthetic sequences, not 45 hours of recorded market data. Prefixes, shifted scenarios and persistence cells share seeds; do not pool them as independent trials.
- Monte Carlo Wilson intervals describe finite simulation precision, not proof of the theorem, market power, calibrated execution or a multiple-testing correction over the experiment grid. The positive scenario has no true null and its false-claim rate is not applicable.
- No original resampling engine, case plan, row limit, source recording, account or historical conclusion is modified. The conditional planner does not enroll an experiment or remove the need for justified assumptions, fresh qualified evidence and execution validation.
