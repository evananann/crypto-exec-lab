# Controlled forecast challenger studies

A challenger study freezes a finite comparison family before scoring supplied
forecasts. It answers: **which declared candidates clear both the shared local
baseline and predicting zero under the declared primary loss and uncertainty
rules?** It does not pick a best model, train candidates or authorize deployment.

## Run an example

In the local workbench (`python -m research.bot serve`), use **Load synthetic
challenger example**, **Freeze challenger set**, review the contract, then run.
The invented example demonstrates a retained passing candidate and a retained
benchmark failure. It is not empirical evidence.

For source-backed retrospective evidence:

```bash
uv run --frozen python -m research.bot.challengers native-example \
  --out data/raw/challenger-native-demo
```

This reproduces the four original native-time lag variants from the packaged
checkpoint and frozen models. All 28,800 evaluation timestamps and all 186
excluded rows remain. It does not train, acquire data, replay the original large
archives or create an unseen holdout. The original descriptive-only scope is
preserved: MAE is the primary loss, all secondary MSE values remain visible, and
no interval or winner selection is requested.

Upload the generated `data/raw/challenger-native-demo/bundle.json` in the
workbench to inspect and run a separate locally frozen copy. The bundle is about
12.4 MB and fits the shared 16 MiB request budget. Re-evaluation adds no independent
observations and does not enroll a forecast-campaign session.

## Bundle contract

One JSON object contains exactly `schema_version` (1), `question`, `parameters`,
`inference`, `scope` and `candidates`. Each candidate contains a unique safe `id`,
`csv` as complete CSV text, and `metadata` using the existing forecast schema.
The [synthetic bundle](../research/bot/examples/challengers_synthetic.json) is a
complete working example. Supported candidate count: 1–10.

The bundle supplies its own question and settings. The single-study form does
not override them. Metadata must declare the same instrument, clock, horizon,
calendar, training cutoff, data end and evidence kind for every candidate.

At evaluation, the runner checks identical opportunity IDs, timestamps, eligibility,
observed targets and local-baseline predictions on the complete calendars. It
never selects an intersection after seeing outcomes. Each candidate's causal
feature cutoff is checked by the existing evaluator. Different eligibility masks,
targets, baselines or training cutoffs stop the comparison.

To separate preparation from evaluation:

```bash
uv run --frozen python -m research.bot.challengers prepare \
  --bundle /path/to/bundle.json --out data/raw/my-challengers
uv run --frozen python -m research.bot.challengers run \
  --protocol data/raw/my-challengers/protocol.json --out data/raw/my-challengers/run
uv run --frozen python -m research.bot.challengers verify \
  --path data/raw/my-challengers/run
```

Preparation copies inputs, binds their hashes and the implementation, and saves a
receipt for the exact candidate list/order and comparison family. It does not
read evaluation outcomes through the ledger parser. Every output directory must
be fresh. Preserve the source files and run store; changed inputs or incomplete
runs are never silently replaced. A local freeze is not independent preregistration
or proof of unseen data.

## Decision rules and controlled improvement

For K candidates, the declared family contains **2 × K** control comparisons.
When intervals are requested, every candidate uses the same frozen settings and
clock-block resampling recipe, with Bonferroni-adjusted marginal percentile
intervals for that entire family. For two candidates, each interval has nominal
98.75% coverage for a nominal 95% family. This is conditional on the bootstrap
approximation, stationarity and adequate block length; it is not a power guarantee.

Every declared candidate and its verdict is retained, including benchmark losses
and unavailable inference. Equivalent prediction vectors are flagged and remain
in the correction family; repeating them does not create more observations.
Any integrity/data-quality failure blocks family-level advancement, even when
another candidate's individual report appears favorable. Missing coverage cannot
produce a positive eligibility verdict. No intervals means no positive
further-research eligibility, even if the observed loss differences are positive.

A candidate that clears both controls and adjusted lower-bound hurdles becomes
eligible for **further independent research only**. All eligible IDs are reported
without ranking. The next evidence gate is an untouched, prospectively defined
evaluation; changing the candidate set, primary metric, hurdle or inference
settings requires a new protocol and does not erase earlier results.

This implements controlled evaluation of supplied challengers. A separate
[local research-history audit](RESEARCH_HISTORY.md) detects exact declared-outcome
reuse across retained requests, including changed candidate predictions or loss
metrics. It does not count independent trials or correct cross-study selection.
Automated model proposals, cross-campaign multiplicity accounting, a complete
selection-history registry and production promotion remain future work. Repeated unplanned studies
and selection outside the frozen family are not corrected by this runner.
