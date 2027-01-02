# crypto-exec-lab

Run a supported economic experiment through **hypothesis → frozen test → audited
evidence → controls and costs → uncertainty → conclusion**. The
[researcher workflow](docs/RESEARCHER_WORKFLOW.md) explains the research decisions;
the [local workbench](docs/START_WORKBENCH.md) fits and evaluates new private cases.

The [public demonstration](https://evananann.github.io/crypto-exec-lab/) contains
eight retained questions and findings. It illustrates completed analyses;
creating a new experiment requires its own specification and evidence.

Read the [current two-page research decision](reports/current_decision_20261216/research-memo.pdf)
and its [reproducible evidence](docs/CURRENT_RESEARCH_DECISION.md): mixed incremental
forecast results, explicit execution costs, observed spot accounting and retained
inference failures. **Withhold advancement; do not deploy.**

Start with [eight scoped research questions and verified conclusions](docs/SCOPED_RESEARCH_LIBRARY.md).
The local workbench answers supported questions from retained evidence, shows the
controls and limitations, and links every conclusion to a reproducible source.
For a new supported experiment, use the separate [study library and offline
walkthrough](docs/RESEARCH_WALKTHROUGH.md): synthetic examples demonstrate the workflow,
while the public findings remain a distinct evidence source.

[![CI](https://github.com/evananann/crypto-exec-lab/actions/workflows/test.yml/badge.svg)](https://github.com/evananann/crypto-exec-lab/actions/workflows/test.yml)

**V1 is closed with limitations. Scientific disposition: inconclusive. Decision: DO NOT DEPLOY.**

Does Binance information improve an OKX execution decision, after costs, compared
with using OKX information alone? This BTC perpetual research case study separates
predictive information from execution economics and preserves missing data,
source failures and the limits of each comparison.

- **[Read the final two-page memo](reports/v1_closeout_20261201/final-memo.pdf)**
- **[Open the portfolio](https://evananann.github.io/crypto-exec-lab/)**
- **[Reproduce V1](docs/V1_CLOSEOUT.md)** · [Structured decision and source hashes](reports/v1_closeout_20261201/v1-decision.json)

## Start the local workbench

From the cloned repository, run `uv sync --frozen` once, then:

```bash
python workbench.py --check
python workbench.py
```

The launcher selects the project environment and a private store beside the
checkout. From another directory, use the full path to `workbench.py`.
[Setup, existing stores and troubleshooting](docs/START_WORKBENCH.md).

## Offline controlled research workflow

The [scoped question library](docs/SCOPED_RESEARCH_LIBRARY.md) connects eight
retained questions to verified answers and downloadable source-bound results.
It asks which experiment a generic forecast question refers to, keeping the
original campaign separate from later inspected-data development. A
[partial source-reuse index](docs/RESEARCH_SOURCE_REUSE.md) shows six forecast
answer scopes sharing three archive identities and 390 indexed target rows;
repeated analyses do not add independent evidence.

| Step | Reproducible handoff |
|---|---|
| [Check original-source features](docs/SOURCE_MODEL_FEATURES.md) | Recompute strictly predecision momentum and imbalance on all 390 retained opportunities; preserve raw witnesses and unknown feature/forecast delivery times. |
| [Inspect causal OFI and microprice](docs/CAUSAL_MICROSTRUCTURE_FEATURES.md) | Reconstruct every observed L1 window update from pinned source records; retain all opportunities and separate snapshot/window availability without generating forecasts. |
| [Test OFI and microprice forecasts](docs/MICROSTRUCTURE_FORECAST_ABLATION.md) | Compare eleven fixed ridge models and three controls on identical development rows; retain added-feature failures, intermediate controls and every session. |
| [Test training-only feature standardization](docs/TRAINING_ONLY_STANDARDIZATION.md) | Retain all fixed-scale models and eleven standardized counterparts; distinguish scaling gains from feature gains on the same development calendar. |
| [Reconstruct normalized L2 books](docs/NORMALIZED_L2_REPLAY.md) | Exercise snapshot/delta sequencing, recovery and exact top-N imbalance against synthetic known truth before native-feed integration. |
| [Validate native OKX books](docs/OKX_BOOKS_ADAPTER.md) | Decode the reviewed public books contract, retain native resets and heartbeats, and convert contracts to BTC using captured instrument terms. |
| [Replay observed OKX L2 source](docs/OBSERVED_OKX_BOOKS.md) | Reproduce 223 native book frames from three retained probes, preserve the port-retirement notice and unavailable clock diagnostics, and run a finite public-data check. |
| [Compare exact-state OKX reference snapshots](docs/OKX_REFERENCE_VALIDATION.md) | Reproduce six matching REST/WebSocket states at depths 1/5/10/400, retaining four unmatched requests and all qualification limits. |
| [Measure causal L2 feature delivery](docs/L2_FEATURE_DELIVERY.md) | Reproduce local L1/L5/L10 imbalance and microprice with recorded computation/selection times; retain all 200 slots, including stale and missed decisions. |
| [Verify L2 feature performance](docs/L2_FEATURE_PERFORMANCE.md) | Compare exact outputs on all 90 retained views and seven paired timing rounds; keep component speed separate from live delivery. |
| [Compare end-to-end feature delivery](docs/PAIRED_FEATURE_DELIVERY.md) | Reproduce two same-source, independent-worker runs with fixed limits: candidate 2/400 READY, reference 0/400, and 182 exact feature matches. |
| [Diagnose low READY coverage](docs/DELIVERY_TIMING_DIAGNOSIS.md) | Separate observed source cadence and polling phase from producer, worker and selection delays, without changing timing limits or original results. |
| [Test bounded quote waiting](docs/BOUNDED_QUOTE_WAITING.md) | Reproduce four fresh fixed-limit runs: READY 123→144, deadline misses 4→150; retain all legs and the mixed policy trade-off. |
| [Diagnose wait deadline misses](docs/RESERVE_QUOTE_WAITING.md) | Audit 150 earlier misses; reproduce six fresh controls: 2 ms waiting reduces misses 197→16 versus 4 ms, but all policies have 98/1,200 READY. Immediate remains the research reference. |
| [Improve immediate READY coverage](docs/PHASE_IMMEDIATE_POLLING.md) | Warm-up-only phase calibration: 543/1,200 READY versus 256 unshifted and 190 fixed-shift; timing gates unchanged, different poll timestamps within shared buckets. |
| [Test phase stability](docs/PHASE_STABILITY.md) | Six continuous 60 s runs: calibrated READY 3,172/7,200, leading both controls in every pooled time segment; fixed timing/metadata limits, no rephasing. |
| [Test sessions and reconnects](docs/PHASE_RECONNECTS.md) | Six fresh sessions with fixed +30 s reconnects: calibrated post READY 1,291/3,600 versus 529/864; retain gaps, two losing sessions and the absolute coverage drop. |
| [Test causal recalibration after reconnects](docs/CAUSAL_PHASE_RECALIBRATION.md) | Six fresh paired sessions: post READY 1,564/3,600 versus 1,342 frozen, misses 28 versus 56; retain all gaps, two losing sessions, concentrated gains and unchanged 5/20 ms gates. |
| [Replicate phase recalibration across fresh batches](docs/PHASE_REPLICATION.md) | Eighteen new sessions: post READY 4,869/10,800 versus 4,565 frozen, misses 117 versus 146; only 2/3 batches pass consistency, so adaptation stays experimental. |
| [Diagnose concentrated phase gains](docs/PHASE_GAIN_DIAGNOSIS.md) | All-slot timing accounting: two sessions supply 248/264 extra receipt-fresh opportunities; completion/start effects mostly offset. Preserve all 43,200 decisions and the failed replication conclusion. |
| [Test receipt alignment on fresh sessions](docs/PHASE_ALIGNMENT_PREDICTION.md) | Fixed receipt-only forecast; 9/18 sessions completed before a service-upgrade notice and handshake failures. Primary test inconclusive; every missing/gap slot and fixed timing limit retained. |
| [Transport recovery and fresh phase prediction](docs/TRANSPORT_PHASE_PREDICTION.md) | 18 complete fresh sessions: predictor MAE 11.955 versus 67.889 slots; descriptive support, but one deadline batch worsens. Recovery regressions pass; no live upgrade/failure occurred. |
| [Fit and freeze models](docs/FROZEN_PRELABEL_MODELS.md) | Derive local-only and cross-venue ridge forecasts from pinned training rows and exact coefficients; admit decision-only features separately. |
| [Run a private model case](docs/PRIVATE_MODEL_CASES.md) | Fit and pin both models, admit features under that pin, then audit later measurements and reopen the saved conclusion. |
| [Check private-case reuse](docs/PRIVATE_MODEL_HISTORY.md) | Verify completed attempts, retain unfinished cases and expose exact measurement reuse or cropped declared-window overlap without claiming independent evidence. |
| [Audit private-case economics](docs/PRIVATE_CASE_ECONOMICS.md) | Reconcile full-calendar utilities and separate absolute value from improvement versus local across a fixed commission grid, without changing decisions. |
| [Plan private-case uncertainty](docs/PLANNED_CASE_UNCERTAINTY.md) | Freeze the full analysis family before measurement intake; retain paired clock blocks and withhold intervals when support is inadequate. |
| [Plan conditional covariance bounds](docs/PRIVATE_CASE_COVARIANCE.md) | Bind assumptions before measurements; retain five comparisons, three variance stresses and budget shortfalls without claiming qualified market inference. |
| [Read one case conclusion](docs/PRIVATE_CASE_DECISION.md) | Combine the original comparisons, fixed-fee economics and selected planned uncertainty into one verified memo with a scoped conclusion and next action. |
| [Inspect later observed spot fills](docs/OBSERVED_SPOT_REPEAT.md) | Reproduce three new demo round trips, private-source reconciliation and a nonzero replay-price error; keep spot evidence separate from perpetual validation. |
| [Explain native execution errors](docs/NATIVE_EXECUTION_ERROR_ATTRIBUTION.md) | Separate quantity, price and fee effects exactly; preserve the raw mismatch while checking commissions on realized native charge bases. |
| [Inspect recorded account fees](docs/OBSERVED_ACCOUNT_FEES.md) | Match demo fee quotes to spot and perpetual instrument groups; keep current planning inputs distinct from historical costs and trading capability. |
| [Stress-test five-comparison inference](docs/FIVE_CONTRAST_BOOTSTRAP_DIAGNOSTIC.md) | Reproduce all 1,800 known-truth synthetic trials; inspect false claims and coverage failures without selecting a favorable block length. |
| [Commit policy decisions](docs/COST_GATE_TRIAL_JOURNAL.md) | Fix five policies and all five comparisons on the full calendar before admitting later measurements. |
| [Interpret missing outcomes](docs/PAIRED_MISSINGNESS_AUDIT.md) | Preserve unknown absolute utilities; distinguish conditional shared-action cancellation from unresolved differences and show algebraic tipping values. |

A [source-derived development ablation](docs/RETAINED_MODEL_ABLATION.md) now fits
local-only and cross-venue models on December 2 and evaluates all December 3–4
opportunities against zero. The pooled MAE reduction is 0.004538 bps versus local,
but one session deteriorates. All dates were already inspected: no new holdout,
trading edge or promotion is claimed. A [training-constant diagnostic](docs/TRAINING_CONSTANT_CONTROLS.md)
checks mean/median controls and exact squared-error accounting while preserving
the parent MAE failure. A [fixed training-deletion diagnosis](docs/TRAINING_STABILITY.md)
finds that all five omissions retain a positive pooled gain, while every fit still
deteriorates on December 3. This narrows one explanation without promoting the model.

The standalone model and policy examples use invented data. The source-feature check
reuses inspected closed-campaign tapes and adds no forecasts or policy outcomes.
Local hashes support replay; they do not authenticate creation time, unseen
evaluation, source truth or live prediction. No inference, strategy promotion or
deployment is authorized.

An [observed compute-timing receipt](docs/OBSERVED_COMPUTE_TIMING.md) now records
current offline feature calculation, synthetic-model prediction and journal
flush/fsync. Its 390-cycle workspace run retains 16 illustrative-budget overruns.
These replay measurements do not fill historical delivery gaps or qualify a host.
A [five-case process-death rehearsal](docs/COMPUTE_JOURNAL_RECOVERY.md) now
checks interrupted journals with fresh readers, preserving torn tails, missing
acknowledgements and unsealed logs without automatic producer restart.

A [forecast-window history audit](docs/FORECAST_WINDOW_HISTORY.md) now detects
shared label windows across shifted evaluation timestamps and different horizons.
It retains unresolved requests and reports dependence warnings without changing
study verdicts or claiming independent replications.

A [conditional experiment-design planner](docs/EXPERIMENT_DESIGN_BUDGET.md) now
estimates the evaluation budget for a declared forecast-loss improvement against
both local-only and zero controls. It retains noise sensitivity and the complete
candidate family, without reading outcomes, enrolling a holdout or claiming
validated power. The hypothetical example is separate from historical findings. A [frozen-specification
review](docs/DESIGN_SPECIFICATION_REVIEW.md) checks whether a saved forecast study
actually matches those design settings, without scoring outcomes or silently
repairing mismatches. [Downloaded designs and reviews can be reopened after
restart](docs/VERIFIED_DESIGN_RESTORE.md), with calculations recomputed and reviews
checked against their original frozen study before display.

A [synthetic bootstrap stress test](docs/BOOTSTRAP_OPERATING_CHARACTERISTICS.md)
now measures the actual benchmark screen under known truths. The persistent
zero-edge case produces false positive benchmark gates in **11–25 of 100 trials**
across the fixed block sizes, versus **0–3 of 100** for independent targets. All
cells, Monte Carlo intervals and trial traces remain; no block size is qualified
and no market advantage is inferred.

A [portable forecast replay packet](docs/PORTABLE_FORECAST_REPLAY.md) now carries
a completed CSV study's exact inputs, controls and expected results to another
machine. It recomputes the same-evidence result without original workspace paths
and preserves negative or inconclusive findings. Packets include source data;
they are not anonymized or independent replications. A synthetic example is
included for a clean-checkout replay.

A [matched forecast-to-execution diagnostic](docs/MATCHED_FORECAST_EXECUTION.md)
now compares local-only, cross-venue and abstaining under identical quotes,
latency, quantity and fees. It audits target alignment and preserves unknown
utility when data or depth are insufficient. The invented example improves on
the baseline by 3 bps per opportunity yet loses after fees; better forecasting
alone does not establish a tradable edge. CLI bundles and the local workbench
support replay without claiming actual fills or a new empirical finding.

## Current economic finding and operational evidence

An [unregistered predecision cost-gate proposal](docs/PREDECISION_COST_GATE.md)
now checks whether a point forecast implies positive net utility under declared
current-quote and fee assumptions. The shared rule vetoes one nominal candidate
action whose implied net is negative, while leaving the baseline action unchanged.
It retains all opportunities and unknown states. This is an action audit with
no new-policy P&L, avoided-loss claim, registration or automatic promotion.

A [reconciled execution-cost waterfall](docs/EXECUTION_COST_ATTRIBUTION.md) now
explains the retained decisions. The candidate predicted 10.004 bps but realized
0.497 bps of mid-price movement on its single active opportunity. Recorded
entry-mid movement contributed zero; spread and commissions led to -9.523 bps
quoted net. The baseline lost before fees. Full calendars, separate forecast
errors and conditional fee boundaries remain visible; no fitted repair or new
empirical validation is claimed.

The [three expired collection workflows were retired on December 9](docs/COLLECTION_WORKFLOW_RETIREMENT.md)
through GitHub settings, with their frozen files, run history and artifacts
retained. The inspected green collection run had skipped outside its registered
window; it supplied no new data. Preservation, monitoring, reporting and the
research controller remain enabled, as recorded in the dated receipt.

A [retained-market execution diagnostic](docs/RELEASED_FORECAST_EXECUTION.md) now
replays original quotes, normalized BTC depth and archived forecasts on all three
130-second evaluation calendars. At a fixed 10 bps forecast threshold, both
models abstain on December 2 and 3. Each acts once at a different timestamp on
December 4: the candidate earns about 0.478 bps gross but loses 9.523 bps after
commissions on its active opportunity. Abstaining beats both policies. All
390 calendar opportunities and raw-line witnesses remain; this small retrospective
sample is not a new holdout, a significance result or verified execution P&L.

A [label-delivery stress test](docs/LABEL_DELIVERY_STRESS.md) retains six fixed
feedback delays across all three dates. None of the 18 scenario/date cells beats
the required controls. Original five-second targets and startup points stay in
the denominator; assumed label timing is distinguished from measured delivery.

A [matured-label learning replay](docs/MATURED_LABEL_REPLAY.md) now tests an
expanding-median correction against equally adaptive controls. It reduces the
candidate's December 4 MAE from **6.590 to 3.643 bps**, but still loses to zero and
the past-target-median control on all three retained dates. Every policy, startup
point and exact trace is retained; this inspected-data replay enables no live
learning or deployment.


A [source-verified scaling diagnosis](docs/MAE_SCALING_DIAGNOSIS.md) now answers
whether prediction magnitude alone explains the forecast failures. On each
retained December 2–4 sample, exact absolute-loss convexity rules out every
positive scaling of the cross-venue forecast beating zero. This is a completed
sample-level finding; it introduces no fitted coefficient or future-performance
claim and preserves the original campaign verdict.


[Would faster entry solve the cost gap?](docs/LATENCY_ECONOMIC_VALUE.md)
The retained book replay gains **0.328 bps** by moving from 50 ms to zero modeled
entry delay, yet remains **−9.412 bps net** at 5 bps commission per fill. All original
72 scenario cells and missing-coverage limitations remain; this is conditional
economic diagnosis, not a profitable strategy or a new significance claim.

[Fresh acquisition readiness](docs/OPERATIONAL_READINESS_RECEIPT.md): a fixed
600-second public-feed rehearsal plus restart retained **571,388 BBO records**.
Ten of eleven checks passed; unavailable clock diagnostics prevent qualification.
The GET-only demo account check still blocks target swaps in spot-only mode.
Public source tapes are preserved separately from private account evidence.

## Research bot MVP

**Hypothesis → frozen protocol → checked evidence → scoped conclusion.** Run a local
web interface or CLI for incremental forecast value and quoted execution-cost
feasibility. Use audited V1 examples or supply a new full-calendar CSV ledger.
Missing inputs, unsupported questions and integrity failures produce explicit
states. Reports include calculations, source hashes and interpretation limits.
Supplied forecast ledgers can also produce a prespecified exploratory paired
clock-block interval; missing data or too few blocks keep inference inconclusive.
New forecast decisions must clear both the local baseline and predicting zero,
with adjusted intervals when requested. A finite daily replication runner retains
every declared date, including failures, and produces a combined research verdict.

```bash
uv sync --frozen
uv run --frozen python -m research.bot serve
```

Open `http://127.0.0.1:3000` on the same computer. [Setup, schemas and CLI examples](docs/RESEARCH_BOT.md).
The interface includes a dated campaign panel, guided recording audit/freeze/run,
and saved-study verification after restart. [Roadmap and real-data walkthrough](docs/RESEARCH_BOT_ROADMAP.md).
The separate market workflow can now train a fixed paired forecast comparison from
sealed recordings, or regenerate all historical prediction ledgers from the packaged
public-quote checkpoint:

```bash
uv run --frozen python -m research.bot market-example --out data/raw/market-demo
uv run --frozen python -m research.bot evidence
```

CSV and published-evidence evaluators do not fit models. Market fitting is isolated
to the explicitly declared training split. These workflows produce exploratory
reports without formal significance claims or trading. The closed V1 findings remain unchanged.

A separate [supervised public-feed pilot](reports/supervised_forecast_20261201/MEMO.md)
now exercises the recording-to-model path on new observations: the candidate improves
MAE over the local model, but both lose to the zero-return control. The decision is
**DO NOT DEPLOY**. The small exploratory result is separate from V1 and is archived
with its source tape, fixed timing recipe and reproduction command.

The [completed fixed-recipe campaign](reports/forecast_replication_20261204/report.md)
retains **3/3 dates**, each with 130/130 evaluation points. The candidate loses to
predicting zero on observed MAE in every session. On December 4 its MAE is
**6.589971 bps**, versus **6.650802** for local and **3.223192** for zero; the
adjusted MAE-reduction interval versus zero is negative. The fixed screen
returns **OBSERVED_BENCHMARK_FAILURE**: withhold advancement and **DO NOT DEPLOY**.
This is a completed, scoped negative finding—not a general proof that cross-venue
information has no value or that an executable strategy's P&L was measured.

A [source-bound diagnosis of all three sessions](reports/forecast_diagnostics_20261204/README.md)
now partitions the primary MAE loss as well as squared error. On December 4,
68 wrong-direction forecasts and 38 correctly signed overshoots contributed to
107/130 points losing to zero; the average forecast was +5.364 bps against a
−1.122 bps average outcome. This describes the failure without changing its verdict
or establishing the market cause.

The [next economic decision](docs/QUOTE_DEFENSE_STUDY.md) asks whether Binance
information improves keeping or canceling an OKX resting quote. A source-checked
[evidence gate](reports/quote_defense_readiness_20261204/report.md) reports the
missing target-maker, cancel-race and counterfactual evidence. This is an
unregistered design, not a new trading arm or measured maker savings.
The [maker lifecycle intake](docs/MAKER_LIFECYCLE_INTAKE.md) now checks normalized
demo exports for contract units, duplicate executions, partial fills and terminal
state consistency, and verifies saved reports against their inputs. Its retained
example is synthetic; mechanical reconciliation does not establish economic value.
A [native OKX REST capture adapter](docs/OKX_NATIVE_MAKER_ADAPTER.md) supplies that
normalized input from original bodies and local timestamps, with source-event
links. Historical order timestamps never stand in for missing local lifecycle data.
The [native recorder](docs/NATIVE_CAPTURE_RECORDER.md) now retains those bodies at
source. A [fresh GET-only demo preflight](reports/target_preflight_20261205/README.md)
authenticated successfully on EEA but found **spot-only account mode**, blocking
the target swap rehearsal. No account settings or orders were changed.
A [paired maker policy evaluator](docs/MAKER_POLICY_ECONOMICS.md) now compares
keep/cancel decisions with local-only and always-keep controls under shared queue
and cancellation scenarios. It counts missed profitable fills as losses. Its
[synthetic result](reports/maker_policy_20261205/README.md) is assumption-sensitive;
actual maker savings remain unestablished.
A [causal reference policy bridge](docs/CAUSAL_MAKER_DECISIONS.md) now derives
those actions from receipt-time quote histories, retains feature/source traces
and blocks comparisons when history is missing, stale or discontinuous. Its
weights are unfitted toy choices; the maker study remains unregistered.
A [real-source policy replay](reports/maker_shadow_20261205/README.md) now applies
that unchanged recipe to all three released sessions: only **150/780** planned
side-decisions meet its 20 ms freshness gate. The workbench exposes this coverage
failure, with full original-archive reproduction in CI. Quote age is not proof of
feed loss; these quote-only recordings do not establish maker fills or savings.
The [training-only timing frontier](reports/maker_development_20261206/README.md)
now quantifies that trade-off without selecting a replacement: 95% mechanical
coverage requires roughly 101–235 ms across the three training sessions, longer
than the 100 ms feature lookback. It retains same-quote reuse and missing cases,
uses no price/outcome inputs, and leaves the original rule unchanged.
A [versioned fallback proposal](reports/maker_proposal_20261206/README.md) now
defines shared cancellation when local information is unavailable and copies
the local decision when leader information is unavailable. Its action audit
defines 780/780 pairs while retaining **150/780** joint feature availability.
It changes no freshness limit and establishes no maker savings or readiness.
A [conditional economic bridge](docs/MAKER_ECONOMIC_BRIDGE.md) now derives the
draft actions from prior quotes and evaluates every fallback on shared fill/cancel
scenarios. Its retained example is **synthetic**: positive incremental utility
can coexist with negative absolute utility, and missing outcomes stay unavailable.
No economic estimate is inferred from the real quote-only recordings.
A [development-only fill prior](docs/MAKER_DEVELOPMENT_BASELINE.md) compares later
forecasts against earlier reconciled orders, enforcing the declared split without
using evaluation labels to fit the benchmark.
A [conditional clock-block uncertainty check](docs/MAKER_FILL_UNCERTAINTY.md) preserves
paired order weights and refuses an interval for the three-order example; its
resampling cannot authorize model promotion or establish trading value.
The [private fill-validation workflow](docs/PRIVATE_FILL_VALIDATION.md) now accepts
these four inputs through the workbench, freezes a review and verifies/reopens
saved findings after restart. User-supplied records require a store outside the
checkout; preparation is not preregistration or empirical validation.
A [fill-history audit](docs/FILL_VALIDATION_HISTORY.md) now flags repeated lifecycle
content, cropped overlap and changed development/evaluation roles across retained
cases, while preserving incomplete attempts and unknown replication status.
[Fill prediction diagnostics](docs/MAKER_FILL_CALIBRATION.md) score terminal-fill
probabilities and quantity fractions against reconciled maker orders, including
rejections, with fixed controls and descriptive reliability bins.
[Input diagnostics](docs/MAKER_INPUT_DIAGNOSTICS.md) explain common maker bundle
faults with safe field paths and corrective actions, without modifying evidence
or computing policy performance.
The [maker history audit](docs/MAKER_RESEARCH_HISTORY.md) exposes retained attempts
and reused execution observations across changed costs, sizing and quote features,
without counting case IDs as independent replications.
The [private evidence intake](docs/PRIVATE_MAKER_INTAKE.md) accepts your own
supported maker bundle, freezes a review and runs it without manually writing
request files. Uploaded counterfactuals remain unverified evidence.
The [cancellation-cost frontier](docs/MAKER_CANCEL_COST_FRONTIER.md) asks whether
lower request charges could change a saved maker case while holding policies and
execution worlds fixed.
Run a [complete maker hypothesis case](docs/MAKER_HYPOTHESIS_WORKFLOW.md) from one
structured request and evidence bundle, or try and reopen the synthetic case in
the local workbench. The report states the supported question, decision and audit trail.
The [decision-mode contribution report](docs/MAKER_MODE_ATTRIBUTION.md) explains
which conditional gains and costs come from cross-venue actions versus shared
local fallback behavior, with per-opportunity replay and both-control reconciliation.
A [research decision screen](reports/maker_research_decision_20261206/README.md)
now verifies that experiment before separating incremental value, absolute marked
utility and evidence eligibility. The current synthetic result does not advance:
relative value is assumption-sensitive and absolute utility is negative in every
supplied world. Even all-positive synthetic screens cannot authorize advancement.

The workbench also includes a [local research-history audit](docs/RESEARCH_HISTORY.md):
it flags exact declared-outcome reuse across completed studies while preserving
failed and unfinished requests. Repeated runs remain research history, not new
independent replications; cross-study selection is not statistically corrected.

A [conditional execution fee frontier](docs/FEE_FRONTIER.md) makes the original
book-replay economics interactive: at 50 ms the full available-set fee budget is
about **0.13018 bps per fill**, before extra penalties. Both recorded spread
crosses and the distinct entry/exit fee notionals are retained. This algebraic
boundary is not a fee tier, a new holdout result or deployment clearance.

For one coherent handoff, read the [dated decision brief](reports/reviewer_brief_20261204/brief.md)
or export it from the workbench. The [reviewer brief](docs/REVIEWER_BRIEF.md) includes
exact evidence, source verification and remaining gates, while keeping forecasts,
book counterfactuals and spot-demo accounting separate.

The [execution-validation diagnostic](reports/execution_readiness_20261202/README.md)
now reproduces redacted actual demo fills and native accounting, and shows why
the sparse quote tape cannot identify a 50 ms arrival delay. It does not validate
perpetual or production execution.

A [controlled challenger comparison](docs/CHALLENGER_STUDIES.md) now evaluates a
frozen set of forecast variants on shared opportunities, retains every result and
adjusts requested intervals across all declared controls. The
[four-model retrospective example](reports/challenger_comparison_20261202/README.md)
keeps the original missing rows and advances no candidate.

## Final findings

| Evidence | Actual finding | Decision limit |
| --- | --- | --- |
| [Registered primary](reports/formal_decision_20261123/README.md) | −4.6954 bps observed entry-net markout; 23/56 eligible sessions, three holdout dates | Unfavorable observed subset; coverage and precision requirements failed. It is not a realized round trip. |
| [Separate cost replay](reports/latency_cost_20261124/MEMO.md) | At 50 ms: +0.2604 bps before commissions and −9.7397 bps with 5 bps per fill | Hypothetical quote-price round trips on a common subset; different cohort and return definition from the primary. |
| [Fixed historical forecasts](reports/cross_date_forecast_20261130/README.md) | All four Binance variants worsen MAE and improve MSE versus local on every valid evaluation window | Native clocks, limited dates and one source-blocked replication date; no complete three-date aggregate. |
| [Post-hoc attribution](reports/error_attribution_20261201/README.md) | Ordinary moves worsen MSE in 12/12 comparisons; training p90–p99 moves improve it in 12/12; extremes are mixed | Explains existing errors. Realized future-move groups cannot select trades in advance. |

**Economically useful incremental execution value remains unestablished.** This
justifies withholding deployment; it does not prove cross-venue information can
never be useful. Forecast loss, entry-net markout and quoted round-trip returns
are different estimands and are never pooled. No profitable strategy, maker
savings, verified capacity or production fill calibration is claimed.

## One supported demonstration

Use Python 3.11–3.13 with the committed dependency lock:

```bash
python -m pip install uv==0.12.23
uv sync --frozen
uv run --frozen python -m research.v1_closeout --out data/raw/v1-demo
```

Choose a fresh output directory. After dependency installation, the command works
offline. It verifies all 184 frozen source bindings, committed evidence inventories
and existing calculations, then rebuilds the memo, PDF, portfolio page, chart copy
and structured decision. It does not acquire new market data, fit models or trade.
Full original-archive reconstruction remains documented in the source reports.
[Scope and reproduction details](docs/V1_CLOSEOUT.md).

## What is finished

V1 delivers a specific economic question, source-bound evidence, a scoped decision
and a reproducible presentation. The framework supports specific study types;
an unavailable comparison produces an explicit inconclusive or blocked result.
It does not force a positive or binary conclusion from insufficient evidence.

The [daily research lab](docs/AUTOMATED_RESEARCH_LAB.md) maintains evidence integrity,
reproduces existing arithmetic and preserves restartable receipts. Its remaining
proposals are deferred V2 work. New models, collectors, source-admission rules,
hypotheses and evaluation dates require a separately defined V2 scope. They are
not unfinished V1 acceptance work.

## Review the implementation

- [Final memo and evidence map](reports/v1_closeout_20261201/README.md).
- [Question, data, findings and interview presentation](docs/RECRUITING.md).
- [Hypothesis interface](docs/HYPOTHESIS_TO_CONCLUSION.md) and [paired-ledger review](docs/PAIRED_LEDGER_REVIEW.md).
- [Execution accounting and sandbox evidence](docs/DECISION_STUDY.md).
- [Source, timestamp and missingness limitations](docs/ENROLLMENT_EVIDENCE.md).

For the software checks:

```bash
uv sync --frozen --extra dev
uv run --frozen --extra dev python -m unittest discover -s tests
uv run --frozen --extra dev ruff check .
```

The separate synthetic demonstration remains available through
`uv run --frozen python -m cel.experiments --demo --out data/raw/synthetic-demo`.
Its generated tape and simulated results are labelled synthetic and add no market
evidence. The portfolio retains the interactive cost lab and decision workbench
as supporting tools.

<details>
<summary>Source studies and supporting audit trail</summary>

- [Authenticated original publication and dated PDF](reports/released_successor_20261122/README.md).
- [Original source-order and capture diagnosis](reports/formal_decision_20261123/decision.json).
- [Missing-data frontier](reports/missingness_frontier_20261123/README.md).
- [Retained-source audit](reports/retained_decision_20261126/README.md).
- [Fixed-policy feasibility](reports/policy_feasibility_20261126/README.md).
- [Direction-reversal control](reports/reversal_control_20261126/README.md).
- [Depth audit](reports/reversal_depth_20261127/README.md) and [conditional liquidation bounds](reports/liquidation_bounds_20261127/README.md).
- [Archive discovery](reports/historical_sources_20261127/README.md) and [run/source review](reports/run_review_20261130/README.md).
- [Native-clock forecast ablation](reports/native_forecast_20261130/README.md).
- [Independent sandbox accounting exercise](reports/spot_validation_20261115/README.md).
- [Durable archive receipts](reports/formal_decision_20261123/current-preservation.json).

The original primary uses an assumed 50 ms delay, one 5 bps entry fee and a
one-second signal-relative horizon. Its missing sessions remain unknown.
Historical native publisher timestamps do not become measured receive times.
Unqualified recordings and source failures never become registered holdout data.

</details>

A [conditional covariance-bound study](docs/CONDITIONAL_COVARIANCE_BOUNDS.md)
provides an assumption-explicit alternative after the bootstrap undercoverage
diagnostic. Its illustrative conservative design needs 16,200 opportunities
for a 0.25 bps anticipated improvement. All 1,200 synthetic trials are retained;
population assumptions and market profitability remain unvalidated.


The preceding V2 [deadline diagnosis and guarded recalibration trial](reports/phase_deadline_v1/README.md)
retains all 64,800 fresh decision slots. Guarding improved READY coverage but did
not meet the deadline safety requirements; a retained cutover-frame discrepancy
also blocks strict equivalence. The policy remains experimental. Reproduce the
source-bound result offline with `python -m research.marketdata.phase_deadline_report verify --out reports/phase_deadline_v1`.


The V2 [FIFO cutover retest](reports/phase_cutover_v1/README.md) resolves the
computed-frame discrepancy in the historical regression and eighteen fresh
sessions: all 10,912 common computations match, with zero noncommon frames.
Old-generation drain work cannot serve post-cutover decisions. Guarded-policy
safety remains inconclusive because batch 0 had no eligible activation; timing
limits and all 64,800 decision slots remain unchanged.


The [prefix eligibility diagnosis](reports/phase_eligibility_v1/README.md)
explains the retest's missing activation without new sampling or a lower gate:
14 zero forecasts preserve the same receipt hit mask, two lose hits and two gain
net hits. Every original session and decision slot remains; this is an explanation
of the frozen proxy, not new evidence of trading value or policy safety.


A [prospective execution-aware eligibility study](reports/execution_eligibility_protocol_v1/README.md)
is specified against the repaired frozen baseline, with the existing controls
retained. It predefines 24 attempts, four balanced workers, completion/latency/depth
inputs, all-slot scoring and fixed stopping rules. **The prospective study has not started.**

The [four-arm adapter](reports/four_arm_adapter_v1/README.md) passes synthetic
replay, and [fresh engineering qualification](reports/four_arm_live_qualification_v1/README.md)
passed on the recorded boot/runtime: four complete fixed attempts, all 19,200
observer decisions retained, 2,430 common native feature computations exactly
matched across four workers, and all 16 live prefix packets replayed. A real
no-network watchdog probe also stopped its process group; its measured trigger
overshoot is reported rather than hidden.

The [runtime/start freeze](docs/FOUR_ARM_RUNTIME_FREEZE.md) is **PREPARED_NOT_ARMED**.
Full-cohort admission/cancellation and durable-state qualification on the intended
host, the final runtime binding and a genuinely future UTC start manifest remain
required. This ephemeral-boot qualification grants no persistent-host guarantee,
scientific endpoint, trading action or production permission.
