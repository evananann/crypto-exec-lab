# Explain native execution errors before changing the model

The [later observed spot check](OBSERVED_SPOT_REPEAT.md) retained one raw fee
prediction mismatch in the earlier batch and none in the later batch. A raw
mismatch alone does not identify the fee rate as the cause: fees can be charged
on a different realized quantity or notional from the replay's prediction.

This offline diagnostic explains both batches using exact rational arithmetic.
It preserves the parent reports, all twelve anonymous orders, and all six fixed
delay comparisons. The [report](../reports/spot_error_attribution_20261215/README.md)
and complete CSV/JSON trace reproduce from the original verified public parents.
The workbench's execution-validation section links **Explain quantity, price and
native fee differences**, with a verified JSON download beside it.

## Completed finding

At the unchanged 50 ms cutoff, the earlier sell's raw fee difference is
**+0.000000055888 USDT**. Its realized fill price was 64,654.1 USDT rather than the
replay's 64,654.8 USDT, on the same 0.00003992 BTC quantity. Under the already
declared 0.002 fee fraction:

```
price-basis fee effect = -0.00003992 * (64654.1 - 64654.8) * 0.002
                      = +0.000000055888 USDT
```

That exactly explains this raw mismatch. All twelve fills have **zero
observed-basis fee residual** at 50 ms. The earlier mismatch counter stays at one;
its interpretation improves without changing its original definition or source.
This is consistency with a declared rule after observing its charge basis, not
verification of an account fee tier or an independent fee prediction.

| Batch, at 50 ms | BTC cash difference | USDT price component | USDT fee component | USDT total cash difference |
|---|---:|---:|---:|---:|
| Earlier | 0 | +0.001268056 | +0.000000055888 | +0.001268111888 |
| Later | 0 | -0.00008 | 0 | -0.00008 |

Differences are **observed minus same-submitted-order replay**. Positive cash
means more of that native currency than the replay, not trading profit. BTC and
USDT are not added together or converted to a USD wealth estimate. The zero
quantity effects in these batches condition on the submitted orders, including
exit quantities chosen after actual entry fills and fees.

The earlier favorable buy price and adverse sell difference, and the later
adverse buy difference, remain errors in the price approximation. Explaining a
fee component does not erase them or make the fill model accurate.

## Exact accounting conventions

For each leg, let s=+1 for a buy and -1 for a sell; q and n are observed executed
BTC quantity and USDT notional, with n summed from each fill's own quantity and
price. Let q0 and p0 be the replay quantity and price, f the observed fee vector,
and f0 the replay's reported fee vector. All fees retain their signed native
currencies. Observed cash flow is `(s*q, -s*n) + f` in `(BTC, USDT)` units.

The native cash difference is the sum of:

1. Quantity: `(s*(q-q0), -s*(q-q0)*p0)`.
2. Price: `(0, -s*(n-q*p0))`.
3. Fee: `f-f0`.

These are a fixed attribution convention: change quantity at the replay price,
then price at observed quantity. Interactions are assigned accordingly. This is
an algebraic identity, not identification of causal market impact or latency.

The fee difference has a separate four-component waterfall. Define G(q,n) as
`(-rate*q, 0)` for a buy and `(0, -rate*n)` for a sell:

1. Prediction arithmetic: `G(q0, q0*p0) - f0`.
2. Quantity basis: `G(q, q*p0) - G(q0, q0*p0)`.
3. Price basis: `G(q, n) - G(q, q*p0)`.
4. Observed-basis residual: `f - G(q, n)`.

All four sum exactly to `f-f0`. They explain the **fee component** of the cash
waterfall; adding them again beside that total would double-count fees. A
residual can include different rules, rounding, rebates or currency conventions;
it alone does not identify a wrong rate. Mixed native currencies retain both
vector components, and scalar currency interpretation is withheld.

The implementation uses Fraction arithmetic throughout, including per-fill
notionals, and writes exact terminating decimal strings. It does not form a
rounded VWAP to recover notional, use binary floats for cash, silently truncate
small amounts, or change the process-wide Decimal context. Derived amounts have
separate bounds from raw inputs so products smaller than an input field are not
replaced by zero.

## Coverage and source gates

Both parent publications must verify before attribution. Every batch/delay keeps
all six orders. A missing quote, unavailable depth, stale prediction or non-full
prediction retains its row and withholds the complete affected component total;
no complete-case subset or zero substitute is reported. CSV columns remain fixed
even if the first row is unavailable.

The 72 trace rows are twelve existing orders viewed at six assumptions. They add
no trades, time periods, independent replications or untouched observations.
Post-response quote cutoffs stay labelled; no delay or fee rule is selected by
fit. These micro-orders cannot establish capacity or execution behavior at larger
sizes. The diagnostic supplies no inference, account authentication, one-way
latency calibration or target-perpetual validation.

## Reproduce

```bash
uv run --frozen python -m research.bot.spot_error_attribution verify \
  --out reports/spot_error_attribution_20261215
uv run --frozen python -m unittest tests.test_spot_error_attribution -v
```

A separate export needs a fresh output directory. Verification recomputes every
row, component total, CSV and rendered report, and checks both parent inventory
and source bindings. Reindexing checksums after modifying results or a trace does
not reproduce the report. Neither command uses credentials or submits orders.

**Decision: DO_NOT_DEPLOY.** Preserve raw discrepancies, distinguish their
mechanical sources, and plan qualified target-matched evidence before changing
execution assumptions or advancing an economic hypothesis.
