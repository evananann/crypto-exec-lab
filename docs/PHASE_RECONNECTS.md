# Frozen phase across fresh sessions and planned reconnects

This V2 experiment tests the calibrated polling phase in six new one-minute
sessions. Every session starts with its own separate two-second calibration
prefix and has one planned reconnect at evaluation +30 seconds. That session's
phase stays frozen through the whole minute, including the reconnect. The test
does not recalibrate on recovery, retry an unfavorable session or replace earlier
evidence.

## Fixed comparison

Three independent workers share one input stream: unshifted immediate polling,
a fixed +25 ms shift and the warm-up-calibrated phase. The last 16 admitted
pre-cutoff receipts, circular medoid, fixed 10 ms headroom, minimum eight updates,
startup lead, all six launch-order permutations, dispatch rotation and baseline
dithers remain unchanged.

The cadence, actual start/finish lateness and source-receipt freshness gates
remain **50 ms / 5 ms / 20 ms**. Instrument metadata still expires after
**30 seconds**, with unchanged-term public GET renewals every twenty seconds.
Every worker keeps its original 1,200 polls and the common sixty-second window.
Comparisons match 50 ms buckets, not identical scheduled timestamps; phase is the
intentional treatment. These are not paired identical-time trading opportunities.

## Cutover protocol and recovery

The +30 s cutover is announced before evaluation. Before an attempt beginning at
or after it, each worker logs invalidation of the retired connection's book/cache.
The producer performs one socket close/open/subscribe sequence. The consumer
calendar continues throughout. Retired queued frames remain in the journal as
`DISCONNECTED_SKIP`, retaining their wire identities; they cannot resurrect the
old book or overwrite a newer cached feature.

A new connection requires a new admitted full snapshot. Post-cutover READY must
refer to a feature from the new connection with actual completion strictly before
selection and original deadline/age gates satisfied. Socket connection, snapshot
receipt, feature completion and first READY selection are reported separately.
Metadata renewal cannot update any quote timestamp, restore an invalidated cache
or change the frozen polling phase.

This is a **preannounced planned intervention**, rather than a test of detecting
an unannounced transport failure. The scheduled cache gate can precede physical
socket closure. Attempt start is measured when the single-threaded eligibility
attempt begins; completion remains a live clock observation that includes the
boundary checks. A reserved first observation prevents a boundary-check/start
race without admitting a queued future quote or backdating feature completion.
Known-truth, retired-frame and boundary-race tests verify the behavior.

## Endpoints fixed before fresh collection

Keep whole-session results, the full thirty-second pre/post halves, all six time
segments and per-session recovery diagnostics. Every post-half has 600 slots per
policy per session, including all outage, stale, missing and missed attempts.
No recovery-conditioned denominator replaces the main comparison.

Two descriptive screens require complete sessions and exact feature-value parity
on common computed frames. The whole-session screen requires calibrated pooled
READY above both controls and gains over unshifted in at least four sessions. The
post-reconnect screen applies the same rule to the entire post-half. Every miss
is separate; no utility weights, significance test or automatic promotion is added.

Admission can differ at the cutover because of real worker timing. The publication
therefore retains a per-frame, per-worker admission/computation matrix and reports
noncommon computations. Conditional feature equality is never presented as proof
that all workers admitted every source frame. New connection IDs are distinct
from the session's common software clock identity.

The plan and runtime/replay source hashes precede all once-only captures; input
bindings follow inspection. All successes, failures, snapshots, metadata and clock
samples remain. There is no concurrent no-reconnect arm, so pre/post changes do
not isolate a causal reconnect effect. Six sequential same-host sessions do not
qualify statistical independence, UTC, a persistent host, cross-venue timing,
forecast utility, fills or trading economics. No production policy is selected.

## Fresh results and limits of portability

All six sessions and all six planned reconnects completed once. The full 21,600
planned decisions remain, including every reconnect gap. All actions are NO_ORDER.

| Policy | Whole-minute READY / 7,200 | Pre READY / 3,600 | Post READY / 3,600 | Whole-minute misses | Post misses |
|---|---:|---:|---:|---:|---:|
| Unshifted | 851 | 322 | 529 | 58 | 36 |
| Fixed +25 ms | 2,176 | 1,312 | 864 | 76 | 36 |
| Calibrated | 2,962 | 1,671 | 1,291 | 85 | 41 |

Both predefined descriptive screens pass. The calibrated policy has more pooled
READY after reconnect, but **less absolute coverage than before reconnect**:
46.42% to 35.86%, a decline of 380 READY per 3,600 opportunities (10.56 percentage
points). It also incurs more deadline misses than either control. A READY-only
count screen is not a deployment utility function.

| Session | Post unshifted READY / 600 | Post fixed-shift READY / 600 | Post calibrated READY / 600 |
|---|---:|---:|---:|
| 0 | 1 | 278 | 278 |
| 1 | 214 | 29 | 29 |
| 2 | 7 | 271 | 271 |
| 3 | 3 | 273 | 267 |
| 4 | 45 | 2 | 256 |
| 5 | 259 | 11 | 190 |

Calibrated loses to unshifted after reconnect in sessions **1 and 5**. It does not
provide uniform session portability, even though the pooled screen passes. The
[publication](../reports/phase_reconnect_v1/README.md) retains every session, time
segment, admission and recovery diagnostic.

All **3,653 common computed feature values match exactly**. No raw frame has a
computation in only a subset of workers in this capture; the full admission matrix
still exposes every frame and skip rather than assuming this for future runs.
No old-connection cache supplies a post-cutover READY decision.

New snapshot receipt takes approximately 1.24–1.49 seconds after planned cutover.
First calibrated READY takes approximately 1.28–2.43 seconds. **11 of the 18 initial
post-reconnect snapshot features finish after the 20 ms receipt-age gate**; these
elapsed intervals include dispatch, reconstruction, validation, feature work and
scheduling. Snapshot admission alone does not make a feature timely, and first
READY can depend on a later delta. No timestamp is reset to hide this cost.

All 18 renewal GETs are used, with the 30 s metadata limit preserved. All 24 clock
samples remain, including 12 periodic samples; NTP is unavailable in every sample.
The reconnect protocol and its timer/cache guards are verified before each actual
selection in offline replay. Keep research status: the pooled relative advantage
survives this planned intervention, but the absolute drop, missed deadlines and
losing sessions require further investigation. No automatic rephasing or production
promotion follows from these observations.

## Reproduce

From the repository root:

```bash
uv run --frozen python -m research.marketdata.phase_reconnect_report verify --out reports/phase_reconnect_v1
uv run --frozen python -m unittest tests.test_phase_reconnect -q
```

CI replays the publication with network calls disabled. A deliberately new finite
Linux public-feed collection uses `python -m research.marketdata.phase_reconnect
capture --source NEW_DIRECTORY`; `inspect --source PATH` verifies an existing
source. All six sessions and their planned cutovers are retained. No account
credentials or orders are needed. Do not overwrite published inputs or tune the
phase/reconnect time on their outcomes.
