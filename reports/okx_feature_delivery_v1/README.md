# Measured local L2 feature delivery

**Engineering evidence only; no orders or financial outcomes.**

The probe retained every one of 200 scheduled slots, 91 public frames and 90 feature computations. It used a 50 ms calendar, a 5 ms lateness limit and a 20 ms receipt-to-decision freshness limit fixed before this capture.

| Decision status | Slots |
|---|---:|
| MISSED_SLOT | 27 |
| NO_VALID_FEATURE | 11 |
| READY | 6 |
| STALE_FEATURE | 156 |

Only 6/200 slots were READY. Stale, late and initially unavailable inputs remain in the denominator. This fraction describes this software observer and schedule, not an exchange fill or win rate.

L1/L5/L10 imbalance and microprice use exact BTC-normalized book arithmetic. Each feature completion and selection start/finish is recorded on one local monotonic clock. Selection never uses a feature completed at or after its start; late completion and stale-at-finish both invalidate selection. Heartbeats never refresh feature age.

Two earlier preflight failures remain under source/preflight. The first has its original generic blocked console; the second has a clearly marked retrospective HTTP 403 diagnostic transcription, not a retained response. Neither started a decision calendar. The completed probe reused the existing collector's explicit public User-Agent.

NTP diagnostics were available in zero of two samples. No UTC accuracy, NIC timestamp, one-way latency, cross-venue delivery, persistent host, maker fill, independent holdout or alpha is established. The source and code hashes were bound after inspection, not as a preregistered financial trial.

The consumer runs sequentially alongside capture and journal writes; those costs affect observed freshness and missed slots. Computation completion excludes later journal serialization. All decisions are NO_ORDER. No live/deployment permission follows from READY.
