# Can matured past errors improve the next forecast?

**The fixed residual-median correction does not clear the observed control screen
on any of the three retained sessions.** On December 4 it reduces candidate MAE
from 6.589971 to 3.643481 bps, but zero scores 3.223192 and the adaptive target-median
control scores 3.310759. On December 2–3 it increases candidate error. All cases
remain in the report; no window or replacement policy is selected.

[Complete replay report](../reports/matured_calibration_20261208/README.md) ·
[Metrics and flags](../reports/matured_calibration_20261208/result.json)

This is retrospective development on already-inspected data. It estimates a new
changing location correction from the evaluation stream under a **nominal label
maturity** rule. It is not a fixed holdout, a live deployment, authenticated label
delivery or an extension of the closed original campaign.

## All policies and all dates

MAE uses every original eligible point, including startup:

| Policy | December 2 | December 3 | December 4 |
|---|---:|---:|---:|
| Zero | 0.982956 | 1.024563 | 3.223192 |
| Original local | 0.999015 | 1.120530 | 6.650802 |
| Original cross-venue | 1.009088 | 1.111496 | 6.589971 |
| Past target median | 1.042427 | 1.081152 | 3.310759 |
| Local + past residual median | 1.044181 | 1.138715 | 3.726073 |
| Cross-venue + past residual median | 1.054120 | 1.130803 | 3.643481 |

Values are bps of forecast absolute error, not trading returns. The corrected
candidate improves on the equally corrected local forecast on December 3–4, but
loses to both zero and the adaptive target-only control on all three dates.
Reducing a failed model's error alone does not establish incremental information
value. No pooled result, ranking, significance claim or independent replication
count is produced.

## The predeclared replay mechanism

The [fixed recipe](../research/bot/examples/matured-calibration-replay.json) was
written before calculating these new policy results, after the data and earlier
failures were already inspected. It is explicitly retrospective, not preregistration.
All six policies and three controls are declared there.

For a historical decision `j`, admit its target only when:

`decision_j + horizon_ms + 1 <= current_decision_ms`.

The original horizon is five seconds. On the one-second source grid this keeps
six startup points before the first admitted label. A label ending exactly at the
current decision is not admitted. Processing uses an ordered pending-label queue;
the current target is queued only after all current predictions are fixed.

For each base forecast, estimate the expanding median of admitted
`target_j - original_forecast_j`, and add it to the current original forecast.
Residuals always reference the **unadjusted** base prediction, avoiding feedback
that would count the correction twice. The adaptive target-median control uses
exactly the same admitted target set. Even-count medians use the midpoint of the
two central values, a valid absolute-loss location estimate.

Before the first admitted label, corrected policies use their original forecast;
the target-median policy uses zero. Those declared fallbacks differ, and every
startup point remains in every policy's scored denominator. All 130 points per
date are retained: six startup and 124 adaptive decisions. By the final decision,
124 labels have been admitted; later-maturing labels are never flushed early.
State resets for each date, and no window length or calibration hyperparameter
is selected. Two heaps maintain each exact median without quadratic re-sorting.

## Reproduce and inspect the traces

```bash
uv run --frozen python -m research.bot.matured_calibration export \
  --out data/raw/matured-replay
uv run --frozen python -m research.bot.matured_calibration verify \
  --out data/raw/matured-replay
```

The producer verifies the original released-ledger identities, full calendars and
unchanged unadjusted/zero losses before evaluating the new policies. All source
and recipe hashes are retained. Each dated CSV contains the original calendar,
nominal label availability, admitted-label count, corrections, all six predictions
and target as exact rational strings. For example, `3/2` means exactly 1.5 bps.
These are audit traces, not fixed-holdout forecast-intake CSVs.

Verification recomputes all metrics and traces. Re-indexing a modified trace
cannot make it pass. Independent tests compare the heap/prefix algorithm with a
sorted prefix-only oracle, perturb future/current targets to test nonanticipation,
and reconstruct every source MAE from the exact trace. Reports use fresh paths;
source files and earlier attempts are not overwritten.

In the workbench, expand **Can past matured errors improve the next forecast in
a replay?** under **Why did the fitted forecasts lose to zero?**. The GET view
replays fixed public evidence without writing research jobs or refitting base
models. It estimates calibration only inside that replay; it starts no service
and enables no production learning.

## Limits and decision

Nominal maturity is a declared recorded-writer-clock contract. Actual target
computation/delivery latency, independent UTC accuracy and executable current
eligibility are not authenticated. The original common eligibility set requires
future target availability and remains retrospective; excluded forecasts are not
reconstructed. The replay cannot qualify a live learning system.

Learning from matured evaluation labels makes this a new prequential policy
experiment. It does not make the inspected period a genuinely unseen holdout.
Overlapping labels and calibration-estimation uncertainty remain; no interval or
p-value is estimated. Forecast loss does not establish execution utility or profit.

Retain **OBSERVED_BENCHMARK_FAILURE** for the original campaign and **DO_NOT_DEPLOY**.
The new primary policy fails its descriptive control screen on all three dates.
Further candidates need a separately declared development procedure and qualified,
untouched evaluation. Host and target-execution evidence gates remain open.
