# Offline maker lifecycle intake

This is the first mechanical intake component for the
[quote-defense design](QUOTE_DEFENSE_STUDY.md). It reads a normalized, single-session
**demo** export for `BTC-USDT-SWAP`. It submits no orders, reads no credentials and
does not contact OKX. It is not a native CSV/API adapter, a complete economic-study
admission validator or proof of maker savings.

## Run the complete synthetic example

```bash
uv run --frozen python -m research.bot.maker_lifecycle \
  --bundle research/bot/examples/maker-lifecycle-synthetic.json \
  --out data/raw/maker-lifecycle-example
uv run --frozen python -m research.bot.maker_lifecycle \
  --bundle research/bot/examples/maker-lifecycle-synthetic.json \
  --verify data/raw/maker-lifecycle-example
```

The [example](../research/bot/examples/maker-lifecycle-synthetic.json) is invented.
It contains one partially filled cancellation, one fully filled order, one
rejection, and a repeated fill notification. One terminal snapshot precedes a
delayed fill notification; the complete export must still reconcile its quantity.
The [retained example report](../reports/maker_lifecycle_20261205/README.md) adds
zero market observations and does not make the quote-defense evidence gate pass.

For an actual normalized export, replace `--bundle` with its private local path
and choose a fresh private output folder. Preserve native exports and their
client/venue ID mapping separately. Do not transcribe or invent observations to
make this schema pass. Normalization must retain receipt order and all declared
submitted/rejected/uncertain orders; a native-source adapter and coverage audit
remain separate work.

## Input contract

The JSON object contains exactly these fields:

| Field | Contract |
|---|---|
| `schema_version` | Integer `1`, never a boolean. |
| `evidence_kind` | `synthetic` or `user_supplied`; the latter does not authenticate an account or venue. |
| `environment` | `demo`; production exports are currently unsupported. |
| `clock` | `local_monotonic_ns`. All events belong to one uninterrupted clock session. |
| `session_id` | Nonempty bounded identifier for that clock session; not exported in the report. |
| `instrument_metadata` | Exactly `instId`, `ctVal`, `ctMult`, `ctValCcy`, `settleCcy`, `lotSz`, `tickSz`. Target `BTC-USDT-SWAP`, BTC contract value and USDT settlement only. All numerical values are explicit positive decimal strings. |
| `declared_order_ids` | Unique stable IDs for all declared orders, including missing or rejected attempts. Use a consistent mapping from original client/venue IDs. |
| `events` | Original local receipt order, with nondecreasing integer nanosecond timestamps. Never sort to repair a regression. |

Each event contains exactly `kind`, `local_ns`, `order_id`, plus the fields below:

| Kind | Additional fields | Checks |
|---|---|---|
| `intent` | `side`, `ordType`, `sz`, `px` | One intent per order, buy/sell, `post_only`, positive contract quantity and limit price on declared lot/tick increments. |
| `ack` | `accepted` | One boolean acknowledgment after intent. A rejected acknowledgment cannot coexist with fills. An accepted acknowledgment is not proof of a fill. |
| `fill` | `trade_id`, `instId`, `side`, `fillSz`, `fillPx`, `fee`, `feeCcy`, `liquidity`, `venue_time_ms` | Matching instrument/side, maker flag `M`, positive contract size/price on lot/tick increments, USDT native fee, and no violation of the intent's limit. |
| `cancel_request` | `request_id` | Unique per-order request ID. Multiple attempts use distinct IDs. |
| `cancel_response` | `request_id`, `accepted` | A response must follow its matching request; the boolean records request acceptance, not terminal cancellation. Rejected responses remain counted. |
| `terminal` | `state`, `accFillSz` | One authoritative reconciled snapshot: `filled` has full requested quantity; `canceled` has less than requested; `rejected` has zero fills. Cumulative size must equal all unique exported fills. |

