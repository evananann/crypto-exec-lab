# Exact-state OKX reference validation

The retained engineering probe compares independently requested OKX REST snapshots
with reconstructed public WebSocket `books` states for BTC-USDT-SWAP. It tests
book reconstruction, not whether a trading signal makes money.

Ten scheduled requests accompany 89 native book frames. Six requests have an
unambiguous exact native sequence ID match. All six agree exactly in price and
BTC quantity on both sides at depths 1, 5, 10 and 400. Four requests have unmatched
IDs and remain unknown. These are six distinct compared states, not 24 independent
observations. No timestamp-nearest or favorable-state fallback is allowed.

The REST book is cached and updates at approximately 50ms; the reviewed WebSocket
channel publishes at 100ms. Their sequences need not all be observed by both
interfaces. Unmatched IDs do not establish packet loss or successful validation.
Both interfaces belong to the same venue and use the captured instrument terms;
independently requested snapshots are not independent venue authentication or
statistical replication. Reused IDs across reconstruction epochs are ambiguous.

## Reproduce the retained evidence

```bash
uv run --frozen python -m research.marketdata.okx_reference verify --out reports/okx_reference_validation_v1
uv run --frozen python -m research.marketdata.okx_reference inspect --source reports/okx_reference_validation_v1/source
```

Verification recalculates the result from retained original responses, source
spools, metadata and every scheduled request. It works with network access denied.
The REST-side quantity conversion uses exact fractions independently of the
candidate normalizer. Tests cover mismatches, ambiguous IDs, unavailable depths,
failed requests, altered artifacts and protocol rejection.

For an optional fresh, finite public-data engineering probe, use a new directory:

```bash
uv run --frozen python -m research.marketdata.okx_reference capture --source /tmp/okx-reference-fresh
```

The packaged driver is unit-tested; the published observation was collected with
a bounded wrapper using the same request plan and existing finite source collector.
It performs no account or order actions. Keep every scheduled slot, including
failures and late skips; do not select a subset after inspection.

## Limits and remaining gates

The plan existed before this engineering capture. Publication input hashes were
bound after inspection; this is not a preregistered financial trial. NTP diagnostics
were available in zero of two samples. Software receive times do not qualify UTC
accuracy or one-way latency. Reference prices are never inserted into predecision
features. No registered study sessions or economic outcomes were added.

This checks six observed book states conditionally. Host qualification, Binance
native bridging, fresh research data and execution evidence remain necessary.
No financial inference, holdout admission or deployment is authorized.

- [Recomputed result and retained inputs](../reports/okx_reference_validation_v1/README.md)
- [Observed source interoperability](OBSERVED_OKX_BOOKS.md)
- Official REST contract: https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-order-book
