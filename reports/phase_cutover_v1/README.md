# FIFO cutover and guarded recalibration retest

INCONCLUSIVE: guarded never activated in batch 0. Do not promote, change the gate or add replacement sessions.

## Boundary diagnosis and implementation

The previous trial's session-1 frame 321 was received before the fixed cutover, but processed afterwards by frozen polling and earlier by the other workers. Scheduled invalidation erased one decoder prefix, creating one noncommon computation. The old INCONCLUSIVE endpoint and all its 21,600 paired buckets remain unchanged and are retained in `diagnosis-slots.jsonl.gz`; prior clocks and screen are pinned in `diagnosis.json`.

The new engine separates stream reconstruction from decision eligibility. The scheduled cutover immediately clears the decision cache but preserves the stream decoder. Identical FIFO DISCONNECT/CONNECTED controls retire physical generations for all workers. An old queued frame can compute after the boundary, and that actual computation remains in the parity audit; it cannot populate the decision cache. Post-cutover READY requires a connected post-era generation and a new snapshot. Initial recovery controls are classified by source availability time rather than worker processing time. Retired frames cannot overwrite a new cache. This changes operational semantics prospectively; it does not relabel the previous computation set or drop frames from the new comparison.

## Frozen fresh protocol

Capture, boundary engine and regressions were committed before collection (`66490d8`); root plan and method hashes were written before session one. This is local freeze evidence, not independently timestamped registration. Eighteen once-only fresh 60-second sessions use three fixed six-session batches, frozen/unconditional/guarded workers sharing each stream, all six launch and dispatch permutations, and a planned +30s reconnect. No outcome inspection during collection, replacements, additional sessions, retuning or pooling with earlier trials.

Guarded remains unchanged: apply only for an available positive receipt-prefix forecast and timely activation; after the first actual post-activation miss, schedule one future-only rollback at least 250 ms after recorded feedback completion, with no rearm or extra fit. All workers validate and assess the same prefix in the measured control interval. Same 2s last-16/minimum-8 medoid +10ms fit, 50ms bucket grid, 5ms actual start/finish deadline, 20ms receipt-age gate, 30s metadata expiry and >=250ms activation lead. Every original gap, lead, rollback, stale, missed, fallback and unobserved slot remains.

The unchanged descriptive policy screen requires eighteen complete/equivalent sessions, an eligible guarded activation in every batch, strictly higher guarded READY than frozen in every batch, and guarded misses no greater than both controls separately in every batch. Missing activation or equivalence is inconclusive; a completed failing conjunction is not supported. READY gains never compensate for misses. No p-value, significance, production or economic-alpha conclusion.

Sessions completed: **18/18**. Budget: **21,600 buckets / 64,800 decisions**, **10,800 post slots per arm**. Common computed frames / exact matches / noncommon: **10912 / 10912 / 0**.

Computed frames deliberately barred from decision eligibility by arm: **{'frozen': 1, 'recalibrated': 1, 'guarded': 1}**. Their presence is measured drain work, not a valid quote or READY observation. Source-order repair and policy safety are reported separately.

Screen: **INCONCLUSIVE**.

| Batch | Frozen READY | Unconditional READY | Guarded READY | Frozen misses | Unconditional misses | Guarded misses | Guarded activations / rollbacks | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 1585 | 1597 | 1578 | 25 | 26 | 33 | 0 / 0 | False |
| 1 | 1325 | 1567 | 1536 | 38 | 27 | 25 | 1 / 1 | True |
| 2 | 1321 | 1573 | 1361 | 21 | 22 | 23 | 1 / 1 | False |

## All session outcomes

