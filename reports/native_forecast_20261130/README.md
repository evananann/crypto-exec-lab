# Native-clock price forecast ablation — November 30, 2026

**Status: DESCRIPTIVE_ONLY. Trading decision: DO NOT DEPLOY.**

## Question and result

Does lagged Binance price information improve a five-second OKX mid-return forecast
relative to OKX information alone? **All four declared Binance variants worsen MAE relative to the local model. All four slightly improve MSE relative to the local model.** The local model's MAE is 1.122003 bps versus 1.114178 bps for zero return. The evidence is metric-dependent and does not establish a robust forecast improvement. Positive paired MAE difference means lower candidate forecast loss. Any observed gain is conditional on this date, common support and unverified native-clock alignment; it does not establish execution value or a population advantage. **Research decision: do not advance this model as a validated improvement; require a separately declared cross-date replication before reconsideration.**

This independent retrospective study uses September 1, 2023 originals. The protocol
was committed at `4331d79ae0c861e88168ecc8d336d4f5f73f447a`. Replay/estimator plus synthetic tests were
committed at `5db8bcf` before raw sampling, and the numerical arithmetic audit at
`2b0e0a87e86478f975934da69b7954fb8a30d325` before model evaluation. These freezes prevent
within-experiment changes; they do not make this an independently registered or
prospective holdout. The date was selected for available matching original archives.

- train: 42,680 eligible calendar points
- validation: 14,374 eligible calendar points
- evaluation: 28,614 eligible calendar points

| Model/control | MAE (bps) | MSE (bps²) | MSE skill vs zero | Paired MAE improvement vs local (bps) |
| --- | ---: | ---: | ---: | ---: |
| local | 1.122003 | 4.499961 | -0.003783 | — |
| local_plus_binance_lag_0 | 1.129551 | 4.466947 | 0.003581 | -0.007548 |
| local_plus_binance_lag_100 | 1.131021 | 4.482156 | 0.000189 | -0.009018 |
| local_plus_binance_lag_500 | 1.128878 | 4.492125 | -0.002035 | -0.006875 |
| local_plus_binance_lag_1000 | 1.129702 | 4.497173 | -0.003161 | -0.007699 |
| zero | 1.114178 | 4.483002 | 0.000000 | — |
| training_mean | 1.116165 | 4.483032 | -0.000007 | — |

![All declared lag cases](comparison.svg)

Train: 00–12 UTC; diagnostic validation: 12–16 UTC; evaluation: 16–24 UTC.
All models share one eligibility mask across all lag cases. Ridge λ=1 and training-only
normalization are fixed. Lookbacks stay inside each split; labels plus a five-second
embargo end strictly before the split boundary. Validation never selects or refits.
`result.json` includes every phase and descriptive evaluation-hour loss table.

## Opportunity accounting

All 86,400 one-second calendar points are retained in `features.npz`, including
ineligible points and rejection masks. Counts below overlap; they are not additive.
Zero placeholders on ineligible rows are storage values, never observed zero returns.

| Reason | Calendar points |
| --- | ---: |
| leader_0_current_unavailable | 128 |
| leader_0_lookback_1000_unavailable | 129 |
| leader_0_lookback_5000_unavailable | 133 |
| leader_1000_current_unavailable | 129 |
| leader_1000_lookback_1000_unavailable | 130 |
| leader_1000_lookback_5000_unavailable | 134 |
| leader_100_current_unavailable | 67 |
| leader_100_lookback_1000_unavailable | 68 |
| leader_100_lookback_5000_unavailable | 72 |
| leader_500_current_unavailable | 9 |
| leader_500_lookback_1000_unavailable | 10 |
| leader_500_lookback_5000_unavailable | 14 |
| local_current_unavailable | 1 |
| local_lookback_1000_unavailable | 2 |
| local_lookback_5000_unavailable | 6 |
| split_boundary_or_embargo | 48 |
| target_unavailable | 5 |

## What is and is not measured

- Binance `event_time` and OKX `ts` are publisher clocks, not measured receive times.
  Lag cases are information shifts, not calibrated wire latency or clock corrections.
- Quotes are strictly earlier than each query, at most 500 ms old. Same-ms updates
  cannot leak into that query; missing endpoints never extend beyond recorded data.
- OKX native sizes are used only for zero/nonzero book updates. Historical contract
  conversion remains unverified. Crossed, empty or over-400-side states stay invalid
  until a valid snapshot; no truncation, record sorting or repair occurs.
- Complete-case support includes future target availability. It is retrospective
  and cannot serve as a deployable admission rule. Gaps and absent sequence IDs mean
  full feed completeness remains unverified.
- One day and overlapping labels do not support independent-observation inference,
  p-values, confidence intervals, annualized Sharpe or a general alpha claim.
- No orders, fills, commissions, funding, cash P&L, maker savings or execution edge
  are estimated. This does not change the original registered conclusion or qualify
  the prospective matched-policy execution study.

## Reproduce and inspect

`design.json`, `manifest.json` and `result.json` bind the protocol, source archives,
full native-member scans, replay implementation and derived features. The source
inspections and official download receipts remain in
[the source review](../run_review_20261130/README.md).

Offline arithmetic audit (no download, refitting or new market observations):

```bash
uv run --frozen python -m research.autolab.native_forecast --verify \
  --out reports/native_forecast_20261130
```

A fresh raw reconstruction requires both exact original archives, approximately
456 MB compressed / 3.55 GB member bytes, in a local source directory. Use new output
directories; the commands refuse overwrite. Archive hashes, complete member hashes,
counts and container integrity are checked against the fixed source inspections.

```bash
uv run --frozen python -m research.autolab.native_grid \
  --source data/raw/historical-pair-20230901-20261130 --out data/raw/new-native-samples
uv run --frozen python -m research.autolab.native_forecast \
  --samples data/raw/new-native-samples --out data/raw/new-native-result
```

Next scientific step: independently declared cross-date replication with verified
clock semantics. A prospective economic test still needs qualified receive-time
captures and matched execution outcomes. Forecast-loss changes alone cannot authorize trading.
