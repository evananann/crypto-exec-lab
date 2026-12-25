# Improving immediate-polling READY coverage

The V2 delivery path now has a causal, optional phase-calibration experiment.
It improves measured READY coverage on six fresh runs while using the **unchanged
immediate-polling worker**, identical fast features and the original timing gates.
The existing unshifted calendar remains a retained research reference.

## Economic and operational purpose

A forecast cannot inform a decision if its input feature is already stale. Earlier
[source/calendar diagnosis](DELIVERY_TIMING_DIAGNOSIS.md) found fresh receipts often
arriving after polling. [Shorter awaiting](RESERVE_QUOTE_WAITING.md) reduced deadline
misses but added no pooled READY over immediate polling. This step tests scheduling
compatibility before fitting another model or making an economic claim.

The question is: **can earlier source receipt timing predict a better polling phase,
without awaiting a quote at the decision or relaxing freshness/deadline limits?**

## Design fixed before fresh collection

Each of six public OKX BTC-USDT-SWAP runs has a two-second warm-up and a separate
ten-second evaluation window. Native admission identifies APPLIED warm-up messages;
heartbeats, acknowledgments and duplicates do not supply new receipt phases. The
last 16 admitted receipts strictly before the cutoff determine a circular L1 medoid
modulo 50 ms, with a numeric tie-break. Fixed 10 ms feature headroom defines the
candidate phase. At least eight updates are required; failed calibration is retained
instead of inventing a phase. No evaluation outcomes or future messages are used.

The phase is frozen before a 250 ms startup lead. Buffered warm-up frames then reach
three independent copies of the existing worker. The candidate and controls are:

| Policy | Calendar origin within each 50 ms bucket |
|---|---|
| Unshifted | Start of the common bucket |
| Fixed shift | Bucket start +25 ms, independent of source observations |
| Calibrated | Frozen warm-up phase +10 ms headroom, modulo 50 ms |

Each policy makes exactly 200 immediate decisions in the same ten-second window.
All six launch-order permutations, rotating frame dispatch and predefined baseline
phase dithers remain. Source observation continues through every final original
deadline. The plan and runtime hashes precede capture; input-file bindings follow
inspection. Every leg ran once, with no outcome-driven retry or parameter sweep.

**Timing gates remain 50 ms cadence, +5 ms actual start/finish deadline and 20 ms
receipt-age limit.** There is no decision-time bounded waiting. Worker, reconstruction,
features, source stream and full decision counts are identical across policies.

**Comparisons match 50 ms buckets, not exact timestamps.** Phase is the intentional
treatment. These are different scheduled instants within common buckets, not paired
identical-time trading opportunities. No old slot, timestamp or result is rewritten.
The fixed-shift calendar supplies a source-independent control; it does not survey all possible offsets.

## All fresh results

| Leg | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |
|---|---:|---:|---:|
| 0 | 0 / 0 | 99 / 0 | 99 / 0 |
| 1 | 100 / 0 | 0 / 3 | 99 / 1 |
| 2 | 2 / 0 | 0 / 1 | 95 / 0 |
| 3 | 1 / 4 | 79 / 2 | 96 / 0 |
| 4 | 72 / 1 | 6 / 4 | 71 / 3 |
| 5 | 81 / 2 | 6 / 0 | 83 / 0 |
| **Total** | **256 / 7** | **190 / 10** | **543 / 4** |

Calibrated coverage is **45.25%**, versus **21.33%** unshifted and **15.83%** for the
fixed-shift control. The calibrated candidate wins against unshifted in four legs;
it loses one READY slot in each of the other two. The descriptive screen fixed before
collection passes: more pooled READY than both controls, gains in at least four of
six legs, complete runs and exact feature equivalence. Misses are reported separately;
no post-hoc utility weights or significance claim are added.

All 717 shared computed feature states match exactly. All 3,600 decisions are
`NO_ORDER`, including 989 READY, 21 missed and 2,590 stale events. The
[publication](../reports/phase_immediate_polling_v1/README.md) retains original raw
frames, native receipt identities, metadata, calibration prefixes, launch/dispatch
order, actual calendars, bucket cross-tabs and every decision. Offline replay checks
strict-before feature completion, original age and actual finish for every slot.

## Interpretation and remaining gates

The source/calendar mechanism now has a measured intervention: a prior receipt
phase can place immediate polling after feature completion more often under this
workload. The effect varies by leg. Native publication is approximately 100 ms,
so a 50 ms polling grid cannot assume a new quote in every bucket. The 10 ms offset
is a frozen engineering heuristic, not a guarantee against jitter or processing spikes.

Keep unshifted polling as the existing research reference and expose phase calibration
as an experimental option. This comparison supports engineering development; it does
not select a production policy. Six short same-host runs do not establish isolated
causality, statistical significance, sustained-host reliability or trading utility.
NTP was unavailable in all 12 samples. UTC, cross-venue timing, fresh paired forecast
or execution evidence and economic conclusions remain unqualified.

Warm-up and calendar origins differ from earlier studies, so historical READY rates
are not a causal before/after baseline. The valid controls are the contemporaneous
three-policy runs. Warm-up buffering is included in all-packet latency summaries;
latency summaries for receipts during evaluation are separate. No faster or earlier
feature timestamps are synthesized.

## Reproduce

From the repository root:

```bash
uv run --frozen python -m research.marketdata.phase_polling_report verify --out reports/phase_immediate_polling_v1
uv run --frozen python -m unittest tests.test_phase_polling -q
```

CI repeats verification with network calls disabled. To inspect another retained
source, use `python -m research.marketdata.phase_polling inspect --source PATH`.
A deliberately new Linux-only public-feed experiment uses `capture --source
NEW_DIRECTORY` and retains all six legs, failures and its own frozen plan. It
requires no account credentials and submits no orders. Do not retune headroom or
replace the published source after seeing its outcomes.