IDs allow 1–100 letters, digits, dots, underscores, colons and hyphens. Decimal
strings have at most 16 integer and 12 fractional digits, magnitude at most
10^12, and no exponent notation, NaN or infinity. JSON numbers are not accepted
for prices, quantities or fees. Timestamps are nonnegative integers below 2^63.
The bounded decimal arithmetic does not round to cents or a binary float.

Fill identity is `(order_id, trade_id)`. Identical economic payloads with different
decimal formatting are duplicates and count once. Different quantity, price, fee
or venue execution time under the same identity blocks the whole report. Trade
IDs are not assumed unique across unrelated orders. Unknown fields and duplicate
JSON keys are rejected; credentials do not belong in these files.

## Units and financial interpretation

`BTC quantity = fill contracts × declared ctVal × declared ctMult`.
No multiplier is guessed. Missing, unsupported or inconsistent unit metadata
blocks the calculation. The metadata remain **caller supplied**, not independently
verified official instrument responses.

The aggregates report gross executed contracts/BTC, signed trade-exposure change,
gross fill notional and signed native USDT fee change. Negative fees are expenses;
positive fees are credits/rebates. Fees are already USDT and are not multiplied
by the contract multiplier again.

**Perpetual notional is not a cash debit or credit.** This intake never applies
spot `cash = ±quantity × price` accounting to a swap wallet. It does not reconcile
margin, starting positions, balances, realized PnL, funding or liquidation. A zero
net exposure change does not prove a flat account or profitable round trip.

## Cancellation timing and missing observations

The report counts unique fill **notifications** received after a cancel request
or response, with request-time ties separate. Venue execution timestamps use a
different clock origin and are never subtracted from local receipt times. A late
notification may describe an earlier execution. This does not identify physical
cancel latency, a post-cancel venue fill or the counterfactual fill avoided.

Terminal snapshots can be received before delayed fill reports. Reconciliation
uses the entire export without reordering it. A missing intent, acknowledgment,
terminal snapshot or cancel response is retained in the missing-evidence counts.
All declared orders stay in the denominator; no successful-fill subset is used.

| Status | Meaning |
|---|---|
| `LIFECYCLE_RECONCILED` | Supplied normalized quantities, limits and terminal states agree and the declared lifecycle fields are complete. Native-source completeness/authenticity remains unverified. |
| `INCOMPLETE_LIFECYCLE` | Required lifecycle evidence is missing. Counts remain visible; financial aggregates are unavailable. |
| `BLOCKED_INTEGRITY` | Schema, identity, ordering, price/quantity or source invariants failed. No financial aggregates are emitted. |

CLI exit code is zero only for the first status; otherwise it is 2. Valid but
incomplete or blocked reports are preserved, not silently replaced or retried.
Bounds are 4 MB, 10,000 events and 100 declared orders. Exceeding a bound fails
rather than truncating observations. Do not drop orders to manufacture a passing
batch; preserve original scope and coverage across any separately declared exports.

## Saved reports and remaining gates

The fresh output contains a source/method receipt, JSON, Markdown, HTML and file
checksums. `--verify` re-evaluates the same input and checks the original method,
full inventory, result and rendered text. Reindexing fabricated results or HTML
does not make them verify. The input is not copied; retain it privately.

Session, order, trade and cancel-request IDs are omitted from generated reports.
Amounts, fees and the input hash can still be sensitive; this is not a general
anonymization guarantee. No observed account export is published by this feature.

Next requirements are native-source normalization/provenance, complete opportunity
and public-book joins, independent metadata/clock checks, wallet reconciliation,
cancel/keep counterfactual identification and untouched evaluation. Mechanical
reconciliation alone leaves `economic_value_established` and
`deployment_authorized` false. The historical forecast verdicts and the
quote-defense draft's evidence gaps remain unchanged.

## Native capture conversion

The separate [native REST capture adapter](OKX_NATIVE_MAKER_ADAPTER.md) can now
produce this normalized bundle when original local capture timestamps and native
request/response bodies are retained. It checks field mappings and ID joins,
without reconstructing missing local clocks from order history. Bulk CSVs and
older journals without native response bodies remain unsupported.
