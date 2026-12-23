# Exact L2 feature computation performance

The optional `research.marketdata.l2_features_fast.compute(view)` path reduces
avoidable arithmetic in the admitted Decimal-book feature component. It validates
**every retained level**, including levels below L10, for finite positive values,
strict ordering and unique prices. It converts only the top ten levels to exact
fractions. Other numeric types and custom View classes retain reference behavior.
The existing implementation and published observer are unchanged.

## Paired engineering measurement

The workload contains all 90 views from the inspected OKX feature-delivery probe.
Both implementations produce identical exact output hashes on every view. The
plan and method hashes were written before seven measured rounds, alternating
which implementation ran first. Each round keeps the same complete chronological
input set. Every round is retained; none is removed for speed or noise.

The recorded median paired reference/candidate batch-time ratio is **8.8041×**.
This covers feature computation and full input validation on preconstructed views.
It excludes decoding, reconstruction, serialization, journal writes, network and
scheduling. The batches run sequentially in a non-isolated runtime; cache, allocator,
GC and host effects remain. Alternating order does not establish independence.
The first batch differs in prior-output lifetime. No significance, portable speed
promise or full-pipeline acceleration is inferred from this small benchmark.

The previous live result is still **6 READY out of 200 slots**. This benchmark does
not rerun that calendar, substitute faster hypothetical completion times, create
new economic observations or qualify the optimized path for live use. A separate
end-to-end delivery comparison is required before claiming better decision coverage.

## Reproduce

```bash
uv run --frozen python -m research.marketdata.l2_feature_performance verify --out reports/l2_feature_performance_v1
uv run --frozen python -m unittest tests.test_l2_feature_performance -q
```

CI denies network access, reconstructs all original views, compares exact outputs,
checks every recorded round and recomputes summaries. It does not regenerate past
nanoseconds or require a machine-specific speed threshold. Recorded timing files
are bound after measurement. This is inspected engineering evidence, not a frozen
financial holdout or proof of clock/host accuracy.

For a separate optional local measurement, use a fresh output directory:

```bash
uv run --frozen python -m research.marketdata.l2_feature_benchmark --out /tmp/l2-feature-benchmark-fresh
```

Known-truth and random differential tests cover small and 5,000-level books,
non-native numeric fallback and custom views. Malformed deep levels, crossing,
non-finite values, zero depth and changed artifacts still block validation.

[Recorded timings and limits](../reports/l2_feature_performance_v1/README.md) ·
[Original feature-delivery evidence](L2_FEATURE_DELIVERY.md)