| Session | Outcome | Receipt forecast | Frozen READY / miss | Unconditional READY / miss | Guarded READY / miss | Guarded control / rollback |
|---|---|---:|---:|---:|---:|---|
| 0 | COMPLETED | 0.0 | 254 / 1 | 252 / 3 | 253 / 1 | NO_POSITIVE_PREFIX_FORECAST / None |
| 1 | COMPLETED | 0.0 | 261 / 2 | 265 / 1 | 256 / 5 | NO_POSITIVE_PREFIX_FORECAST / None |
| 2 | COMPLETED | 0.0 | 266 / 11 | 267 / 12 | 265 / 14 | NO_POSITIVE_PREFIX_FORECAST / None |
| 3 | COMPLETED | -38.242513415547904 | 269 / 3 | 274 / 0 | 270 / 3 | NO_POSITIVE_PREFIX_FORECAST / None |
| 4 | COMPLETED | 0.0 | 261 / 3 | 267 / 4 | 260 / 5 | NO_POSITIVE_PREFIX_FORECAST / None |
| 5 | COMPLETED | 0.0 | 274 / 5 | 272 / 6 | 274 / 5 | NO_POSITIVE_PREFIX_FORECAST / None |
| 6 | COMPLETED | 177.35073989465764 | 11 / 3 | 247 / 2 | 219 / 2 | TIMELY_VALIDATED / 1130 |
| 7 | COMPLETED | 0.0 | 274 / 5 | 271 / 3 | 275 / 2 | NO_POSITIVE_PREFIX_FORECAST / None |
| 8 | COMPLETED | 0.0 | 261 / 4 | 261 / 3 | 261 / 3 | NO_POSITIVE_PREFIX_FORECAST / None |
| 9 | COMPLETED | 0.0 | 238 / 19 | 249 / 7 | 241 / 8 | NO_POSITIVE_PREFIX_FORECAST / None |
| 10 | COMPLETED | 0.0 | 272 / 4 | 271 / 7 | 272 / 6 | NO_POSITIVE_PREFIX_FORECAST / None |
| 11 | COMPLETED | -18.79629673224547 | 269 / 3 | 268 / 5 | 268 / 4 | NO_POSITIVE_PREFIX_FORECAST / None |
| 12 | COMPLETED | 264.835143214733 | 2 / 3 | 247 / 4 | 42 / 3 | TIMELY_VALIDATED / 749 |
| 13 | COMPLETED | 0.0 | 274 / 4 | 275 / 8 | 273 / 4 | NO_POSITIVE_PREFIX_FORECAST / None |
| 14 | COMPLETED | 0.0 | 256 / 4 | 258 / 2 | 256 / 3 | NO_POSITIVE_PREFIX_FORECAST / None |
| 15 | COMPLETED | 0.0 | 258 / 2 | 258 / 4 | 259 / 4 | NO_POSITIVE_PREFIX_FORECAST / None |
| 16 | COMPLETED | 0.0 | 262 / 5 | 261 / 4 | 263 / 5 | NO_POSITIVE_PREFIX_FORECAST / None |
| 17 | COMPLETED | 0.0 | 269 / 3 | 274 / 0 | 268 / 4 | NO_POSITIVE_PREFIX_FORECAST / None |

## Full post budget

| Status | Frozen | Unconditional | Guarded |
|---|---:|---:|---:|
| MISSED_SLOT | 84 | 75 | 81 |
| NO_VALID_FEATURE | 488 | 490 | 490 |
| READY | 4231 | 4737 | 4475 |
| STALE_FEATURE | 5997 | 5498 | 5754 |

![Fixed batch READY and miss counts](figures/policy-comparison.svg)

## Scope and decision

Transport observations: `{'handshake_attempts': 36, 'retry_attempts': 0, 'failed_handshakes': 0, 'upgrade_recoveries_attempted': 0}`. Absence of a notice/failure is not live validation of that recovery path. Clock samples: 72; periodic: 36; NTP available: 0. These software diagnostics do not qualify the host or clocks.

Earlier descriptive support, incomplete endpoints, failed replication and engineering abort remain unchanged. This experiment changes boundary handling identically in all arms, not an isolated speed comparison against the old runtime. Consecutive same-host sessions are dependent, software clocks and host remain unqualified, and no financial holdout, economic P&L or capital decision is evaluated. No account action, order or production policy is enabled.

INCONCLUSIVE: guarded never activated in batch 0. Do not promote, change the gate or add replacement sessions.

```bash
uv run --frozen python -m research.marketdata.phase_cutover_report verify --out reports/phase_cutover_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_cutover*.py' -v
```
