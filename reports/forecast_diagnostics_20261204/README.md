# What failed in the completed forecast campaign?

**Research decision: keep all three benchmark-failure verdicts and withhold advancement.**
This report diagnoses the already-inspected December 2–4 recordings. It adds no
market observations, independent replications, fitted models or significance tests.
The earlier [December 3 diagnosis](../forecast_diagnostics_20261203/README.md) is
preserved as its historical two-session snapshot.

## December 4: positive forecasts against a negative average outcome

The candidate predicted an average **+5.363617 bps**, while the realized return
averaged **−1.122185 bps**. Its average signed error was **+6.485802 bps**.
It predicted the correct direction at **61/129** nonzero-target points (47.29%),
and its absolute error exceeded predicting zero at **107/130** eligible points.
The zero-target point stays in the loss calculation, though it is excluded from
the directional denominator.

The primary-loss identity is evaluated point by point:

`MAE excess versus zero = mean(|forecast − target| − |target|)`

| Candidate category | Points | Contribution to MAE excess (bps/opportunity) |
|---|---:|---:|
| Opposite direction | 68 | +2.826068 |
| Correct direction, magnitude > twice target magnitude | 38 | +0.909587 |
| Nonzero forecast when target is zero | 1 | +0.050380 |
| Other same-direction forecasts | 23 | −0.419256 |
| Zero forecasts | 0 | 0.000000 |
| **Total** | **130** | **+3.366779** |

Each contribution divides by **all 130 opportunities**, not its selected category
count. The twice-target boundary follows directly from absolute loss; it is not
a tuned signal threshold. Same-direction-other includes helpful forecasts and
boundary ties. This partitions the primary MAE, rather than explaining a different
loss and treating it as the registered decision metric.

The secondary squared-error identity also reconciles:

`60.023280 = 17.311368 + 34.116502 − (−8.595411) bps²`

Here the terms are candidate MSE, zero MSE, forecast squared size, and twice the
forecast-target raw cross-moment. Negative alignment and nonzero forecast size
both add squared error on this sample. These are raw moments, not covariance.

## All dates retained

| UTC date | Candidate MAE | Zero MAE | Candidate MAE excess | MAE-worse points |
|---|---:|---:|---:|---:|
| December 2 | 1.009088 | 0.982956 | +0.026132 | 67/130 |
| December 3 | 1.111496 | 1.024563 | +0.086933 | 82/130 |
| December 4 | 6.589971 | 3.223192 | +3.366779 | 107/130 |

[report.md](report.md) retains both models, all three dates, every loss component
and original coverage. [result.json](result.json) includes exact values and counts.
The short windows have overlapping five-second labels; these are not independent
trades, continuous daily coverage or a pooled significance test.

![Primary loss and its exact attribution for each original session](attribution.png)

## Interpretation and next action

The December 4 deterioration includes a strong positive sample bias, wrong-sign
errors and overshoots. Realized target MAE also rose relative to the earlier
windows. These observations describe a changed sample; they do **not** identify
whether estimation noise, spread-feature instability, clock issues, regime change
or another mechanism caused the error. No causal market diagnosis or population
impossibility follows from three short sessions.

Do not reverse the forecast, fit a shrinkage factor or choose a new threshold on
these points and present them as untouched validation. A future challenger needs
separate development decisions, a finite disclosed family and new evaluation.
Forecast loss is not execution profit; it cannot establish maker savings.

The [next economic decision and evidence specification](../../docs/QUOTE_DEFENSE_STUDY.md)
asks whether Binance information improves an OKX keep/cancel decision. Its current
[evidence gate](../quote_defense_readiness_20261204/report.md) explicitly reports
missing target-maker/cancel and counterfactual identification evidence. The design
is unregistered and authorizes no new orders, collection or deployment.

## Reproduce

```bash
uv run --frozen python -m research.bot.campaign_diagnostics \
  --published --out data/raw/reproduced-closed-campaign-diagnosis
```

The six CSV/metadata inputs are exact original Release members, checked against
the historical member indices. The command recomputes the original losses and
coverage before attributing them, then requires exact agreement with this result.
It neither downloads data nor contacts an account. Altered inputs, reindexed
replacement ledgers and fabricated components fail verification. Public hashes
preserve provenance but do not authenticate the venues or prove unseen data.

In the workbench, **Explain forecast errors** now shows all three sessions and
the primary MAE contributions. The old two-date CLI and report remain unchanged.

To regenerate the figure from verified values, use a fresh output path:

```bash
uv run --frozen python reports/forecast_diagnostics_20261204/plot.py \
  --out /tmp/closed-campaign-attribution.png
```
