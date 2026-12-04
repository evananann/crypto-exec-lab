# Public forecast archive reproduction — December 4, 2026

All three December 2–4 sessions reproduced from the public Release archives in clean checkouts. Every selected field matched exactly; maximum absolute floating-point difference was **0.0** on every date and runtime.

| Environment | Python | Sessions reproduced | Strict selected-field equality |
|---|---|---|---|
| Local isolated checkout | 3.12.14 | 3/3 | All dates |
| Fresh Actions runner | 3.11.18 | 3/3 | All dates |
| Fresh Actions runner | 3.12.16 | 3/3 | All dates |
| Fresh Actions runner | 3.13.18 | 3/3 | All dates |

Source revision: [`6e20582bb5aae0d4e97d73e914ff4a0b475224d8`](https://github.com/evananann/crypto-exec-lab/commit/6e20582bb5aae0d4e97d73e914ff4a0b475224d8).
Remote verification: [Actions run 47251687878](https://github.com/evananann/crypto-exec-lab/actions/runs/47251687878).
The JSON receipts retain the archive hashes, verifier hash, actual metrics and checks; `checksums.json` binds those receipt files.

Each checkout started without `data/raw`, used its locked dependencies and imported research code from the pinned checkout. Exchange credentials were absent. Python socket connections and DNS were denied during recomputation; this is not an OS firewall or air gap. The predetermined precision contract allowed 1e-12 absolute difference with zero relative tolerance, but no tolerance was needed in these runs.

These are repeated computations of the **same observations**, adding zero new market observations and zero independent scientific replications. All three sessions retain `OBSERVED_BENCHMARK_FAILURE`. The result establishes reproducibility, not positive forecast value, executable profits or deployment readiness.

See the [completed study](../forecast_replication_20261204/report.md) and [verification contract and rerun instructions](../../docs/PUBLIC_FORECAST_REPLAY.md).
