# Forecast error attribution — December 1, 2026

**Status: POSTHOC_DESCRIPTIVE_ATTRIBUTION. Trading decision: DO NOT DEPLOY.**

## Question and empirical finding

Which realized-move groups explain the fixed Binance forecasts reducing squared
error while increasing absolute error? Across the 12 declared date/lag
comparisons against local:

- Ordinary moves contribute an MSE deterioration in **12/12** cases.
- The group between training p90 and p99 contributes an MSE improvement in **12/12** cases.
- The extreme group improves MSE in **10** cases and worsens it in **2**.
- Total MAE worsens in **12/12** cases; total MSE improves in **12/12**.

This localizes the observed loss tradeoff; it does not establish a uniform benefit
on extreme moves. These are correlated comparisons on already inspected windows,
not independent replications or a new holdout. The contribution tables below are
arithmetic explanations of the existing forecasts, not causal effects.

## Fixed thresholds and opportunity accounting

Cutoffs use only **42,680 eligible September 1 training
points**, before 12:00 UTC, with NumPy linear quantiles of absolute five-second
returns. Invalid placeholders and validation/evaluation targets are excluded.

- Ordinary: absolute realized return ≤ **1.03769325 bps** (training p90).
- Large: training p90 < absolute realized return ≤ **2.96236451 bps** (training p99).
- Extreme: absolute realized return > training p99.

These labels refer to training thresholds, not each evaluation window's own
percentiles. Equal cutoffs would leave an empty middle bin; thresholds are never
moved to obtain a preferred result. No model or normalization is refitted.

| Evaluation window (UTC) | Group | Points | Window share |
| --- | --- | ---: | ---: |
| 2023-09-01 | ordinary | 18,227 | 63.70% |
| 2023-09-01 | large | 7,312 | 25.55% |
| 2023-09-01 | extreme | 3,075 | 10.75% |
| 2023-09-03 | ordinary | 73,223 | 88.77% |
| 2023-09-03 | large | 8,071 | 9.78% |
| 2023-09-03 | extreme | 1,193 | 1.45% |
| 2023-09-04 | ordinary | 69,127 | 85.08% |
| 2023-09-04 | large | 10,626 | 13.08% |
| 2023-09-04 | extreme | 1,496 | 1.84% |

September 1 retains the original 16–24 UTC evaluation; September 3 and 4 retain
their existing full-day eligible sets. Counts and all seven forecasts' overall
metrics reproduce the source reports. **September 2 remains source-blocked with
unknown eligible coverage and zero evaluated points.** No complete three-date
replication, pooled date estimate or reconstructed missing outcome is claimed.

## Contributions to the loss differences

Every contribution is **sum of paired loss differences in that group divided by
full valid-window N**. Group contributions add to the total. Conditional means
must not be added without their observed weights. Positive means lower candidate
loss. Units are forecast-error units, not realized return or P&L.

![Additive error contributions for every lag and valid window](contributions.svg)

### 2023-09-01

