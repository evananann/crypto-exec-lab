# Does a fill forecast beat a prior learned from earlier orders?

This advances roadmap stages **4 (execution validation)** and **6 (controlled
improvement)** with a development-only benchmark. It complements the fixed
zero/full controls in [fill prediction diagnostics](MAKER_FILL_CALIBRATION.md).
It delivers separation checks and descriptive scores, not an authenticated,
untouched holdout or proof of model quality.

## Declared split and prior

One uninterrupted normalized demo lifecycle supplies all declared orders. A
caller-provided split is on that session's local monotonic nanosecond clock:

- Intent strictly before the split: development order.
- Intent strictly after the split: evaluation order.
- Intent tied to the split: rejected boundary, not an arbitrary assignment.

Every declared order belongs to a cohort. Empty cohorts emit no scores. The full
lifecycle must reconcile before proceeding; missing evidence blocks the whole
comparison rather than selecting surviving complete orders.

The development input is a new in-memory prefix containing only events received
**strictly before** the split and exactly the development order IDs. This prefix
must independently pass the original lifecycle reconciliation. A terminal report
whose unique fill notification arrives later cannot supply a training label yet.
An unresolved development cancel response also blocks training. An identical late
duplicate can remain in the full export if the unique economic information was
already known and reconciled in the prefix.

Only the reconciled prefix enters the fitting function:

`prior_any_fill = development orders with any fill / development orders`

`prior_expected_fraction = mean development terminal fill fraction`

The constant stays fixed throughout evaluation. No evaluation labels, errors,
future fills, rejected-order filtering or chosen performance threshold enter the
fit. Candidate forecasts are required **only for evaluation orders**, one per
order. There is no need to invent historical development forecasts. Evaluation
forecast timestamps must be strictly after the split and strictly before their
own intents on the declared same-session clock.

## Scores and interpretation

All later evaluation orders, including rejections, are scored with equal weight.
The primary metric is Brier any-fill error; fill-fraction MAE and signed bias are
secondary diagnostics. Controls are the development-only prior, predicting zero
fill and predicting full fill. Per-order indices refer to the full original
order list; raw IDs/session IDs are not exported.

`primary_error_reduction_vs_development_prior` is prior error minus candidate
error on the **same evaluation orders**. Positive means lower descriptive Brier
error, not statistical significance, economic edge or a promotion decision.
Incoherent probability/fraction heads remain flagged and included, as in the
original scorer. An eventual terminal-fill target includes recorded cancellation
behavior; it is neither a fixed-horizon target nor a causal quote-defense effect.

## Separate synthetic example

The invented six-order fixture has three development orders and three later
evaluation orders, with partial fills, full fills, rejections and duplicate fill
notifications. The development prior is approximately **0.666667** any-fill
probability and **0.500000** expected filled fraction.

| Evaluation model/control | Brier error | Fraction MAE |
|---|---:|---:|
| Supplied candidate | 0.136667 | 0.383333 |
| Development-only prior | 0.222222 | 0.416667 |
| Predict zero fill | 0.666667 | 0.416667 |
| Predict full fill | 0.333333 | 0.583333 |

These are hand-supplied synthetic mechanics. There are no new market observations
or independent replications and no evidence of profitable trading. This is a
separate fixture from the original three-order calibration example.

```bash
uv run --frozen python -m research.bot.maker_development_baseline \
  --plan research/bot/examples/maker-development-split.json \
  --predictions research/bot/examples/maker-development-predictions-synthetic.json \
  --lifecycle research/bot/examples/maker-development-lifecycle-synthetic.json \
  --out data/raw/maker-development-baseline

uv run --frozen python -m research.bot.maker_development_baseline \
  --plan research/bot/examples/maker-development-split.json \
  --predictions research/bot/examples/maker-development-predictions-synthetic.json \
  --lifecycle research/bot/examples/maker-development-lifecycle-synthetic.json \
  --verify data/raw/maker-development-baseline
```

The workbench shows this read-only example under **How accurate are maker fill
predictions? → Does it beat a prior learned from earlier orders?**

## Private inputs and remaining evidence gates

Use the existing normalized lifecycle and prediction row contracts. The prediction
manifest covers evaluation orders only; its session, clock and instrument match
the full lifecycle. The split plan has exactly `schema_version: 1`,
`family: maker_development_prior_v1`, matching `session_id`/`clock`, integer
`split_local_ns`, `baseline: empirical_development_rate_and_mean_fraction`, and
`primary_metric: brier_any_fill`. Future outcome-file hashes are not required in
a supposedly prospective plan; audit outputs bind all input bytes afterward.

Private `user_supplied` inputs require output outside the repository. Reports
retain **UNVERIFIED_DEVELOPMENT_BASELINE_DIAGNOSTICS** even if candidate errors are
lower. Timestamps, clock origins, boundary selection, forecast creation and native
source completeness remain caller declarations. The code cannot establish that
someone did not inspect evaluation outcomes before choosing the split or forecasts.
A supplied chronological split alone is not genuine out-of-time validation.

No model is selected, candidate is fitted, confidence interval produced or order
submitted. The tool does not independently reconcile the account or qualify a
collection host. Preserve all plans, forecasts, inputs, attempts and matching code;
changed boundaries are new retrospective analyses, not fresh evidence. These CLI
diagnostics are not automatically enumerated by the maker-case history audit.
Actual validation still needs a prospectively fixed acquisition/commitment design,
target-matched source evidence and an appropriate dependence/inference protocol.
