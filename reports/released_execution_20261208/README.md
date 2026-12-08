# Retained forecasts under matched quoted execution costs

**Retrospective diagnostic — DO NOT DEPLOY. All three original dates retained.**

| Date | Policy | Active / total | Known pairs | Gross bps / opportunity | Fee bps / opportunity | Net bps / opportunity |
|---|---|---:|---:|---:|---:|---:|
| 2026-12-02 | baseline | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-02 | candidate | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-02 | do_nothing | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-03 | baseline | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-03 | candidate | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-03 | do_nothing | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |
| 2026-12-04 | baseline | 1 / 130 | 130 / 130 | -0.051072 | 0.076898 | -0.127970 |
| 2026-12-04 | candidate | 1 / 130 | 130 / 130 | 0.003675 | 0.076925 | -0.073250 |
| 2026-12-04 | do_nothing | 0 / 130 | 130 / 130 | 0.000000 | 0.000000 | 0.000000 |

2026-12-02: NO_OBSERVED_INCREMENTAL_VALUE; excluded forecast rows: 0; unknown active pairs: 0.

2026-12-03: NO_OBSERVED_INCREMENTAL_VALUE; excluded forecast rows: 0; unknown active pairs: 0.

2026-12-04: INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN; excluded forecast rows: 0; unknown active pairs: 0.

No pooling across dates, significance test, annualization or portfolio return. Original archived models and predictions are unchanged.

- Retrospective diagnostic of all three already-inspected closed campaign dates. No new holdout, independent replication, model fitting, recipe selection or statistical inference.
- Each date contributes its original 130-second evaluation calendar at one-second spacing, not a full trading day. The 390 five-second labels overlap and do not constitute 390 independent trades.
- One illustrative rule is fixed across dates: 0.001 BTC, 50 ms arrival delay, 5 bps commission per fill and 10 bps forecast threshold (the nominal commission-only round-trip hurdle). The 2000 ms quote-age ceiling matches the original source study, not the synthetic example's 500 ms. No outcome-driven sensitivity grid is run.
- The original public archive and every member are hash-checked before normalization. Only OKX BTC-USDT-SWAP books are used for execution; original before/after instrument metadata converts contract quantities to BTC. Checksums do not authenticate exchange messages or UTC accuracy.
- Sampling uses original writer-admission nanoseconds strictly before each decision, arrival and decision-relative exit. Exact nanosecond freshness is checked before conservative ceiling conversion to the millisecond intake. Raw timestamps are retained in lineage and never rewritten in the source.
- Original archived predictions and metadata are reused unchanged and their metrics checked against the parent. The portable comparison is a new descriptive two-control calculation without intervals; it does not replace the parent's six-comparison campaign protocol or verdict.
- Quoted utility is conditional on immediate full BBO availability, not a verified fill. Missing or insufficient-depth active pairs withhold full means. Funding, borrowing, queue competition and extra impact are unmodeled. Opportunities overlap; no portfolio returns, Sharpe or drawdown are inferred.
- Artifact verification recomputes forecast and economic arithmetic from the retained derived inputs. Only the archive replay command reopens original tapes and verifies the raw-line lineage. The original-source CI job performs that separate check.
- The original campaign remains closed at OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. This report provides no promotion, order, deployment or host-qualification permission.
