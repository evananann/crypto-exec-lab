# Stability of frozen phase calibration on longer runs

This V2 study extends the [short phase experiment](PHASE_IMMEDIATE_POLLING.md)
to six **continuous sixty-second** evaluation runs. The phase is frozen once from
a separate two-second warm-up, then held through all six ten-second segments.
There is no rolling calibration, outcome-driven retry or restarted book at a
segment boundary.

## What remains fixed

The native reconstruction, fast feature calculations and decision method are
reused. Poll cadence remains **50 ms**, actual start/finish lateness **5 ms**,
and receipt-age limit **20 ms**. The last 16 admitted pre-cutoff receipt phases,
circular medoid, fixed 10 ms headroom, minimum eight updates and 250 ms startup
lead remain. Original studies and their timestamps are unchanged.

The three policies are unshifted immediate polling, fixed +25 ms polling and
warm-up-calibrated polling. Independent continuous workers share the source
stream. All six launch-order permutations, rotating dispatch and predefined
baseline dithers remain. Each worker makes 1,200 polls in the same minute.
Comparisons match **50 ms buckets**, not identical scheduled timestamps; phase
is the intentional policy difference. These are not paired economic outcomes.

The longer runner records explicit global slots and segments while passing a
local slot index modulo 200 to the unchanged decision method. This indexing
wrap does not reset state or shift any scheduled time. Source observation lasts
through all final original deadlines. Bounded gzip journals apply equally to
all policies and retain original wire bytes, metadata and actual worker events.
The record budget grows for the longer duration; timing gates do not change.

## Preserve the metadata expiry bound

The adapter's existing metadata expires after **30 seconds**. Widening that
budget would make a one-minute comparison invalid. Instead, a separate thread
performs public instrument GETs every twenty seconds while the receiver continues.

Each response records request start, observed response, validated availability,
raw body and its position in the common dispatch stream. Every worker independently
requires unchanged validated contract terms before renewing metadata. Future or
regressing availability is rejected. Changed terms invalidate the book/cache and
abort the worker. Required failed renewal cannot bypass the original expiry gate.

A successful renewal preserves native sequence state, book contents, cached event
identity and quote receipt/completion times. It cannot make an old quote fresh,
recompute features earlier or alter the polling phase. All attempts remain, including
terminal responses unused by workers. New unit tests verify exact expiry boundaries,
unchanged book/cache behavior, future metadata rejection and changed-term failure.

## Temporal endpoints specified before collection

Report each complete leg, all six pooled time segments, first-versus-last READY
changes and every deadline miss. The predefined **descriptive persistence screen**
requires complete/equivalent runs, calibrated pooled READY exceeding both controls
in each time segment and a full-run gain over unshifted in at least four legs.
Misses remain a separate endpoint; no utility score or inferred significance is
added. Segment views are dependent slices, not 36 independent replications.

A separate retrospective diagnostic compares each segment's admitted receipt-phase
medoid with the frozen warm-up medoid. Signed displacement is circular modulo
50 ms, in [-25 ms,25 ms); residual quantiles expose tail jitter. A displacement
outside the fixed 10 ms headroom is flagged as a planning diagnostic. Neither this
flag nor any later segment data feeds back into calibration. It is not a one-way
latency measurement, cumulative clock-drift estimate or availability guarantee.

The plan, duration, endpoint rules and runtime hashes precede all six fresh runs.
Input-file bindings follow inspection. The new continuous runner, metadata controls
and compression affect every policy equally; historical short-run totals are not
a causal before/after comparison.

## Fresh results and decision

| Policy | READY / 7,200 | Coverage | Deadline misses |
|---|---:|---:|---:|
| Unshifted | 631 | 8.76% | 56 |
| Fixed +25 ms | 2,114 | 29.36% | 70 |
| Frozen calibrated | 3,172 | 44.06% | 46 |

| Seconds into evaluation | Unshifted READY | Fixed-shift READY | Calibrated READY |
|---|---:|---:|---:|
| 0–10 | 89 | 356 | 510 |
| 10–20 | 111 | 340 | 546 |
| 20–30 | 130 | 325 | 487 |
| 30–40 | 104 | 370 | 559 |
| 40–50 | 95 | 358 | 530 |
| 50–60 | 102 | 365 | 540 |

Each segment column has a denominator of 1,200. Calibrated READY rises from
42.50% in the first segment to 45.00% in the last (+2.50 percentage points),
while leading both controls in every segment. It also beats unshifted READY in
all six whole legs. The predefined descriptive persistence screen passes.
All misses and stale slots remain; no threshold was changed to obtain a pass.

All 3,711 shared computed feature states match exactly. All 21,600 decisions
are NO_ORDER. Eighteen renewal GETs were retained and used, with 54 worker
applications preserving book and quote identity. Six initial metadata preflights
are recorded separately. The maximum absolute circular segment-medoid shift is
0.447025 ms; none of 36 medoids exceeds the fixed 10 ms headroom. Residual tails,
admitted-receipt counts and every segment remain in the
[generated publication](../reports/phase_stability_v1/README.md).

The advantage persists over these one-minute observations. This is conditional
engineering evidence, not formal stationarity, statistical significance or a
production reliability guarantee. Six short same-host runs share CPU/OS/IPC and
uncontrolled source jitter. Metadata handling/compression changed equally for all
new policies, so old ten-second and new sixty-second totals are not causal
before/after effects. NTP is unavailable at all 24 clock samples, including all
12 periodic samples. Host/UTC, cross-venue, forecast and execution-economics gates
remain open. Preserve the controls and experimental status; no production
policy is selected.

## Reproduce

From the repository root:

```bash
uv run --frozen python -m research.marketdata.phase_stability_report verify --out reports/phase_stability_v1
uv run --frozen python -m unittest tests.test_phase_stability -q
```

CI repeats source and claim verification with network calls disabled. Inspect another
original source directory with `python -m research.marketdata.phase_stability_audit inspect
--source PATH`. A deliberate new Linux-only public-feed collection uses the same audit entry point with `capture
--source NEW_DIRECTORY`; it retains its own once-only six-leg plan and failures.
It requires no account credentials and submits no orders. Do not overwrite the
publication or tune a phase on its results.

## Clock replay correction

The frozen collector's original post-capture replay expected two clock records,
a short-run assumption. Longer runs also contain periodic samples. All six
captures completed; the original CLI then reported that replay failure. A separate
versioned offline auditor validates every start/periodic/end sample and counts
them all, while retaining the frozen capture source and every original input.
The polling, calibration, deadline and freshness code is unchanged. No capture
was rerun or clock sample discarded to resolve the replay assumption.
