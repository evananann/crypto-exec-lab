# Receipt-phase prediction with bounded transport recovery

This step repairs the transport gaps exposed by the previous incomplete study,
then tests the **same receipt-only forecast** on a separately frozen fresh
endpoint. It does not alter the earlier publications or pool their observations.

The source and recovery policy are committed before capture, and the runtime
plan and method hashes are written before session one. Eighteen sessions are
attempted once in three fixed batches of six. Each lasts sixty seconds with a
planned reconnect at +30s. Every original bucket and outage, calibration,
activation-lead, transition, stale, missed and unknown slot remains. Forecasts
are reconstructed offline from their causal prefixes, rather than represented
as live-written predictions or independently timestamped preregistration.

A strict `64008` notice follows a separate control path: invalidate the worker's
cached feature and book, open a new physical connection within the declared
budget, then require a new snapshot. The notice is not a quote update and does
not refresh receipt age. Both workers receive the same ordered inputs and
validate the same proposal; only the candidate changes phase. Extra operational
recoveries do not introduce extra fits. A disrupted original calibration prefix
fails/falls back without an extension or replacement prefix.

Each open permits at most three attempts, with 1s/2s backoff and bounded numeric
Retry-After support. Retry only declared 429/5xx responses and transport
connection/timeouts. Authorization denials, unsupported or long Retry-After,
exhausted time budgets and other failures stop that open. No host/proxy switch
or access bypass is used. Capture safe HTTP status/error class and retry timing;
exclude exception strings, bodies, credentials and cookies. At most two
unplanned recoveries are allowed in a session. A failed initial setup retains
1,200 unknown slots. In-window exhaustion retains the original worker calendar
and marks the trial incomplete.

**The 50ms grid, 5ms start/finish deadline, 20ms receipt-age gate, 30s metadata
expiry, two-second calibration, last-16/minimum-8 medoid fit, 10ms headroom and
at least 250ms future activation lead stay fixed.** One phase transition can
have spacing in (0,100ms); other scheduled spacings remain 50ms. Transport and
routing work are measured in both arms. The optional CI coverage job has a
separate 50-minute wall budget to accommodate the expanded offline replay;
that changes no collector, model or decision limit.

The fixed forecast estimates incremental receipt opportunity from the original
planned-generation calibration prefix, scales by its capped update rate, then
sums the same per-bucket prediction over all 600 post slots, with zero before
nominal activation. Compare count MAE against a zero-gain baseline, signed bias,
average-tie rank agreement, exact sign agreement and every fixed batch. Support
requires complete/equivalent observations and forecasts in all eighteen
sessions, positive rank variation/agreement, and lower READY MAE than zero both
pooled and in each batch. Missing data or invariant ranks are inconclusive.
Receipt opportunity is a secondary outcome; it never replaces executable READY.
Deadline non-worsening is checked separately.

The fresh endpoint completed all eighteen sessions. The frozen proxy's mean
absolute error is **11.955 READY slots/session**, versus **67.889** for the
zero-gain baseline, with average-tie rank correlation **0.784**. MAE improves in
each fixed batch, so the predeclared descriptive predictive screen passes.
Candidate post READY is **4,838/10,800**, versus **3,644** frozen (+1,194).

This does not clear deadline consistency: batch 0 misses rise **40→44**, despite
pooled misses falling **107→102**. Retain the frozen control and keep adaptation
experimental. All 36 fresh handshakes succeeded without retry, and no live
upgrade notice occurred. The recovery/denial paths are regression-tested; this
run does not validate them under a live failure. All 10,892 common feature
outputs match exactly, with zero noncommon computations.

The [source-bound publication](../reports/phase_transport_v1/README.md) contains
all session forecasts, errors, statuses, handshake/lifecycle records and the
measured conclusion. Synthetic recovery tests and observed live recovery counts
are explicitly separated. A live run with no upgrade notice does not validate
that recovery path by itself.

The initial `de62b38` engineering build was stopped after a code-review finding,
without inspecting READY/model results: planned cutover could retire the future
connection ID before establishment. The raw pilot, original source and abort
receipt remain under `engineering-abort/`. They are mechanically invalid,
excluded from the separately frozen corrected endpoint and carry no empirical
performance claim. A regression test covers that ordering. The corrected
capture commit is `c643faf`.

The nested historical predictor plan specifies unchanged weights and scoring;
the outer transport protocol specifies this new harness. Prior failed and
incomplete conclusions remain unchanged. These are dependent same-host,
development-only engineering observations, with software clocks and no qualified
production host, financial holdout, economic P&L, account action or deployment.
Keep recalibration experimental regardless of the descriptive screen.

```bash
uv run --frozen python -m research.marketdata.phase_transport_report verify --out reports/phase_transport_v1
uv run --frozen python -m unittest discover -s tests -p 'test_*transport*.py' -q
```
