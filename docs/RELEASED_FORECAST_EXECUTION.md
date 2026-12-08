# Retained forecasts under matched quoted execution costs

**Observed finding:** under one fixed illustrative taker rule, neither original
model acts in the December 2 or 3 evaluation window. Each acts once at a different
timestamp on December 4. The cross-venue candidate loses less than local-only,
but doing nothing beats both after commissions. **Withhold advancement; do not
deploy.** This descriptive diagnostic does not establish population expectancy.

Read the [complete retained report](../reports/released_execution_20261208/README.md)
or open `/released-forecast-execution.html` in the local workbench. The workbench
recomputes the saved arithmetic before displaying the report. Original-tape
verification is a separate replay described below.

## What was actually evaluated

All three original evaluation calendars are retained: **130 seconds at one-second
spacing per date, 390 opportunities total**. These are not full trading days, and
their five-second labels overlap. Dates identify the original recordings; the
decision timestamps use their original recorded writer clock. Independent UTC
accuracy and physical cross-venue leadership remain unverified.

The original archived forecasts, training results, target labels and metadata
are reused unchanged. No model is refitted. The adapter checks every compressed
archive and its complete member inventory against the published Release hashes,
then normalizes original OKX books with the original before/after instrument
metadata. Displayed contract quantities are converted to BTC by the existing
normalizer, rather than treated as BTC directly.

The [fixed recipe](../research/bot/examples/released-forecast-execution-plan.json)
has SHA-256 `7164a09fedc65cf02dbd5a03c2aeb759549a2d09f8d0daf4c01e2e43902a1c69`:

| Setting | Value and reason |
|---|---|
| Quantity | 0.001 BTC, identical for both policies |
| Threshold | Absolute forecast at least 10 bps, the nominal commission-only round-trip hurdle |
| Commission | 5 bps per fill, applied to each fill's own notional |
| Arrival delay | 50 ms after decision |
| Exit | 5,000 ms after decision, not after arrival |
| Maximum quote age | 2,000 ms, matching the original forecast study |

The 2,000 ms age ceiling preserves the original study's declared ceiling. It is
not the preceding synthetic example's 500 ms setting, and is not a measured
acceptable live stale-quote budget. Actual selected ages remain in the lineage.
The 10 bps threshold is a reference policy, not a calibrated estimate of costs:
spread and latency can make the hurdle larger, and a forecast can be wrong.
This rule was implemented as a retrospective diagnostic after the campaign had
already been inspected. Its local hash does not make it a prospective freeze.
No threshold, fee or latency grid is searched, and no replacement policy is chosen.

## Observed utilities

Means below use the **entire eligible calendar**, including abstentions. Bid/ask
crossing is already reflected in gross utility. It is not deducted again.

| Date | Baseline actions | Candidate actions | Baseline net bps / opportunity | Candidate net bps / opportunity | Do nothing |
|---|---:|---:|---:|---:|---:|
| December 2 | 0 | 0 | 0 | 0 | 0 |
| December 3 | 0 | 0 | 0 | 0 | 0 |
| December 4 | 1 | 1 | -0.127970 | -0.073250 | 0 |

All 130 paired utilities are known on each date, with no excluded forecast rows
or missing active utilities under this recipe. The two December 4 actions are
**different opportunities**, not the same trade with improved execution:

| Policy | Original opportunity ID | Side | Gross quote utility | Commission | Net quote utility | Net bps on that opportunity |
|---|---|---|---:|---:|---:|---:|
| Local-only | `writer-380000` | Buy | -0.034800 USDT | 0.05239690 USDT | -0.08719690 USDT | -16.636106 |
| Cross-venue | `writer-414000` | Buy | +0.002500 USDT | 0.05233425 USDT | -0.04983425 USDT | -9.522538 |

The candidate's quoted gross gain is about **0.478 bps**, consumed by roughly
10 bps of two-sided commissions. Candidate minus baseline is approximately
**+0.054720 bps per calendar opportunity** on December 4, while candidate minus
abstaining remains negative. The informative comparison pairs utilities at every
calendar timestamp, including zero when a policy abstains; it does not pair the
two different trades by their ordinal position.

This is a conditional quote-based cost diagnosis, not verified fill P&L. Two
single-action policy samples cannot support a claim of statistical significance,
reliable expectancy, capacity, a volatility regime effect or a deployable edge.
No returns, Sharpe ratios, drawdowns, pooled date estimates or bootstrap intervals
are produced. The original campaign's `OBSERVED_BENCHMARK_FAILURE` and
`DO_NOT_DEPLOY` disposition remain unchanged.

## Quote lineage and conservative clocks

For decision, arrival and exit, sampling chooses the last original book admitted
strictly before the query on the recorded writer clock. It never substitutes an
exchange timestamp for local availability, stitches connections, sorts a broken
tape or forward-fills after source extent. Exact nanosecond age must satisfy the
fixed ceiling before a book is admitted. Its exported timestamp is conservatively
rounded up to milliseconds for the existing
[matched-policy intake](MATCHED_FORECAST_EXECUTION.md); original nanoseconds stay
in the lineage. Rounding cannot rescue a source quote that is one nanosecond stale.

Every source witness retains its compressed segment SHA-256, uncompressed line
number and byte offset, exact receive/admission times, price and normalized size.
Every quote-derived target must reproduce its original forecast label within the
existing fixed tolerance. Missing or insufficient-depth active pairs would retain
their actions and withhold full paired means, rather than become invented zero
losses. The original campaign opportunity set is never enlarged or filtered by
this rule's profitability.

Displayed BBO size does not prove a fill: competition, additional impact, funding
and borrowing remain unmodeled. The same quote-only limitations apply even where
all supplied utilities are known. Execution validation still needs target-matched
order, acknowledgement, fill, fee and inventory records.

## Reproduce and distinguish the verification layers

Artifact-level verification recalculates the forecast comparison and all utility
accounting, checks original archived CSV hashes and validates internal
quote/lineage consistency. It needs no network:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.released_execution \
  --verify --out reports/released_execution_20261208
```

To verify source-line selection itself, obtain **all three** exact public source
assets; the adapter will not accept substitutes or a selected subset:

```bash
for day in 2026-12-02 2026-12-03 2026-12-04; do
  mkdir -p "data/raw/released-execution-archives/$day"
  gh release download "qualification-cloud-forecast-replication-${day//-/}" \
    --repo evananann/crypto-exec-lab --pattern qualification.tar.gz \
    --dir "data/raw/released-execution-archives/$day"
done
uv run --frozen python -m research.bot.released_execution \
  --archives data/raw/released-execution-archives \
  --out data/raw/released-execution-replayed --compare-published
```

Use fresh destination directories. Full replay checks original archive members,
rebuilds quote selection and normalized sizes, recomputes accounting and compares
**every output byte**, including the lineage, with the published diagnostic.
The original-source CI job performs this replay with networking disabled after
the public downloads. Matching hashes and calculations are not signatures or
proof of exchange origin, an unseen holdout, live fills or host qualification.

## What remains

This closes the gap between the synthetic policy-comparison example and a
replayable retained-market cost diagnosis. It does not close execution calibration
or unattended acquisition. A next empirical campaign requires a separately
declared policy and untouched, target-matched observations; the inspected windows
above cannot be reused as a fresh holdout. No collector, account transaction or
automatic policy promotion is started by this diagnostic.
