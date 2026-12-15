# Measure the five-comparison inference engine under known truths

The private-case interval engine had correctness tests, but its operating
characteristics had not been measured. The older [two-control diagnostic](BOOTSTRAP_OPERATING_CHARACTERISTICS.md)
exercises a different engine. This experiment runs the **unchanged five-comparison
resampler and actual decision-memo screen** under a fixed synthetic recipe.

**Finding: the administrative 20-block floor and nominal Bonferroni allocation do
not establish reliable coverage under serial dependence. No block is qualified.**
This is method evidence, not market alpha, execution validation or an independent
holdout. Existing engines, plans and case conclusions remain unchanged.

[All eighteen cells](../reports/case_bootstrap_diagnostic_v1/README.md) ·
[Every trial](../reports/case_bootstrap_diagnostic_v1/trials.csv) ·
[Standalone figure](../reports/case_bootstrap_diagnostic_v1/operating-characteristics.svg) ·
[Fixed recipe](../research/bot/examples/case-bootstrap-diagnostic.json)

## Exact synthetic truths

Four synthetic policy-utility series share one common shock plus individual
shocks. Each of the five noise chains is initialized from its stationary
Rademacher distribution: −1 or +1 with equal probability. At the next timestamp,
it retains its sign with probability rho; otherwise it draws a fresh sign.
Centered lag-k autocorrelation is rho^k. Each policy's common and individual
loadings are 0.5, giving zero-mean noise.

The original policy ordering is local nominal, cross nominal, local cost gate,
cross cost gate; doing nothing remains zero. For utilities `(A, B, C, D)`, the
actual five contrasts are `(C−A, D−B, D−C, C, D)`. Thus the last contrast equals
the third plus the fourth. They are neither five independent signals nor five
arbitrary unrelated vectors.

| Scenario | Four policy means | True five-contrast means |
| --- | --- | --- |
| Global null | `(0, 0, 0, 0)` | `(0, 0, 0, 0, 0)` |
| Partial null | `(0.25, 0.25, 0.25, 0.5)` | `(0, 0.25, 0.25, 0.25, 0.5)` |
| Positive | `(−0.25, −0.25, 0.25, 0.5)` | `(0.5, 0.75, 0.25, 0.25, 0.5)` |

Units are synthetic utility bps, not generated quotes, filled orders or a funded
portfolio. All scenarios use 120 points, two persistence levels (0 and 0.8),
three block sizes (10, 30 and 60 declared-clock seconds), 100 trials per cell and
1,000 bootstrap replications. A 10-second grid and five-second horizon produce
120, 40 and 20 blocks. All 18 cells and 1,800 trace rows are retained; common
innovations and seeds pair conditions, so cells must not be pooled as independent
replications.

## Measured zero-edge behavior

For the global-null process:

| Persistence | Block seconds | Any true-null positive claim | Joint coverage when all five intervals issued |
| --- | ---: | ---: | ---: |
| 0 | 10 | 5/100 | 93/100 |
| 0 | 30 | 7/100 | 90/100 |
| 0 | 60 | 8/100 | 88/100 |
| 0.8 | 10 | 60/100 | 15/100 |
| 0.8 | 30 | 36/100 | 33/100 |
| 0.8 | 60 | 24/100 | 55/100 |

Even the longest tested block, with the engine's 20 required blocks, has joint
coverage of only 55/100 under the persistent process. This is residual dependence
stress, not proof of a coding bug. Independent-process estimates also have finite
Monte Carlo uncertainty; none certifies nominal coverage.

In the partial-null process, the single true-null contrast produces false positive
claims in 15/100 persistent shortest-block trials. The full-family screen clears
in 4/100. In the global null it never clears in these 100 trials, despite many
individual false claims. Judging only the final all-five screen would hide those
interval-level failures. Zero observed claims do not establish zero risk.

For positive means, all-five clearance ranges from 84–87/100 under independent
noise and 3–35/100 under persistent noise. Those are finite synthetic detection
frequencies, not power guarantees for market data or grounds to choose a block.

## Denominators and interpretation

A false claim requires a true mean at or below zero, a positive observed mean and
an issued lower endpoint above zero for at least one such comparison. The positive
scenario contains no true null; its false-positive rate is **N/A**, not zero.
Blank `any_false_positive` CSV fields in that scenario mean not applicable.

All trials, including those with incomplete interval families, remain in the
screen and issued-and-covered denominators. Joint coverage conditional on all
five intervals being issued has a separate denominator. Degenerate tests exercise
withheld intervals explicitly; they are not reported as covered or discarded.

Every rate includes a pointwise 95% Wilson Monte Carlo interval in JSON. These
quantify seeded simulation precision, not simultaneous grid inference, market
confidence, dependence calibration or a validated familywise error guarantee.
The method's 99% marginal percentile intervals allocate nominal family alpha 0.05
across five comparisons; their validity still depends on the resampling assumptions.

## Reproduction and workbench access

```bash
MPLCONFIGDIR=/tmp/cel-method-plot uv run --frozen python -m research.bot.case_bootstrap_diagnostic export \
  --out data/raw/case-bootstrap-diagnostic
MPLCONFIGDIR=/tmp/cel-method-plot uv run --frozen python -m research.bot.case_bootstrap_diagnostic verify \
  --out reports/case_bootstrap_diagnostic_v1
```

Exports always run the complete pinned recipe; there is no public trial-count,
scenario or block-selection option. Verification reruns the actual engine,
regenerates every trace row and chart, and checks all artifacts. Reindexed
invented results do not validate. The NumPy version is recorded and exact replay
of the committed publication requires that version (2.5.4, in the locked Python
3.12+ environment). Another locked runtime may export its own full version-labelled
bundle, but verification does not silently ignore a publication-runtime mismatch.

The workbench's optional uncertainty panel links to `/case-bootstrap-diagnostic.html`,
`.json` and `.svg`. These explicit read-only views reverify the publication; they
perform no account request or acquisition. The figure is inline in HTML and
available separately for export. Other private plans, results and frozen studies
are untouched. Qualified new evidence, independently justified dependence and
execution validation remain open requirements.
