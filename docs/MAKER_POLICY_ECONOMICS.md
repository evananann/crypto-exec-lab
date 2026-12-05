# Paired maker policy economics

The economic question is whether a candidate keep/cancel policy improves on both
an OKX-only policy and always keeping the same hypothetical resting quote. The
[retained example](../reports/maker_policy_20261205/README.md) demonstrates the
calculation, not a measured trading edge. It does not implement a signal model,
register a new experiment, or change the closed forecast campaign.

Run and independently verify the complete synthetic example:

```bash
uv run --frozen python -m research.bot.maker_policy \
  --bundle research/bot/examples/maker-policy-synthetic.json \
  --out data/raw/maker-policy-example
uv run --frozen python -m research.bot.maker_policy \
  --bundle research/bot/examples/maker-policy-synthetic.json \
  --verify data/raw/maker-policy-example
```

Use a fresh output directory. JSON, Markdown and standalone HTML reports bind the
exact input and evaluator/mechanism source hashes. Verification recomputes the
result and rendered reports; recomputing a checksum list cannot conceal changed
numbers. Malformed inputs produce a blocked report or nonzero CLI exit, never
partial estimates. The module performs no network requests or order submission.

## Economic accounting

Each opportunity supplies one side, resting price, requested BTC quantity,
displayed BTC depth, trade/cancellation tape and endpoint mid. The quote is
assumed active at offset zero. Actions are supplied and fixed across scenarios;
the evaluator does not learn policies or verify their claimed information source.
A declared feature cutoff must not exceed the decision time. Endpoint marks and
future trades are valuation inputs, never policy inputs.

For policy p at opportunity t, marked utility in USDT is:

```
sign(side) × filled_BTC × (endpoint_mid − resting_price)
− filled_BTC × resting_price × maker_fee_bps_charge / 10,000
− I(action=CANCEL) × requested_notional × cancel_request_cost_bps / 10,000
```

Bid sign is +1 and ask sign is −1. Positive maker fee means an expense; negative
means a rebate. Quote-to-mid valuation already includes the entry price relative
to mid: no additional spread deduction is added. It does not include a subsequent
inventory liquidation, hedge, funding or borrowing cost. Cancel request costs are
explicit hypothetical bps on requested notional, not a claim that OKX bills them.
They apply even if cancellation has no effect before the horizon.

Divide each utility by its own requested quote notional and multiply by 10,000;
then take an equal-opportunity mean over the complete declared calendar. Both
paired differences use that same denominator. Do not divide by selected fills,
compare unmatched opportunities, or interpret these independent hypothetical
quotes as a feasible self-financing portfolio. Positive incremental value can
coexist with negative absolute utility; both policy means remain in the JSON.

The candidate-minus-control attribution sums exactly to the paired difference:
avoided negative marked fills, foregone positive marked fills, and incremental
cancel request costs. The first two include signed maker fees. A candidate that
keeps a quote the control cancels reverses those contributions. Profitable fills
lost to cancellation therefore reduce estimated value.

## Joint scenarios and evidence limits

Each scenario specifies the queue ahead as a fraction of displayed depth, the
fraction of observed cancellation volume ahead, effective cancel delay, the
trade/cancel tie convention, maker fee and cancel request cost. Every policy uses
the **same scenario and exogenous tape**. All declared scenarios are retained;
policies cannot choose favorable worlds independently. A null effective delay
means cancellation does not take effect through the valuation horizon. An API
acceptance timestamp is not evidence of effective cancellation.

The existing single-price FIFO mechanism consumes only explicit BTC executions
at the quoted price with the appropriate aggressor. Book changes do not count as
executions; trades through the quote do not invent sweep allocation. Queue
position, replenishment, impact and counterfactual fill allocation remain assumed.
The finite scenario envelope is a range of global scenario means, not a confidence
interval, identified bounds, or proof that omitted cases are impossible.

The complete regular opportunity calendar is mandatory. Missing endpoint marks,
insufficient declared tape coverage or stale endpoint quotes block **all aggregate
comparisons**. No favorable covered subset is silently substituted. A fully
covered empty execution tape can represent zero fills; coverage and authenticity
are declarations, not independently proven by this calculator. Inputs use bounded
decimal strings and BTC quantities, not native perpetual contract counts. Values
that cannot round-trip through the FIFO mechanism's float representation are
rejected, preventing distinct decimal price levels from collapsing into one.

`user_supplied_counterfactual` bundles must write outside the repository to avoid
accidental publication of private observations. This label does not authenticate
a source. A bundle has one exact BTC-USDT spot or BTC-USDT-SWAP instrument identity;
a spot calculation cannot validate the registered perpetual target.

## Decision and remaining work

The synthetic example is assumption-sensitive: the fast-cancel case is positive
against both controls, while ineffective cancellation is negative. Even if every
supplied scenario were positive, the strongest output would be
`POSITIVE_ON_SUPPLIED_SCENARIOS_ONLY`. Economic value, inference, identified bounds,
formal conclusion and deployment flags remain false in every successful report.

The [maker study](QUOTE_DEFENSE_STUDY.md) remains an unregistered design. To reach
an empirical conclusion it still needs frozen causal policy definitions, a
prospective shared calendar, authentic target-matched maker and cancellation
observations, independently justified fill uncertainty, portfolio accounting and
out-of-time evaluation with dependence-aware inference. The observed demo account
is spot-only and the swap rehearsal remains blocked. This offline extension does
not change account settings, retarget the study or require a server.
