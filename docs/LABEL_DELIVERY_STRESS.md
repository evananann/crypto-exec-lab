# Adaptive forecasts with delayed feedback

Research question: **does delayed label feedback change the retained adaptive
forecast comparison?** This extends roadmap stages 3/6/7 with a sensitivity test
of an explicit assumption, without retuning the original candidate or changing
its closed campaign verdict.

The [original replay](MATURED_LABEL_REPLAY.md) admits a historical label at its
decision time plus the five-second target horizon plus 1 ms. Actual delivery was
not authenticated. This stress test keeps the target window unchanged and adds
one of six fixed label delays: **1, 50, 250, 1,000, 5,000 or 30,000 ms** after its
endpoint. These are illustrative scenarios, not measured latency percentiles.
All scenarios were specified together in code; the observations were already
inspected. This is neither prospective preregistration nor fresh validation.

## Retained result

**Zero of 18 date/delay combinations beats all three required controls.** The
screen compares the corrected candidate with zero, the equally adaptive corrected
local forecast, and the past-target median. Every date, scenario, policy and
eligible startup point is retained; no preferred delay is chosen.

| Date | Corrected candidate MAE, 1 ms | Corrected candidate MAE, 30 s | Zero MAE, unchanged |
|---|---:|---:|---:|
| December 2 | 1.054120 bps | 1.018991 bps | 0.982956 bps |
| December 3 | 1.130803 bps | 1.176259 bps | 1.024563 bps |
| December 4 | 3.643481 bps | 4.326901 bps | 3.223192 bps |

Each cell scores all 130 eligible points. Startup grows from 6 points at 1 ms to
35 at 30 seconds; those points use the original forecasts and are never dropped.
The first four delays produce identical predictions on the retained one-second
opportunity grid. A feedback delay can change calibration in either direction;
more feedback is not guaranteed to lower error. Equal results on this grid do
not establish operational equivalence at subsecond resolution.

[Full generated report](../reports/label_delivery_stress_20261208/README.md) ·
[All 108 policy/date/scenario MAEs and exact results](../reports/label_delivery_stress_20261208/result.json)

## Reproduce and inspect

```bash
uv run --frozen python -m research.bot.label_delay export --out data/raw/label-delay-stress
uv run --frozen python -m research.bot.label_delay verify --out data/raw/label-delay-stress
uv run --frozen python -m research.bot.label_delay verify --out reports/label_delivery_stress_20261208
```

The fresh output contains 18 exact per-decision CSV traces, JSON, Markdown,
printable HTML and checksums. Verification recomputes sources and calculations;
changing a metric or trace and rebuilding its checksum does not make it valid.
Source verification happens before creating the export directory. Original
published source and replay files remain unchanged.

The workbench links the report beside matured-label diagnostics. Read-only local
routes `/label-delay` and `/label-delay.html` reverify the published stress test;
source/report failure blocks the response. The feature acquires no data and
submits no account actions.

## Admission contract and limits

A historical row enters all adaptive controls only when
`historical_decision + original_target_horizon + scenario_delay <= current_decision`.
The unchanged median engine's admission offset is adapted explicitly; original
target values and their horizon are never recomputed. The 1 ms scenario exactly
reproduces the original replay. A separate sorted-prefix oracle, exact boundary
cases and future-target perturbations test this contract.

Fixed delays do not model variable delivery, dropped labels, out-of-order arrivals
or stress-correlated queues. Eligibility is still retrospective. Forecast errors
are not execution returns. There are no confidence intervals, population claims,
model promotion or deployment clearance. The old campaign remains
OBSERVED_BENCHMARK_FAILURE / DO NOT DEPLOY.

The next evidence requirement is actual label-availability receipts and a
prospectively declared policy tested on untouched target-matched observations.
A favorable hypothetical delay would not satisfy that requirement. Unattended
host and execution-validation gates remain open.
