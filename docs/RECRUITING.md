# Presenting the finished V1 case study

Lead with the [final two-page memo](../reports/v1_closeout_20261201/final-memo.pdf),
[portfolio](https://evananann.github.io/crypto-exec-lab/) and
[reproducible demonstration](V1_CLOSEOUT.md). V1 is closed with limitations.
Its scientific conclusion remains inconclusive and the decision is not to deploy.

## A concise explanation

“I investigated whether Binance information improves an OKX execution decision
after costs. I built source-bound replay and accounting checks, then separated
forecast quality from execution economics. The registered study had an unfavorable
observed subset but insufficient coverage. A separate cost replay was negative
after the declared fees. Fixed historical forecasts showed lower squared error
but higher absolute error; a diagnostic explained which realized-move groups
drived that tradeoff. I kept the missing observations and failed source date
visible and did not claim an executable edge.”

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
- Compared fixed local-only and Binance-augmented forecasts across historical
  evaluation windows; attributed the MAE/MSE tradeoff using training-derived
  thresholds, zero-return controls and exact loss decomposition.
- Published execution-cost evidence, documented an inconclusive registered result
  with 23/56 qualified sessions, and delivered a verified research memo and
  one-command reproduction with Python 3.11–3.13 CI.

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
