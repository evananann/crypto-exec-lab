# Observed offline computation timing

**Engineering timing only. Historical delivery times remain unknown.**

390 offline cycles; 15 exceed the illustrative 1 ms compute budget. Every cycle is retained. This is not a trading deadline or a host qualification screen.

Source verification: 113.351 ms; synthetic model integrity refit: 10.737 ms; whole session: 389.730 ms. Setup is outside per-cycle percentiles.

| Measured stage | p50 ms | p95 ms | p99 ms | Maximum ms |
|---|---|---|---|---|
| feature_ns | 0.146 | 0.213 | 0.290 | 0.517 |
| prediction_ns | 0.041 | 0.080 | 0.179 | 0.255 |
| journal_commit_ns | 0.331 | 0.647 | 1.682 | 2.906 |
| other_ns | 0.028 | 0.096 | 0.131 | 6.265 |
| cycle_ns | 0.577 | 0.942 | 2.000 | 7.091 |

Nearest-rank descriptive percentiles; current replay monotonic clock, not the original writer timeline. No live processing or network latency is measured.

- Observed local offline replay timing only: retained source-derived quote witnesses and the previously published synthetic ridge model. This is not live market processing, a new alpha test or a production latency distribution.
- Current replay monotonic timestamps are a separate clock domain from all historical writer timestamps. Original feature-completion and forecast-delivery times remain unknown and are never filled from replay measurements.
- The measured cycle includes feature arithmetic on already-selected witnesses, both model predictions, payload hashing/serialization and an intent-log flush/fsync. Original acquisition, quote selection, normalization, consumer delivery, orders and exchange transport are not measured.
- Source loading/verification and the frozen synthetic model's integrity refit occur separately in setup. Per-cycle percentiles do not include that setup; recorded-session elapsed time is also retained. Final report construction and verification occur after that interval.
- The one-millisecond budget is illustrative, not a trading deadline or an enrollment/host qualification criterion. Every cycle, including overruns and missing-feature skips, remains. No fastest-run, favorable-window or model selection is performed.
- Journal commit acknowledgement is sampled after the intent file's flush/fsync returns. Receipt logging is sealed at session end. OS fsync completion is not remote preservation, WORM storage or verified power-loss recovery.
- All percentiles are descriptive nearest-rank statistics from one workload/run. Warm caches, Python/runtime behavior, filesystem and host contention matter; this does not establish unseen-load p99, market-stress performance or network round trips.
- Verification checks source/model arithmetic, stage ordering, intent-chain integrity and timing summaries. It cannot authenticate clock observations or prove that operator-controlled logs describe a real execution. Independent timing/host qualification remains absent.
- No historical packet is changed, no new models are trained or promoted, no strategy is scored and no account actions occur. Future live instrumentation needs a qualified source adapter, common witnessed clocks, original model publication and consumer-delivery records.
