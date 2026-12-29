# Can receipt alignment predict recalibration gains?

The previous concentration diagnosis identified receipt/schedule alignment as a
plausible mechanism, using already inspected data. This step tests a **fixed
receipt-only forecast on fresh sessions**, rather than fitting another
explanation to the same large-gain cases.

## Design and decision

Before capture, commit the predictor and explicit protocol. Collect three
consecutive batches of six sixty-second sessions once, using the original
unmodified two-worker capture. Both arms start at the same calibrated phase and
validate the same post-reconnect proposal. Only the candidate applies the phase
update. No outcome inspection between sessions, retries, tuning or extension.

The prediction uses the proposal's original two-second calibration prefix on the
new connection: last sixteen/minimum eight native-admitted receipts. At each
policy's absolute scheduled phase, a receipt counts as aligned when its circular
age is strictly positive and at most 20 ms. The difference in mean alignment
hits is multiplied by the capped calibration mean update rate per 50 ms bucket.
This yields a receipt-opportunity proxy for incremental READY probability.

Forecast zero difference before nominal activation and the fixed probability
difference afterwards, summing over **all 600 original post slots**. Outage,
snapshot, calibration, activation lead, transition, future gaps, stale decisions
and missed deadlines remain in the budget. An unavailable forecast is missing,
not zero. Actual READY comes from the original worker's genuine feature
completion, depth and start/finish checks; admission at receipt never makes a
feature executable.

The prediction formula is fixed before capture; per-session forecasts are
**reconstructed offline from the bounded input prefix**. They are not claimed as
live-written predictions or independently timestamped preregistration. Future
receipts, actual completion times, measured READY, realized activation success
and other fresh-session outcomes never enter a forecast.

The baseline predicts zero incremental READY. The frozen descriptive screen
requires all eighteen complete/equivalent sessions and forecasts, positive rank
variation and rank agreement, and lower count-prediction MAE than zero both
pooled and in each of the three fixed batches. Report every session, exact sign
agreement including ties, signed bias and a secondary receipt-opportunity target.
Missing records or insufficient rank variation are inconclusive. A failed batch
cannot be hidden by a positive pooled improvement.

The [source-bound results](../reports/phase_prediction_v1/README.md) contain the
measured finding, every forecast/error, full statuses, complete slot audit and
predicted-versus-observed figure. The original failed replication remains
failed; its observations do not enter the fresh endpoint.

## Recorded outcome: incomplete fresh test

Nine of eighteen planned sessions completed. In the next session, OKX sent
notice `64008`: “The connection will soon be closed for a service upgrade.
Please reconnect.” The frozen decoder rejected this unsupported control message.
The following eight attempts recorded `WebSocketBadStatusException`; their HTTP
status/reason was not recorded. No attempt was retried or replaced.

The primary prediction screen is **INCONCLUSIVE_INCOMPLETE**: 9/18 forecasts are
available, and all 5,400 missing post slots per arm remain in the 10,800-slot
budget. There is no available-case pooled score or validated predictive claim.
The completed sessions show observed READY 2,317→2,350, but this partial +33 is
not an estimate for missing sessions and cannot rescue the primary test.

The original replication wrapper also remains **blocked**: its batch envelope
check expects a planned source deadline to precede batch completion even for a
configured session that terminates early. New failure-aware **diagnostic**
accounting reuses every unchanged original leaf replay, validates all actual
recorded timestamps and retains future NOT_OBSERVED slots. Complete sessions
still require their full planned interval inside the capture envelope. This
post-capture diagnostic does not turn original verification into a pass or
relax the primary completeness requirement. The source-bound report records
both the obstruction and the full failure inventory.

## What the test can establish

This is a development-only engineering forecast test. It examines whether the
retrospective mechanism transfers to new same-host observations. Receipt-only
scores omit processing, queueing, actual start drift, depth and deadline
feasibility. Representative calibration cadence and stable receipt phase are
model assumptions, not guarantees. Consecutive sessions are dependent, and a
passing descriptive screen is not a calibrated significance test or production
promotion.

The **50 ms bucket grid, 5 ms start/finish deadline, 20 ms receipt-age bound,
30 s metadata expiry, two-second calibration, original 10 ms headroom and
250 ms future activation lead remain unchanged**. One phase transition can have
spacing strictly between 0 and 100 ms; other scheduled spacings remain 50 ms.
Deadline non-worsening is reported separately from predictive accuracy.

No financial holdout, economic P&L, account action, order submission or host/clock
qualification follows. Retain the frozen control and keep adaptation experimental.

## Reproduce offline

From the repository root, after installing locked dependencies:

```bash
uv run --frozen python -m research.marketdata.phase_prediction_report verify --out reports/phase_prediction_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_prediction*.py' -q
```

Verification replays original source admission, book/features, causal proposals
and every original decision before scoring. Source manifests, runtime method
hashes, code-owned bindings and checksums protect raw and derived records. Numeric
outputs and uncompressed audit content are recomputed; pinned SVG/gzip bytes
avoid platform-specific renderer/compressor differences. CI runs verification
with socket access disabled. Capture is a separate deliberate command with a new
nonexistent destination; reproduction never collects replacement observations.
