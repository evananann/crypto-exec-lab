# Can magnitude scaling repair the observed forecast failure?

**For each retained December 2–4 session, every positive scaling of the original
cross-venue forecast has strictly higher sample MAE than predicting zero.** This
rules out a magnitude-only repair of those fixed forecast vectors on those exact
observations. It does not rule out other models, future information value, sign
flips or nonlinear calibration, and it establishes no trading P&L.

[Readable source-verified diagnosis](../reports/mae_scaling_20261208/README.md) ·
[Exact rational calculations](../reports/mae_scaling_20261208/result.json) ·
[Printable report](../reports/mae_scaling_20261208/report.html)

## Observed finding

| Retained date | Eligible points | Cross-venue versus zero: initial MAE slope, bps per unit weight | Consequence on this sample |
|---|---:|---:|---|
| December 2 | 130 | +0.000063498 | Every positive magnitude strictly worse than zero |
| December 3 | 130 | +0.073612845 | Every positive magnitude strictly worse than zero |
| December 4 | 130 | +0.368361729 | Every positive magnitude strictly worse than zero |

Shrinking can reduce error relative to the original full-weight forecast; the
finding is that it cannot clear the zero benchmark on these samples.

These are slopes, not returns or economically significant effect estimates.
Their signs are computed exactly from the retained decimal strings, rather than
rounded floats. Exact arithmetic does not remove price, measurement, timing or
provenance uncertainty. The dates and overlapping labels are not independent
replications; no pooled effect or confidence interval is estimated.

All **nine fixed date/comparison combinations** remain in the report: zero to
local, zero to cross-venue, and local to cross-venue on all three dates. Moving
from local toward cross-venue initially improves local-model MAE on December 3–4,
yet the cross-venue scaling ray still cannot beat zero on those samples. On
December 2, the local forecast has some initial shrinkage headroom while the
cross-venue forecast does not. Improving a weak local model is therefore distinct
from clearing the zero-return benchmark. No scale is selected from these cases.

## Why a whole scaling ray can be ruled out without a search

For fixed reference forecasts `r`, alternative forecasts `a` and targets `y`,
define the empirical loss along a fixed path:

`g(alpha) = mean(|r + alpha * (a - r) - y|)`, for `alpha >= 0`.

Absolute loss is convex, so its supporting-line bound is:

`g(alpha) >= g(0) + alpha * g'(0+)`.

At each point, let `e = r - y` and `d = a - r`. The right-derivative contribution
is `sign(e) * d` when `e != 0`, and **`|d|` when `e = 0`**. A tied error cannot
be treated as a zero contribution. The mean uses every eligible point.

A positive right derivative implies every positive weight is strictly worse than
the reference on the observed sample. A zero derivative rules out strict
improvement but permits ties. A negative derivative establishes that some local
sample improvement exists; it does not mean the original alternative at weight
one improves, identify a useful coefficient, or show future expected value.

For zero-to-model paths, weight zero predicts zero and weight one is the original
forecast. For local-to-cross-venue, the path is
`local + alpha * (cross_venue - local)`. Shrinkage weights between zero and one
are a subset of the analyzed nonnegative ray. This is forecast-value scaling,
not an experiment in leverage, position sizing, stops or order execution.

## Reproduce and inspect

```bash
uv run --frozen python -m research.bot.mae_scaling export \
  --out data/raw/mae-scaling-review
uv run --frozen python -m research.bot.mae_scaling verify \
  --out data/raw/mae-scaling-review
```

The producer first verifies the existing closed-campaign publication, original
release-member identities, loss calculations, full calendars and source hashes.
Every new endpoint loss is reconciled to its original model's MAE. Exact rational
losses, signed slope contributions, derivative signs and nonnegative
supporting-line slack at weight one are retained. Re-indexing a modified result
cannot make verification pass. Existing outputs and original reports are not
overwritten.

In the workbench, expand **Would shrinking the forecasts toward zero repair the
observed errors?** under **Why did the fitted forecasts lose to zero?**. It reads
fixed retained evidence only: no model fitting, exchange queries or order actions.

## Research decision and remaining gates

The [fixed diagnostic recipe](../research/bot/examples/mae-scaling-diagnostic.json)
was motivated by already-inspected failures. It declares all three dates and
comparisons, uses no scale grid or fitted coefficient, and is explicitly
retrospective. It is not a preregistered hypothesis test or an untouched holdout.

Retain **OBSERVED_BENCHMARK_FAILURE** and **DO_NOT_DEPLOY**. A positive-scale-only
repair does not solve the observed candidate failures. Any new calibration or
model proposal needs a separately declared development procedure and qualified,
untouched evaluation; this report chooses none. Execution and acquisition-host
qualification remain unestablished. This completes a deterministic sample-level
diagnosis without upgrading the evidence into a population or trading conclusion.
