# Can faster execution rescue this taker signal?

**Removing the modeled entry delay does not clear the quoted fee hurdle on the recorded common set.**

At the fixed 5 bps commission per fill, moving from 50ms to zero delay changes the signal-notional mean from -9.739638 to -9.412084 bps: +0.327555 bps. The zero-delay shortfall is 9.412084 bps.

Coverage: 22/56 planned slots, 21 observed dates, 11441 overlapping signals on the ex-post common set. These are not independent executed trades.

Denominator: Signal-mid notional bps; equal observed-day means of equal available-session means. Separate entry-notional returns are preserved in result.json and are not used in the additive bridge.

## Fixed primary contrast: net-change bridge

| Component | Contribution to zero-minus-50ms net (bps) |
|---|---:|
| gross move change | +0.000000000 |
| latency drag saving | +0.328466579 |
| entry spread saving | -0.000896349 |
| exit spread saving | +0.000000000 |
| entry fee saving | -0.000015597 |
| exit fee saving | +0.000000000 |
| Total reconciled net change | +0.327554633 |

This recovers 3.363% of the reference conditional mean shortfall. This ratio is not an account return or a causal execution-effect estimate.

Zero-delay algebraic break-even commission: 0.293966 bps per fill on these fixed paths and weights; not an available account fee tier.

## All original phase, delay and fee scenarios

| Phase (already inspected) | Delay ms | Fee bps/fill | Net on signal-mid notional bps |
|---|---:|---:|---:|
| development | 0 | 0 | +0.569056 |
| development | 0 | 1 | -1.430947 |
| development | 0 | 3 | -5.430953 |
| development | 0 | 5 | -9.430959 |
| development | 25 | 0 | +0.373856 |
| development | 25 | 1 | -1.626144 |
| development | 25 | 3 | -5.626144 |
| development | 25 | 5 | -9.626144 |
| development | 50 | 0 | +0.246544 |
| development | 50 | 1 | -1.753455 |
| development | 50 | 3 | -5.753453 |
| development | 50 | 5 | -9.753451 |
| development | 100 | 0 | +0.207116 |
| development | 100 | 1 | -1.792883 |
| development | 100 | 3 | -5.792881 |
| development | 100 | 5 | -9.792879 |
| development | 250 | 0 | +0.115985 |
| development | 250 | 1 | -1.884017 |
| development | 250 | 3 | -5.884019 |
| development | 250 | 5 | -9.884022 |
| development | 500 | 0 | +0.039114 |
| development | 500 | 1 | -1.960886 |
| development | 500 | 3 | -5.960887 |
| development | 500 | 5 | -9.960887 |
| holdout | 0 | 0 | +0.701187 |
| holdout | 0 | 1 | -1.298816 |
| holdout | 0 | 3 | -5.298823 |
| holdout | 0 | 5 | -9.298829 |
| holdout | 25 | 0 | +0.458913 |
| holdout | 25 | 1 | -1.541092 |
| holdout | 25 | 3 | -5.541103 |
| holdout | 25 | 5 | -9.541114 |
| holdout | 50 | 0 | +0.343269 |
| holdout | 50 | 1 | -1.656737 |
| holdout | 50 | 3 | -5.656749 |
| holdout | 50 | 5 | -9.656761 |
| holdout | 100 | 0 | +0.274261 |
| holdout | 100 | 1 | -1.725746 |
| holdout | 100 | 3 | -5.725760 |
| holdout | 100 | 5 | -9.725775 |
| holdout | 250 | 0 | +0.154413 |
| holdout | 250 | 1 | -1.845596 |
| holdout | 250 | 3 | -5.845612 |
| holdout | 250 | 5 | -9.845628 |
| holdout | 500 | 0 | +0.083100 |
| holdout | 500 | 1 | -1.916910 |
| holdout | 500 | 3 | -5.916928 |
| holdout | 500 | 5 | -9.916946 |
| full | 0 | 0 | +0.587932 |
| full | 0 | 1 | -1.412071 |
| full | 0 | 3 | -5.412077 |
| full | 0 | 5 | -9.412084 |
| full | 25 | 0 | +0.386007 |
| full | 25 | 1 | -1.613994 |
| full | 25 | 3 | -5.613995 |
| full | 25 | 5 | -9.613997 |
| full | 50 | 0 | +0.260362 |
| full | 50 | 1 | -1.739638 |
| full | 50 | 3 | -5.739638 |
| full | 50 | 5 | -9.739638 |
| full | 100 | 0 | +0.216709 |
| full | 100 | 1 | -1.783292 |
| full | 100 | 3 | -5.783292 |
| full | 100 | 5 | -9.783292 |
| full | 250 | 0 | +0.121474 |
| full | 250 | 1 | -1.878528 |
| full | 250 | 3 | -5.878533 |
| full | 250 | 5 | -9.878537 |
| full | 500 | 0 | +0.045398 |
| full | 500 | 1 | -1.954604 |
| full | 500 | 3 | -5.954607 |
| full | 500 | 5 | -9.954610 |

## Research and operational decision

Retain DO NOT DEPLOY. Faster engineering alone does not fix the observed fee gap in this recorded replay. This is a retrospective conditional diagnosis, not proof about every latency strategy or an identified live-fill effect. Retain the original scientific disposition: inconclusive_missing_coverage_or_precision.

- Descriptive fixed contrast on already-inspected, ex-post common opportunities, not a new registered experiment, untouched holdout or identified causal latency effect.
- All additive contributions use signal-mid notional. The separate entry-notional returns are retained but never inserted into this waterfall or subtracted from signal-notional components.
- Each observed day receives equal weight; within each day the original available-session means are equally weighted. Signals overlap; missing slots are not zero outcomes and counts are not independent trades.
- Zero-delay replay uses only quotes available by the original signal record. It is a hypothetical recorded-book benchmark, not achievable transport, race performance, actual fill probability or a best possible execution bound.
- Gross endpoint movement and exit quotes are held fixed. Changing arrival also changes entry spread and entry fee, so the net gain is not simply the latency-drag component.
- All six original delays, four fee assumptions and three phases remain visible. Historical holdout data are already inspected; no delay, phase or fee tier is selected as a winner.
- Algebraic break-even fees hold prices, fills, depth eligibility and weights fixed. They are not an available account fee tier, maker rebate, price-impact model or funding/margin reconciliation.
- Saved original replay outputs are verified and reaggregated. This report does not replay raw market tapes, submit orders, acquire new observations or establish population significance.

Source: [original latency/cost replay](https://github.com/evananann/crypto-exec-lab/tree/main/reports/latency_cost_20261124). Saved outputs are reaggregated; raw tapes are not replayed by this report.
