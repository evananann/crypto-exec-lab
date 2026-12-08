# From forecast error to an execution decision

The question is: **does the cross-venue forecast improve the same fixed taker
decision rule, relative to local-only information and doing nothing, after
quoted execution costs?** MAE alone does not answer this question.

`research.bot.forecast_execution` joins a verified portable forecast comparison
to a matched quote ledger. It retains both policies, every original opportunity,
the original forecast verdict, exclusions and unknown economic outcomes. It is a
retrospective supplied-evidence diagnostic, not a new approved trading arm.

## Run the complete invented example

From a clean checkout, use a fresh output directory:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.forecast_execution run \
  --packet research/bot/examples/forecast-execution/packet.json \
  --quotes research/bot/examples/forecast-execution/quotes.csv \
  --quote-metadata research/bot/examples/forecast-execution/quote-metadata.json \
  --plan research/bot/examples/forecast-execution/plan.json \
  --out data/raw/matched-execution-example
uv run --frozen python -m research.bot.forecast_execution verify \
  --out data/raw/matched-execution-example
```

Open the output's `report.html`. The private report directory includes exact input
bytes, an opportunity-level JSON ledger, readable summaries and checksums.
Move the complete directory to another machine with matching methods and rerun
`verify`; original workspace paths are unnecessary. Verification recalculates
both the forecast and economic outputs, rather than trusting a pasted summary or
checksums that a caller could rewrite.

The workbench also has **Does the forecast improve an execution decision?**
with four file inputs and a downloadable summary report. Start it with
`uv run --frozen python -m research.bot serve`. Uploads go to the loopback server
and are not saved as studies by this endpoint; retain the four inputs yourself.
Use the CLI for a complete persisted replay bundle. Supplied evidence must be
exported outside the checkout; synthetic CLI outputs within the checkout belong
under `data/raw/`. Bundles include their original data and are not anonymized.

The example has 40 invented opportunities, 10 abstentions per policy and 30 active
decisions. They are nonoverlapping only for simplicity; this is not a portfolio
simulator. The candidate forecast is closer to its labels than the baseline.
At five bps commission per fill, the decision diagnostic reports:

| Fixed policy | Gross quoted bps / opportunity | Commission bps / opportunity | Net quoted bps / opportunity |
|---|---:|---:|---:|
| Local-only baseline | -1.650000 | 7.499750 | -9.149750 |
| Cross-venue candidate | +1.350000 | 7.499750 | -6.149750 |
| Do nothing | 0 | 0 | 0 |

Candidate minus baseline is **+3.000000 bps per opportunity**, while candidate
minus abstaining is **-6.149750 bps**. The disposition is
`INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN`. These invented numbers demonstrate the
decision rule and accounting; they are not a market finding or a replacement for
the December 2–4 campaign's observed benchmark failure.

## Fixed decision and accounting rules

The plan is a strict JSON object. Numeric economic inputs are decimal strings;
timings and schema version are integers, with booleans rejected:

```json
{
  "schema_version": 1,
  "quantity_base": "0.001",
  "fee_bps_per_fill": "5",
  "threshold_bps": "0.5",
  "delay_ms": 50,
  "max_quote_age_ms": 500
}
```

For each eligible timestamp, each policy buys when its own forecast is at least
the positive threshold, sells when at most the negative threshold, and otherwise
abstains. Both use identical settings. The threshold is declared by the caller;
the diagnostic does not optimize it or guarantee that it covers costs.

Entry is evaluated at **decision + delay**, exit at **decision + label horizon**.
The exit is not shifted later by the latency. Buy orders enter at ask and exit at
bid; sells enter at bid and exit at ask. Quantity is in base-asset units, and
monetary utilities are in the instrument's quote currency. Two commissions use
the entry and exit notionals separately. Spread is already inside the fills and
is not subtracted a second time.

All policies' bps use the same quantity times decision-mid denominator at each
opportunity. Reported means include eligible abstentions, rather than comparing
different selected trade populations. Gross, fee and net attribution are retained.

## Matched source contract

Use a [portable supplied-forecast packet](PORTABLE_FORECAST_REPLAY.md). Its original
CSV must already pass the forecast schema, causal feature cutoff, full calendar,
both controls and replay checks. The quote manifest has exactly these fields:

```json
{
  "schema_version": 1,
  "forecast_csv_sha256": "SHA256_OF_EXACT_FORECAST_CSV_BYTES",
  "instrument": "EXACT_FORECAST_INSTRUMENT",
  "clock": "EXACT_FORECAST_CLOCK",
  "evidence_kind": "EXACT_FORECAST_EVIDENCE_KIND",
  "horizon_ms": 5000,
  "quantity_unit": "base_asset"
}
```

The quote CSV has this exact ordered header, one row per original forecast row,
in original order. No sorting, dropping missing rows, extra rows or ID substitution
is allowed:

```text
opportunity_id,decision_time_ms,quote_status,missing_reason,decision_quote_time_ms,decision_bid,decision_ask,entry_quote_time_ms,entry_bid,entry_ask,entry_bid_size,entry_ask_size,exit_quote_time_ms,exit_bid,exit_ask,exit_bid_size,exit_ask_size
```

- `AVAILABLE`: empty reason; finite positive noncrossed prices, nonnegative size,
  and integer quote observation timestamps. Quotes cannot be from after their
  evaluation times. Any stale sample makes active utility unknown.
- On fresh matched quotes, the forecast target must equal
  `(exit_mid / decision_mid - 1) * 10000` within **0.00001 bps**. This tolerance is
  fixed, not an adjustable setting for accepting unrelated sources. Contradictory
  BBO prices or sizes attributed to the same quote timestamp are rejected.
- `MISSING`: a concrete reason of at most 200 characters; every quote measurement
  cell empty. Intended policy actions are retained, but active utility is unknown.
- `EXCLUDED`: allowed only for an excluded forecast row, with the same original
  reason and empty quote cells. It cannot turn an original exclusion into a trade.

This intake uses the declared millisecond timestamp as snapshot identity. It
cannot distinguish multiple different updates quantized to the same millisecond;
such ambiguous inputs are blocked, not resolved by choosing a favorable update.
A sequence-aware source adapter would be needed for that case. Do not modify
original timestamps, drop conflicting updates or change target labels to make an
export pass this contract.

Each active side needs the full declared quantity at both entry and exit BBOs.
Insufficient size is `UNKNOWN_INSUFFICIENT_DEPTH`. The method does not invent a
rejection, assume a partial position can be closed, or silently remove that event.
Missing or stale quotes have their own unknown statuses. Both-policy means and
the incremental mean are withheld if any eligible pair has unknown utility.
Two abstentions have known zero utility even without quotes, but incomplete quote
coverage still prevents a complete-evidence disposition. Original exclusions stay
in the full calendar and prevent a complete-evidence disposition too.

## Limits and next evidence

A matching manifest is a consistency check, not authentication of venue, source
origin, training, timing delivery or preregistration. Its instrument and clock
must describe the actual shared underlying data. Native exchange-time comparisons
do not become receive-time causal tests through this import.

Quoted BBO liquidity is only a necessary condition. Actual queue competition,
impact, funding, borrowing and extra slippage remain unmodeled. Each opportunity
is a separate counterfactual round trip and may overlap another one. Do not
interpret sums as a funded portfolio, annualize them, or derive Sharpe/drawdown.
No inference is attempted; a descriptive positive mean does not establish an
expected edge or authorize deployment. Settings and sources are bound for replay,
not certified as frozen before inspection.

The next economic evidence is a target-matched forecast and quote export with
original receive timestamps, followed by a separately specified, untouched
evaluation. Actual demo fills and matching order logs are still required for
execution validation; a qualified collection host is still required for an
unattended campaign. This addition satisfies neither gate through software alone.
