# Daily replication decision

**INCONCLUSIVE_INCOMPLETE_REPLICATION**

Exploratory fixed-recipe daily replication. Local timestamps and hashes do not prove independent preregistration or unseen data. No pooling across days; all declared slots retained.

Advance only to further research if every declared day clears both benchmark hurdles and adjusted intervals. A missing or failed day prevents a complete replication claim. Forecast accuracy does not establish tradable value.

| UTC day | Status | Finding |
|---|---|---|
| 2026-12-02 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-03 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-04 | PENDING | Not available |

## Measured forecast loss

MAE is in basis points of follower return, not strategy profit. Every session uses
its own declared training partition and the same frozen estimator, timing recipe
and controls. The procedure is unchanged; fitted coefficients are session-specific.

| UTC session | Eligible / declared | Local MAE | Candidate MAE | Zero MAE |
|---|---:|---:|---:|---:|
| December 2 | 130 / 130 | 0.999015 | 1.009088 | 0.982956 |
| December 3 | 130 / 130 | 1.120530 | 1.111496 | 1.024563 |

The December 3 sole attempt began at 01:22:47 UTC and completed at 01:29:06 UTC.
The fixed six-minute capture includes separate training, embargo and evaluation
windows; the 130 scored points are not six minutes of continuous evaluation.
The candidate slightly improves on local information on this window but loses
to the zero forecast. No further-research advancement criterion is satisfied.

## Paired uncertainty

Positive reduction means candidate MAE is lower than the stated control. Each
interval uses fixed five-second clock blocks (26 evaluation blocks), 2,000 seeded
resamples and the original six-comparison family across both controls and all
three declared sessions. The per-comparison nominal confidence is 99.1667%; the
95% family coverage depends on the bootstrap approximation and dependence assumptions.

| UTC session | Control | Mean MAE reduction (bps) | Adjusted interval (bps) |
|---|---|---:|---|
| December 2 | Local | -0.010073 | [-0.051406, 0.018903] |
| December 2 | Zero | -0.026132 | [-0.125755, 0.078487] |
| December 3 | Local | +0.009034 | [-0.006815, 0.025681] |
| December 3 | Zero | -0.086933 | [-0.239559, 0.071191] |

Every interval includes zero. These short windows and overlapping forecast labels
do not establish stationarity, adequate statistical power, regime stability or a
population advantage/disadvantage. No pooling across days is performed. Retain the
December 4 disposition regardless of earlier outcomes; no retries, tuning,
replacement slots or outcome-driven early termination are permitted.

## Reproduce the released source

The [December 3 public archive](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261203)
contains the original public market messages, official instrument responses,
recipe and retained attempt outputs. SHA-256 of `qualification.tar.gz`:
`0e5e75c0a0be0b7411f0d11453f277a1a35802f133b6a28b7006a54034979e40`.
The [preservation job](https://github.com/evananann/crypto-exec-lab/actions/runs/47012516684)
verified upload and readback. After downloading the archive, use a fresh output directory:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.replication_replay \
  --session-day 2026-12-03 \
  --archive /path/to/qualification.tar.gz \
  --out data/raw/reproduced-december-3
```

The helper verifies the bounded archive and all 72 member hashes before restoring
source, reruns original-order audits, refits on training only, and requires exact
numeric agreement of losses, intervals, control decisions and coverage. The saved
`reproduction.json` records a fresh Release-download replay. Replay adds **zero**
observations or independent replications. The original December 2 report and its
default replay command remain preserved.

## Decision boundary

Withhold advancement and deployment. The campaign remains incomplete (2/3),
separate from the closed V1 study and the December 1 development pilot. Two short
supervised recordings do not qualify an always-on host. Forecast loss supplies
neither fee-adjusted P&L nor a maker-cancellation savings estimate. Local hashes
and GitHub Release readback are reproducibility evidence, not independent
preregistration, proof of unseen data or immutable/WORM storage.
