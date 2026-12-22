# Do OFI and microprice improve the retained forecasts?

**Finding: NO_CONSISTENT_DEVELOPMENT_FEATURE_GAIN. Decision: DO_NOT_DEPLOY.**

Under the unchanged fixed-scale ridge recipe, none of the nine added-feature
variants improves its original within-family baseline in both evaluation
sessions. All nine also have higher pooled MAE than that original baseline.
The models still beat the simple constant controls; that alone does not establish
useful incremental features. This is a retrospective development finding, not a
population rejection of OFI or microprice predictability.

## Fixed design and fair comparisons

The [recipe](../research/bot/examples/microstructure-ablation.json) was saved
locally before this calculation, after parent results and feature coverage were
already inspected. It is not independent preregistration or a new holdout.

- Fit every model on the same 130 December 2 rows. Score all 130 December 3 and
  130 December 4 rows; retain both sessions separately and pooled. These are
  short 130-second recordings with overlapping five-second labels.
- Reuse the exact five-second OKX midpoint-return targets, source IDs, strict
  information cutoffs and baseline feature values. A missing, duplicate, shifted,
  unavailable or incompatible input blocks the entire common-grid benchmark.
- Use exact ridge normal equations with penalty 1 and an unpenalized intercept,
  matching the retained parent. No parameter/horizon/scale search, clipping,
  evaluation refit or feature selection.
- Preserve zero, training mean and training median controls. Both constants use
  December 2 labels only.
- Use normalized quote OFI (OFI divided by observed mean side depth), not raw BTC
  flow. Use microprice **offset from midpoint in bps**, not absolute BTC price.
  Divide microprice offset by ten, matching the original momentum bps scale.
  Dimensionless imbalance and normalized OFI receive no further scaling.

The retained local and cross-venue baselines reproduce the parent's coefficients
and complete prediction CSV exactly. They belong to the
[post-hoc fitted-model development ablation](RETAINED_MODEL_ABLATION.md), not the
original campaign's historical model outputs. Both scopes and verdicts remain.

## Model families

Each feature bundle is OFI alone, microprice alone, or both. Keep all eleven
learned models and all three constant controls.

| Family | Inputs | Role |
|---|---|---|
| `local_base` | Intercept, local momentum, local imbalance | Retained local reference |
| `cross_base` | Local reference plus Binance momentum | Retained cross-venue reference |
| `local_*` | Local reference plus the local feature bundle | Test added local inputs |
| `cross_local_*` | Enriched local inputs plus original Binance momentum | Isolate local feature changes within the cross model |
| `cross_full_*` | The bridge model plus the matching Binance feature bundle | Isolate added Binance features versus the bridge |

A full-cross-versus-original-cross comparison changes both venues' feature sets.
It is labeled a joint bundle effect. Full-cross-versus-bridge holds the local
inputs and Binance momentum fixed, isolating the additional Binance bundle
within this learner. Cross-versus-matched-local comparisons keep the local
features identical. The report retains all **19 feature contrasts and 33
model/constant contrasts** with primary MAE and secondary MSE.

## Observed development results

Lower MAE is better. The table below is rounded to six decimals; the complete
[generated report](../reports/microstructure_ablation_v1/README.md) retains all
models, both sessions and full exported precision. Microprice-only changes are
very small and are not evidence of economic value.

| Model | Dec 3 MAE (bps) | Dec 4 MAE (bps) | Pooled MAE (bps) |
|---|---:|---:|---:|
| local_base | 0.945286 | 3.197511 | 2.071398 |
| local_ofi | 0.945643 | 3.202212 | 2.073927 |
| local_microprice | 0.945286 | 3.197511 | 2.071398 |
| local_both | 0.945643 | 3.202212 | 2.073927 |
| cross_base | 0.950219 | 3.183501 | 2.066860 |
| cross_full_ofi | 0.961842 | 3.181872 | 2.071857 |
| cross_full_microprice | 0.950219 | 3.183501 | 2.066860 |
| cross_full_both | 0.961842 | 3.181872 | 2.071857 |

Adding Binance OFI beyond the intermediate control lowers its pooled MAE, but
the full OFI model still has higher error than the original cross-venue model
and fails the first-session comparison. The intermediate control itself has
higher error than the original. This distinguishes a gain against one control
from an improvement over the existing forecasting system.

All nine new variants beat the three constant controls in both sessions, but
none clears the original-family improvement requirement. No favorable pooled
mean or secondary MSE result overrides a primary session failure.

## Interpretation and research decision

Retain the tested recipe and its failures. Do not add these feature bundles to
the current candidate based on this experiment. No winning model, feature or
horizon is selected, and no fresh evaluation or account action is triggered.

Holding ridge=1 fixed controls the previous learner's recipe; it does **not**
equate model capacity or make the penalty invariant to feature units. Microprice
offset is algebraically half the relative spread times L1 imbalance before
rounding. It adds a spread/imbalance interaction, not an independent measurement.
A small fixed-scale effect cannot distinguish weak information from an
inappropriate functional form or regularization geometry. A training-only
scaling study would be a separately declared development experiment; it would
not turn these inspected dates into an untouched holdout.

The 130 training targets are reused across eleven fits. The 260 evaluation
targets produce 3,640 forecast values including controls, not independent
replications. No p-values, confidence intervals, effective sample size, Sharpe,
execution utility or profitability is reported. Recorded quote availability
does not establish actual historical model, feature or forecast delivery.

## Reproduce and inspect

```bash
uv run --frozen python -m research.bot.microstructure_ablation verify --out reports/microstructure_ablation_v1
uv run --frozen python -m research.bot.microstructure_ablation write --out data/raw/microstructure-ablation-review
uv run --frozen --extra dev python -m unittest tests.test_microstructure_ablation -q
```

Use a new output directory. The package includes the nine input CSVs, pinned
recipe, all exact rational coefficients, training-only model identity, all
forecasts, every loss comparison, reports and checksums. Verification rechecks
the parent packages, refits every model and compares every output byte.

CI also passes the freshly replayed original-source feature, microstructure and
execution packages into `replay`, with sockets disabled after archive download:

```bash
uv run --frozen python -m research.bot.microstructure_ablation replay \
  --microstructure-source data/raw/causal-microstructure-reproduced \
  --feature-source data/raw/source-model-features-reproduced \
  --execution-source data/raw/released-execution-reproduced \
  --out data/raw/microstructure-ablation-reproduced
```

The local workbench links **Test OFI and microprice forecast improvements**. Its
verified read-only report preserves all comparisons after reopening. Source
hashes establish replay consistency; original-archive selection is a separate
check, and neither authenticates venue truth or historical UTC/delivery.
Qualified fresh evaluation, target-instrument execution calibration and justified
inference remain required before advancement.
