# Training-only standardization: development comparison

Question: does training-only z-score scaling change the OFI/microprice ablation,
and does adding those features then beat an equally standardized baseline?

**Finding: no consistent standardization gain; no model or normalization selected.**
None of eleven standardized models improves its fixed-scale counterpart in both
sessions. None of nine enriched models clears the joint descriptive feature
screen. These are the same inspected development recordings, not a fresh holdout,
independent replication, statistical conclusion or trading approval.

## Controlled design

The [pinned recipe](../research/bot/examples/training-standardization.json) was
saved before standardized calculations, after inspecting the fixed-scale failure.
This is a retrospective development follow-up, not independent preregistration.
December 2 supplies 130 training rows; December 3 and 4 each supply 130 evaluation
rows. All 11 fixed-scale models, their coefficients and forecasts, all 11
standardized counterparts, and three unchanged constant controls remain.
There is no scale, ridge, horizon or winner search.

Seven shared input columns use their December 2 mean and population variance
(`ddof=0`), computed once from features alone. The old physical unit conversions
precede scaling. The intercept stays unscaled and unpenalized; targets stay in
bps. A training-constant column receives zero slope, even if it later varies.
Missing or invalid source rows block the shared benchmark; they are not imputed.
Evaluation features and labels never change scalers, coefficients or model IDs.

The objective remains sum of squared errors plus ridge parameter one. For
`z_j = (x_j - mean_j) / sqrt(variance_j)` and raw slope
`b_j = w_j / sqrt(variance_j)`, the standardized penalty is exactly
`sum_j variance_j * b_j**2`. Centered raw-coordinate normal equations therefore
implement conventional z-score ridge using exact rational arithmetic, without
rounding irrational square roots. Exported coefficients use the original physical
coordinates; displayed standard deviations never enter fitting. Independent NumPy
z-score fits check every learned model, forecast and reported loss comparison.

Standardization changes the effective ridge prior. It does not establish equal
model capacity: correlated or duplicate columns also change shrinkage. Microprice
offset is a spread/imbalance interaction, not an independent market measurement.

## Results retained in full

MAE below is forecast error in bps, not profit. Lower is better.

| Model | Dec 3 fixed | Dec 3 standardized | Dec 4 fixed | Dec 4 standardized | Pooled fixed | Pooled standardized |
|---|---:|---:|---:|---:|---:|---:|
| Local baseline | 0.945286 | 0.956844 | 3.197511 | 3.171392 | 2.071398 | 2.064118 |
| Cross-venue baseline | 0.950219 | 0.964537 | 3.183501 | 3.158494 | 2.066860 | 2.061515 |
| Local OFI + microprice | 0.945643 | 0.975966 | 3.202212 | 3.232763 | 2.073927 | 2.104365 |
| Full cross OFI + microprice | 0.961842 | 0.997246 | 3.181872 | 3.304418 | 2.071857 | 2.150832 |

Standardizing the simple baselines improves pooled error through December 4,
while worsening December 3. This cannot override the both-session requirement.
All nine standardized enrichments have higher pooled MAE than their standardized
original family baseline. Some microprice variants look better than a fixed-scale
baseline in pooled error; the equally standardized baseline is stronger still.
Credit for changing the regularization geometry must not become evidence of
incremental feature information.

The [complete generated report](../reports/training_standardization_v1/README.md)
retains all 25 model/control rows and separate screen flags. Its
[result.json](../reports/training_standardization_v1/result.json) includes all
58 feature/scaling contrasts, 66 model/constant contrasts, primary MAE and
secondary MSE for both sessions and pooled data. Intermediate cross-venue models
separate local additions from additional Binance features. The entire prior
fixed-scale study and its failed finding reproduce byte for byte.

The 130 unique training targets are reused across 22 fits. The 6,500 stored
forecast values are not independent observations or trades. Overlapping five-second
targets and the short inspected sessions do not justify p-values, confidence
intervals, effective sample size, Sharpe, profitability or population claims.
No qualified delivery timestamps, new observations or account actions are added.

## Reproduce and inspect

From the repository root:

```bash
uv run python -m research.bot.training_standardization verify --out reports/training_standardization_v1
uv run python -m research.bot.training_standardization write --out data/raw/training-standardization-local
uv run python -m unittest tests.test_training_standardization -q
```

For the original-source pipeline, first reconstruct the parent ablation as in
[MICROSTRUCTURE_FORECAST_ABLATION.md](MICROSTRUCTURE_FORECAST_ABLATION.md), then:

```bash
uv run python -m research.bot.training_standardization replay --parent-study data/raw/microstructure-ablation-reproduced --out data/raw/training-standardization-reproduced
```

The original-source CI job reconstructs both studies offline from the three
pinned archive assets. Verification recomputes scalers, coefficients, forecasts,
metrics and reports; replacing checksums does not validate altered output.
Use a new output directory for each replay. The local workbench links to the
verified read-only `/training-standardization.html` report, with separate fixed
and standardized results. A verification failure returns an unavailable report.

**Research decision:** retain both regimes and every failed variant. No feature,
model or normalization is promoted. A separately frozen fresh evaluation must
justify the feature set, normalization, regularization and inference before any
advancement; execution economics and target-instrument qualification remain
separate gates. The current decision remains `DO_NOT_DEPLOY`.
