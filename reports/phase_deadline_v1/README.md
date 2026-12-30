# Deadline diagnosis and causal guarded recalibration

The strict safety comparison is inconclusive because a recorded cutover frame is noncommon across arms; do not promote. Deadline non-worsening also fails in the observed complete budget.

## Why batch 0 worsened in the previous trial

This retrospective diagnosis uses the immutable two-arm transport publication, not fresh outcomes. All 43,200 old decision rows are retained in `diagnosis-slots.jsonl.gz`; source worker journals are checked against the pinned old result. The new policy was committed before fresh collection (`2406c6e`). This is a local protocol freeze, not independently timestamped preregistration.

Batch 0 had **40 frozen vs 44 unconditional post misses**. Every one started more than 5 ms late; service-only overruns were **0 vs 0**. There were **22 shared, 18 frozen-only and 22 unconditional-only** miss buckets. None fell within one bucket of activation. Session miss differences were **0, -5, +4, 0, -1, +6**, so sessions 2 and 5 account for the excess, offset by sessions 1 and 4. This does not establish that phase changes caused those differences.

Measured operations are clipped to each missed slot's scheduled-to-start interval. Wire processing exposure totals **110.653385 vs 139.852115 ms**; phase-validation exposure **95.341122 vs 89.106877 ms**; residual exposure **944.038747 vs 738.724466 ms**. A long operation can overlap multiple slots: these sums are repeated slot exposure, not CPU utilization or total elapsed wall time. For every row, operation overlap + residual wait + decision service equals finish lateness.

Residual wait is not identified as pure OS scheduling. It includes unmeasured loop, queue, journal, preceding-decision and scheduler time. Both arms perform the same original proposal validation, whose long control intervals overlap common misses. There is no transition-local evidence of a deterministic scheduling bug. A positive-forecast gate and future rollback are testable conservative heuristics, not a proven cure for unexplained stalls.

## Fresh frozen comparison

Three contemporaneous arms share each stream: original frozen phase, unconditional recalibration, and guarded recalibration. Eighteen once-only 60-second sessions use three fixed six-session batches, a planned +30-second reconnect, all six launch/dispatch permutations, and no outcome inspection during collection, replacement or extension. Three-worker load differs from the previous two-worker experiment: old and fresh observations are not pooled or treated as an isolated implementation comparison.

Every worker validates the identical original two-second prefix and computes the same receipt-only forecast inside its measured control interval. Guarded applies only if that available forecast is strictly positive and the original causal activation checks pass. After its first actual post-activation MISSED_SLOT, it schedules exactly one rollback to the original phase in a bucket beginning at least 250 ms after feedback completion, no earlier than the next unconsumed slot. It never changes a past/current bucket, rearms, refits or reads another arm's outcomes. A terminal breach without a future bucket is recorded without a rollback.

**Unchanged limits:** 50 ms original grid, 5 ms actual start and finish deadline, 20 ms receipt-age gate, 30 s metadata expiry, original last-16/minimum-8 medoid +10 ms fit, and >=250 ms activation lead. Activation and rollback can each cause one spacing strictly between 0 and 100 ms; other spacings remain 50 ms. All gap, control, lead, stale, missed, fallback, rollback and unobserved slots remain. Bounded upgrade/handshake recovery is inherited unchanged.

The audit replays every worker event with recorded clocks and verifies mandatory immediate feedback after the triggering observation, the exact future rollback, native book admission, proposal prefix, feature identity and source lifecycle. Missing feedback, changed status, removed gap or changed timing fails verification. Live forecasts were assessed in all three workers; per-arm timing differences remain measured.

Completed sessions: **18/18**. Declared budget: **21,600 buckets / 64,800 decisions**, including **10,800 post slots per arm**. Common computed frames / exact matches / noncommon: **10933 / 10933 / 1**.

## Predeclared safety screen

All eighteen sessions must complete with equivalent features. Each batch needs at least one timely guarded activation, strictly more guarded READY than frozen, and guarded post misses no greater than **both** frozen and unconditional, separately. No activation in a batch is inconclusive, not success. READY gains never compensate for extra misses. No weighted score, p-value, available-case score or production selection is used.

Screen: **INCONCLUSIVE**.

| Batch | Frozen READY | Unconditional READY | Guarded READY | Frozen misses | Unconditional misses | Guarded misses | Guarded activations / rollbacks | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 1263 | 1536 | 1269 | 57 | 24 | 55 | 2 / 2 | False |
| 1 | 1050 | 1513 | 1113 | 35 | 51 | 38 | 2 / 2 | False |
| 2 | 1326 | 1588 | 1494 | 38 | 55 | 42 | 1 / 1 | False |

## All session outcomes

