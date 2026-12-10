# Record computation time without inventing historical delivery

The [original-source feature packet](SOURCE_MODEL_FEATURES.md) cannot recover
feature-completion or forecast-delivery timestamps that were never recorded.
This recorder observes stage boundaries **while current operations execute**.
Its first application is a bounded offline engineering rehearsal, not a live
collector or an enrolled trading study.

The [recorded receipt](../reports/compute_timing_20261210/README.md) covers all
390 retained feature opportunities and both previously published **synthetic
ridge models**. It reports current replay computation on already selected quote
witnesses. It does not claim to measure the original prediction process.

## Observed workspace result

The single published run retained every cycle:

| Recorded quantity | Observation |
|---|---:|
| Cycles | 390 |
| Cycle p50 | 0.618 ms |
| Cycle p99 | 1.968 ms |
| Maximum cycle | 10.173 ms |
| Cycles exceeding illustrative 1 ms budget | 16 |

These are descriptive nearest-rank percentiles from this workload and runtime,
including a local file flush/fsync. The budget is an illustration, not the old
study's decision deadline, a validated feature-processing allowance, or a host
qualification criterion. Overruns do not fail the test or disappear from the
denominator. Even zero overruns would not establish live delivery readiness.

The receipt identifies the Python implementation/version, nominal local clock
resolution, source/model hashes and included operations. Warm caches, workload
order, synthetic coefficient sizes, filesystem behavior and host contention can
matter. The recorded times are not a forecast of an exchange's p99 or a general
throughput guarantee. No faster run or alternative budget is selected to pass.

## What is timed

For each original opportunity, the recorder samples the local monotonic clock:

1. Before and after feature arithmetic on its four already-selected quote witnesses.
2. Before and after computing both fixed-model forecasts.
3. Before intent-file write/flush/fsync and after fsync returns.

The intent includes source identity, feature/prediction digests, stage timestamps,
sequence and the previous intent's hash. The post-fsync receipt binds that exact
intent line. The two logs preserve every cycle and are sealed at session end.

`cycle_ns` spans feature start through observed commit acknowledgement. `other_ns`
contains the gaps between the named operations, including feature/prediction
hashing, intent serialization and clock/scheduling overhead. It does not identify
the cause of a stall. Receipt construction/hashing/logging follows acknowledgement
and is outside the per-cycle interval, but inside the recorded session.

The recorded session starts inside the recorder, after interpreter/module startup.
Source-derived-packet verification/loading and the frozen synthetic model's
integrity refit are measured separately in setup. Acquisition, normalization,
as-of selection, feature transport, consumer receipt, orders and exchange/network
latency are **not** in the per-cycle measurement. The log binds computation
results, not buy/sell order intents; policy action selection is not timed here.
Final report construction and
verification occur after the session interval. No strategy returns are scored.

Stage percentiles are marginal summaries. **Do not add stage p99 values** to
obtain cycle p99: complete per-cycle durations are calculated first, then ranked.
The logs retain each component and its pairing for inspection.

## Clock and durability boundaries

Fields end in `_replay_ns` and belong to `CURRENT_PROCESS_REPLAY_MONOTONIC_NS`.
They are not aligned with original writer clocks. Nominal clock resolution is
not clock accuracy or independent authentication. The historical packet's
`feature_available_ns` and `forecast_available_ns` remain null and its
`model_runner_input_ready` remains false.

The commit acknowledgement is an observation **after OS fsync returns**. It is
not an exchange acknowledgement, fill, external consumer delivery, remote archive,
WORM guarantee or power-loss recovery test. Receipt logging is fsynced when the
session closes. A crash between intent commit and its receipt leaves an incomplete
run; the verifier refuses to promote missing receipts to successful measurements.
There is no automatic retry or deletion of incomplete attempts.

Hashes and stage-order checks make the recorded calculation auditable, but cannot
prove that operator-controlled timestamps describe an actual execution. Independent
observation, common qualified source clocks and witnessed delivery remain separate
requirements. An honestly measured offline duration cannot be used to backdate a
historical forecast or fill an absent delivery field.

## Reproduce the checks, or record a separate run

```bash
# Recompute digests, stage ordering, intent chain, percentiles and readable reports.
# This does not rerun the timing experiment or authenticate its clock observations.
uv run python -m research.bot.compute_timing verify \
  --out reports/compute_timing_20261210

# Record another complete 390-cycle run in a fresh directory.
uv run python -m research.bot.compute_timing record \
  --out /tmp/compute-timing-rehearsal
uv run python -m research.bot.compute_timing verify \
  --out /tmp/compute-timing-rehearsal
```

A new run should have different clock observations. Verification requires neither
the reader's runtime to match the reported runtime nor elapsed times to match the
published run. CI checks the recorded receipt and makes a separate current run;
it sets **no performance threshold**. The scientific/source inputs remain fixed.

`measure_cycle` is reusable instrumentation around feature, prediction and commit
callbacks. `Clock` rejects regressions and invalid clock values. Test injection
supports deterministic boundary/failure tests; the recording CLI uses the real
local monotonic clock and exposes no simulated-clock option. `IntentSink` requires
a complete write, flush and fsync before returning. A failed commit has no ack or
automatic retry. Partial runs lack a valid completed receipt and remain blocked.

The bundle contains the fixed protocol/source bindings, current-run observations,
intent and commit-receipt JSONL logs, structured result, Markdown/HTML and checksums.
It can move to another checkout of the same code version without original local
paths. It depends on the committed source-derived packet and synthetic model,
not on the original machine's private files. Runtime metadata omits hostname,
environment variables and credentials.

The workbench's `/compute-timing.html` route reads this fixed receipt. It does not
start a benchmark or refresh measured numbers when opened.

This advances timing instrumentation and an engineering rehearsal only. Future
live integration still needs a qualified source adapter, witnessed model readiness,
feature and consumer-delivery logs on a common clock, an externally reviewable
prospective plan, untouched evaluation and target-matched execution calibration.
The host remains unqualified; existing study outcomes remain unchanged. There are
no new market observations, policy promotions, account actions or deployment rights.
