# Source-derived model ablation: development result

**Question:** Does adding Binance momentum improve five-second OKX return
forecasts beyond local-only features and a zero-return forecast?

**Result:** Mixed by evaluation session. The pooled cross-venue MAE is slightly
lower, but the candidate loses to local-only on December 3. These dates were
already inspected before this recipe was introduced. This is retrospective
development, not a new holdout, a statistically established advantage or an
executable strategy. **Decision: DO_NOT_DEPLOY; no advancement authorized.**

## Fixed comparison

Fit two ridge models on all 130 December 2 opportunities. Evaluate each frozen
model on every original December 3 and December 4 opportunity (130 per session).
The candidate adds exactly one feature; both share the training labels, local
features, fixed physical scaling, unpenalized intercept and ridge penalty of 1.

| Model | Features |
| --- | --- |
| Zero control | Always predicts zero return |
| Local ridge | Intercept, OKX one-second midpoint momentum / 10, OKX top-book imbalance |
| Cross-venue ridge | Same local inputs, plus Binance one-second midpoint momentum / 10 |

Features come from the [source-derived feature packet](SOURCE_MODEL_FEATURES.md),
including its original callback/writer admission clocks, one-millisecond guard,
source witnesses and six-decimal rounding. Labels are the original archived
five-second OKX return targets in the
[released comparison](RELEASED_FORECAST_EXECUTION.md); their original decimal
strings are retained without rounding or replacement.

The exact rational normal equations are solved once on the training session.
Coefficients are stored as numerator/denominator pairs. Predictions use the
existing exact 12-decimal HALF_EVEN export convention. There is no evaluation
refit, parameter search, normalization fitted on evaluation, prediction clipping,
threshold sweep or favorable-date selection. Missing or misaligned inputs block
the complete benchmark; they never trigger pairwise row deletion.

## Observed error comparison

Lower MAE is better. Positive reduction means cross-venue error is lower than the
named control. Values below are rounded for readability; the
[reproducible report](../reports/retained_model_ablation_20261214/README.md)
and prediction ledger retain the full exported precision.

| Evaluation | N | Zero MAE, bps | Local MAE, bps | Cross-venue MAE, bps | Reduction vs local, bps |
| --- | ---: | ---: | ---: | ---: | ---: |
| December 3 | 130 | 1.024563 | 0.945286 | 0.950219 | -0.004933 |
| December 4 | 130 | 3.223192 | 3.197511 | 3.183501 | +0.014010 |
| Combined, descriptive | 260 | 2.123878 | 2.071398 | 2.066860 | +0.004538 |

The pooled difference is about 0.22% of local-model MAE. Both fitted models beat
the zero forecast descriptively in these windows, but the candidate does not
clear both controls in every evaluated session. The fixed report therefore keeps
`DESCRIPTIVE_BENCHMARK_FAILURE`. This is a diagnostic screen, not a significance
test. Forecast-error reduction is not expected trading profit: it has no direct
conversion into executable basis points after fees.

## What remains unresolved

All three dates had already been inspected. Calling the last two dates
chronologically later does not restore untouched evaluation. Each recording
contributes only 130 seconds; overlapping five-second outcomes on a one-second
grid are dependent. These are not 260 independent trades or two full market days.
No bootstrap interval, p-value, Sharpe or population-level claim is supplied.

The writer clocks are session-relative. Date order defines this declared split;
the report does not compare monotonic clocks across dates or independently
establish UTC chronology. The models and forecasts were calculated offline now.
No historical model-ready, feature-delivery or forecast-delivery timestamp is
created. This artifact deliberately stays separate from the commit-before-label
trial and does not impersonate a prospectively recorded prediction journal.

Derived verification rechecks both parent artifacts, input identity, the fixed
split, fitted coefficients, every forecast, error arithmetic and rendered report.
The original-archive CI job separately proves raw-source selection and target
lineage. Hashes support reproducibility, not independently authenticated exchange
messages or creation times.

The original campaign remains closed at `OBSERVED_BENCHMARK_FAILURE /
DO_NOT_DEPLOY`. This new development recipe changes none of its models or verdicts.
Actual target-instrument execution calibration, untouched evaluation and qualified
collection remain open. There are no new market observations or account actions.

## Reproduce

```bash
uv run python -m research.bot.retained_model_ablation verify \
  --out reports/retained_model_ablation_20261214

uv run python -m research.bot.retained_model_ablation write \
  --out /tmp/retained-model-ablation-new

uv run python -m unittest tests.test_retained_model_ablation -v
```

Use a fresh output directory. The same source checkout and retained parents are
required; verification refits the declared models and rejects reindexed changes
to coefficients, predictions, targets, split or verdict. The workbench's
`/retained-model-ablation.html` verifies the published artifact without writing a
new study. Invalid receipts return a sanitized HTTP 409.