**MAE contribution (bps per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.01712225 | +0.00661262 | +0.00296120 | -0.00754843 |
| 100 | -0.01505008 | +0.00450602 | +0.00152606 | -0.00901800 |
| 500 | -0.00985695 | +0.00253918 | +0.00044257 | -0.00687520 |
| 1000 | -0.00997386 | +0.00233998 | -0.00006492 | -0.00769880 |

**MSE contribution (bps² per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.00699030 | +0.01392087 | +0.02608378 | +0.03301435 |
| 100 | -0.00572153 | +0.00852740 | +0.01499930 | +0.01780516 |
| 500 | -0.00309692 | +0.00384459 | +0.00708825 | +0.00783592 |
| 1000 | -0.00352751 | +0.00372638 | +0.00258941 | +0.00278828 |

### 2023-09-03

**MAE contribution (bps per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.01461700 | +0.00266304 | +0.00027662 | -0.01167735 |
| 100 | -0.01287484 | +0.00210490 | +0.00021178 | -0.01055817 |
| 500 | -0.00818312 | +0.00115898 | +0.00000458 | -0.00701955 |
| 1000 | -0.00763621 | +0.00097937 | +0.00003117 | -0.00662567 |

**MSE contribution (bps² per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.00210300 | +0.00697652 | +0.00092894 | +0.00580245 |
| 100 | -0.00172761 | +0.00556445 | +0.00105518 | +0.00489202 |
| 500 | -0.00066667 | +0.00277095 | -0.00071286 | +0.00139142 |
| 1000 | -0.00057052 | +0.00257470 | -0.00016158 | +0.00184259 |

### 2023-09-04

**MAE contribution (bps per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.01714209 | +0.00455927 | +0.00047470 | -0.01210812 |
| 100 | -0.01497849 | +0.00355267 | +0.00031633 | -0.01110949 |
| 500 | -0.00953044 | +0.00196087 | +0.00012608 | -0.00744348 |
| 1000 | -0.00891148 | +0.00166094 | +0.00012874 | -0.00712180 |

**MSE contribution (bps² per evaluated point); positive means improvement over local.**

| Binance lag (ms) | Ordinary | Large | Extreme | Total |
| --- | ---: | ---: | ---: | ---: |
| 0 | -0.00188865 | +0.01263540 | +0.00275048 | +0.01349723 |
| 100 | -0.00136851 | +0.00976130 | +0.00148432 | +0.00987711 |
| 500 | -0.00023845 | +0.00525388 | +0.00035599 | +0.00537142 |
| 1000 | -0.00035059 | +0.00440395 | +0.00078627 | +0.00483963 |


## Exact squared-loss explanation

For reference forecast b, candidate c, target y, and d=c−b:

`(y−b)² − (y−c)² = 2*d*(y−b) − d²`

The first term measures the candidate adjustment's realized alignment with the
reference error. The nonnegative second term penalizes the adjustment's size.
The full candidate/local forecast difference includes their different fitted
coefficients; it is not an isolated causal Binance-feature coefficient effect.

| Window | Lag (ms) | Alignment (bps²) | Adjustment penalty (bps²) | Net MSE improvement (bps²) |
| --- | ---: | ---: | ---: | ---: |
| 2023-09-01 | 0 | +0.05586136 | 0.02284701 | +0.03301435 |
| 2023-09-01 | 100 | +0.03727254 | 0.01946737 | +0.01780516 |
| 2023-09-01 | 500 | +0.02205288 | 0.01421696 | +0.00783592 |
| 2023-09-01 | 1000 | +0.01637661 | 0.01358833 | +0.00278828 |
| 2023-09-03 | 0 | +0.01349951 | 0.00769705 | +0.00580245 |
| 2023-09-03 | 100 | +0.01085516 | 0.00596314 | +0.00489202 |
| 2023-09-03 | 500 | +0.00491701 | 0.00352559 | +0.00139142 |
| 2023-09-03 | 1000 | +0.00468007 | 0.00283748 | +0.00184259 |
| 2023-09-04 | 0 | +0.02389719 | 0.01039996 | +0.01349723 |
| 2023-09-04 | 100 | +0.01805676 | 0.00817965 | +0.00987711 |
| 2023-09-04 | 500 | +0.00969237 | 0.00432095 | +0.00537142 |
| 2023-09-04 | 1000 | +0.00866577 | 0.00382614 | +0.00483963 |

The JSON and [paired contribution CSV](paired-contributions.csv) also retain each
bin's positive and negative loss contributions, improvement/harm/tie counts and
both algebra terms. The [model CSV](bin-models.csv) includes all five fixed models,
the zero-return control and original-training-mean control, with every conditional
MAE/MSE and weighted contribution. Every Binance lag is compared with both local
and zero; local and training mean are also compared with zero. All models, lags and declared windows are retained.

## Research decision and limits

**Retain research status.** Investigating an ex-ante large-move or risk-sensitive
decision requires a separately declared objective, observable predictors and new
validation. The current bins use the **future realized target**. They cannot select
trades or cancellations in advance, and their conditional results are not an
implementable strategy. A lower quadratic forecast loss alone cannot establish
execution savings, maker value, fees paid or profitability.

The original native-clock alignment assumptions, future-availability eligibility,
overlapping five-second labels and limited dates remain. No receive-time accuracy,
quantity conversion, significance, confidence interval, annualized metric or
population advantage is established. Frozen studies and their dispositions are
unchanged.

## Provenance and reproduction

The protocol and tested method were committed at `9f775092b8f61eb0e00fd08a13314c5fc56ecdab` before this
attribution was calculated. Data outcomes were already inspected in prior studies;
this freeze fixes the diagnostic bins; the analysis remains post-hoc.
`protocol.json` pins every input and source method. The output records method hashes
and retains the unchanged blocked-date disposition.

```bash
uv run --frozen python -m research.autolab.error_attribution --verify \
  --out reports/error_attribution_20261201
```

Daily verification reproduces thresholds, row membership, source metrics, all bin
losses and additive/algebra conservation. It downloads no data, refits no model
and creates no new market observations. For a fresh diagnostic use the same command
with a new output directory and omit `--verify`.
