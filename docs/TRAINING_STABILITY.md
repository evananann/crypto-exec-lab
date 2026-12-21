# Does the incremental forecast gain depend on one training slice?

The retained cross-venue ridge model has a small pooled forecast advantage over
local-only features, yet deteriorates in one of its two evaluation sessions.
A training-influence diagnosis asks whether that pooled sign depends on a
particular portion of the training recording. It does not introduce another
strategy or select a better model.

**Finding: POOLED_GAIN_RETAINED_UNDER_FIXED_DELETIONS / DO_NOT_DEPLOY.**
The pooled sign survives all five fixed omissions. The first evaluation session
still deteriorates in all six fits. The original failed per-session screen and
research decision remain unchanged.

## Controlled experiment

The [fixed recipe](../research/bot/examples/training-stability.json) was saved
locally before calculating this diagnosis, after the parent findings had already
been inspected. It is retrospective development, not independent preregistration.
The original full fit and every contiguous 26-row deletion are retained.

Both models use identical retained December 2 targets, exact ridge penalty 1,
fixed physical feature scaling and an unpenalized intercept. The local model
omits only the leader feature. The zero predictor remains unchanged. Every fit
is scored on all 130 December 3 and 130 December 4 opportunities. No evaluation
label enters fitting and no omission becomes a selected model.

| Omitted training rows (zero based, inclusive) | Retained rows | Dec 3 gain (bps) | Dec 4 gain (bps) | Pooled gain (bps) |
|---|---:|---:|---:|---:|
| None, original reference | 130 | -0.004933 | +0.014010 | +0.004538 |
| 0–25 | 104 | -0.004259 | +0.013112 | +0.004427 |
| 26–51 | 104 | -0.003775 | +0.014578 | +0.005402 |
| 52–77 | 104 | -0.003329 | +0.012624 | +0.004647 |
| 78–103 | 104 | -0.001990 | +0.012419 | +0.005215 |
| 104–129 | 104 | -0.003291 | +0.015468 | +0.006089 |

Gain is **local MAE minus cross-venue MAE**, measured in basis points of forecast
error. These numbers are not returns, execution savings or fee-adjusted P&L.
The leader coefficient remains negative in every fit; that conditional regression
coefficient is not evidence of a causal price response or a profitable reversal
rule. Full-precision results, coefficients and all predictions are in the
[recomputable report](../reports/training_stability_v1/README.md).

## Interpretation and next decision

The proposed explanation “one particular fifth of training rows is solely
responsible for the pooled sign” is not supported by these fixed deletions.
That is a narrow sensitivity finding. It does not establish population
robustness: the common evaluation data still contain only two inspected
130-second sessions, and the first session consistently deteriorates.

Keep the current candidate at research status. A later candidate must declare
its mechanism, controls, data split and evaluation rule before new outcomes.
Evaluate on a qualified, untouched calendar and realistic target execution
before considering advancement. Do not choose a deletion, change the screening
rule to pooled MAE, or treat the best row here as a new champion.

## Reproduction and evidence boundaries

```bash
uv run --frozen python -m research.bot.training_stability verify --out reports/training_stability_v1
uv run --frozen python -m research.bot.training_stability write --out data/raw/training-stability-review
uv run --frozen python -m research.bot.training_stability verify --out data/raw/training-stability-review
uv run --frozen --extra dev python -m unittest tests.test_training_stability -q
```

Use a new output directory for `write`. Verification recomputes the parent
packages, coefficients, forecasts, exact paired errors and every output byte;
reindexing an altered result cannot make it pass. The full reference must match
the original weights, metrics and prediction file exactly.

There are **130 unique training rows and 260 unique evaluation rows**. The
650 training memberships and 1,560 prediction rows reuse those data. Five-second
labels on a one-second grid overlap. The deletions neither purge complete market
events nor create independent replicates or a jackknife uncertainty estimate.
Holding ridge=1 fixed while reducing sample size also changes relative shrinkage;
this experiment measures training-deletion sensitivity, not pure causal influence.
No confidence interval, p-value, effective sample size or new market observation
is reported. Source hashes establish replay consistency; original archive-line
selection is checked separately, and venue truth, registration chronology and
live forecast delivery remain unestablished.
