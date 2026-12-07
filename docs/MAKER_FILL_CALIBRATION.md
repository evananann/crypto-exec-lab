# Check execution predictions against reconciled fills

This implements a software component of roadmap **stage 4: validate execution**.
It scores supplied fill forecasts against a complete normalized demo-maker
lifecycle. It does not establish that the existing simulator is calibrated or
that any strategy earns money. Actual target-matched, out-of-time calibration
remains unestablished.

## Target and fixed metrics

The primary forecast is **probability of any eventual terminal fill under the
recorded submission/cancellation behavior**. The secondary forecast is expected
terminal filled quantity divided by requested quantity. The targets include
rejected submissions. They are not conditional on acceptance and do not isolate
queue position from later cancellation actions.

- Primary: mean Brier error, `(predicted_probability − any_fill_indicator)^2`.
- Secondary: mean absolute error of terminal fill fraction.
- Diagnostic: signed fill-fraction bias, predicted minus observed.

Both metrics use every declared order with equal weight. Fixed controls predict
zero fill and full fill. Lower errors on the supplied sample are descriptive;
there is no control selection, fitted correction, confidence interval or promotion.
Fraction error is in quantity fractions, not bps, returns or dollars.

Five fixed probability bins are `[0, .2)`, `[.2, .4)`, `[.4, .6)`, `[.6, .8)` and
`[.8, 1]`. Each reports count, mean prediction and observed any-fill rate. Empty
bins have null means, not a zero observed rate. Small sample counts are visible;
the table does not establish population calibration.

## Synthetic example

```bash
uv run --frozen python -m research.bot.maker_fill_calibration \
  --predictions research/bot/examples/maker-fill-predictions-synthetic.json \
  --lifecycle research/bot/examples/maker-lifecycle-synthetic.json \
  --out data/raw/maker-fill-calibration

uv run --frozen python -m research.bot.maker_fill_calibration \
  --predictions research/bot/examples/maker-fill-predictions-synthetic.json \
  --lifecycle research/bot/examples/maker-lifecycle-synthetic.json \
  --verify data/raw/maker-fill-calibration
```

The three invented orders include a half-filled cancellation, a full fill and a
rejection. One repeated fill notification is reconciled once. Candidate Brier
error is approximately **0.136667**; zero/full controls are **0.666667/0.333333**.
Candidate fill-fraction MAE is **0.300000** versus **0.500000** for both controls.
These hand-supplied forecasts demonstrate arithmetic only, not an execution-model
result or an empirical finding.

The workbench's **How accurate are maker fill predictions?** panel recomputes this
synthetic example read-only. It does not load private forecasts or contact OKX.

## Private input contract

Use a normalized lifecycle matching [the existing intake](MAKER_LIFECYCLE_INTAKE.md),
with a prediction manifest shaped like the example:

| Manifest field | Required value |
|---|---|
| `schema_version` | Integer `1`. |
| `family` | `maker_terminal_fill_calibration_v1`. |
| `evidence_kind` | Match lifecycle: `synthetic` or `user_supplied`. |
| `environment`, `clock`, `session_id` | Match the source demo session and local monotonic nanosecond clock. |
| `instrument` | Match source metadata: `BTC-USDT-SWAP`. |
| `primary_metric` | `brier_any_fill`. |
| `target` | `eventual_terminal_fill_under_recorded_actions`. |
| `predictions` | Exactly one row for every declared order, including rejections. |

Each prediction has exactly `order_id`, integer `local_prediction_ns`,
`probability_any_fill` and `expected_fill_fraction`. The two predictions are
explicit fixed-point decimal strings in `[0, 1]`. Declared prediction time must be
**strictly before** that order's intent on the same declared clock. Ties, missing,
duplicate or unknown order IDs block the result. A future lifecycle-file hash is
not a required prediction input; audit output binds both source files afterward.

A coherent joint forecast satisfies
`probability × lot_size / requested_size <= expected_fraction <= probability`
under the supplied lot metadata. Violations are flagged, but never removed from
scores; otherwise a model could improve its reported error by excluding bad rows.

## Reconciliation and limits

The original lifecycle validator checks contract units, all declared orders,
unique fills, fees and terminal cumulative quantities before scoring. A terminal
snapshot may precede a delayed fill notification; reconciliation uses the whole
export. Missing intents, acknowledgments, terminal records or cancel responses
make **all scores null**, with declared orders retained and zero scored. Conflicting
quantities block the report. No convenient complete-order subset is selected.

The target is eventual terminal fill, **not fill by a fixed horizon**. Local receipt
times do not identify venue execution/cancel races. Venue timestamps are never
subtracted from local prediction times. The score does not validate execution
prices, fees, market impact, PnL, inventory, funding or causal maker-defense savings.

Private `user_supplied` inputs require output outside the repository. They yield
**UNVERIFIED_FILL_PREDICTION_DIAGNOSTICS**, not an authenticated empirical calibration.
Matching IDs and timestamps are declarations; the tool cannot prove when forecasts
were created, whether they were outcome-blind, whether every account order was
exported, or whether observations are independent. A capture/commitment protocol,
qualified host, native-source audit, development/validation separation and fresh
target-matched evidence remain necessary.

Verification recomputes source reconciliation, scores and reports with exact
input/method bindings. Original IDs/session IDs are omitted from reports; row
indices refer back to the original declared-order list. Preserve private source
files and mappings. Output cannot overwrite an existing run or be nested inside
a sealed source folder. No observations or orders are created by scoring.
