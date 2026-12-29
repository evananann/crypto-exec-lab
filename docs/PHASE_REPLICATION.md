# Replicating causal phase recalibration across fresh sessions

The [first six-session experiment](CAUSAL_PHASE_RECALIBRATION.md) improved pooled
post-reconnect READY by 222 decisions, but one session supplied 180 of that gain.
This V2 step asks whether the same unchanged update repeats across more fresh
sessions, rather than promoting it on a concentrated development result.

## Design and decision rules

The new standalone plan fixes **three new batches of six one-minute sessions**,
in order 0, 1, 2. Every session has one preannounced reconnect at +30 s. The
original capture, workers, causal phase fit, metadata handling and full offline
replay are reused byte for byte. Both arms start at the same initial phase and
validate the same proposal; only the candidate can apply it. The fixed two-second
new-connection window, last-sixteen/minimum-eight medoid, 10 ms headroom, 250 ms
future activation lead and fallback behavior remain unchanged.

The original **50 ms bucket grid**, **5 ms start/finish deadline**, **20 ms receipt
age**, and **30 s metadata expiry** remain. There is exactly one poll per bucket.
One phase transition can have inter-poll spacing in (0,100 ms), explicitly
recorded; every other spacing is 50 ms. Corresponding buckets can have different
scheduled timestamps after activation. They are not identical-time financial
opportunities.

Every planned decision remains: **21,600 buckets / 43,200 decisions**, including
all **10,800 post-reconnect slots per policy**. The full post half includes socket
gaps, snapshot recovery, calibration, activation lead, transition, missed polls,
fallback and unobserved slots. The earlier six sessions remain a separate
reference and never enter the new denominator.

The unchanged original READY screen must pass in **all three new batches**:
complete equivalent sessions, six timely candidate activations, pooled READY
gain and at least four winning sessions in each batch. A favorable pooled total
does not replace a failed batch. Pooled and per-batch deadline non-worsening stay
separate; READY gains cannot compensate for deadline misses through a score.
All sessions, concentration, ties and losing cases are reported. No outcomes are
inspected between batches, durations extended, sessions retried or parameters
retuned.

An unhandled capture exception retains a full unknown budget and blocks the
screens. A returned source with a mechanical replay error blocks publication;
it is not silently converted to missing data. New envelopes check batch order,
receipt/clock chronology and connection identities disjoint from the original
study and all other new sessions.

## Fresh empirical result and decision

All 18 sessions and planned reconnects completed, with 18 timely candidate
activations and every declared slot retained.

| Batch (3,600 post slots per arm) | Frozen READY | Candidate READY | Gain | Winning sessions | Frozen / candidate misses | READY screen |
|---|---:|---:|---:|---:|---:|---|
| 0 | 1,638 | 1,652 | +14 | 2/6 | 51 / 45 | Fail |
| 1 | 1,635 | 1,660 | +25 | 4/6 | 42 / 28 | Pass |
| 2 | 1,292 | 1,557 | +265 | 4/6 | 53 / 44 | Pass |
| New pooled (10,800 post slots per arm) | 4,565 | 4,869 | +304 | 10/18 | 146 / 117 | Three-batch rule fails |

The pooled gain is **2.81 percentage points** (42.27% → 45.08% READY), but the
predeclared replication screen **fails**: only two batches meet the unchanged
four-of-six-session consistency rule. Ten sessions improve, five lose and three
tie. Session 15 supplies **202 of the net 304** extra READY decisions (66.45%);
batch 2 supplies 265 (87.17%). Positive pooled totals in all three batches do not
override the failed first batch or the remaining concentration.

Deadline non-worsening passes both pooled and in each batch. This is a separate
engineering observation, not compensation for the failed READY consistency
screen. Identical pre-reconnect schedules still produce slightly different
READY totals (5,159 frozen / 5,150 candidate), reflecting residual scheduling
variation; these count screens do not establish statistical causality.

**Decision: keep recalibration experimental and retain the frozen control.**
The new data support a conditional pooled availability benefit, not a generally
replicated coverage advantage. Do not retune this dataset, promote adaptation or
claim a profitable trading strategy. Any new rule needs a separately declared
experiment.

All **10,887 common computed feature values match exactly**, with zero noncommon
computations. All **54** metadata renewals preserve the original age limit. All
**72 clock rows** remain, including **36 periodic samples**; NTP is unavailable in
all of them. The captured CLI output's hash matches the independently replayed
result exactly, and all original source/worker journals remain source-bound.

## Provenance and scope

The explicit parent plan describes the actual replication without inheriting
contradictory narrative fields. Nested original leaf plans/code remain unchanged,
including the previously disclosed three inherited prose fields; their explicit
policy fields and executable code define the reused two-worker comparison.
Pre-capture plan/source hashes are retained. This is local protocol recording,
not independently timestamped registration.

Three consecutive batches on one software-clock host do not establish independent
regimes, multi-day stability, host/UTC qualification, unannounced outage detection,
repeated adaptations within one session or financial value. No account credentials,
orders, production promotion or financial holdout are involved. Both policies
remain development variants regardless of the descriptive result.

## Reproduce

The [source-bound publication](../reports/phase_replication_v1/README.md) contains
every session, batch, admission, control and time-segment count, plus the original
raw/worker/clock journals.

```bash
uv run --frozen python -m research.marketdata.phase_replication_report verify --out reports/phase_replication_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_replication.py' -q
```

CI replays this publication with networking disabled. A deliberately new finite
capture uses `python -m research.marketdata.phase_replication capture --source
NEW_DIRECTORY`; do not overwrite this publication or tune on its outcomes.
