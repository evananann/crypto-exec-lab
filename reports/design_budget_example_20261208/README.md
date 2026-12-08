# Plan an economically meaningful next forecast experiment

**Conditional planning only. No experiment or holdout is enrolled.**

Evidence class: synthetic. Units: bps_mae_reduction. Anticipated reduction 0.15 versus hurdle 0.05, for every one of 4 candidate/control comparisons.

Two-sided family alpha: 0.05; target all-comparison power bound: 0.8. Normal approximation with Bonferroni alpha and union-bound failure allocation. These inputs are assumptions, not validated power.

| SD multiplier | Assumed block SD | Blocks required, including reporting floor | Evaluation hours required | Complete blocks in budget | Conditional power lower bound at budget | Budget meets design? |
|---|---:|---:|---:|---:|---:|---|
| 1.0 | 0.5 | 430 | 7.166667 | 360 | 0.610757 | False |
| 1.5 | 0.75 | 966 | 16.100000 | 360 | 0.000000 | False |
| 2.0 | 1 | 1717 | 28.616667 | 360 | 0.000000 | False |

Complete evaluation span excludes training, warm-up, final-label completion and operational gaps. No finish date or guaranteed sample sufficiency is established.

## Calculation

For m comparisons, zα = Φ⁻¹(1 − α/(2m)) and zβ = Φ⁻¹(1 − (1 − power)/m). Required blocks = ceil(((zα + zβ) × block_SD / (anticipated_reduction − hurdle))²), subject to the separate 20-block reporting floor. The all-comparison power lower bound is max(0, 1 − m × (1 − marginal_power)).

## Next action

Use a separate sealed development pilot to justify the worst-comparison block SD and dependence length. Freeze the complete candidate/control family and an untouched evaluation calendar before outcomes. Qualify acquisition and execution separately; do not enroll or stop a campaign based only on this approximation.

## Limits

- Planning only: inputs are hypothetical or caller-supplied assumptions. No outcomes are read, no variance is estimated, and no experiment is enrolled or executed.
- The normal-means approximation assumes independent, stationary, equally weighted complete block means with a known worst-comparison standard deviation. Neither independence, stationarity, variance nor normal approximation is verified.
- The anticipated reduction must hold separately against local-only and zero for every declared candidate. A favorable average across controls is insufficient. The supplied SD is assumed to upper-bound every paired comparison.
- Alpha is Bonferroni allocated across two-sided intervals for the full two-controls-per-candidate family. Failure probability is also union-bound allocated across comparisons to target the all-comparison power bound; comparison independence is not assumed.
- Block duration covering the label horizon is only a necessary design guard; overlapping labels, serial dependence and cross-block regime shifts can invalidate the independent-block approximation. Longer blocks are not automatically independent.
- Budget counts complete evaluation blocks only, assuming complete eligible coverage. Training, warm-up, label completion, missing blocks, outages and operational qualification require additional collection time. No calendar finish date is promised.
- The minimum reporting floor of 20 blocks matches the current exploratory evaluator. It is not a power or coverage guarantee. This planner does not establish power for the actual percentile-bootstrap implementation.
- All three fixed noise multipliers are retained; no candidate, block length or favorable scenario is selected. Development variance estimation and selection uncertainty are not quantified.
- MAE reductions have bps units and MSE reductions have bps-squared units. These are forecast-loss hurdles, not net returns, transaction-cost budgets or proof of trading value.
- A saved local design and its hashes establish reproducibility, not independent preregistration, untouched data, authenticated provenance, formal power, research advancement or deployment readiness.