| Session | Outcome | Receipt forecast | Frozen READY / miss | Unconditional READY / miss | Guarded READY / miss | Guarded control / rollback |
|---|---|---:|---:|---:|---:|---|
| 0 | COMPLETED | -17.460054763362738 | 277 / 3 | 277 / 3 | 279 / 1 | NO_POSITIVE_PREFIX_FORECAST / None |
| 1 | COMPLETED | -17.514636242290198 | 273 / 5 | 269 / 6 | 271 / 8 | NO_POSITIVE_PREFIX_FORECAST / None |
| 2 | COMPLETED | 0.0 | 258 / 7 | 259 / 1 | 260 / 6 | NO_POSITIVE_PREFIX_FORECAST / None |
| 3 | COMPLETED | 17.492828879213814 | 211 / 28 | 229 / 5 | 212 / 28 | TIMELY_VALIDATED / 682 |
| 4 | COMPLETED | 267.85989609915816 | 7 / 3 | 262 / 2 | 8 / 4 | TIMELY_VALIDATED / 669 |
| 5 | COMPLETED | 0.0 | 237 / 11 | 240 / 7 | 239 / 8 | NO_POSITIVE_PREFIX_FORECAST / None |
| 6 | COMPLETED | 0.0 | 255 / 9 | 252 / 12 | 253 / 12 | NO_POSITIVE_PREFIX_FORECAST / None |
| 7 | COMPLETED | 0.0 | 263 / 6 | 261 / 6 | 263 / 4 | NO_POSITIVE_PREFIX_FORECAST / None |
| 8 | COMPLETED | 0.0 | 267 / 8 | 260 / 8 | 266 / 8 | NO_POSITIVE_PREFIX_FORECAST / None |
| 9 | COMPLETED | 268.48958840494197 | 9 / 2 | 224 / 11 | 30 / 6 | TIMELY_VALIDATED / 717 |
| 10 | COMPLETED | 278.9197592977362 | 3 / 2 | 261 / 7 | 47 / 3 | TIMELY_VALIDATED / 754 |
| 11 | COMPLETED | 0.0 | 253 / 8 | 255 / 7 | 254 / 5 | NO_POSITIVE_PREFIX_FORECAST / None |
| 12 | COMPLETED | 0.0 | 270 / 10 | 269 / 11 | 270 / 9 | NO_POSITIVE_PREFIX_FORECAST / None |
| 13 | COMPLETED | 0.0 | 265 / 11 | 265 / 11 | 266 / 9 | NO_POSITIVE_PREFIX_FORECAST / None |
| 14 | COMPLETED | 0.0 | 249 / 4 | 271 / 8 | 246 / 7 | NO_POSITIVE_PREFIX_FORECAST / None |
| 15 | COMPLETED | 0.0 | 260 / 3 | 261 / 5 | 258 / 3 | NO_POSITIVE_PREFIX_FORECAST / None |
| 16 | COMPLETED | 0.0 | 275 / 7 | 266 / 15 | 275 / 9 | NO_POSITIVE_PREFIX_FORECAST / None |
| 17 | COMPLETED | 268.8811070895492 | 7 / 3 | 256 / 5 | 179 / 5 | TIMELY_VALIDATED / 1037 |

## Full post budget

| Status | Frozen | Unconditional | Guarded |
|---|---:|---:|---:|
| MISSED_SLOT | 130 | 130 | 135 |
| NO_VALID_FEATURE | 478 | 478 | 478 |
| READY | 3639 | 4637 | 3876 |
| STALE_FEATURE | 6553 | 5555 | 6311 |

![Fixed batch READY and miss counts](figures/policy-comparison.svg)

## Scope and decision

Transport observations: `{'handshake_attempts': 36, 'retry_attempts': 0, 'failed_handshakes': 0, 'upgrade_recoveries_attempted': 0}`. Absence of a notice/failure is not live validation of that recovery path. Clock samples: 72; periodic: 36; NTP available: 0. These software diagnostics do not qualify the host or clocks.

The old descriptive prediction support, earlier incomplete prediction endpoint, failed replication and blind engineering abort remain unchanged. Consecutive same-host development sessions are dependent. Session 1 frame 321 straddles the planned cutover: frozen processing starts after invalidation and skips the retired-generation update; unconditional and guarded processing start before cutover and compute it before their cutover invalidation. All 10,933 common computations match exactly, but that one noncommon computation blocks the strict equivalence gate. It is retained rather than dropped or replaced. Even setting that issue aside descriptively, the frozen per-batch deadline requirement fails in every batch. This engineering experiment establishes neither financial alpha nor economic P&L and uses no financial holdout. No order, account action or deployment is authorized by the screen.

The strict safety comparison is inconclusive because a recorded cutover frame is noncommon across arms; do not promote. Deadline non-worsening also fails in the observed complete budget.

```bash
uv run --frozen python -m research.marketdata.phase_deadline_report verify --out reports/phase_deadline_v1
uv run --frozen python -m unittest discover -s tests -p 'test_phase_deadline*.py' -v
```
