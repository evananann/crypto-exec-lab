# Cross-venue research decision
As of 2026-12-16 | DO NOT DEPLOY | WITHHOLD ADVANCEMENT

## Economic question and decision
Does Binance information improve an OKX execution decision beyond local information alone, after costs? Economically usable incremental value remains unestablished. Retain the original V1 inconclusive scientific result and the later campaign's observed benchmark failure. Do not deploy aggressive taker trading or claim that passive quote defense is validated.

## Forecast evidence: mixed, retrospective development
Train fixed local-only and augmented ridge models on 130 December 2 rows. Evaluate on the same 260 December 3-4 rows; only the augmented model adds Binance momentum. Keep zero-return controls and all evaluation sessions.

2026-12-03: local MAE 0.945285562507; augmented MAE 0.950218775644 bps (130 rows).
2026-12-04: local MAE 3.197511317024; augmented MAE 3.183501106288 bps (130 rows).

Pooled MAE reduction versus local: 0.004538498800 bps. The augmented model worsens MAE on December 3 and improves it on December 4, failing the declared per-session screen. A pooled gain cannot override that failure. MAE reduction is forecast accuracy, not trading P&L or a tradable return.

These are already-inspected 130-second recordings with overlapping five-second labels on one-second grids. The bounded reuse index maps six forecast answer scopes to 3 archives and 390 unique target rows, including development training rows. These counts are not independent trades or full market days; effective sample size is unknown. No fresh holdout or population significance is established.

## Execution economics: separate historical quote counterfactual
At 50 ms entry delay, the retained one-second round-trip quote replay averages 0.260364 bps before commission and -9.739667 bps after 5 bps per fill. Denominator: entry-price notional; equal observed-date means, 11441 common points across 21 occupied dates. Spread crosses are already embedded. These inspected quotes are not fills, a portfolio backtest, or the development forecast model's P&L.

<!-- pagebreak -->

# What the evidence supports
## Accounting and fees: engineering evidence with instrument limits
Two short demo cash-spot batches supply 12 actual orders. Their 72 delay-sensitivity rows reuse those orders. At the fixed 50 ms assumption, the earlier raw fee mismatch is exactly attributed to a changed fill-price basis; the original mismatch count remains. All twelve observed fee vectors match the declared rate on their own observed bases. Native BTC and USDT identities reconcile separately. This does not establish latency calibration or perpetual execution quality.

The saved demo fee snapshot (2026-12-16T01:56:00.196155+00:00) reports positive costs in bps per fill: BTC-USDT: maker 10, taker 20; BTC-USDT-SWAP: maker 2, taker 5. Both ordinary maker quotes are charges, not rebates. Same-venue, equal-notional taker+taker fees are 40 bps for spot and 10 bps for the swap, excluding spread, impact, funding, borrow and another venue's hedge fees. No historical results are repriced. The account reported spot-only mode; receiving a swap fee quote does not establish swap tradability. Future fees and zero-fee promotions are not verified.

## Inference diagnostic: failure retained
In the fixed synthetic persistent global-null scenario (persistence 0.8), 10s blocks: 60/100 false-positive trials, 15/100 joint coverage; 30s blocks: 36/100 false-positive trials, 33/100 joint coverage; 60s blocks: 24/100 false-positive trials, 55/100 joint coverage. The family has five comparisons. The nominal interval procedure is unreliable under these tested conditions. All eighteen diagnostic conditions remain; no favorable block is selected. Monte Carlo counts are method diagnostics, not market observations, market p-values or validated market coverage.

## Explicit completion gates
Acquisition [OPEN]: Qualified continuous capture, clock diagnostics and retained missing-slot dispositions; hosting remains deferred.
Execution [OPEN]: Target BTC-USDT-SWAP account readiness and out-of-time fill, fee, rejection and cancel evidence; spot fills cannot substitute.
Inference [OPEN]: Independently justified dependence assumptions, calibrated error control and a feasible evidence budget; synthetic method checks alone cannot qualify market inference.
Independent evaluation [OPEN]: Freeze the supported question, models, local-only and zero controls, full calendar, execution rules, hurdle and stopping rule before fresh evaluation. Preserve all failures and abstentions.

## Conclusion and scope
The lab can turn supported, structured hypotheses and supplied evidence into reproducible scoped reports. It cannot infer profitable trading from arbitrary text or replace absent evidence with more software. The current decision is complete for this specified source set; the empirical gates above remain open. Maker quote defense remains a separate unvalidated hypothesis.

This memo combines seven specified public packages, not all research or global selection history. Parent verification replays derived arithmetic; separate original-archive CI checks establish raw-line selection. Source hashes do not independently authenticate a venue, account, clock or preregistration. No observations, orders, formal inference or deployment authorization are created by this memo.

Reproduce from repository root:
.venv/bin/python -m research.bot.current_decision verify --out reports/current_decision_20261216
Source paths and SHA-256 receipts: adjacent result.json.
Historical V1 memo: reports/v1_closeout_20261201/final-memo.pdf
