# Presenting the research case study

Use the [public question-to-conclusion workflow](https://evananann.github.io/crypto-exec-lab/)
for an interactive walkthrough: choose an explicit economic question and show
its retained measurements, controls, limitations and next action. This is saved
research verified during build; it does not run new experiments in the browser.

Lead with the [current two-page research decision](../reports/current_decision_20261216/research-memo.pdf)
and [reproduction guide](CURRENT_RESEARCH_DECISION.md) for the later evidence.
It combines seven specified packages through December 16, 2026: mixed fixed-model
ablation results, explicit quoted costs, twelve demo spot orders, a fee snapshot
and a failed synthetic inference diagnostic. These remain separate experiments.
The current decision is to withhold advancement and not deploy.

The original V1 case study retains its [historical two-page memo](../reports/v1_closeout_20261201/final-memo.pdf),
[portfolio](https://evananann.github.io/crypto-exec-lab/) and
[reproducible demonstration](V1_CLOSEOUT.md). V1 is closed with limitations.
Its scientific conclusion remains inconclusive and the decision is not to deploy.

## A concise explanation

“I investigated whether Binance information improves an OKX execution decision
after costs. A fixed local-versus-augmented forecast ablation had a small pooled
MAE improvement but failed its per-session screen. A separate quote replay lost
its gross gain after commissions. I reconciled twelve actual demo spot orders
and found that a raw fee mismatch came from the fill-price basis. I also tested
the inference procedure against known synthetic truth and retained its failures
under dependence. The findings support withholding deployment; they do not
establish profitable trading or validated perpetual execution.”

## Five-minute walkthrough

1. **Question and decision:** identify the economic comparison and the current
   inconclusive evidence. Explain why the deployment decision is still no.
2. **Execution economics:** distinguish the primary one-fee entry-to-mid metric
   from a separate two-fill quoted round trip. Show costs and denominators.
3. **Forecast comparison:** explain the local, Binance-augmented, zero and
   training-mean controls, frozen weights and chronological evaluation windows.
4. **Loss attribution:** explain why MSE can improve while MAE worsens. Show the
   training-defined groups and exact weighted loss identity. Future-target groups
   cannot be used as entry filters.
5. **Reproduction and limits:** run the one-command demonstration. Discuss
   incomplete coverage, native-clock assumptions, overlapping labels, partial
   replication and the difference between quote counterfactuals and actual fills.

## Resume description

**crypto-exec-lab | Cross-venue execution research | Python**

- Built a reproducible BTC cross-venue research lab with frozen hypotheses,
  timestamp and source checks, explicit execution costs, and auditable decisions.
- Compared fixed local-only and Binance-augmented forecasts against zero-return
  controls; retained session-level benchmark failures and separated forecast
  accuracy from fee-adjusted execution economics.
- Reconciled twelve demo spot orders in native BTC/USDT, tested five-comparison
  inference under synthetic serial dependence, and published a reproducible
  two-page decision memo with Python 3.11–3.13 CI.

Use the result you can personally explain and reproduce. Native message counts
and overlapping evaluation points are not independent statistical observations.
The observed markout is not realized portfolio P&L. Do not claim profitable
trading, completed three-date replication, physical latency calibration, maker
savings, production capacity or live deployment.

## Supporting proof

The [defense pack](RESEARCH_DEFENSE.md), [execution guide](DECISION_STUDY.md),
[original case study](INTERVIEW_CASE_STUDY.md) and interactive workbench remain
available for technical follow-up. Independent sandbox spot trades establish a
narrow accounting exercise. Synthetic examples test mechanics and add no market
evidence. Source studies retain their original labels and limitations.

V1 does not need further features before it can be presented. A new experiment
belongs to a separately scoped V2 and does not revise the published V1 findings.
