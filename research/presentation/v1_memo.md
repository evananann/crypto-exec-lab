# crypto-exec-lab — final V1 research memo

**Project status: V1 CLOSED WITH LIMITATIONS · December 1, 2026**

**Scientific disposition: INCONCLUSIVE. Decision: DO NOT DEPLOY.**

## Question and answer

Does Binance information improve an OKX execution decision, after costs, compared with OKX information alone?

V1 does not establish economically useful incremental execution value. The registered observed subset is unfavorable, but incomplete coverage prevents a conclusive full-study finding. Separate historical forecast comparisons show an observed tradeoff between absolute and squared error. They do not establish profitable execution.

## Evidence 1 — registered execution study

The frozen primary is follower entry-to-mid markout after an assumed 50 ms decision delay, one 5 bps entry fee, and a one-second signal-relative horizon. It is not a realized round trip or an incremental local-versus-cross policy estimate.

- Eligible sessions: **$eligible/$planned**; occupied dates: **$dates**; holdout dates: **$holdout_dates**.
- Observed equal-day entry-net mean: **$primary_mean bps**.
- Missing and failed sessions remain unknown. A narrow interval on observed days cannot repair systematic coverage gaps or meet the frozen precision requirement.

## Evidence 2 — execution economics

A separate post-release, common-quote-set replay examines **$cost_points overlapping signals** across **$cost_dates dates**. At an assumed 50 ms arrival delay:

- Quote-price round trip before commissions: **$before_fee bps**.
- With 5 bps commissions on each fill: **$after_fee bps**.

Both values use entry-price notional and equal-date averaging. This cohort differs from the primary study and is never pooled with it. These are hypothetical recorded-quote outcomes with ex-post depth/quote eligibility, not observed fills, portfolio returns or production calibration.

## Decision

Keep the strategy in research and deploy no capital on this evidence. This is a completed V1 decision under limited evidence, not proof that cross-venue information can never be useful. The original scientific conclusion remains unchanged.

<!-- pagebreak -->

# Supporting evidence, reproduction and closure

## Evidence 3 — fixed historical forecast comparison

The independent price study uses native publisher timestamps on September 1, 2023. Its **$initial_points evaluation points** compare an OKX-only ridge forecast with four fixed Binance-lag variants and zero/training-mean controls. The same coefficients and normalization are applied to two further valid dates, adding **$additional_points points**.

All four Binance variants worsen MAE and improve MSE versus local on each valid evaluation window. The third declared replication date, September 2, remains source-blocked; the planned three-date aggregate is unavailable. The original evaluation is 16–24 UTC; the two later evaluations cover full dates. No pooled date performance is reported.

A post-hoc attribution fixes move-size cutoffs from **$training_points original training targets**. Ordinary moves worsen MSE in **$ordinary_harm/12** comparisons; the training p90–p99 group improves it in **$large_gain/12**. Extreme moves improve MSE in **$extreme_gain** cases and worsen it in **$extreme_harm**. Weighted contributions and the exact squared-loss identity reconcile to the source results.

The bins use future realized targets. They explain existing errors and cannot select trades in advance. Native-clock alignment, overlapping labels, future-availability conditioning and limited dates constrain interpretation. No significance, population advantage, maker savings or executable edge is established.

## Reproduce the finished case study

From a checkout with the locked dependencies installed:

`uv run --frozen python -m research.v1_closeout --out data/raw/v1-demo`

The command verifies **$bindings frozen source bindings**, the committed evidence inventories and existing arithmetic, then rebuilds this memo, the portfolio page and structured decision. It needs a fresh output directory. It performs no new market acquisition, fitting or trading. It reproduces the V1 case study using supported, fixed analyses.

The accompanying portfolio links the original reports, recorded limitations and machine-readable source inventory. The source repository provides the full reproduction and verification instructions.

## V1 completion boundary

V1 is closed with its evidence, reproducible demonstration and scoped decision. Daily jobs maintain integrity and reproduce existing calculations. New models, collectors, source-admission changes, hypotheses and evaluation dates belong to a separately defined V2. A V2 study does not revise the published V1 conclusions.
