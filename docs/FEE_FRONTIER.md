# What commission could the recorded move support?

The fee frontier answers a narrow economic question: **on the original fixed
recorded-book opportunity set, how much per-fill commission can the observed
price-only mean pay before its conditional mean reaches zero?** It does not
answer whether an executable strategy has positive expected value.

In the workbench, expand **Could the recorded move pay the trading costs?** and
verify the source. Choose the recorded cohort, assumed commission on each fill,
and an additional round-trip penalty. Every original delay remains visible.
A positive hypothetical mean never changes **DO NOT DEPLOY**.

## Measured boundary

On the full available set, at a fixed **50 ms** entry delay:

| Quantity | Source-backed value |
|---|---:|
| Price-only round trip, including both spread crosses | +0.260364 bps |
| Entry-plus-exit commission exposure factor | 2.000006304 |
| Algebraic zero-mean fee, per fill | 0.130182 bps |
| Mean at assumed 5 bps commission per fill | -9.739667 bps |
| Supplement coverage | 22 / 56 scheduled slots |
| Available dates / overlapping signals | 21 / 11,441 |

The quote-based counterfactual uses **0.001 BTC** orders with a one-second exit
measured from the signal; a longer entry delay shortens the holding period.
The dates receive equal weights. Signals overlap, share market moves and do not
constitute independent trades or an inventory-constrained portfolio. Eligibility
uses future quote/depth availability on the ex-post common set. Missing and
excluded slots are not assigned zero returns.

The [original supplement](../reports/latency_cost_20261124/README.md) already
published its scenarios and a signal-mid-normalized frontier. This interface
adds an explicitly **entry-notional-normalized** budget and hypothetical extra
cost sensitivity. Those boundaries are slightly different because their weights
and denominators differ. Neither replaces the original primary result.

## Exact fee convention

For entry price `Pe`, exit price `Px`, side `s` (+1 buy, -1 sell), quantity `q`
and commission `f` bps on each fill:

```text
gross_cash = s × q × (Px − Pe)
commission_cash = q × (Pe + Px) × f / 10,000
net_bps = gross_cash / (q × Pe) × 10,000 − (1 + Px/Pe) × f
```

The entry leg costs `f` bps of entry notional. The exit leg costs `(Px/Pe) × f`
on that same denominator; it is not automatically another `f`. Selling at 200
and covering at 100 gives a commission factor of 1.5; buying at 100 and selling
at 200 gives a factor of 3. Short-side signs affect gross P&L, not the positivity
of the commission charges. The quantity cancels in normalized returns; that does
not establish scalable fills or capacity.

For the original equal-day means, the source's same-price fee cells establish
`net(f) = a − b × f`. The module derives `a` and `b` from the zero/one-bps cells,
then verifies the three/five-bps cells and common observed dates at every delay.
The original publication verifier also reaggregates all saved sessions and
recomputes selected source-linked trace examples. It does **not** replay the
large raw tapes on each button press or authenticate exchange fills.

With additional hypothetical round-trip cost `c` in entry-notional bps:

```text
scenario_net_bps = a − b × f − c
fee_budget_bps_per_fill = (a − c) / b
```

Both recorded spread crosses are already embedded in `a`; do not deduct them
again as a new spread penalty. The extra cost is a user assumption, not measured
slippage, a fixed-dollar fee, a stop-loss or a leverage adjustment. A negative
budget is retained as negative: it would require an assumed rebate and does not
identify a real fee tier or a maker strategy. The interface accepts nonnegative
commission assumptions only. Changing assumptions does not calibrate them.

## Reproduce offline

```bash
uv sync --frozen
uv run --frozen python -m research.bot.fee_frontier \
  --fee-bps-per-fill 5 --additional-cost-bps 0 \
  --out data/raw/execution-fee-frontier
```

Use a fresh output directory. JSON, Markdown, HTML and checksums retain all three
original cohorts, all six delays, all four original fee cells per delay, the
additional scenario, source/method hashes, and the source-reproduction receipt.
Development and the already-inspected historical holdout stay separate; the
full view is the original published full aggregation, not a new validation set.
No scenario is selected as an optimized trading policy.

## Decision and remaining evidence

At the assumed 5 bps per fill the recorded price move cannot pay the commissions,
even before adding unmodeled execution penalties. A lower entered fee can make
the arithmetic positive but does not fix missing coverage, fill races, impact,
funding, perpetual margin or statistical precision. No confidence interval,
Sharpe ratio, capital-growth claim, fee-tier availability or deployment clearance
is generated. Forecast MAE improvements are not gross trading returns and must
never be entered here as if they were.

The original scientific disposition remains inconclusive, and the decision
remains **DO NOT DEPLOY**. The separate December 2–4 forecast campaign, its
estimator and its evaluation rules are unchanged.
