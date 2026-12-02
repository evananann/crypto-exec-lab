# Can the retained demo evidence validate the execution model?

**Decision: insufficient execution validation. Accounting is reconciled; the
perpetual execution model and its latency distribution remain unvalidated.**

Three already-inspected November 15 cash-spot demo round trips supply six orders
and 55 concurrent REST quote snapshots. Original private journal hashes,
order/fill identities, native-currency balance reconciliation and the original
50 ms comparisons were checked before exporting the allowlisted observations.
No new account connection or order was needed. Submitted quantities were around
0.00004 BTC; this does not establish capacity or fill quality at larger sizes.

## Empirical findings

- At the original assumed 50 ms arrival, four observed prices match their snapshot
  comparison. One sell is approximately 0.108267 bps worse; one buy is approximately
  5.009338 bps better. The maximum absolute error is **not** the maximum adverse
  error and neither is an estimated tail quantile.
- The six price comparisons are identical at 0, 25, 50 and 100 ms. This tape does
  not identify which of those arrival assumptions is correct. It does not validate
  a fixed 50 ms latency or a stochastic latency distribution.
- At 500 ms, all six modeled quote cutoffs occur after the observed HTTP responses.
  These are explicitly retrospective comparisons with fixed observed fills, not
  predictions available before those fills. Choosing a delay to minimize this
  error would not estimate physical transport or matching-engine latency.
- All six observed orders fill completely. This batch cannot estimate partial,
  rejection, cancel-race or timeout probabilities. The separately preserved
  [November 22 pre-submission depth rejection](../spot_condition_20261122/README.md)
  sent no order; it does not supply a venue-unfilled observation for this batch.

See [result.json](result.json) for all six assumptions and every submitted order,
including unavailable comparisons. [report.md](report.md) gives the generated
sensitivity table. No delay is selected as optimal, and missing comparisons are
never replaced with zero error.

## Reproduce without credentials or private journals

```bash
uv run --frozen python -m research.bot.execution run \
  --bundle reports/execution_readiness_20261202/observations.json \
  --out data/raw/execution-readiness-replay
```

The input contains anonymized submitted orders, terminal quantities, native fees,
reported balance changes and the normalized public quote observations. Quantities
are BTC; prices are USDT/BTC; fees remain in their original currencies. Entry BTC
fees reduce inventory and must not be deducted a second time from USDT proceeds.
The report verifies quantity conservation and cash changes before computing any
aggregate diagnostics. Integrity failures block analysis.

The public calculations reproduce the redacted evidence; they cannot independently
authenticate the original account snapshots, fills or anonymization mapping. The
original private source hashes and published reference are retained in provenance.
Private order/account IDs, credential values and account balance levels are absent.
[checksums.json](checksums.json) binds the public files; the analysis protocol binds
the implementation and original helper sources. Reanalysis adds no observations.

## Evidence needed for the next gate

1. Record an approved execution experiment on the actual target instrument; cash
   spot cannot validate a perpetual-order simulator or its funding/margin mechanics.
2. Freeze the model, acceptance tolerances, conditions and an untouched evaluation
   interval before looking at its outcomes. This historical batch is development
   evidence and cannot be relabeled as a holdout.
3. Retain matching intents, responses, terminal order states, fills, native fees,
   balances and contemporaneous public books. Preserve failed and unresolved cases.
4. Measure client timings honestly. One-way arrival requires an identifiable
   measurement method; local HTTP round trips do not supply it.
5. Evaluate out-of-time errors and condition coverage before claiming calibration.
   No production order, hosting purchase, estimator fit or deployment is authorized
   by this diagnostic report.
