# Next economic decision: keep or cancel a resting quote

**Design draft, not a registered experiment, trading arm or measured maker edge.**
The December 2–4 forecast campaign is closed. Its failed five-second forecast is
not evidence for this new one-second quote-management application. No further
orders, collection, parameter search or deployment are activated by this design.

## Decision and economic question

At a predeclared quote opportunity, keep or cancel a resting OKX BTC-USDT-SWAP
quote. Does adding Binance perpetual information improve that decision beyond
OKX information alone, after allowing for late cancellations, adverse fills,
native fees and missed profitable fills? Both bid and ask opportunities must be
retained. The primary comparison is candidate versus local policy, with always
keep as an additional control; a favorable result against only one is insufficient.

The [machine-readable draft](../research/bot/examples/quote-defense-draft.json)
states the action space, instrument, proposed valuation horizon and unresolved
registration choices. A draft hash proves bytes, not preregistration or unseen
data. The existing [maker mechanism](MAKER_OPPORTUNITY.md) remains synthetic.

## What is measured

Define the opportunity calendar independently of either policy's signals, using
the same initial quote side, price and requested quantity. Features must be
available before the decision on a verified common local clock. The local model
uses OKX history; the candidate adds Binance history with identical training,
calendar, size limits and action constraints. Candidate-specific filtering must
not silently remove an opportunity from the comparison.

Proposed valuation is at **decision time + 1,000 ms**, a design choice rather than
an empirically selected profitable horizon. Count fills through that endpoint;
uncovered endpoint books make valuation unavailable. A later cancel cannot erase
an earlier fill. Record same-timestamp ordering ambiguity and evaluate its bounds.

For policy a, value each fill j in USDT as
`s_j * q_j * (mid_at_endpoint - fill_price_j)`, then include actual native fees
converted with retained conversion evidence and other attributable costs. Here
`s_j` is +1 for a bid fill and -1 for an ask fill; q is BTC after verified contract
conversion. Normalize the sum by the **initial requested notional**, not selected
filled notional, and multiply by 10,000 for bps. This is marked inventory utility,
not closed round-trip profit. Funding, liquidation and residual inventory require
separate accounting before any realized-profit claim.

The paired economic quantity is candidate utility minus local-policy utility.
Avoiding an adverse fill can help; canceling a profitable fill contributes a
negative difference. A well-observed no-fill case can have zero fill utility;
missing or unresolved execution cannot. Report intended, submitted, filled,
unfilled, canceled, rejected and unresolved quantities without conditioning the
denominator on successful fills.

## Identification comes before a savings estimate

Two different claims require different designs:

1. **Matched counterfactual replay.** Replay local and candidate policies on the
   same exogenous tape, charging fees and missed opportunities. Aggregate L1 size
   cannot reveal queue priority, cancellations ahead or our impact. Executed
   trade flow, queue assumptions and cancel timing must support explicit bounds.
   Show conservative and optimistic values; do not choose the profitable queue
   scenario. These are assumption-dependent counterfactual utilities, not causal
   realized savings. If plausible bounds straddle the hurdle, the result remains
   unidentified or inconclusive.
2. **Separately approved controlled execution.** An appropriately randomized
   policy assignment can estimate an effect over distinct opportunities, subject
   to interference, inventory and safety constraints. One actual order cannot
   simultaneously reveal both keep and cancel outcomes. Such a design needs its
   own assignment protocol and uncertainty method; do not call distinct orders a
   paired observation. No such experiment is approved or implemented here.

Predicting negative markouts only among observed fills is a narrower descriptive
task. Conditioning on future fill status changes the population, and canceled
orders have missing counterfactual fills. A lower conditional prediction loss
does not identify a better cancellation policy or dollars saved.

## Required event evidence

Keep private order/account identities in protected local storage. Public exports
use consistent pseudonyms and hashes; redaction itself is not venue authentication.

