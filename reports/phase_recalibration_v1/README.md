# Causal phase recalibration after reconnects

**Six once-only fresh sessions; frozen phase versus one causal post-reconnect update. Every bucket retained.**

## Question and predeclared design

Does one bounded phase recalibration improve immediate-polling READY coverage after a reconnect, relative to retaining the initial phase? Both workers start from the same two-second warm-up calibration, native admission, last-sixteen/minimum-eight receipt phases, circular medoid and fixed 10 ms headroom. They share one public OKX books stream and metadata. ABBAAB worker launch order and alternating fanout order are fixed before capture. They use the same decoder, cached feature calculation, planned +30 s cutover, stale checks and deadline accounting.

The new calibration uses only the reconnected socket, receipts in [subscription-send, subscription-send + 2 s), and genuine metadata available before its first receipt. Both workers independently validate the identical proposal from their already processed input prefix. Only the candidate applies it. The parent freezes after the fixed window; activation is the first original bucket whose beginning is at least 250 ms later. Validation must finish before that beginning, and no past bucket may change. Missing, unsuccessful or late controls leave the old phase; no retries or fit-window extensions occur. Calibration never refreshes source, quote, metadata, feature-completion or decision clocks.

All **1,200 original 50 ms buckets per session per worker** remain. The full post half is all 600 buckets starting at +30 s, including socket outage, snapshot recovery, calibration, activation lead, transition, misses and any fallback. The worker continues polling on the frozen phase while learning. There is exactly one poll per original bucket. At the one allowed phase transition, scheduled inter-poll spacing becomes 50 ms + new offset − old offset, strictly between 0 and 100 ms. Every other spacing is 50 ms. This is disclosed treatment behavior, not perfectly periodic 50 ms spacing at that boundary. **Actual start/finish lateness stays 5 ms; source receipt age stays 20 ms; metadata expires after 30 s** with identical-term asynchronous renewals every 20 s.

## Full post-reconnect endpoint

Each row includes all 600 post slots per policy. Corresponding buckets can have different scheduled timestamps after activation; they are not identical-time financial opportunities.

| Session | Frozen READY / missed | Recalibrated READY / missed | Candidate applied | Transition spacing (ms) |
|---|---:|---:|---|---:|
| 0 | 251 / 12 | 250 / 4 | True | 42.504863 |
| 1 | 266 / 6 | 264 / 5 | True | 94.160763 |
| 2 | 68 / 1 | 248 / 7 | True | 39.284249 |
| 3 | 241 / 11 | 248 / 6 | True | 54.034291 |
| 4 | 269 / 10 | 285 / 2 | True | 57.007278 |
| 5 | 247 / 16 | 269 / 4 | True | 55.777308 |

| Half / policy | READY | NO_VALID_FEATURE | MISSED_SLOT | STALE_FEATURE | Other / unobserved |
|---|---:|---:|---:|---:|---:|
| pre / frozen | 1633 | 0 | 31 | 1936 | 0 |
| pre / recalibrated | 1635 | 0 | 29 | 1936 | 0 |
| post / frozen | 1342 | 169 | 56 | 2033 | 0 |
| post / recalibrated | 1564 | 168 | 28 | 1840 | 0 |

| Seconds since evaluation | Frozen READY | Recalibrated READY |
|---|---:|---:|
| 0–10 | 549 | 551 |
| 10–20 | 516 | 518 |
| 20–30 | 568 | 566 |
| 30–40 | 397 | 455 |
| 40–50 | 472 | 553 |
| 50–60 | 473 | 556 |

READY screen: **True**. It requires complete/equivalent sessions, six timely candidate activations, a pooled full-post READY gain and gains in at least four sessions. Observed gains: **4/6**; timely activations: **6/6**. Separate deadline non-worsening screen (candidate full-post misses ≤ frozen): **True**. These are prespecified descriptive screens, not significance, non-inferiority or utility tests; neither screen overrides the other.

## Causal proposal and control receipts

All times below are relative to the announced cutover. Control work and its wall-clock cost apply to both arms. Full per-worker start/finish, next slot, reason and activation records are in controls.jsonl; the source journal reproduces every decision and feature.

| Session | Subscription (ms) | Fit cutoff (ms) | Parent freeze (ms) | Activation bucket start (ms) | Frozen validation (ms) | Candidate validation (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 831.016336 | 2831.016336 | 2888.188163 | 3150.000000 | 60.213588 | 52.863305 |
| 1 | 959.787964 | 2959.787964 | 2990.538913 | 3250.000000 | 30.293837 | 32.940707 |
| 2 | 937.921697 | 2937.921697 | 2970.064923 | 3250.000000 | 28.976260 | 30.914958 |
| 3 | 809.629144 | 2809.629144 | 2848.636773 | 3100.000000 | 46.968711 | 44.762266 |
| 4 | 812.632635 | 2812.632635 | 2850.907872 | 3150.000000 | 45.706980 | 48.621162 |
| 5 | 990.419206 | 2990.419206 | 3023.570424 | 3300.000000 | 44.408979 | 43.590766 |

## Integrity, limits and engineering decision

Plan inheritance caveat: the original plan retains earlier prose in calibration, fairness and reconnect_policy describing a frozen three-worker experiment. The new kind, policy, post_calibration, cadence, launch_orders and stopping_rule fields, plus the executable code hashed before capture, specify the actual two-worker future-only adaptation. The captured plan/code are preserved without post-capture correction or repeated sessions. This inconsistency is disclosed; the manifest is not presented as a pristine standalone preregistration. Fixed-shift configuration remains an unused inherited reference; both active arms start at the calibrated phase.

Every source binding and pre-capture runtime/replay hash verifies. **3650 common computed frames / 3650 exact feature matches**; **0 noncommon computed frames**, all exposed in admissions.jsonl. Conditional feature equality does not conceal missing computations or imply identical decision timestamps. All old-connection messages after cutover remain DISCONNECTED_SKIP; a new full snapshot is required before recovery. Calibrating from a receipt phase is admission-only work, never a counterfactual feature-completion clock.

Retained clock rows: **24**, including **12** periodic; NTP available: **0**. Metadata renewals used: **18**. No claim of a qualified host or synchronized UTC. Pre-capture plan/code hashes precede the once-only sessions; input bindings were created after inspection. The capture CLI exit status is recorded rather than presumed from desired outcomes.

The predeclared READY screen passes; the separate deadline non-worsening screen passes. Retain both variants. This conditional same-host engineering comparison does not authorize production adaptation or demonstrate economic value.

The reconnect is a preannounced controlled intervention, not unannounced failure detection. There is no concurrent no-reconnect arm, multi-host/session-independence proof, financial holdout, P&L, hypothesis conclusion or order submission. Frozen-phase historical studies remain unchanged; their totals are not causal before/after estimates for this new comparison. Any further activation or window policy requires a separate development experiment.

```bash
uv run --frozen python -m research.marketdata.phase_recalibration_report verify --out reports/phase_recalibration_v1
```
