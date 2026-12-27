# Causal phase recalibration after reconnects

This V2 experiment asks whether one bounded recalibration after a planned reconnect
improves READY coverage over retaining the initial phase. It isolates an operational
feature-availability decision; it does not test trading profitability. The
[previous frozen-phase study](PHASE_RECONNECTS.md) stays unchanged.

## Fair comparison and causality

Six fresh one-minute sessions run two independent workers on one shared public
OKX books stream. Both start at the identical warm-up-calibrated phase, with the
same decoder, cached feature path, metadata renewals and planned +30 s reconnect.
The launch sequence is ABBAAB and fanout order alternates. Each worker validates
the same calibration control from its own already processed input prefix. The
frozen worker does the validation work without applying the phase change.

One fixed two-second window begins when the new subscription is sent. Only
native-admitted new-connection receipts strictly before its cutoff can enter the
fit. The minimum-eight, last-sixteen circular medoid and 10 ms headroom stay
unchanged. Instrument metadata must actually be available before the first selected
connection receipt; its 30 s expiry is preserved. The parent freezes once after
the window. Activation can affect only original buckets beginning at least 250 ms
later, and worker validation must finish before that boundary. A failed fit or
late control retains the old phase. There is no extension, retry, retrospective
rescheduling or refresh of quote/feature clocks.

All original **50 ms buckets**, **5 ms start/finish deadlines**, and **20 ms
receipt-age gates** remain. There is exactly one poll in each bucket. A one-time
phase change necessarily changes one inter-poll interval to
`50 ms + new_offset - old_offset`, between 0 and 100 ms; all other intervals are
50 ms. The exact transition is published, rather than described as perfectly
periodic polling. After activation the two policies share buckets, not identical
scheduled decision timestamps.

## Evaluation and decision rules

The primary comparison keeps **all 600 post-reconnect slots per policy per
session**: socket gaps, snapshot recovery, calibration, activation lead,
transition, deadline misses and fallback. The old phase continues while learning.
Across six sessions that is 3,600 post slots per policy, with no recovery- or
activation-conditioned replacement denominator.

The prespecified descriptive READY screen requires complete sessions, exact
conditional feature parity, six timely candidate activations, more pooled
candidate post READY, and gains in at least four sessions. A separate deadline
screen asks whether candidate post misses are no greater than frozen misses.
These are descriptive engineering screens, not a significance test or a weighted
deployment score. Neither result permits automatic promotion.

## Fresh results

All six sessions and reconnects completed once; every one of the 14,400 decisions
is retained. All six candidate proposals were causal, validated and activated on
future buckets. The frozen worker validated each without changing its phase.

| Full post half / 3,600 slots | Frozen | Recalibrated |
|---|---:|---:|
| READY | 1,342 | 1,564 |
| NO_VALID_FEATURE | 169 | 168 |
| MISSED_SLOT | 56 | 28 |
| STALE_FEATURE | 2,033 | 1,840 |

READY rises from 37.28% to 43.44%, a **6.17 percentage point** gain. Both descriptive
screens pass, with gains in four of six sessions. Sessions 0 and 1 lose one and
two READY decisions respectively. Session 2 contributes **180 of the net 222**
extra READY decisions (81.1% of the pooled gain), and its deadline misses increase
from 1 to 7. The pooled improvement is concentrated and does not establish uniform
session stability or a per-session deadline guarantee. Before reconnect the arms
have 1,633/1,635 READY and 31/29 misses despite identical schedules; residual OS and
worker scheduling variation remains in the comparison.

All **3,650 common computed feature values match exactly**, with zero noncommon
computations. All admission records remain available. The original 30 s metadata
age bound and all 18 renewals verify; 24 clock samples, including 12 periodic
samples, remain. NTP is unavailable in all of them.

Retain both policies as development variants. These sessions support further
engineering evaluation of the bounded update; they do not qualify a production
host, prove a tradable advantage, or authorize automatic adaptation. The next
useful experiment should test a predeclared policy across different phase shifts
and unannounced connection failures, with the same full-slot accounting. That
requires a separate design rather than tuning these six sessions.

## Manifest inheritance caveat

The original captured plan inherits three prose fields (`calibration`, `fairness`,
`reconnect_policy`) from the earlier three-worker frozen-phase experiment. New
explicit design fields and the pre-capture executable code specify this two-worker
comparison and bounded future-only update. The captured plan and runtime are
preserved exactly, with the inconsistency disclosed in the publication. They
are not described as a pristine standalone preregistration. No session is repeated
or plan rewritten after outcomes are available.

## Reproduce

From the repository root:

```bash
uv run --frozen python -m research.marketdata.phase_recalibration_report verify --out reports/phase_recalibration_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_recalibration.py' -q
```

The [source-bound publication](../reports/phase_recalibration_v1/README.md) includes
all input records, connection lifecycles, per-worker controls, recovery, admission
matrices, time segments and clock telemetry. CI verifies it with network calls
disabled. A deliberately new finite collection uses
`python -m research.marketdata.phase_recalibration capture --source NEW_DIRECTORY`;
never overwrite this publication or tune a policy on its outcomes.

The host and clocks remain unqualified. This is a preannounced controlled reconnect,
not unannounced outage detection. There is no financial holdout, P&L, production
policy selection or order submission. It tests whether the feature-delivery path
can support later research with its original timing constraints intact.
