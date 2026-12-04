# Research decision brief

**DO NOT DEPLOY · WITHHOLD ADVANCEMENT**

Evidence snapshot: 2026-12-04T02:14:24.984154+00:00. This is a dated publication, not live account or collection status.

## Question and decision

Does Binance information improve OKX forecasts, and does the available evidence justify aggressive execution?

The available evidence does not justify advancing the current candidate or deploying aggressive execution. This is a scoped research decision, not proof that cross-venue information can never be useful.

## Forecast evidence

3/3 frozen sessions completed. Campaign status: OBSERVED_BENCHMARK_FAILURE. Both local and zero-return controls remain required; every date is retained separately.

Frozen slot dispositions: 2026-12-02 COMPLETED; 2026-12-03 COMPLETED; 2026-12-04 COMPLETED.

| UTC session | Local MAE bps | Candidate MAE bps | Zero MAE bps | Eligible / declared | Verdict |
|---|---:|---:|---:|---:|---|
| 2026-12-02 | 0.999015 | 1.009088 | 0.982956 | 130/130 | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-03 | 1.120530 | 1.111496 | 1.024563 | 130/130 | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-04 | 6.650802 | 6.589971 | 3.223192 | 130/130 | OBSERVED_BENCHMARK_FAILURE |

Adjusted paired MAE-reduction intervals, positive favoring the candidate (bps):

- 2026-12-02: baseline [-0.051406, +0.018903]; zero [-0.125755, +0.078487]. Declared comparison family: 6.
- 2026-12-03: baseline [-0.006815, +0.025681]; zero [-0.239559, +0.071191]. Declared comparison family: 6.
- 2026-12-04: baseline [-0.107727, +0.245990]; zero [-4.724851, -1.978124]. Declared comparison family: 6.

These short-window bootstrap intervals depend on unverified stationarity/dependence assumptions and are not power guarantees. No daily pooling or forecast-to-profit conversion occurs.

## Execution economics — a separate historical experiment

At 50 ms, price-only round trip: **+0.260364 bps**. Entry-notional zero-mean fee: **0.130182 bps per fill**. At assumed 5 bps per fill, conditional mean: **-9.739667 bps**. Both recorded spread crosses are included; exit fees use exit notional. No fee tier is verified.

Coverage: **22/56 slots**, 21 dates, 11441 overlapping signals. Equal observed-date weights and ex-post quote/depth eligibility do not establish independent executable trades. Original disposition: inconclusive_missing_coverage_or_precision. Missing slots remain missing.

## Execution validation — a separate spot-demo batch

3 round trips, 6 orders and 55 quote snapshots. Redacted accounting reconciles: True. Status: INSUFFICIENT_EXECUTION_VALIDATION. Accounting consistency is not target-matched perpetual execution calibration; no fresh account check is performed.

## Remaining evidence gates

- RETAIN_ALL_DISPOSITIONS: Retain every frozen slot; unresolved dates: none. No retries, replacement observations or outcome-driven tuning.
- NOT_VALIDATED: Target-matched, out-of-time execution validation remains unestablished; spot demo accounting does not validate perpetual fills.
- NOT_QUALIFIED: Supervised recordings do not qualify an always-on acquisition host; no collection service is installed by this brief.
- NEW_EVIDENCE_REQUIRED: Retain earlier failures and inspected data as development history. Any new candidate family needs a new declared protocol and untouched evaluation, separate from this frozen campaign.

## Scope and source verification

- This brief consolidates separate experiments; forecast losses, historical book counterfactuals and spot-demo fills are not one combined backtest.
- The dated campaign is exploratory and incomplete until all declared dispositions are retained. Software receive clocks and local hashes do not prove independent preregistration or unseen data.
- No pooled significance, executable alpha, capital growth, full raw-tape replay or independent replication is produced by this export.
- Public evidence only: no account authentication, private journals, uploaded studies, local request history or credentials are read or bundled.

Source reports: [forecast campaign](https://github.com/evananann/crypto-exec-lab/blob/main/reports/forecast_replication_20261204/report.md), [book replay](https://github.com/evananann/crypto-exec-lab/blob/main/reports/latency_cost_20261124/README.md), [execution diagnostic](https://github.com/evananann/crypto-exec-lab/blob/main/reports/execution_readiness_20261202/README.md).

The JSON retains exact values and source hashes. Package checksums detect byte changes; they do not authenticate venues or replace raw-source replay. Verify against the matching repository revision with `python -m research.bot.brief verify --path /path/to/export`.
