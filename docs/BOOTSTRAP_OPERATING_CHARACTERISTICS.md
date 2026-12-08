# Test the actual inference engine under known synthetic truths

The lab's [design planner](EXPERIMENT_DESIGN_BUDGET.md) uses a conditional normal
approximation. This separate diagnostic exercises the **unchanged benchmark
assessment and fixed-clock block bootstrap**. It asks how often the delivered
screen makes a false positive claim, clears both controls, issues an interval and
covers known truths in a finite synthetic experiment.

This advances roadmap stages 3/6/7. It is a method stress test, not new market
evidence, a trading strategy, execution-model calibration or validation of the
planner's power assumptions.

## Fixed experiment

The [pinned recipe](../research/bot/examples/bootstrap-operating-plan.json) contains
12 cells: two target probabilities × two persistence levels × three block sizes.
Each cell has 100 trials, 120 one-second targets per trial and 500 bootstrap
resamples. All cells and trial outcomes remain; no block size is selected.
The recipe is a fixed synthetic diagnostic, not an independently timestamped
preregistration or an untouched market holdout.

Targets are `Y ∈ {-1, +1}` bps. Baseline and candidate forecasts are always −0.5
and +0.5 bps respectively; the other control predicts zero. These constants are
available before every target and require no fitting. Their paired MAE gains are
exactly `Y` against baseline and `Y/2` against zero. Therefore:

| Probability of +1 bps | True mean gain vs baseline | True mean gain vs zero |
|---|---:|---:|
| 0.50 | 0 bps | 0 bps |
| 0.65 | 0.30 bps | 0.15 bps |

The target chain starts with a Bernoulli(p) sign, its stationary distribution.
At each later step it keeps its previous value with probability ρ; otherwise it
refreshes an independent Bernoulli(p) sign. Its centered lag-k autocorrelation is
`ρ^k`. The fixed persistence levels are 0 and 0.8. Block durations are 1, 3 and 6
seconds, yielding 120, 40 and 20 blocks respectively.

The controls' gain series are exactly proportional here. This exercises the
existing two-control family and shared-index resampling; it is not a comprehensive
calibration across many candidates, nonlinear models or arbitrary dependence.

## Measured synthetic results

For the known zero-edge case (`p = 0.5`):

| Persistence | Block seconds | Trials with any false positive benchmark gate | Joint interval coverage when issued |
|---|---:|---:|---:|
| 0 | 1 | 0 / 100 | 99 / 100 |
| 0 | 3 | 1 / 100 | 97 / 100 |
| 0 | 6 | 3 / 100 | 95 / 100 |
| 0.8 | 1 | 25 / 100 | 51 / 100 |
| 0.8 | 3 | 18 / 100 | 66 / 100 |
| 0.8 | 6 | 11 / 100 | 80 / 100 |

The persistent six-second case has the engine's 20 required blocks, yet observed
coverage is only 80/100 in this diagnostic. The result illustrates why an
administrative block floor does not establish independence or calibrated coverage.
Residual dependence across blocks is present by construction; these results do
not establish a coding bug or show that a different block size is qualified.

For the positive-gain case, both-control screen clearance occurs in 91–92/100
independent-target trials and 40–65/100 persistent-target trials. Those are finite
simulation detection frequencies, not market power guarantees.

[Generated report with all twelve cells](../reports/bootstrap_operating_characteristics_20261208/README.md) ·
[Standalone vector chart](../reports/bootstrap_operating_characteristics_20261208/operating-characteristics.svg) ·
[Every scenario/trial decision](../reports/bootstrap_operating_characteristics_20261208/trials.csv)

## Rates and uncertainty

A false positive benchmark gate requires a true gain at or below zero, a positive
observed gain and a lower interval endpoint exceeding the frozen zero hurdle.
The both-control clearance event is taken directly from the actual engine's
`FURTHER_RESEARCH_ONLY` verdict. It does not authorize advancement in this diagnostic.

Every rate includes a pointwise 95% Wilson Monte Carlo interval over its seeded
trials. For example, 25/100 false claims has an interval of approximately
17.5%–34.3%; 0/100 still has a nonzero upper endpoint, approximately 3.7%.
These intervals are simulation-precision summaries, not market confidence
intervals, simultaneous grid intervals or a multiple-testing decision about
which configuration to use.

No-interval trials remain in false-claim and clearance denominators. The JSON
also reports **issued-and-covered frequency over every trial**, **coverage
conditional on interval issuance**, the number without an interval and all status
counts. None of the current fixed cells has a missing interval; explicit tests
exercise degenerate cases without creating zero-width intervals or dropping trials.

Common innovations and bootstrap seeds pair conditions and block sizes. Trials
within a cell use distinct reproducible seeds; the 1,200 cell/trial decisions
are not 1,200 independent datasets and must not be pooled. The CSV retains the
source CSV hash, seeds, sampled sign count, paired means, both intervals, status
and verdict for each decision.

## Reproduce

```bash
uv run --frozen python -m research.bot.bootstrap_diagnostic export \
  --out data/raw/bootstrap-method-diagnostic
uv run --frozen python -m research.bot.bootstrap_diagnostic verify \
  --out data/raw/bootstrap-method-diagnostic
uv run --frozen python -m research.bot.bootstrap_diagnostic verify \
  --out reports/bootstrap_operating_characteristics_20261208
```

Export uses a fresh directory and always runs the complete fixed recipe; there
is no trial-count or block-selection CLI option. Verification reruns the actual
screen, regenerates traces and the deterministic vector chart, and checks every
file. Plot styles are isolated from other figures so application-wide style changes
do not change the vector artifact. Reindexing a changed result or chart does not make it valid. Temporary
synthetic CSVs are removed after each trial; no market campaign or workbench study
is created. Original registered sources and publications remain unchanged.

In the workbench, expand **How does the actual bootstrap behave under known
synthetic truths?**, then replay the diagnostic. Read-only local routes
`/bootstrap-diagnostic` and `/bootstrap-diagnostic.html` recompute the complete
publication before returning it. One replay per workbench instance is allowed at
a time; another request receives an explicit busy response. Source/reproduction
failure blocks output and releases that replay slot. The HTML includes its chart
inline and can be saved as a self-contained report.

## Research decision

Keep the delivered intervals exploratory. Use a separately justified dependence
analysis and untouched observations before making an empirical advantage claim.
Do not pick the six-second block because its stress result looks less poor, or
interpret an independent-target simulation as universal calibration. Heavy tails,
nonstationarity, endogenous sampling, overlapping labels, model fitting and
selection across research attempts are not covered here.

No market observations, file restoration, archive verification or synthetic
simulation closes the qualified-host and target-matched execution-evidence gates.