| Evidence | Fields and joins required | Failure disposition |
|---|---|---|
| Instrument metadata | Venue, instrument, contract value/multiplier, base/quote/settlement currencies, tick/lot rules, effective timestamp and raw response hash | Unknown units block quantity and utility calculations. Spot cannot substitute for swaps. |
| Public books and trades | Connection/session ID, local monotonic receipt and UTC anchor, venue event time/sequence, side prices/depth and executed trade aggressor/size units | Gaps, resets and stale books remain explicit; quotes alone never manufacture maker fills. |
| Opportunity and decision | Immutable opportunity ID, complete declared calendar, side, price, requested quantity, policy/model version, causal feature source IDs and cutoffs | Missing/excluded opportunities remain in coverage; future information blocks scoring. |
| Order lifecycle | Opportunity/client/venue IDs, send and receive times, intent, ack/reject, terminal status, original/filled/remaining quantity | An ack is not a fill; timeouts and unknown submissions require reconciliation before retry. |
| Fills and balances | Unique execution IDs, order joins, partial quantities/prices, native fees/rebates, liquidity flags, cash and inventory snapshots | Deduplicate consistently; quantity, fee and balance violations block aggregate utility. |
| Cancel races | Cancel request/response times, reason/reject, terminal state and fills before/after request | Cancel request or ack alone cannot imply no fill. Unresolved races remain unavailable. |
| Counterfactuals and endpoint | Identified queue evidence or explicit bound assumptions, original quote lifetime, endpoint mid/age and missed profitable fills | Missing counterfactual or future valuation blocks a point estimate of savings. |
| Trial history | Training/development identity, future evaluation interval, all attempts/abort reasons, source hashes and recovery receipts | Inspected recordings are development only; retries cannot replace unfavorable sessions. |

Local send-to-ack measures a local round trip, not one-way matching-engine arrival.
Do not manufacture an empirical latency distribution from an assumed 50 ms delay.
Native maker fees can be rebates, but require actual fee evidence and correct signs.

## Current evidence gate

Run the read-only check:

```bash
uv run --frozen python -m research.bot.next_study --out data/raw/quote-defense-readiness
```

It reproduces the closed-campaign diagnostics and the retained execution-accounting
diagnostic before reporting gaps against this draft. It reviews those specific
public sources, not arbitrary private stores or a freshly authenticated account.
Its output is an evidence-gap assessment, **not an admission validator for future
execution exports**. Source failures block the check. Even a complete future
inventory will need lifecycle reconciliation, identification review and an
untouched protocol before scoring.

The existing recordings support forecast research. The retained execution batch
is cash-spot demo accounting; it does not contain target swap-maker/cancel evidence.
Neither synthetic queue examples nor three completed forecast sessions establish
the counterfactuals needed here. The correct current conclusion is **economic
quote-defense value not established**.

## Bounded development and registration gates

Use inspected data to develop **one local policy and one augmented policy** with
the same learner and constraints, plus always keep. Disclose every tried feature,
threshold and variant; the final declared family cannot erase earlier searches.
Do not retest this failed forecast as a newly unseen maker trial. The present
forecast challenger runner is not a maker-value evaluator.

Before evaluation, freeze actual future dates, source/clock identity, the full
opportunity calendar, feature and training recipe, order/cancel rules, queue
identification bounds, primary hurdle, coverage rules, full comparison family,
dependence blocks, sample-size justification and abort/recovery policy. No sample
or acceptance SLA is invented from six successful spot orders. Multiple windows
and overlapping inventory labels require uncertainty at an appropriate session
or time-block level, not IID ticks.

A candidate may advance to further research only with audited coverage and
positive adjusted incremental value against **both** controls under the declared
identification bounds. Missing evidence yields no conclusion; an identified
failure rejects the candidate; uncertainty crossing the hurdle is inconclusive.
Even a passing result does not authorize trading. Host qualification, actual
instrument execution validation and any order authorization remain separate gates.

## First intake component

The [offline maker lifecycle intake](MAKER_LIFECYCLE_INTAKE.md) now checks normalized
single-session demo exports for target contract units, limits, unique fills,
terminal quantities and cancel-response coverage. It is tested on an explicit
synthetic example. This does not supply native observed maker data, authenticate
metadata, reconcile a swap wallet or identify counterfactual savings. The current
evidence-gap assessment and unregistered status remain unchanged.
