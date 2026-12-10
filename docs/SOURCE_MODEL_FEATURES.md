# Original quote records to predecision model features

The [frozen-model workflow](FROZEN_PRELABEL_MODELS.md) can reproduce fitting and
forecast derivation, but its feature values were supplied. This adapter checks the
earlier source-to-feature calculation on **all three original closed-campaign
archives**. It retains their exact 130-second evaluation calendars: **390 scheduled
opportunities**, not three full trading days or independent replications.

The [published report](../reports/source_model_features_20261210/README.md) finds
that all 390 rows have calculable features under the fixed rule below. That is a
retrospective coverage result. It is not evidence that the features predict
returns, improve a policy, or were delivered on time by a live process. No model
is fitted, and no new forecasts, markouts or policy P&L are calculated.

## Fixed feature definition

For decision time `t`, the information deadline is **t - 1 ms**. Select the last
original quote whose **writer-admission nanoseconds are strictly less than** each
deadline. The current and lookback information deadlines are separated by exactly
**1000 ms** on each venue's original recording clock. Selected quote timestamps
can be older than those deadlines, so their actual spacing can differ; this is
an as-of feature, not uniform quote resampling.

| Feature | Formula |
|---|---|
| Local momentum, bps | `10000 * (OKX current midpoint / OKX lookback midpoint - 1)` |
| Local imbalance | `(OKX current bid BTC size - ask BTC size) / sum of both sizes` |
| Leader momentum, bps | `10000 * (Binance current midpoint / Binance lookback midpoint - 1)` |

Both callback-receipt age and writer-admission age must be no more than **2000 ms**
at their respective information deadlines. This prevents a queued old packet
from appearing fresh merely because it was admitted recently. Exact nanoseconds
are checked before any feature rounding. Depth must have a positive sum, and each
venue's current/lookback samples must belong to the same connection session.
Momentum outside the model parser's ±1000 bps range becomes explicitly missing;
it is never clipped. Six-decimal HALF_EVEN export uses integer arithmetic.

This coverage does not upgrade the earlier maker-readiness result: the feature
recipe and age/window constraints are different.

These are **new, unregistered feature definitions**. They differ from the original
forecast model's spread feature and 100 ms leader lag. No original model, policy,
protocol or finding is modified. A receipt guard is an assumed information rule,
not measured computation latency.

## Future-independent feature rows

The extractor does not admit targets or require later quotes to exist. It does
not compare a decision with the tape's final quote time. A fresh prior quote can
supply a feature even if no future quote is present in the loaded prefix. Valid
future suffixes do not change earlier feature values or their availability.
Every calendar point remains; missing/stale history has an explicit reason and
blank feature values, not an invented zero momentum or an excluded row.

The source loader separately verifies a sealed recording, all member hashes,
original instrument metadata and structural invariants. A whole-recording fault
can block that retrospective source check. This is distinct from using future
targets to select feature rows. Sampled session consistency does not establish
transport liveness, heartbeat health, executable liquidity or live eligibility.
No operational connection-state policy is inferred from the last quote time.

OKX native sizes are converted to BTC using the original before/after instrument
metadata, through the unchanged source loader. Source writer and callback times
are retained; they are not replaced by exchange time or an authenticated UTC clock.
The three dates remain separate clock contexts and must not be blindly stitched
into a shared time axis.

## The missing timing handoff stays missing

Original tapes record when source messages were received and admitted. They do
**not** record when these new features finished computing or when a model forecast
became available. Accordingly, every witness keeps:

```json
{
  "feature_available_ns": null,
  "forecast_available_ns": null
}
```

The report's `model_runner_input_ready` remains false. Its source-feature CSV
deliberately differs from the model runner's `FEATURES` schema and is rejected by
that reader. `max_source_available_ns` is the latest selected input admission,
**not feature completion or forecast delivery**. Do not rename it to bypass that
gap. Actual timing observations and a qualified source adapter are needed before
claiming an authenticated source-to-prediction handoff. A separate hypothetical
timing scenario would require explicit assumptions and its own evidence scope.

## Files and verification boundary

Each date includes a full CSV and JSONL witness file. Every feature row retains
the four selected quote records, original segment SHA-256, one-based raw line,
uncompressed byte offset, writer/callback timestamps and normalized venue position.
The position distinguishes multiple normalized quotes emitted by one raw message.
The verifier also checks that reused positions have consistent values and that
selection is internally maximal among the retained witnesses.

**Derived verification** recomputes formulas, statuses, rounding, full calendars,
witness consistency, summaries and readable outputs. It cannot prove that an
unretained quote was not a better as-of match, or authenticate the content of an
original tape line. **Original-archive replay** reopens all raw records and checks
that selection and normalization reproduce the published output byte-for-byte.
Hashes do not authenticate venue origin or independent clock accuracy.

```bash
# Recompute the retained derived packet; no network or original tapes required.
uv run python -m research.bot.source_model_features \
  --verify --out reports/source_model_features_20261210

# Place the exact qualification.tar.gz under each original date in ARCHIVE_ROOT.
# The source CI job downloads these same public Release assets, then disables
# network access during all replay steps.
uv run python -m research.bot.source_model_features \
  --archives /path/to/ARCHIVE_ROOT \
  --out /tmp/original-source-features --compare-published
```

The assets are the repository's
`qualification-cloud-forecast-replication-20261202`, `...20261203` and `...20261204`
GitHub Releases, each containing `qualification.tar.gz`. All three exact archives
are required; source hashes and original membership are checked before use. Use a
fresh output directory. A failed attempt can leave a partial directory, which is
not a valid report and should be retained or replaced by a new attempt path.

The read-only workbench route `/source-model-features.html` verifies the derived
publication and shows coverage plus the first/last scheduled feature rows from
each window. These examples are fixed endpoints, not selected by feature value.
Complete rows and raw-line witnesses remain in the report bundle. The route
neither downloads archives nor authenticates raw selection by itself.

The original campaign remains **OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY**.
No new observations, confidence intervals, model promotion, account actions,
future enrollment or deployment permission are supplied. Witnessed model/feature
timing, untouched evaluation, execution calibration and host qualification remain
open requirements.
