# Why guarded recalibration mostly abstained

Keep guarded recalibration experimental. Missing activation in batch 0 is explained by prefix hit geometry, not missing data. No lower gate, replacement sample or production selection is justified by this retrospective diagnosis.

## Scope and causal separation

This is a retrospective explanation of the already-published FIFO cutover trial, not a new validation sample, forecast, policy test or threshold search. Full source replay of the pinned prior endpoint runs first. All eighteen sessions, all 21,600 original buckets and all 64,800 decisions remain, including gaps and unfavorable outcomes. Earlier conclusions are not rewritten or pooled.

The geometry function receives only the original schedule and the proposal's native-admitted causal calibration prefix. It cannot inspect later receipts, READY counts, deadline misses, realized activation or policy P&L. Recorded guarded controls and outcomes are attached afterwards as descriptive references; they are not inputs to the explanation or a new eligibility rule.

## Exact mechanism

For receipt R and scheduled phase q, a hit requires `0 < (q - R) mod 50ms <= 20ms`. A simultaneous receipt is excluded; the 20ms boundary is included. Let G be gained hits and L lost hits, N selected receipts, H remaining original post buckets from nominal activation, and r = min(1, 50ms × (N−1) / prefix span). The exact diagnostic forecast is `H × r × (G−L) / N`.

Integer hit masks and rational factors are recomputed independently and compared with the unchanged published float forecast, including every one of its 600 post-bucket weights. This rational decomposition explains the original output; it never replaces it. Since r and H are positive for every available prefix, sign and zero are determined entirely by net hit changes. The rate cap can change magnitude, not create these zero forecasts.

## All-session finding

Available prefixes: **18/18**; categories: **{'NEGATIVE_NET_HITS': 2, 'POSITIVE_NET_HITS': 2, 'ZERO_IDENTICAL_HIT_MASK': 14}**. Zero forecasts with a saturated frozen hit mask: **5**; zero forecasts with only partial frozen hits: **9**. Rate-cap engagement: **0 sessions**. Nonzero phase shifts: **18/18**.

In all fourteen zero cases, the entire receipt hit mask is unchanged despite a nonzero phase shift. Five already hit every selected receipt at both phases; nine retain the same partial hit set. These are binary-alignment plateaus, not missing quotes, identical phase offsets, zero update rates, zero activation horizons or cancellation between gained/lost receipts.

Negative sessions 3 and 11 lose two and one hits respectively, with no gains. Positive session 6 gains thirteen and loses three (net +10); session 12 gains fourteen and loses none (net +14). The medoid-plus-10ms proposal is not an optimizer of the existing phase's hit count; therefore it can leave the count unchanged or reduce it. No alternative phase, headroom, fee tier, threshold or forecast is searched here.

| Session | Category | N | Frozen hits | Proposed hits | Gained | Lost | Active post buckets | Capped rate | Original forecast | Guarded applied |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | ZERO_IDENTICAL_HIT_MASK | 16 | 14 | 14 | 0 | 0 | 536 | 0.565720 | 0.000000 | False |
| 1 | ZERO_IDENTICAL_HIT_MASK | 16 | 15 | 15 | 0 | 0 | 536 | 0.521517 | 0.000000 | False |
| 2 | ZERO_IDENTICAL_HIT_MASK | 16 | 14 | 14 | 0 | 0 | 537 | 0.554439 | 0.000000 | False |
| 3 | NEGATIVE_NET_HITS | 16 | 16 | 14 | 0 | 2 | 536 | 0.570784 | -38.242513 | False |
| 4 | ZERO_IDENTICAL_HIT_MASK | 16 | 16 | 16 | 0 | 0 | 538 | 0.499229 | 0.000000 | False |
| 5 | ZERO_IDENTICAL_HIT_MASK | 16 | 15 | 15 | 0 | 0 | 538 | 0.527807 | 0.000000 | False |
| 6 | POSITIVE_NET_HITS | 16 | 3 | 13 | 13 | 3 | 537 | 0.528419 | 177.350740 | True |
| 7 | ZERO_IDENTICAL_HIT_MASK | 15 | 13 | 13 | 0 | 0 | 537 | 0.488581 | 0.000000 | False |
| 8 | ZERO_IDENTICAL_HIT_MASK | 16 | 14 | 14 | 0 | 0 | 537 | 0.523938 | 0.000000 | False |
| 9 | ZERO_IDENTICAL_HIT_MASK | 16 | 15 | 15 | 0 | 0 | 538 | 0.493358 | 0.000000 | False |
| 10 | ZERO_IDENTICAL_HIT_MASK | 16 | 16 | 16 | 0 | 0 | 535 | 0.499791 | 0.000000 | False |
| 11 | NEGATIVE_NET_HITS | 16 | 16 | 15 | 0 | 1 | 538 | 0.558998 | -18.796297 | False |
| 12 | POSITIVE_NET_HITS | 16 | 0 | 14 | 14 | 0 | 538 | 0.562581 | 264.835143 | True |
| 13 | ZERO_IDENTICAL_HIT_MASK | 16 | 15 | 15 | 0 | 0 | 537 | 0.499009 | 0.000000 | False |
| 14 | ZERO_IDENTICAL_HIT_MASK | 16 | 16 | 16 | 0 | 0 | 535 | 0.500087 | 0.000000 | False |
| 15 | ZERO_IDENTICAL_HIT_MASK | 16 | 16 | 16 | 0 | 0 | 538 | 0.499698 | 0.000000 | False |
| 16 | ZERO_IDENTICAL_HIT_MASK | 16 | 16 | 16 | 0 | 0 | 538 | 0.499752 | 0.000000 | False |
| 17 | ZERO_IDENTICAL_HIT_MASK | 16 | 15 | 15 | 0 | 0 | 538 | 0.525692 | 0.000000 | False |

![Every session, including all zero forecasts](figures/receipt-transitions.svg)

## What this does and does not establish

The missing excitation is structural under the frozen receipt-only proxy: the baseline was already inside the same binary freshness window for most selected receipts. It does not establish that phase movement has zero effect on actual feature completion or worker scheduling. Receipt opportunity deliberately ignores computation, queueing, deadline and future phase drift. An unchanged prefix hit mask can coexist with different later READY counts.

The original policy screen remains INCONCLUSIVE. Batch 0 has no positive forecasts and no guarded activations. Batch 1 passes the observed conjunction; batch 2 misses its deadline requirement. Outcome differences in sessions where both arms use the same phase remain runtime variation, not evidence of a changed policy action. Pooled gains never override the every-batch screen.

The repaired FIFO boundary remains validated by the prior source replay: all 10,912 common computations match and no noncommon frames occur. This diagnosis adds no new independent observation, statistical significance, financial alpha, qualified host/clock claim or deployment clearance. No financial holdout or account action is used.

## Research decision and next gate

Keep the guard and its positive-forecast gate frozen. Do not lower the gate to manufacture activation or collect until an active batch appears. Before any new eligibility experiment, specify its economic/engineering decision, distinct target, fixed attempt budget, availability rule and all-slot comparison prospectively. Choose collection windows without using the observed forecast or READY outcome; report any unexcited batch as inconclusive. The current data explain the limitation but cannot validate a proposed replacement proxy.

```bash
uv run --frozen python -m research.marketdata.phase_eligibility_report verify --out reports/phase_eligibility_v1
```
