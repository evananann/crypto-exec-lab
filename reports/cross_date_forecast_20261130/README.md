# Frozen-forecast cross-date replication — November 30, 2026

**Status: BLOCKED_INCOMPLETE_REPLICATION. Trading decision: DO NOT DEPLOY.**

**The planned three-date replication is incomplete. No overall loss estimate or claim of replication is made.**

The question is whether the five fixed September 1 forecasts retain incremental
Binance forecast value on the next three dates. Model coefficients, feature
normalization, the training-mean control, ridge setting and four lags are unchanged.
The protocol was committed at `60805ca659bfa8f21f940aaa5139a1de42ca5a9e` before archive checks or new outcomes;
source identities and evaluation code were committed before feature reconstruction.
This is retrospective work, not an independently registered or prospective holdout.

| Declared UTC date | Disposition | Evaluated common points |
| --- | --- | ---: |
| 2023-09-02 | BLOCKED_SOURCE_PROFILE | 0 |
| 2023-09-03 | DESCRIPTIVE_ONLY | 82,487 |
| 2023-09-04 | DESCRIPTIVE_ONLY | 81,249 |

## Empirical findings and research decision

- 2023-09-03: 0/4 Binance lags reduce MAE and 4/4 reduce MSE versus the fixed local model.
- 2023-09-04: 0/4 Binance lags reduce MAE and 4/4 reduce MSE versus the fixed local model.

These statements describe the valid dates only. They do not fill in the missing
date or establish an advantage across regimes. **Retain research status; do not
advance this model as a validated trading signal.** Forecast error is not execution
P&L. Native publication times do not establish measured cross-venue receive order.

![Per-date differences for every declared lag](comparison.svg)

## Every declared date and control

### 2023-09-02: blocked

binance_STRUCTURE_GATE_FAILED; okx_INITIAL_SNAPSHOT_MISSING. No features, forecasts or losses computed. No replacement date.

### 2023-09-03

| Model/control | MAE (bps) | MSE (bps²) |
| --- | ---: | ---: |
| local | 0.313079 | 0.755510 |
| local_plus_binance_lag_0 | 0.324757 | 0.749707 |
| local_plus_binance_lag_100 | 0.323638 | 0.750618 |
| local_plus_binance_lag_500 | 0.320099 | 0.754118 |
| local_plus_binance_lag_1000 | 0.319705 | 0.753667 |
| zero | 0.305991 | 0.754298 |
| training_mean | 0.309665 | 0.754312 |

### 2023-09-04

| Model/control | MAE (bps) | MSE (bps²) |
| --- | ---: | ---: |
| local | 0.412245 | 0.966795 |
| local_plus_binance_lag_0 | 0.424353 | 0.953297 |
| local_plus_binance_lag_100 | 0.423355 | 0.956917 |
| local_plus_binance_lag_500 | 0.419689 | 0.961423 |
| local_plus_binance_lag_1000 | 0.419367 | 0.961955 |
| zero | 0.406118 | 0.967923 |
| training_mean | 0.409288 | 0.967976 |


## Source failures remain visible

September 2's original Binance file has one publication timestamp exactly at the
following midnight; every transaction timestamp is within the archive date. The
initial strict source gate rejects that spillover. The companion boundary
observation is **not an applied admission change**. Independent OKX prefix inspection
also finds an initial update instead of the snapshot required by the frozen
inspector. No prefix is skipped, no missing snapshot is invented, no record is
sorted or shifted, and the date remains blocked. Its OKX member was not fully scanned
or CRC-validated after the prefix failure. The original downloads, hashes, publisher
checksum and first-row failure witness remain bound in `sources.json`.

## Methods and limits

- Every valid date retains all 86,400 one-second calendar points and rejection masks.
  Evaluation covers each complete date with the original start lookback and ending
  embargo. This differs from the original within-day 16–24 UTC evaluation window.
- Both models and all lags share identical eligibility. Future endpoint availability
  is a retrospective complete-case condition, not a deployable admission rule.
- Freshness ≤500 ms, strict-before queries, target horizon five seconds, features
  and book invalidation rules are unchanged. No quantity conversion is inferred.
- No fitting or standardization update occurs on any replication date. Zero and
  September 1 training-mean controls are retained. Hourly losses are descriptive.
- The declared aggregate is blocked if any fixed date fails. Do not pool the valid
  subset and call it the planned result. Three adjacent dates would still not prove
  generalization across independent regimes. No p-values, confidence intervals,
  annualized statistics, fills, cash P&L or deployment authorization are produced.
- The original registered study and its inconclusive disposition remain unchanged.

## Reproduce

Offline CI verifies fixed model provenance, per-date feature hashes, calendar and
rejection invariants, every reported loss and blocked-date membership. It neither
refits models nor downloads or replays the original archives:

```bash
uv run --frozen python -m research.autolab.cross_date_forecast verify \
  --out reports/cross_date_forecast_20261130
```

For a new raw reconstruction, retain the exact date directories named in
`sources.json`, then run `cross_date_forecast sample` with `--day`, `--directory`,
`--out` and `--source-commit f1c417e88906bc07e3e1b51f1981abbe2761bfd7` for a date whose source gate passed.
Run `cross_date_forecast evaluate` with that sample directory and a fresh output
folder. Outputs refuse overwrite. Source identities must match that exact Git
commit. A source-blocked date cannot be sampled or evaluated.

The next scientific requirement is an explicitly amended source design or qualified
new captures, followed by a separately fixed replication. This report does not
retroactively change admission rules to complete the current experiment.
