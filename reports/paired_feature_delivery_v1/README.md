# Fixed-limit paired end-to-end feature delivery

**Local software engineering comparison; NO_ORDER throughout.**

Two predetermined ten-second legs retained 400 paired calendar slots. Candidate READY: 2; reference READY: 0. The paired difference is descriptive, not a validated causal or statistical effect.

| Leg | Reference READY | Candidate READY | Both READY | Reference only | Candidate only | Neither READY |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 2 | 0 | 0 | 2 | 198 |
| 1 | 0 | 0 | 0 | 0 | 0 | 200 |

| Status | Reference slots | Candidate slots |
|---|---:|---:|
| MISSED_SLOT | 4 | 3 |
| NO_VALID_FEATURE | 42 | 42 |
| READY | 0 | 2 |
| STALE_FEATURE | 354 | 353 |

| Leg | Reference receipt → feature completion p50 (ms) | Candidate p50 (ms) |
|---|---:|---:|
| 0 | 4.272226 | 2.119404 |
| 1 | 4.889306 | 2.485157 |

All 182/182 paired computed states matched exactly. Every common input frame, queue dispatch, worker event and declared slot remains. All 800 consumer actions are NO_ORDER.

The 50 ms cadence, 5 ms start/finish lateness and 20 ms source-receipt freshness limits are identical to the existing observer. Both workers receive the same public frame and common library receipt stamp; queue waiting is included in age. The reference worker preserves the original decoder, features and selection rules, with queue admission explicitly allowing source receipt to precede prior worker work. In the absence of queueing its records match the existing observer byte for byte in tests.

Worker launch order is reversed between legs; dispatch order alternates by frame. Independent processes prevent a sequential reference/candidate barrier. They still contend for one host, OS, CPU and IPC. Two legs are not independent market replications and do not identify an isolated-production speed effect. Freshness remains strongly affected by publication cadence and receipt phase. Do not compare the coverage fraction causally with the earlier 6/200 single-thread run.

Receipt-to-completion includes shared fanout, queueing, normalization, reconstruction and feature work, and is measured on the same local monotonic clock. Consumer selection has its own observed start/finish and fixed deadlines. This is not exchange-to-NIC or order-to-fill latency. Serialization and journal writes affect scheduling. Raw queue dispatch acceptance is not proof of worker processing; the verifier separately reconciles every processed frame.

NTP diagnostics were available in 0/4 samples. No absolute UTC, sustained-host, cross-venue, maker-fill, financial holdout or inference qualification is established. The plan and method hashes were written before both legs; source bindings were made after inspection. No timing limit was retuned, source slot dropped or hypothetical faster timestamp substituted.

Retain research status. Faster local computation does not establish usable 20 ms cross-venue delivery, execution economics or deployment readiness.
