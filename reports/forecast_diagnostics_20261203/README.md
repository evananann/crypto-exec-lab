# Why did the fitted forecasts lose to zero?

**Decision: keep both campaign verdicts unchanged and withhold advancement.**
This is a post-outcome diagnostic of the original December 2 and 3 public-feed
sessions, not another experiment or another independent replication. The final
December 4 slot remains pending. No capture, model fit or parameter search occurs.

## Measured attribution

For realized follower return `y` and forecast `f`, the exact sample identity is:

`MSE(f) = mean(y²) + mean(f²) − 2 × mean(f × y)`

Predicting zero incurs `mean(y²)`. A fitted forecast only improves MSE when its
alignment term exceeds its squared size. These are **raw moments**, not centered
covariance. All components below have units **bps²**. This secondary diagnosis
does not replace **MAE**, the primary loss fixed by the campaign.

| UTC day / model | Forecast squared size | Twice alignment | MSE excess vs zero |
|---|---:|---:|---:|
| December 2 / local | 0.103816 | +0.028791 | +0.075024 |
| December 2 / candidate | 0.132320 | -0.005239 | +0.137559 |
| December 3 / local | 0.157323 | +0.073196 | +0.084126 |
| December 3 / candidate | 0.164406 | +0.099261 | +0.065146 |

The candidate's December 2 forecasts were negatively aligned with the observed
returns: their squared size and negative alignment both increased squared error.
On December 3, adding leader information increased alignment relative to the
local model, and reduced observed MSE by 0.018981 bps². Alignment still fell short
of the forecast's squared size, leaving the candidate worse than zero.

![Exact squared-error attribution, separately by session and model](mse-attribution.png)

Every session retains all 130 declared evaluation opportunities. The diagnostic
also reports sample mean errors, directional hit counts with zero/tie denominators,
and MAE better/worse/equal counts. It performs no confidence-interval calculation
or significance test. Original adjusted MAE intervals include zero on both days;
see the [unaltered campaign report](../forecast_replication_20261203/report.md).

## Reproduce without account credentials or network access

```bash
uv sync --frozen
uv run --frozen python -m research.bot.forecast_diagnostics \
  --published --out data/raw/reproduced-forecast-attribution
```

The checked-in CSV and metadata files are exact copies of the **original Release
members**, not rounded exports. The command verifies their hashes against each
historical archive-member index and recomputes losses and coverage against the
original published session result. It then requires exact agreement with the
published diagnostic JSON. A changed input, reindexed replacement ledger, altered
numeric result, future feature cutoff or malformed calendar stops processing.
The original raw tapes remain available through each dated campaign publication.

For another supplied forecast ledger using the existing schema:

```bash
uv run --frozen python -m research.bot.forecast_diagnostics \
  --data /path/to/predictions.csv --metadata /path/to/metadata.json \
  --out data/raw/my-forecast-attribution
```

Preserve the complete calendar and existing exclusions. Excluded observations
never become zero returns; no eligible values yields unavailable metrics.
A generic supplied-ledger diagnostic does not inherit public-archive provenance.
Both commands require a fresh output directory and produce JSON, Markdown, HTML
and checksums. In the local workbench, select **Explain forecast errors** to rerun
the published diagnosis offline; a failed check never displays a successful table.

To regenerate the figure from the verified published numeric result:

```bash
uv run --frozen python reports/forecast_diagnostics_20261203/plot.py \
  --out /tmp/mse-attribution.png
```

## Research action and limits

The useful development question is whether the training recipe produces stable
forecast magnitudes and alignment on longer, separate development recordings.
This diagnosis alone cannot distinguish estimation noise, regime change, weak
features or structural lack of predictability. It does not prove miscalibration.
Do not estimate a shrinkage factor, change the loss or select a new model on these
evaluation points and then present the same points as validation. Any later
baseline-centered or zero-shrunk challenger needs a declared development recipe,
a retained finite comparison family and untouched evaluation data **after** the
current frozen campaign. Do not add it to the December 4 arm.

No pooled daily statistic, new observation, significance claim, fitting,
automatic model promotion, execution simulation or order submission is made.
Forecast error does not measure transaction-cost feasibility, fill quality,
capacity or P&L. Hashes preserve provenance, not independent preregistration or
proof that supplied forecasts were constructed causally.
