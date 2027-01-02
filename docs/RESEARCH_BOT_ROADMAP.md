# Research bot delivery roadmap

The finish line is a reproducible decision system for supported economic questions:
**hypothesis → frozen experiment → audited evidence → benchmark comparison →
uncertainty → conclusion and next action**. A research verdict never authorizes orders.

## Delivery gates

| Stage | Completion criterion | Current state and next action |
|---|---|---|
| 1. Close one complete campaign | Every declared session has a final disposition; publish the combined decision without replacing failures or extending the campaign for a favorable outcome. | Delivered: [December 2–4 closed at 3/3](../reports/forecast_replication_20261204/report.md), all sessions failing the observed zero-return benchmark. The fixed campaign verdict is OBSERVED_BENCHMARK_FAILURE; withhold advancement and deployment. Supervised captures do not qualify an unattended host. |
| 2. One interface | Select evidence, audit a recording, review its frozen recipe, execute, read the verdict and verify a saved result after restart without editing Python. | Implemented in the local workbench. Original recordings use an explicitly configured inbox. Collection and campaign enrollment remain separate operations. |
| 3. Small hypothesis library | Each supported template defines inputs, controls, units, assumptions and decision rules. | Forecast information and quoted taker-cost templates are available. An interactive [conditional fee frontier](FEE_FRONTIER.md) exposes the existing book-replay cost budget, distinct fee notionals and additional-cost sensitivity without interpreting forecast loss as profit. Maker defense has a [decision and evidence design](QUOTE_DEFENSE_STUDY.md), still unregistered. A [conditional paired scenario evaluator](MAKER_POLICY_ECONOMICS.md) now counts avoided adverse fills, missed profitable fills and cancel request costs against local-only and always-keep controls. Its retained example is synthetic and assumption-sensitive; it is not an empirical executable study template. A [causal reference bridge](CAUSAL_MAKER_DECISIONS.md) derives both policies from timestamped quote histories and prevents missing history from becoming an invented action. Its rule is unfitted, not registered or empirically validated. A [source-backed replay](MAKER_SHADOW_REPLAY.md) now rejects its feature-coverage readiness (150/780 side-opportunities available), retaining all three dates without changing the recipe or estimating maker savings. The evidence gate still reports missing target-maker, cancel-race and counterfactual support. |
| 4. Validate execution | Reconcile matching orders, acknowledgments, fills, fees and inventory; quantify unexplained differences and held-out simulation error. | Source-checked, publicly reproducible redacted demo diagnostics and a delay-identifiability check are available in the workbench. All original journal comparisons and accounting were rechecked privately. An [offline normalized maker lifecycle intake](MAKER_LIFECYCLE_INTAKE.md) checks contract units, unique fills, terminal quantities and cancellation notification coverage. A [native REST capture adapter](OKX_NATIVE_MAKER_ADAPTER.md) now translates captured bodies and original local times without inventing missing history. A [native recorder and observed preflight](NATIVE_CAPTURE_RECORDER.md) now close the payload-capture gap; the tested account is spot-only and blocks the target swap rehearsal. A [terminal-fill prediction scorer](MAKER_FILL_CALIBRATION.md) now measures descriptive Brier/fraction errors against reconciled supplied orders and fixed zero/full controls, retaining rejections and incomplete evidence. A [development-only prior](MAKER_DEVELOPMENT_BASELINE.md) now learns a constant from a reconciled pre-split prefix and scores all later orders, without fitting to evaluation labels. A [conditional clock-block uncertainty check](MAKER_FILL_UNCERTAINTY.md) now preserves paired order weights and reports insufficient blocks explicitly. Native-source completeness, swap-wallet accounting, counterfactual identification, target-instrument out-of-time calibration and validation bounds remain unestablished. See [the evidence gate](../reports/execution_readiness_20261202/README.md). |
| 5. Unattended lifecycle | One approved finite campaign runs on a verified host, preserves source data, handles restart recovery and stops at its endpoint. | Partially exercised: the [December 7 workspace rehearsal](OPERATIONAL_READINESS_RECEIPT.md) completed 600 seconds plus restart, retained 571,388 BBO records, and passed 10/11 fixed checks. Clock diagnostics were unavailable (0/24); no always-on host or campaign is qualified. Both official metadata sources were reachable in this later workspace check; the earlier GitHub-runner failure remains historical evidence. Public tapes have a separate release readback and pinned replay path. The local workbench is not an installed scheduler. |
| 6. Controlled improvement | Record all challengers, use development data for diagnosis, freeze bounded tests and evaluate untouched data before advancement. | A [bounded challenger runner](CHALLENGER_STUDIES.md) now freezes a finite set, enforces shared opportunities and controls, retains every result and adjusts requested intervals across the full family. A [released-ledger error diagnosis](../reports/forecast_diagnostics_20261204/README.md) explains observed forecast failures without fitting corrections or changing campaign verdicts. A [local history audit](RESEARCH_HISTORY.md) now exposes exact declared-outcome reuse and shared declared timestamps across cropped windows or changed eligibility masks in retained requests, with failed and unfinished attempts visible. A [versioned predecision cost-gate proposal](PREDECISION_COST_GATE.md) now audits a shared economic mechanism using decision inputs only, without scoring its outcomes. General proposal search, complete cross-campaign history, cross-study multiplicity correction and independent promotion remain unimplemented. No automatic tuning or deployment is enabled. |
| 7. Portfolio demonstration | A reviewer can reproduce a source-backed result, inspect a readable decision and explain its limits. | Delivered: [one source-verified reviewer brief](REVIEWER_BRIEF.md), downloadable from the workbench and reproducible offline, with exact evidence and remaining gates. Source archives and numeric replay remain separate checks. The [closed-campaign example](../reports/reviewer_brief_20261204/brief.md) retains all three dispositions; a profitable strategy is not claimed. |

Stages 2/3/7 now also deliver [five supported questions to verified retained
conclusions](RETAINED_RESEARCH_ANSWERS.md). The first workbench panel resolves an
explicit scope, recomputes its sources and exposes controls, limitations and next
action. Unsupported questions do not become guessed experiments. A reproducible
answer book completes this bounded reviewer handoff; it does not close stages 4/5.

The next software extension should be driven by an actual research or execution
validation gap. Software changes alone cannot qualify a host, validate execution
or create new independent observations.

Stages 2/3 now include a [matched forecast-to-execution comparison](MATCHED_FORECAST_EXECUTION.md).
Completed supplied forecasts can be evaluated as identical threshold policies
against local-only and abstaining, with quote/label identity checks, bid/ask costs,
per-leg commissions and explicit unknown outcomes. The synthetic counterexample
separates incremental information from absolute economic value. No real fill
calibration, new observations or unattended qualification is supplied by this step.

The [retained-market execution diagnostic](RELEASED_FORECAST_EXECUTION.md) now
connects stage 3 to original quotes and normalized depth across all three closed
campaign windows. The fixed nominal commission-hurdle policy abstains in the first
two windows and acts once per model in the third. The candidate's quoted gross
gain does not clear commissions. All 390 opportunities, source-line witnesses,
controls and parent verdicts remain. Original-archive CI replays the complete
artifact separately from arithmetic-only verification. This is an inspected-data
cost diagnosis, not fresh evidence for stage 4 or qualification for stage 5.

A [December 9 operational closeout](COLLECTION_WORKFLOW_RETIREMENT.md) retires
three expired collection workflows through GitHub settings while retaining
registered source bytes, run history and artifacts. Nine protected workflows
remained active. This stops expired collector wake-ups; green date-gate skips do
not imply new evidence. The frozen successor registration's historical state is
separate from the current repository workflow setting. This lifecycle cleanup
does not qualify an unattended host or close target-execution validation.

The [retained cost attribution](EXECUTION_COST_ATTRIBUTION.md) now explains
forecast error separately from the realized quote accounting in stages 3/6/7.
Decision-mid markout, recorded entry-mid movement, both spread crossings and
own-notional commissions reconcile to the parent net utility for both sides.
Full calendars, no-action fee states, a deterministic chart and all active cases
remain. The same-data diagnostic fits no correction, selects no fee tier and
supplies no fresh validation or target-matched execution evidence.

Stage 6 now has a [bounded predecision cost-gate proposal](PREDECISION_COST_GATE.md)
linked to the retained failure diagnosis. The same exact-rational rule is applied
to both forecasts using current BBO, a point forecast and declared commissions;
arrival, exit and realized labels are excluded from the action calculator. Its
complete action audit, exact specification download and offline source-chain
replay are implemented. Retrospective eligibility and post-inspection provenance
are explicit. No new-policy performance is scored and no campaign is enrolled.
Untouched evaluation and execution/host qualification remain required.

## Current finish line and next evidence gates

The reviewer handoff and the original three-date forecast campaign are delivered.
The [closeout](../reports/forecast_replication_20261204/report.md) rejects this
candidate's advancement under the frozen screen. All original attempts and
outcomes are retained; do not extend the dates or replace a benchmark failure.
A [clean-checkout reproduction check](PUBLIC_FORECAST_REPLAY.md) verifies public
archives separately from the new-evidence count.

Further progress now needs **target-matched, out-of-time execution evidence** and
a qualified unattended acquisition host. Both remain unestablished. Any new
challenger family needs an explicitly declared development procedure and untouched
evaluation after this campaign. Replaying, exporting or tuning on these now
inspected observations does not supply independent validation. Automated model
search and production promotion remain outside the delivered system.

## Walkthrough: a real dataset and an explicit decision

1. Download `qualification.tar.gz` from the
   [December 2 public source release](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261202).
2. Restore and verify the exact published experiment. Use a fresh output directory:

   ```bash
   uv sync --frozen
   uv run --frozen python -m research.bot.replication_replay \
     --archive /path/to/qualification.tar.gz \
     --out data/raw/workbench-recordings/december-2
   ```

3. Start the local interface with that parent folder as its explicit inbox:

   ```bash
   uv run --frozen python -m research.bot serve \
     --recordings-dir data/raw/workbench-recordings
   ```

4. Open `http://127.0.0.1:3000`. Read the dated campaign snapshot. Under evidence
   source, choose **Local sealed recording + fixed recipe**, then `december-2`.
   Prepare the protocol: the complete recording is audited, original faults are
   retained and the supplied timing recipe is frozen before fitting.
5. Review the contract, then run it. Inspect both local and zero controls and the
   saved report. The workbench's standalone exploratory comparison declares two
   benchmark comparisons. The published campaign replay above retains its original
   six-comparison family across three planned sessions; these are distinct protocols.
6. Reload the page or restart the same server/store. Use **Saved studies** to review
   a prepared contract or **Verify and reopen result**. Verification checks source,
   method and saved-report bindings. A changed input or partial run prevents reuse.

The published first-session MAE is 1.009088 bps for the candidate, 0.999015 for
local and 0.982956 for predicting zero. Both adjusted campaign intervals include
zero. The observed benchmark hurdle fails; a population-level detriment is not
established. The [three-session closeout](../reports/forecast_replication_20261204/report.md) retains the same failure on every declared date.

Running the workbench on these same observations is retrospective and adds no
independent sessions. It cannot fill a missing frozen campaign slot. Replaying
an archived result also does not establish execution profit, capacity or fill
calibration.

## Local recording contract

The `--recordings-dir` parent contains direct child directories such as
`session-01/`, each with original `spool/`, bracketing `metadata/` and a
`recipe.json` using the schema in
[recording-recipe.json](../research/bot/examples/recording-recipe.json).
No directory path can be supplied through the browser. Symlink recordings,
missing originals and invalid recipes are rejected; the audit is retained under
the request's private run directory. Listing a recording is not qualification.

The web server remains loopback-only. It submits no orders, reads no private
exchange credentials and starts no capture service. Stop it with Ctrl+C; preserve
the run store and original recordings for checked recovery.

## Source-backed policy milestone

The [retrospective maker-policy diagnostic](MAKER_SHADOW_REPLAY.md) closes the
raw-source-to-decision and workbench-display gaps. Full original-archive CI replay
checks exact source bytes and all retained outputs. Its feature-coverage failure
(150/780 available side-opportunities) is a development finding, not an economic
conclusion. The reference recipe is unchanged; no host or perpetual account mode
was supplied by this software milestone.

## Mechanical development without selecting a replacement

A [training-only coverage frontier](MAKER_POLICY_DEVELOPMENT.md) now reports the
receipt-age budgets needed for all six illustrative coverage targets on each
original training calendar. It accepts timing-only inputs and excludes evaluation
admissions before calculation; no price label or outcome enters the frontier.
Same-quote reuse and irreducible missing cases stay visible. The result selects
no recipe, restores no unseen holdout, and leaves the failed parent unchanged.
Original-source CI reproduces both reports separately.

## Explicit missing-state proposal

The [versioned fallback draft](MAKER_FALLBACK_PROPOSAL.md) defines a shared local
risk-cancel action and local-policy fallback when leader data is unavailable, with
unchanged feature parameters. All 780 source action pairs are defined; joint
feature availability remains 150/780. Parent hashes, unchanged formulas and all
source opportunities are checked. This is a retrospective action audit, not a
registered policy, economic conclusion, fresh validation or execution permission.

## Draft policy to conditional economics

The [economic bridge](MAKER_ECONOMIC_BRIDGE.md) now derives draft actions from
causal quote histories before evaluating shared execution scenarios, full
opportunity denominators and both controls. The complete synthetic example
includes fallback cancellations, foregone profitable fills and late cancellation.
It establishes software mechanics only; quote-only real recordings cannot supply
the missing maker outcomes. No protocol, economic conclusion or deployment is
approved by completing this bridge.

## Verified economic research disposition

The [research screen](MAKER_RESEARCH_DECISION.md) now derives separate relative,
absolute-utility and evidence-eligibility assessments from a verified economic
run. It retains both controls and every scenario, handles missing estimates and
numerical boundaries explicitly, and accepts no pasted metric summaries. Both
current evidence classes remain ineligible for empirical advancement, even if all
conditional screens pass. This does not replace prospective economic inference.

## Explain economic results before changing a policy

The [mode contribution report](MAKER_MODE_ATTRIBUTION.md) now separates
cross-venue decisions from local risk cancellations and leader-data fallback.
Every opportunity is replayed; full-denominator contributions and signed economic
components reconcile to both controls. This prevents shared fallback behavior
from being presented as a Binance increment. It diagnoses conditional mechanisms
without new observations, tuning, causal identification or empirical advancement.

## One supported maker hypothesis workflow

The [maker case runner](MAKER_HYPOTHESIS_WORKFLOW.md) now connects a structured
hypothesis request and byte-bound evidence to policy replay, the research screen,
mode contributions and a portable report. The local interface runs the synthetic
case and reopens saved cases after full verification. User text is context only;
the fixed supported question is shown explicitly. This closes a workflow gap,
without adding empirical admission, arbitrary model generation or new evidence.

## Explain the economic cost budget

The [cancellation-cost frontier](MAKER_CANCEL_COST_FRONTIER.md) now answers whether
lower request charges could clear both controls across all supplied worlds, with
absolute utility reported separately. Exact action-count slopes reconcile to
source replay. The synthetic case still fails the all-world incremental hurdle
at zero cancellation request cost because its late-cancel world adds no value.
This is conditional diagnosis, not a tuned candidate or new empirical evidence.

## User-supplied maker evidence without manual request files

The [private intake](PRIVATE_MAKER_INTAKE.md) now freezes submitted bundle bytes,
generates the matching request and exposes header review before execution. The
workbench restores reviews after restart and verifies matching completed runs
instead of overwriting them. Full content validation remains a run-time check;
private counterfactuals stay outside the repository and cannot become empirical
evidence through upload, repetition or favorable conditional results.

## Maker attempt history and reused observations

The [maker history audit](MAKER_RESEARCH_HISTORY.md) now verifies retained maker
cases, joins their intake reviews, keeps failures and flags exact input reuse,
shared declared execution observations and coordinate overlap. Changed costs,
sizing, features, IDs or evidence labels cannot automatically become fresh
outcomes. Prepared-only reviews are not evaluated. Independent replication remains
unestablished; no pooled inference, research selection or promotion is performed.

## Actionable maker input diagnostics

The [read-only checker](MAKER_INPUT_DIAGNOSTICS.md) now explains common schema,
unit, quote-order and event faults before execution, with missing/stale valuation
coverage treated as a warning. It exposes no received values, changes no inputs
and computes no policy or PnL results. Passing these implemented checks is not data
qualification and does not replace the original execution validator.

## Execution-model error before economic claims

Stage 4 now includes [fill prediction diagnostics](MAKER_FILL_CALIBRATION.md):
complete lifecycle reconciliation, declared pre-intent prediction matching, fixed
controls, reliability bins and fill-fraction bias. The retained demonstration is
synthetic; private supplied forecasts remain unverified. Missing lifecycle evidence
prevents scoring the whole cohort rather than selecting survivors. This delivers
the scoring mechanism, not target-matched out-of-time model validation or an
empirical economic conclusion. Host/account/source qualification remains blocked.

## Development-only execution benchmark

Stages 4/6 now include a [declared split and learned fill prior](MAKER_DEVELOPMENT_BASELINE.md).
The prior sees only a complete development prefix; later evaluation labels cannot
alter its fit. All evaluation orders remain in the denominator, with no invented
development forecasts required. Unclosed development evidence blocks scoring.
This demonstrates computational separation, not proof that a caller-chosen split
was genuinely unseen. Prospective source/host/account qualification and empirical
out-of-time validation remain outstanding.

## Conditional uncertainty before any model claim

Stages 4/6 now include [paired fill-error uncertainty](MAKER_FILL_UNCERTAINTY.md).
Declared occupied clock blocks are resampled together, with order-weighted gains
against the fixed development prior. The three-order synthetic example receives
no interval or standard error. Larger supplied cohorts remain conditional and
exploratory: split provenance, training uncertainty, arrival intensity, dependence
and independent evaluation are not established. No empirical gate, model promotion
or deployment is completed by this software component.

## Private fill-validation workflow

Stages 2/4/6 now connect [private fill evidence](PRIVATE_FILL_VALIDATION.md) to a
reviewed, source-bound case without manual CLI assembly. The interface freezes the
clock-block plan, split, forecasts and lifecycle, runs the unchanged benchmark and
uncertainty methods, and verifies a matching saved result after restart. Failed
attempts remain visible and cannot be silently overwritten. The generated finding
is descriptive, conditionally exploratory or not scorable; it never establishes
fresh observations, independent replication, model promotion or deployment. The
prospective target-evidence and host/account gates remain outstanding.

## Detect reused fill observations before model claims

Stage 6 now includes a [read-only fill-history audit](FILL_VALIDATION_HISTORY.md).
It retains prepared and failed attempts, re-verifies completed source chains, and
flags exact/normalized lifecycle reuse and shared declared coordinates across
cropped cohorts. Matched development/evaluation roles expose changed assignments
without claiming chronology or that a model actually trained on those labels.
Renamed identifiers and formatting do not automatically become fresh outcomes.
Independent replication, full search history and cross-study selection correction
remain unestablished; no result is pooled or authorized for advancement.

## Question-first library and reviewer walkthrough

Stages 2/3/7 now have an [executable study library and offline walkthrough](RESEARCH_WALKTHROUGH.md).
The study-library section declares each supported question's controls, units,
inputs and limits, checks defaults against the existing engine and loads the form
without evaluating outcomes. Navigation exposes the study form and public decision
before the detailed diagnostic workflows. The finite walkthrough freezes both
synthetic example protocols first, runs them, verifies the separate public decision
brief, and produces a printable linked index. Completed parts can be verified and
resumed; partial parts remain blocked. Neither this local analysis automation nor
the synthetic examples qualify the stage 5 acquisition host, create new market
observations or replace prospective execution validation.

## Economic finding and fresh operational receipts

Stages 2/3/7 now expose a [source-recomputed latency economic bridge](LATENCY_ECONOMIC_VALUE.md):
0 versus 50 ms recovers 0.327555 bps at the fixed 5 bps per-fill commission,
leaving −9.412084 bps net. All 72 original cells, 22/56 slot coverage and the
inconclusive scientific disposition remain. No policy is optimized or promoted.

Stages 4/5 now have [dated, allowlisted observations](OPERATIONAL_READINESS_RECEIPT.md)
from GET-only account checks and an actual bounded public-feed rehearsal. The
spot-only account blocker and failed daemon-diagnostic gate remain explicit.
The separately preserved public archive supports original measurement replay,
not UTC accuracy, immutable storage, an unattended host or new strategy outcomes.
This advances evidence and reproducibility while keeping the final empirical
execution and prospective campaign gates open.

## Operations inspection without losing failure evidence

Stage 5 now uses a [bounded read-only timeline delivery layer](OPERATIONS.md#bounded-timeline-delivery-and-partial-evidence)
with transient retries, request/time budgets, checked pagination and preserved
partial reports. Unresolved metadata errors still fail inspection and remain in
the uploaded diagnostics. The registered interpreter and collectors are unchanged;
truncated history is explicit. This strengthens operations reporting, without
qualifying the collection host, starting a campaign or creating market outcomes.

## Shared label windows across shifted evaluation grids

Stage 6 now has a [declared forecast-window audit](FORECAST_WINDOW_HISTORY.md)
that complements exact target/coordinate reuse checks. Verified cohorts with
shifted starts or different horizons can expose overlapping return windows even
when no timestamps match. Calendar and eligible contact, within-cohort overlap,
identical windows and boundary-only contact remain distinct. Source failures and
prepared requests stay visible; no independent count, leakage conclusion,
cross-study correction, model selection or research advancement is produced.
The local workbench and offline synthetic example make this diagnostic reviewable
without a collection server. Fresh evidence and qualified execution remain open.

## Model diagnosis beyond a parameter search

Stages 3/6/7 now include a [sample MAE scaling diagnosis](MAE_SCALING_DIAGNOSIS.md).
Exact right derivatives and convex supporting lines show that every positive
magnitude of the original cross-venue forecast is strictly worse than zero on
each retained December 2–4 sample. All nine fixed comparisons, including local
and zero controls, remain visible. No coefficient is fitted or chosen, and no
confidence interval or new independent observation is claimed. This narrows a
possible repair mechanism while keeping the original benchmark failures and
execution/host gates unchanged. The workbench and CLI reproduce the same finding.

## Adaptive policy replay with matured-label controls

Stages 3/6/7 now include a [retrospective residual-median learning replay](MATURED_LABEL_REPLAY.md).
The new policy estimates corrections from nominally matured past evaluation
labels, with matched adaptive local and target-median controls. All six policies,
three dates and startup points remain. The candidate's December 4 MAE falls
substantially, yet it loses to zero and the target-median control on every date;
no policy advances. Exact per-decision traces, nonanticipation tests and the
workbench make the learning mechanism reviewable. Label delivery and executable
eligibility remain unauthenticated, the period is already inspected, and no live
learning, host qualification or deployment is enabled.

## Label-delivery assumptions under stress

Stages 3/6/7 now include a [fixed delayed-feedback stress test](LABEL_DELIVERY_STRESS.md).
Six illustrative label delays retain all three dates and all six policies, with
unchanged target horizons and complete eligible startup denominators. None of
18 scenario-date cells passes the full descriptive control screen. The original
1 ms replay reproduces exactly. Independent prefix and nonanticipation checks
test mechanics; delivery authentication, fresh evaluation and host/execution
gates remain outstanding. No scenario is selected or promoted.

## Budget the next experiment before collecting outcomes

Stages 3/6/7 now include a [conditional evaluation-budget planner](EXPERIMENT_DESIGN_BUDGET.md).
The request declares an improvement hurdle, anticipated reduction, conservative
paired block-mean SD, complete candidate family, block duration and time budget.
Normal-model alpha and failure budgets cover both local and zero comparisons for
every candidate; all three noise scenarios remain. The workbench and verifiable
CLI export separate assumptions from results and create no enrolled experiment.
Actual block dependence, variance provenance, bootstrap power, untouched data,
host qualification and execution validation remain open. This closes the planning
interface gap without treating an administrative observation floor as power.

## Bind planning assumptions to the frozen study

Stages 2/3/6/7 now include a [design-to-specification review](DESIGN_SPECIFICATION_REVIEW.md).
A saved CSV forecast or challenger protocol is reverified and compared with the
planner's candidate family, controls, metric, horizon, interval request, block
length, hurdle, alpha and exact calendar. Matching settings, conditional budget
shortfalls and mismatches remain distinct; no rows are scored and no settings are
repaired. This closes the planning handoff gap, not empirical qualification.
Actual coverage, dependence, variance, untouched evaluation and host/execution
evidence remain open. Historical studies retain their original execution rules.

## Restore the planning handoff after restart

Stages 2/3/7 now include [verified download restoration](VERIFIED_DESIGN_RESTORE.md).
The workbench reopens design and specification-review JSON only after current
calculation and method checks; reviews additionally bind their original saved
protocol and source files. Rejected uploads never populate inputs, delayed
responses cannot attach to edited designs or another study, and no source files
are changed. Actual process-restart browser checks demonstrate this local
lifecycle. They do not qualify the unattended acquisition host, establish file
creation time or replace the stage 4 execution evidence requirement.

## Check the inference engine under known truths

Stages 3/6/7 now include [synthetic bootstrap operating characteristics](BOOTSTRAP_OPERATING_CHARACTERISTICS.md).
The unchanged benchmark screen is exercised across twelve fixed null/alternative,
independent/persistent-target and block-size cells. Every trial, no-interval status,
pointwise Monte Carlo interval and source hash remains. Persistent zero-edge
simulations produce 11–25 false positive benchmark gates per 100 trials; the
20-block scenario still has only 80/100 observed joint coverage. No block is
selected or qualified. This exposes assumption sensitivity without changing the
original engine, validating market power or closing execution/host evidence gates.

## Share a complete forecast calculation without private path bindings

Stages 2/3/7 now include [portable supplied-forecast replay packets](PORTABLE_FORECAST_REPLAY.md).
Export re-verifies completed metrics and both controls, copies exact input bytes
and omits original workspace bindings and question context. Recipient replay uses
private temporary paths and compares every expected calculation, without creating
a new study or independent replication. Larger comparison-family members cannot
be exported alone. The explicit synthetic packet works from a clean checkout;
source data inside real packets remain private unless intentionally shared.
This closes a reproducibility handoff gap, not the target-execution, qualified-host
or untouched-evaluation evidence gates.

## Separate decision commitments from measurement admission

Stages 2/3/6 now include a [local policy trial journal](COST_GATE_TRIAL_JOURNAL.md).
A reviewed contract fixes five policies and five contrasts; decision-only intake
commits actions on a complete calendar before the scorer opens later measurements.
The original pinned identity prevents replacement by reindexed local edits.
Missing labels preserve decisions and withhold affected full-calendar means.
A portable result and the read-only workbench demonstration replay both complete
and missing synthetic cases against the same journal. No market finding is added.

This is an offline batch contract, not an authenticated per-event recording or
future enrollment. The finite UTC window, frozen model/training lineage, witnessed
timing/source acquisition, execution calibration and dependence/uncertainty design
remain unmet. It advances the controlled workflow without closing stages 4/5 or
reusing inspected campaign outcomes as a new test.

## Interpret paired missingness without inventing absolute outcomes

Stages 3/6/7 now include a [paired missingness audit](PAIRED_MISSINGNESS_AUDIT.md)
for verified local policy trials. It retains all five contrasts and the complete
calendar, distinguishes conditional same-action cancellation from unresolved
paired differences, and reports the algebraic unresolved average needed to reach
zero. Unknown absolute utilities, original coverage flags and strict source means
remain unchanged. The synthetic workbench example demonstrates why a conditional
relative comparison can be available while absolute profitability stays unknown.

Cancellation requires an explicit finite common-utility completion under the
shared quoted execution rules; equal intents do not establish equal real fills or
make inadequate depth executable. Tipping values are not estimates or confidence
bounds. This is a descriptive research interpretation step, not source recovery,
authenticated registration, inference, stage 4 execution calibration or stage 5
host qualification. No old study or hypothesis conclusion is changed.

## Derive journal forecasts from frozen model artifacts

Stages 2/3/6 now include a [frozen-model prediction workflow](FROZEN_PRELABEL_MODELS.md).
It fits fixed ridge models to declared pre-cutoff training labels, verifies their
original model pin before admitting evaluation features, and derives a full
five-policy journal without evaluation targets. The local-only model and the
augmented model share training targets and local inputs; only the candidate adds
leader momentum. Exact rational coefficients and fixed physical feature scales
make refitting reproducible. An origin pin binds model, features and journal.
Later measurements enter the unchanged scorer without refitting or selecting a
policy; verification after relocation checks both origin and scored result.

The workbench example is entirely invented. No actual feature extractor, source
clock authentication, witnessed model publication or online delivery is supplied.
Declared cutoffs and embargoes constrain these local inputs but cannot prove
chronology or an unseen holdout. Original-source model/feature timing, prospective
enrollment, dependence planning, target execution evidence and qualified capture
remain required; no existing conclusion, registered study or model is changed.

## Check model features against original quote records

Stages 2/3/7 now include an [original-source feature calculation](SOURCE_MODEL_FEATURES.md)
on all three exact closed-campaign archives. Fixed one-second local/leader
momentum and OKX top-book imbalance retain all 390 opportunities, with strict
predeadline source admission, callback/admission freshness, session checks and
raw-line/normalized-position witnesses. Source CI reproduces the published packet
from original archives with network disabled; derived verification separately
checks arithmetic and internal witness consistency.

All 390 feature rows are available under this new unregistered recipe. This is
not new model performance, an independent sample, actual execution or future
validation. Feature-completion and forecast-delivery timestamps were never
recorded and remain null. The packet deliberately fails the model runner's ready
feature schema, so source admission is not relabeled as computation or delivery.
Witnessed timing and source qualification, future enrollment, untouched scoring,
target execution evidence and a qualified host remain open; stages 4/5 are not
closed and the existing campaign verdict is unchanged.

The same work also fixes a workbench response-lock race exposed by CI. Chart
computation remains serialized, but the shared computation lock is released
before completed success/error responses are written to the client. Deterministic
blocked-response tests preserve genuine concurrent-computation rejection while
preventing a completed request from causing a spurious busy response.

## Observe computation without backfilling historical clocks

Stages 2/5/7 now include [current-process timing instrumentation](OBSERVED_COMPUTE_TIMING.md)
and a bounded offline rehearsal. A monotonic-clock recorder wraps feature
arithmetic, both frozen synthetic-model predictions and per-intent flush/fsync;
acknowledgements are observed after fsync returns. All 390 cycles, sequence/hash
links, stage timestamps, setup phases and overruns remain in a portable receipt.
The published run recorded 16 cycles over an illustrative 1 ms budget; no faster
run or budget is selected to pass. CI verifies recorded arithmetic and runs a
separate rehearsal without performance thresholds.

This is not original writer time, source acquisition latency, live feature or
consumer delivery, independent clock authentication or qualified collection.
Historical delivery fields remain null and original source packets unchanged.
The recorder is reusable for future qualified callbacks, but a live adapter,
common witnessed clocks, model publication, consumer receipts, prospective design,
untouched evaluation and target execution evidence remain necessary. Stage 5 and
stage 4 remain open; no host, research candidate or deployment is promoted.

## Preserve interrupted compute attempts before considering restart

Stages 2/5/7 now include a [read-only prefix auditor and process-death rehearsal](COMPUTE_JOURNAL_RECOVERY.md).
All five fixed cases are retained: before commit, a deliberately torn write,
a full intent without its acknowledgement, complete logs without a final
receipt, and a clean control. The controller terminates only its own paused
writers; fresh readers leave every journal unchanged. Source/model arithmetic,
sequence/hash links and clock order are verified without producer restart or
acknowledgement repair. Unknown acknowledgements remain unknown.

This is local process-lifecycle evidence, not hardware power-loss durability,
exchange recovery or qualified unattended collection. The synthetic model and
retained inputs supply no new market observations, independent replication or
strategy promotion. These stages remain partial until their outstanding source,
host and execution-evidence requirements are met.

## Fit a source-derived model without relabeling development as holdout

Stages 3/6/7 now include a [fixed retained-data ridge ablation](RETAINED_MODEL_ABLATION.md):
130 December 2 training rows, two frozen models and all 260 December 3–4
opportunities. Both zero and local-only controls, per-session errors, exact
coefficients and every prediction remain. Evaluation labels cannot reach the
fitter; perturbed evaluation labels leave model identity and forecasts unchanged.
The candidate's pooled MAE reduction versus local is 0.004538 bps, but December 3
deteriorates. The descriptive screen retains failure rather than hiding the
session behind a favorable pooled result.

All dates were inspected before the new recipe. The benchmark supplies no fresh
holdout, authenticated historical prediction, inference, new-policy P&L or
advancement permission. It closes the real-feature-to-fitted-model development
gap while leaving untouched evaluation, host qualification and target execution
validation open. Original campaign methods and verdicts remain unchanged.

## Distinguish fitted-feature comparisons from constant forecasts

Stages 3/6/7 now include [training-only mean and median controls](TRAINING_CONSTANT_CONTROLS.md)
for the retained model ablation. Both use December 2 labels only; every December
3–4 opportunity and parent forecast remains unchanged. Both fitted models beat
the constants descriptively in both windows, but the local-only MAE advantage on
December 3 remains. The supplement does not reverse the parent failure.

Exact empirical MSE identities separate squared mean error from centered error;
fixed constants correctly leave centered error unchanged. MAE/MSE disagreement
is explicit, without changing the primary metric to a favorable secondary one.
The control diagnostic was introduced after inspection, supplies no inference or
new market observations and authorizes no promotion. Untouched evaluation, target
execution calibration and qualified hosting remain open.

## Connect recent findings to the question-to-conclusion interface

Stages 2/3/7 now include an [eight-question scoped research library](SCOPED_RESEARCH_LIBRARY.md).
The primary question box composes the original five retained answers with the
source-derived development ablation, training constants and MAE/MSE disagreement.
Generic forecast-value wording requests the experiment scope instead of silently
returning an older or more favorable model's result. Canonical selections expose
controls, evidence dates, verified metrics, limitations and next action.

Single-answer HTML/JSON downloads and a portable eight-answer book reverify source
receipts and methods. Failed sources block their answer without falling back to
a different experiment. Original APIs, published reports, study code and verdicts
remain unchanged. This closes an interface/provenance gap; it does not create a
new study, qualify a host, collect fresh observations or close execution and
untouched-evaluation requirements.

## Expose source reuse across published research answers

Stages 2/6/7 now include a [bounded source-reuse index](RESEARCH_SOURCE_REUSE.md)
for six forecast-related answer scopes. Verified archive/member identities and
normalized target fingerprints collapse 18 answer-to-dataset links and 2,340 row
references to three source-local target datasets with 390 rows. The matrix retains
all roles, including 130 original December 2 evaluation labels later used as
batch-training dependencies in explicit development. Adaptive evaluation-stream
label use is separately classified and is not included in that batch-training
count. Repeated reports are not new
observations or replications.

Cost and readiness scopes remain explicitly unmapped, and new catalog scopes
cannot silently disappear. Matching fingerprints across different archives remain
unresolved aliases. The index does not comprehensively cover all original model
training data, campaigns, private stores or external work. Global selection
history is incomplete, independent replication/ESS remain unknown and no
cross-study inference, fresh holdout or promotion is supplied. Target execution
validation and qualified unattended collection remain open gates.

## Run a private model case through the existing engines

Stages 2/3/6/7 now include a [three-phase private model-case workflow](PRIVATE_MODEL_CASES.md).
The browser and CLI connect training-only fitting, explicit model-stage pinning,
decision-only feature intake, origin/journal pinning, later quoted measurements
and an audited descriptive conclusion. All five fixed policies and contrasts
remain; unknown utilities withhold affected means. Context text does not generate
or tune strategies. Saved cases can be explicitly reverified after restart.

Raw model/origin/measurement artifacts require a store outside the repository.
Interrupted transitions remain preserved and blocked, with no automatic retry,
repair or producer resume. Locally coherent hashes do not authenticate original
chronology, unseen evaluation or delivery clocks; original pins must be retained
independently. The synthetic example is a method check only, and supplied cases
remain unauthenticated/descriptive. No new market observations, formal conclusion,
advancement or deployment are authorized. Qualified hosting and target execution
validation remain open.

## Launch from the actual checkout without cwd or environment guesses

Stage 2 now includes a [standalone workbench launcher](START_WORKBENCH.md) that
locates its checkout, prefers the project `.venv`, pins the child working/import
directory and chooses the established private sibling store. Explicit relative
stores resolve against the caller's directory; existing stores are never moved.
A bounded `--check` reports interpreter/module presence and source import identity
without starting a server, creating the store or installing packages.

The launcher has been exercised from an unrelated directory through the actual
HTTP workbench and orderly Ctrl+C shutdown. It changes no frozen packaging or
study engine and supplies no acquisition, account action, host qualification or
research evidence. The default/private-case path is usable without a persistent
host; qualified collection and target execution validation remain open.

## Retain reuse warnings across private model cases

Stages 2/6/7 now include a [read-only private model-history audit](PRIVATE_MODEL_HISTORY.md).
Completed cases must pass their full existing verifier before normalized
measurement, training-label and forecast fingerprints are admitted. Renamed cases,
changed models and cropped declared calendars cannot silently appear as fresh
measurements. Unfinished and invalid attempts stay visible without being ranked
or promoted; unfinished numerical inputs are not opened.

The browser exposes an explicit snapshot and clears it after case activity. CLI
exports reverify against the original private store. At most 20 retained entries
are inspected, with no automatic truncation or deletion. Declared-clock matching
is not source authentication; other stores and deleted attempts remain outside
coverage. Global selection history, independent replication and effective sample
size remain unresolved. Qualified collection, untouched evaluation and target
execution validation remain open gates.

## Turn private case results into explicit conditional economics

Stages 2/3/7 now include a [fixed-decision economic audit](PRIVATE_CASE_ECONOMICS.md)
for caller-pinned completed model cases. It reconciles the original quote-based
utilities and all five paired contrasts before computing commission sensitivity
on the unchanged full calendar. Absolute cross-policy value and incremental value
versus local remain separate. Own-leg notionals, signed paired exposure differences,
zero-action controls and unknown active outcomes retain their accounting meaning.

The workbench and private CLI exports show every fixed fee scenario without
retuning actions or selecting an optimum. Completion pins are checked before
numerical admission, original case files are never changed, and exports reverify
from the source case. These are descriptive conditional means, not calibrated
fills, statistical evidence or clearance. Qualified collection, untouched
measurement, dependence/uncertainty design and target execution validation remain
required before a formal empirical advancement decision.

## Plan uncertainty before private measurements are admitted

Stages 2/3/6/7 now include [optional premeasurement uncertainty plans](PLANNED_CASE_UNCERTAINTY.md).
The workbench and CLI freeze analysis settings and the complete original five-
comparison family only while the caller-pinned case awaits measurements. Plans
are separate immutable artifacts; incomplete planning remains blocked and no
retrospective plan is created for a completed or partially scored case.

The exploratory analysis preserves the full opportunity calendar, shares seeded
clock-block draws across comparisons and applies Bonferroni nominal family
allocation. Unknown family outcomes, too few blocks and degenerate support are
explicit. Partial intervals cannot produce a full-family positive screen, and
no interval grants formal-conclusion or promotion authority. Local stage pins
remain unauthenticated, dependence and coverage remain unverified, and synthetic
results remain method checks. Independent registration, fresh qualified evidence,
execution validation and an empirically justified inferential design remain open.

## Finish the private-case conclusion handoff

Stages 2/3/6/7 now include a [combined private decision memo](PRIVATE_CASE_DECISION.md).
One explicit action verifies the original completion pin, all five original-fee
comparisons, fixed-decision economics and an explicitly selected original
uncertainty plan. It reports a scoped conclusion and concrete research action,
separating absolute quoted value from incremental value versus local information.

Requested invalid evidence blocks the memo; unselected uncertainty is marked
NOT_SUPPLIED rather than silently treated as nonexistent. Incomplete means,
benchmark failures, insufficient uncertainty and exploratory positive screens
remain distinct. Synthetic inputs remain method checks. Private exports reverify
against original sources; no case, policy, fee, plan or historical verdict is
modified or selected to improve an outcome.

This completes the software handoff from a supported private experiment to a
readable conclusion and next action. It does not complete independent enrollment,
fresh qualified acquisition, global selection-history coverage, calibrated
inference or target execution validation. Those evidence requirements cannot be
closed by adding more report machinery, and formal advancement remains blocked.

## Test the delivered five-comparison engine against known truths

Stages 3/6/7 now include a [fixed operating-characteristics experiment](FIVE_CONTRAST_BOOTSTRAP_DIAGNOSTIC.md)
for the unchanged private-case bootstrap and actual memo screen. All 18 conditions
and 1,800 seeded trials are retained across global-null, partial-null and positive
truths, with shared policy shocks, persistence stress and every block size.
Trace-backed false-claim, detection and joint-coverage frequencies retain missing
interval denominators and pointwise Monte Carlo uncertainty.

The persistent global-null process produces 60/100 any-comparison false claims at
the shortest block. Even the 20-block configuration covers all five true means in
only 55/100 trials. Thus the floor and nominal family allocation do not establish
calibrated coverage; no block is selected or qualified. This closes a method-test
gap and supplies a concrete limitation, without changing source engines, case
plans or earlier verdicts. Fresh qualified acquisition, independent registration,
an empirically justified inferential design and target execution validation remain
open gates.

## Conditional inference and acquisition budgeting

Stages 3/6/7 now include [covariance-bound inference and evidence budgets](CONDITIONAL_COVARIANCE_BOUNDS.md).
An exact rational design calculation and outward-rounded intervals separate a
conditional finite-sample guarantee from unverified market assumptions. A fixed
12-condition, 1,200-trial synthetic experiment retains every scenario and records
both conservative coverage and the substantial data requirement. The illustrative
base design needs 16,200 opportunities, exceeding existing private-case limits;
those protocols are not enlarged or retrospectively reanalyzed.

The next substantive gates are independent justification of population bounds,
a feasible registered acquisition design, fresh qualified measurements and target
execution validation. Existing host deferral and account constraints remain;
method development does not satisfy those gates or authorize deployment.

## Extend observed execution evidence within its instrument scope

Stages 2/4/7 now include a [later observed cash-spot batch](OBSERVED_SPOT_REPEAT.md),
using the unchanged locally frozen three-attempt protocol. Six new filled orders
and 55 REST BBO snapshots reconcile to native cash/inventory changes. The 50 ms
same-order replay has one approximately 0.445 bps adverse price discrepancy, with
zero later quantity or native-fee mismatches. Both the earlier and later batches
and all six fixed delay assumptions remain; no optimal delay or tolerance is fitted.

Private export checks source copies, unique native identities across attempts,
continuous balances and local chronology. Public reproduction uses pinned
allowlisted observations and does not independently authenticate private records.
The workbench exposes the verified comparison without starting transactions.
This advances the spot engineering evidence, while target-perpetual execution,
qualified acquisition, independent enrollment and calibrated inference remain open.

## Diagnose execution discrepancies before changing assumptions

Stages 2/4/7 now include [exact native execution-error attribution](NATIVE_EXECUTION_ERROR_ATTRIBUTION.md)
for both retained spot batches. All twelve orders and six delay assumptions remain.
The earlier 50 ms raw fee mismatch is exactly explained by its changed fill-price
basis; the original counter stays unchanged. Quantity, price and fee cash effects
and the four fee components conserve BTC and USDT separately using rational
arithmetic. Missing predictions withhold the full affected total.

This supports a concrete model-diagnosis step without fitting a new fee rate,
selecting a delay, rewriting a source result or treating accounting identities as
execution accuracy. It adds no observations and does not advance the hypothesis.
Target-perpetual evidence, qualified collection and justified inference remain
unestablished; the research decision remains DO_NOT_DEPLOY.

## Ground future cost assumptions in instrument-matched fee metadata

Stages 2/3/4/7 now include [recorded demo account fee quotes](OBSERVED_ACCOUNT_FEES.md).
A bounded GET-only capture retained account configuration, both target metadata
records and both fee profiles. The matched spot group reports 20 bps taker and
10 bps ordinary maker cost; the linear USDT perpetual group reports 5 and 2 bps.
Both per-fill quotes and all three same-venue equal-notional fee stencils remain.
Provider signs, rebates, unsupported groups and identity failures are explicit.

This is point-in-time planning evidence. It does not validate historical fees,
zero-fee promotions or production tiers, and no completed case is repriced. The
account still reported spot-only mode despite receiving a swap fee profile;
profile availability cannot close target execution readiness. The saved workbench
view is offline and never refreshes the account or places orders. Qualified
collection, independent registration and target execution remain open.

## Consolidate the economic decision and finish the reviewer handoff

Stages 6/7 now include the [current research decision](CURRENT_RESEARCH_DECISION.md)
and a deterministic two-page PDF. Seven specified parent packages are verified
before the memo is regenerated. The synthesis keeps forecast accuracy, quote
economics, actual spot accounting, fee metadata and synthetic inference separate.
It preserves both the original inconclusive V1 result and later benchmark failure.

The workbench starts with this current decision and its four open empirical
gates. This completes the reviewer handoff for the specified evidence; additional
software does not substitute for qualified data, target execution validation,
justified inference or fresh frozen evaluation. Hosting remains deferred.

## Make the supported question workflow publicly reviewable

Stages 2/3/7 now include the [static public research workflow](PUBLIC_RESEARCH_WORKFLOW.md).
Reviewers select one of eight explicitly scoped questions and inspect the saved
conclusion, controls, full retained measurement table, limitations and sources.
The build verifies the parent packages; the browser checks pinned answer bytes
and rejects missing, corrupt, ambiguous or unsupported selections. It clears
stale answers during scope changes. The complete V1 site and existing non-home
URLs remain available.

The existing Pages pipeline builds and verifies the complete allowlisted site
before deployment. This provides a public demonstration without a collection
server, account credentials, new market observations or experimental enrollment.
The four empirical advancement gates and DO_NOT_DEPLOY remain unchanged.

## Researcher workflow and conditional private-case inference

The [researcher workflow](RESEARCHER_WORKFLOW.md) makes new supported experiments
the working goal; the public questions remain examples of retained findings.
Stages 3/6 now include [premeasurement covariance plans](PRIVATE_CASE_COVARIANCE.md)
in the local workbench. An immutable sidecar binds the original decision pin,
model, journal, calendar, five comparisons and method hashes before measurement
intake. All variance stresses, exact paired means, outward-rounded endpoints and
the original ex-ante budget remain. Unknown utility withholds the entire family.

This connects the existing conditional theorem to staged cases while preserving
the bootstrap plans and original descriptive verdicts. Population bounds and
independent plan selection remain unqualified. The illustrative 16,200-point
requirement still exceeds the 1,000-row case cap; no evaluation is extended to
obtain a favorable outcome. Qualified evidence and execution remain open gates.


### Retained-model training sensitivity

Stages 3/6/7 now include a [fixed training-deletion diagnosis](TRAINING_STABILITY.md).
The original fit is reproduced exactly, then five contiguous 26-row deletions
refit both models on identical retained rows. Every fit uses the same complete
260-row evaluation calendar. All five pooled gains stay positive (0.004427 to
0.006089 bps of MAE reduction), while every fit still deteriorates in the first
evaluation session. All six fits, both sessions, exact coefficients and 1,560
reused prediction rows are retained. No omission is selected, no independent
replication or significance is inferred, and the original failed per-session
screen and DO_NOT_DEPLOY decision remain. This is an actual controlled diagnosis
of a candidate explanation, not another saved answer scope or a new holdout.


## V2 causal OFI and microprice milestone

Stages 3/6 now include a [strict-before L1 feature adapter](CAUSAL_MICROSTRUCTURE_FEATURES.md).
It reuses the original normalized source path, keeps the boundary predecessor and
every observed window update, and computes exact OFI, normalized OFI, microprice,
spread, momentum and imbalance. Snapshot and window availability remain separate
per venue. The retained 390-opportunity coverage check uses 255,130 existing quote
witnesses; it is not fresh data, forecast performance or maker profitability.

The original archive replay is separately enforced in CI. Derived quote/witness
verification, malformed and missing input tests, strict timestamp boundaries,
connection changes, unit declarations and budgets are explicit. The workbench
provides a verified read-only report. Original inclusive-time helpers, registered
studies, models and no-deploy verdicts remain unchanged. Fresh acquisition, target
execution and inferential qualification remain independent empirical gates.


## V2 development forecast feature ablation

Stages 3/6/7 now include the [fixed OFI/microprice ablation](MICROSTRUCTURE_FORECAST_ABLATION.md).
Eleven ridge models, three constants, nineteen feature contrasts and thirty-three
model/constant contrasts share the original 130-row training and 260-row
evaluation calendars. Intermediate cross controls separate local feature
changes from additional Binance features. Existing retained-model coefficients
and predictions reproduce exactly. No parameter, scale or horizon search occurs.

None of the nine added-feature variants improves its original family baseline
in both sessions; all nine pooled MAEs are also higher. All beat the simple
constant controls, which does not clear the stronger incremental comparison.
Microprice-only changes are near-neutral under the fixed physical scaling and
ridge penalty. These are inspected development recordings, not fresh evidence
or a general rejection of either feature. All variants and MSE results remain,
with no selection, inference, advancement, account action or deployment.


## V2 training-only feature standardization

The [controlled standardization follow-up](TRAINING_ONLY_STANDARDIZATION.md)
retains all eleven fixed-scale models and adds eleven counterparts, with shared
December 2 feature means and population variances. The original three controls,
training/evaluation calendars and sum-loss ridge parameter remain. Exact rational
variance-weighted normal equations reproduce conventional z-score ridge;
independent NumPy fits, leakage tests and offline source replay verify the result.

None of eleven counterparts improves its fixed version in both sessions; none
of nine enriched variants clears the joint feature screen. Simple standardized
baselines improve pooled error but worsen the first session. This separates a
regularization effect from incremental OFI/microprice information. All variants,
58 feature/scaling contrasts, 66 constant contrasts and MSE results remain. No
normalization is selected; these inspected development recordings do not supply
independent inference, fresh evaluation, execution utility or promotion.


## V2 normalized L2 reconstruction foundation

The [offline normalized L2 path](NORMALIZED_L2_REPLAY.md) adds the next book-data
prerequisite without changing the L1 collector or any empirical verdict. Atomic
absolute-size updates, strict-before current views, exact top-N imbalance,
sequence-gap invalidation, reconnect recovery and bounded duplicate handling are
covered by known-truth and independent 500-update reference tests. An eight-record
synthetic CI demonstration retains three failures and snapshot recovery.

This completes normalized reconstruction mechanics only. Native Binance/OKX wire
decoders, snapshot bridging, checksums, contract conversion, actual L2 capture and
clock/host qualification remain. It supplies no new observations, queue positions,
fill calibration, economic result or promotion. Those source-admission gates must
precede adding L5/L10 features to the research program.


## V2 native OKX books admission

The [offline OKX books adapter](OKX_BOOKS_ADAPTER.md) adds a reviewed native
contract for BTC-USDT-SWAP. Captured instrument terms control exact contract-to-BTC
conversion and tick/lot checks. Native sequence links, maintenance resets,
heartbeats and duplicate frames are retained; separate reconstruction tokens
preserve the core invariant without hiding native resets. Empty continuity
messages do not refresh quote age. The reviewed books checksum is deprecated
and zero, so no obsolete CRC check is presented as integrity evidence.

Known-truth and independent 300-update native tests supplement the normalized
book tests. A twelve-record offline CI demo keeps every failure and recovery.
This is software admission, not a live receiver or new empirical study. Native
Binance bridging, original captures, book comparisons, clock/host qualification
and execution evidence remain. No model, source campaign or deployment advances.


## V2 observed OKX original-spool interoperability

The [source-backed OKX probes](OBSERVED_OKX_BOOKS.md) now exercise the new native
adapter on retained public L2 input. Three bounded captures retain 230 original
records and replay all 223 book frames without native rejections. The first
source includes a service notice retiring port 8443; the current 443 profile and
its finite CLI proof are retained alongside it. Original metadata, source-line
IDs, controls, manifests and unavailable clock samples remain reproducible offline.

NTP diagnostics were unavailable in all six samples. No always-on host, UTC
accuracy, independent reference book, financial holdout or execution behavior is
qualified. These are inspected engineering probes, not additional research trials
or evidence for alpha. All financial findings remain unchanged. The native
Binance bridge remains blocked on verified contract access in this environment.


## V2 exact-state reference comparison

The [OKX reference diagnostic](OKX_REFERENCE_VALIDATION.md) compares independently
requested public REST snapshots against reconstructed WebSocket books. Six of ten
scheduled requests have unambiguous matching native IDs and exact price/quantity
agreement at depths 1/5/10/400 on both sides. Four unmatched IDs remain unassessed;
all slots, failures and depth results remain visible. Original inputs and offline
CI reproduction accompany tests for mismatches and ambiguity.

This is conditional engineering evidence for six states from one venue. It adds
no registered financial sessions, holdout or inference. Zero of two NTP diagnostics
were available. Native Binance contract access, host/clock qualification, fresh
research data and execution evidence remain gates before financial conclusions.


## V2 measured local L2 feature delivery

The [finite feature-delivery observer](L2_FEATURE_DELIVERY.md) connects admitted
OKX books to exact L1/L5/L10 imbalance and microprice, recording local computation
completion and consumer selection start/finish. The inspected ten-second probe
retains all 200 slots: six READY, 156 stale, 27 missed and 11 initially unavailable.
Fixed deadline/freshness rules, no-order fallback, original payloads and offline
reproduction prevent arithmetic availability from being mistaken for timely input.

These are measured local software timings, not NIC or one-way exchange latency.
No NTP diagnostics were available in two samples. Earlier preflight failures are
retained; bindings were made after inspection. No registered financial sessions,
new forecasts, maker fills, independent inference or deployment were added.
Native Binance admission, measured cross-venue delivery, qualified sustained
collection and fresh paired economic evidence remain gates.


## V2 exact feature-component performance

The [paired feature benchmark](L2_FEATURE_PERFORMANCE.md) addresses avoidable
full-depth fraction conversion and sorting found during profiling. A separate
optional Decimal-native implementation validates every level, then computes exact
L1/L5/L10 and microprice features using only the required top ten. All 90 retained
views match the unchanged reference exactly. Seven alternating-order rounds remain;
the recorded median batch speed ratio is 8.8041× for this component and runtime.

This is not an end-to-end or live speed claim. No timestamps were replaced with
counterfactual faster values, and the prior 6/200 READY result remains unchanged.
The observer, registered models and financial verdicts are unchanged. Live-path
selection, end-to-end paired delivery, native Binance admission, qualified fresh
data and execution calibration remain necessary before economic advancement.


## V2 fixed-limit paired end-to-end delivery

The [independent-worker comparison](PAIRED_FEATURE_DELIVERY.md) measures both paths
from common source receipt through queue admission, decoding, reconstruction,
features and consumer selection. Two predetermined legs reverse launch order;
frame dispatch alternates. The original 50 ms cadence, 5 ms lateness and 20 ms
freshness limits remain fixed. All 400 paired slots and 182 exact feature matches
remain: candidate READY 2, reference READY 0. Most slots are stale in both paths.

The candidate has lower observed receipt-to-feature medians in both legs, but
component acceleration does not qualify fast delivery. Retain research status;
do not advance this configuration. This is a short same-host software comparison,
not isolated-production causality or a financial result. Source phase, OS/CPU/IPC
contention and unavailable NTP diagnostics (0/4 samples) remain limitations. No
threshold was retuned, timestamp replaced or historical observer finding changed.
Qualified source cadence, native Binance admission, sustained collection and fresh
paired execution evidence remain gates toward the flagship economic question.


## V2 fixed-limit delivery timing diagnosis

The [original-tape diagnosis](DELIVERY_TIMING_DIAGNOSIS.md) separates receipt cadence,
source/calendar phase, producer fanout, dispatch-to-worker wait, decode/feature work
and selection lateness. It reconstructs every one of 400 source windows and 800
original decisions, with 364 packet stage records and exact cached-age identities.

Forty-two slots precede a book receipt; 185 have no fresh receipt in the complete
allowed window; two terminal windows remain unknown. Of 171 windows with a logged
receipt satisfying a necessary input condition, most selections had already started
when that fresh receipt arrived (169 reference, 162 candidate). This retrospective
bound is not an actual policy result or a hypothetical faster timestamp. Original
READY counts remain 0/400 and 2/400. No limit, schedule or feature value is retuned.

Observed worker waiting and selection lateness are retained. Pure IPC queue versus
OS run-queue delay cannot be identified from the available stamps; no fabricated
split or one-way network latency is reported. Keep research status and investigate
source/calendar compatibility in a separately specified causal scheduling study.
The diagnosis adds no new recording, economic outcome, inference or deployment.


## V2 fresh bounded-wait policy trial

The [fresh four-leg comparison](BOUNDED_QUOTE_WAITING.md) tests immediate polling
against waiting for an eligible completed quote, with the same fast computation
in both workers. The 50 ms calendar, 5 ms lateness and 20 ms freshness gates are
unchanged. Waiting stops at scheduled +4 ms; overrun computation or wakeups still
face the original actual-finish gate. The source covers the final legal deadline.

All four predeclared legs and 800 paired slots remain. Immediate READY is 123;
waiting READY is 144. Deadline misses increase from four to 150. The per-leg READY
differences are 0, 0, −1 and +22; all 359 computed states match exactly. Eligibility
checks are audited against their input prefix, not interpreted as successful
policy outcomes. There is no success-only retry, retrospective cap tuning or
hidden removal of stale, late or initially unavailable slots.

Keep research status. The pooled gain is concentrated in one leg and does not
qualify bounded waiting for production. Four short same-host runs leave source
phase and OS/IPC effects uncontrolled; NTP diagnostics are unavailable in all eight
samples. No financial holdout, statistical inference, maker fill or trading outcome
is added. The mixed deadline/readiness trade-off is preserved for future research
rather than converted into a post-hoc objective or promotion decision.

## V2 deadline diagnosis and reserve-aware waiting

The [deadline diagnosis and fresh three-policy trial](RESERVE_QUOTE_WAITING.md)
partitions the prior 150 misses without assigning an unsupported OS cause. A
2 ms await target was fixed from that development evidence, retaining immediate
and 4 ms controls, identical fast features and the original 50/5/20 ms limits.
Six new launch-balanced runs retain 1,200 common slots and 3,600 decisions.
Deadline misses are 13/197/16 for immediate/4 ms/2 ms; all three have 98 READY.
All 536 shared feature states match. The 2 ms candidate passes the predefined
descriptive miss screen against 4 ms in every leg, but adds no pooled READY over
immediate. Immediate remains the research reference, with both wait variants
unpromoted. New inbox call/return witnesses support a more precise interval audit;
this is not a pure OS-delay measurement, statistical or economic finding, or
qualified-host result. Stages requiring sustained capture and execution evidence
remain open.

## V2 causal phase calibration for immediate polling

The [fresh phase-calibration experiment](PHASE_IMMEDIATE_POLLING.md) addresses
source/calendar compatibility using only a separate warm-up prefix. The last 16
admitted receipt phases determine a circular medoid plus fixed 10 ms headroom;
all future calendar origins are frozen before evaluation. The unchanged fast
immediate worker runs against unshifted and fixed +25 ms controls on one common
stream. Six launch-balanced runs retain 1,200 shared 50 ms buckets and 3,600
decisions with the original 50/5/20 ms timing gates. Bucket timestamps differ by
policy; this is not an identical-time economic comparison.

READY is 256/190/543 for unshifted/fixed-shift/calibrated, with 7/10/4 misses.
All 717 shared feature states match. Calibration gains against unshifted in four
of six legs and loses one READY in each remaining leg; the predeclared descriptive
screen passes. Every slot, control, phase and original input remains reproducible
offline. Calibration is an experimental delivery option, with the unshifted
research reference retained. No production policy, statistical inference, host/UTC
qualification, financial holdout, forecast utility or execution economics advances.

## V2 longer-run phase stability

The [one-minute stability study](PHASE_STABILITY.md) freezes the same warm-up
phase through six continuous sixty-second runs. All 7,200 common buckets and
21,600 decisions remain, with original 50/5/20 ms gates. Separate unchanged-term
metadata renewal preserves the existing 30 s expiry without resetting book,
quote or phase state. All 18 renewal GETs and 54 worker applications are audited.

READY is 631/2,114/3,172 for unshifted/fixed-shift/calibrated, with 56/70/46
misses. Calibration leads both controls in every pooled time segment; first/last
calibrated READY is 510/540 per 1,200. All 3,711 shared states match. The fixed
descriptive persistence screen passes; maximum circular medoid displacement is
0.447025 ms and no segment medoid exceeds 10 ms headroom. No rephasing, retries
or outcome-driven extension occurs. A separate replay auditor preserves and
validates all periodic clock samples, correcting the frozen collector's two-row
post-capture assumption without rerunning or changing source data.

These remain short same-host engineering observations, with unavailable NTP at
all 24 samples. Bucket timestamps differ by policy. No stationarity inference,
qualified sustained host, forecast/economic result or production policy advances.

## V2 fresh sessions and planned reconnects

The [session/reconnect comparison](PHASE_RECONNECTS.md) keeps the warm-up phase
frozen through six new one-minute sessions with a preannounced +30 s cutover each.
All 7,200 buckets and 21,600 decisions continue, including gaps. All workers
invalidate old caches, retain retired queued frames and require a new connection's
full snapshot before post-cutover READY. Timing/metadata limits and phase controls
remain fixed. The capture and replay source hashes precede collection.

Calibrated post READY is 1,291/3,600 versus 529 unshifted and 864 fixed-shift.
The descriptive screens pass, but calibrated absolute coverage falls from 46.42%
to 35.86%, loses to unshifted in two sessions, and incurs more deadline misses.
Eleven initial post-reconnect snapshot features miss the original 20 ms age gate.
All 3,653 common feature values match; all admissions, failures, gaps and recovery
stages remain. No phase is retuned or automatically adapted. This is a planned,
preannounced cutover study without a concurrent no-reconnect arm; unannounced
outage handling, isolated causality, host/UTC qualification, inference and financial
value remain unestablished. No production policy is selected.


## V2 causal recalibration after reconnects

The [causal phase comparison](CAUSAL_PHASE_RECALIBRATION.md) runs six fresh
one-minute paired sessions. Both workers start at the same calibrated phase and
share all input, metadata and planned reconnects. One fixed two-second window
uses only new-connection native-admitted receipts; both workers validate its
proposal. Only the candidate can apply it, to original buckets beginning at least
250 ms after the parent freeze. Late/unsuccessful controls keep the old phase.
There are no retries, deleted gap slots or retrospectively changed decisions.

All 7,200 original buckets / 14,400 decisions remain, including outage, training,
activation lead and transition slots. The 5 ms start/finish, 20 ms receipt-age and
30 s metadata limits stay fixed. One phase transition changes its inter-poll
spacing within (0,100 ms); every bucket still has exactly one poll. Frozen and
candidate timestamps can differ after activation.

The full post half yields 1,564 versus 1,342 READY and 28 versus 56 misses.
Both prespecified descriptive screens pass, with READY gains in four sessions;
180 of the net 222 gain comes from session 2, which also has more misses. Two
sessions lose narrowly. All 3,650 common feature outputs match exactly, with no
noncommon computations. All 18 metadata renewals and 24 clock rows remain.
The source-bound publication and network-disabled CI replay preserve each
proposal, activation, fallback rule, connection gap and admission.

Three inherited narrative plan fields still describe the prior three-worker
study; the new explicit policy/design fields and pre-capture code define this
implemented two-worker comparison. The inconsistency is disclosed, with the
original captured plan/code unchanged. This is not a pristine standalone
preregistration. No production policy, qualified host, financial inference,
order submission or later roadmap stage is claimed. Keep both variants; future
unannounced-failure and cross-session testing needs a separately declared design.


## V2 fresh-batch replication of causal phase recalibration

The [three-batch replication](PHASE_REPLICATION.md) reuses the immutable causal
phase experiment across 18 new one-minute sessions and planned reconnects.
Every 50 ms bucket, 5 ms start/finish deadline, 20 ms receipt-age bound, 30 s
metadata expiry, calibration/activation rule and gap slot is preserved.
All 21,600 new buckets / 43,200 decisions remain, including all 10,800 full-post
slots per policy. The earlier six sessions stay a separate development reference.

Candidate post READY is 4,869 versus 4,565 frozen, with 117 versus 146 misses.
The pooled availability gain is positive, but **the predeclared three-batch
replication rule fails**: only two batches pass the original four-of-six-session
screen. Ten sessions win, five lose and three tie; one session supplies 202 of
the net 304 extra READY decisions. All three deadline screens pass separately.
Keep adaptation experimental and retain the frozen control; pooled gain is not
permission to override a failed consistency screen.

All 18 candidate activations are causal/timely. All 10,887 common feature outputs
match exactly, with zero noncommon computations. The report retains all 54
renewals, 72 clock rows, source/worker/admission/control records and per-batch
chronology. A standalone explicit parent plan precedes capture; nested original
plans/code, including their disclosed legacy prose, remain unchanged. The CLI
capture output and independent offline replay also match by hash.

These are consecutive same-host batches, not independent market regimes,
multi-day proof, unannounced outage handling, qualified clocks/host, economic
inference or production promotion. No financial holdout or account action is
claimed. Any new policy must use a separately declared experiment rather than
tuning these sessions.


## V2 retrospective concentration diagnosis

The [all-slot timing diagnosis](PHASE_GAIN_DIAGNOSIS.md) uses the bound original
18-session tapes without new captures, threshold sweeps or policy changes.
Every one of the 21,600 buckets / 43,200 decisions and all 10,800 post slots per
arm remains. Receipt admission, recorded feature completion, actual decision
start, finish age, depth and the unchanged deadline are reconciled per slot.

The two leading sessions supply 248 of 264 extra scheduled receipt-fresh
opportunities and 259 of the net 304 READY gain. In session 15 a roughly +13 ms
phase update moves a poll from just before the new receipt-phase medoid to the
original +10 ms headroom. Receipt-fresh scheduled slots rise 5→210 and READY
4→206 despite slightly slower update receipt-to-feature p95. Most other sessions
have little measured fresh-input headroom from changing phase.

The complete ordered account is +264 source opportunity, +228 completion gap,
−213 actual start-clock drift, +1 finish-age erosion, 0 depth and +24 deadline
qualification = +304. Completion/start effects largely cancel: late starts can
catch recorded completions while sometimes remaining inside the same 5 ms gate.
The accounting is order-dependent and observational, not an independent causal
effect or executable retiming backtest. No receipt is substituted for real feature
completion. Work/queue/scheduling residuals, missing ages, snapshot latency and
all gap/calibration/lead slots are exposed rather than deleted.

The failed original three-batch consistency result remains failed. Keep the
frozen control and adaptation experimental; a new condition-dependent rule needs
a separately frozen fresh-data test. Software receive timestamps cannot locate
phase changes within exchange batching, network transport or pre-callback
buffering/scheduling. No new inference, financial holdout, host qualification,
order or production promotion is claimed. CI reproduces the bound diagnosis with
networking disabled and checks every stage, age and delay identity.


## V2 fresh prediction of phase-alignment gains

The [receipt-alignment prediction test](PHASE_ALIGNMENT_PREDICTION.md) freezes a
receipt-only forecast before three fresh six-session batches. It compares the
forecast's full-post incremental READY error against a fixed zero-gain baseline,
with rank/sign agreement and each batch reported separately. It uses only the
original proposal's two-second new-connection calibration prefix and unchanged
poll phases. No measured feature completion, later receipt, READY outcome or
realized activation success enters a prediction. Per-session forecasts are
reconstructed offline from their causal prefixes, not claimed as live-written
predictions or externally timestamped preregistration.

The original workers and capture are reused without changes. All 21,600 fresh
buckets / 43,200 decisions and all 10,800 post slots per arm remain, including
outage, snapshot, calibration, activation lead, transition, misses and fallback.
The 50 ms grid, 5 ms start/finish deadline, 20 ms receipt-age bound, 30 s metadata
expiry and original calibration/headroom/activation rules stay fixed. Actual
READY is validated by the original full offline worker replay, separately from
receipt-fresh input opportunity. CI reproduces the new source-bound report with
network access disabled.

Predictive support requires lower READY MAE than zero both pooled and in every
batch, positive rank agreement/variation, and complete/equivalent data and
forecasts in all eighteen sessions. Missing data or invariant ranks remain
inconclusive; an unsuccessful test is retained without tuning or rerunning the
fresh sessions. The published report contains the measured result and all errors.
Neither a passing prediction screen nor new pooled READY gain overrides the
previous failed replication or selects a production policy. These are dependent
same-host engineering observations, with no financial holdout, economic return,
host/clock qualification, account action or deployment claim.

Recorded outcome: **INCONCLUSIVE_INCOMPLETE**. Only nine sessions completed;
OKX upgrade notice 64008 terminated the next session and later handshakes failed.
All 5,400 unobserved post slots per arm remain. The original wrapper's early-end
envelope obstruction remains blocked and explicitly disclosed. Post-capture
failure-aware accounting reuses unchanged leaf validators and preserves missing
suffixes; no available-case score, retry, threshold change or positive predictive
claim replaces the frozen primary screen.


## V2 transport-aware fresh prediction test

The [bounded recovery study](TRANSPORT_PHASE_PREDICTION.md) routes observed OKX
64008 notices outside book admission, invalidates the cache, requires a new
physical connection/snapshot, and records bounded handshake attempts with safe
HTTP status and retry timing. Authorization denials are not retried or bypassed.
Both workers receive the same controls; clock/freshness gates, original buckets,
calibration rule and activation lead remain fixed. Recovery does not add a fit,
extend an interval, replace a session or omit any gap slot.

A separately committed corrected protocol attempts eighteen fresh sessions once,
using the unchanged receipt-only predictor and the same all-batch scoring rule.
Report every original slot, unavailable forecast, actual deadline miss and
physical-generation transition. Distinguish synthetic handler regressions from
live observed recovery counts and from the predictive endpoint. The report is
source-bound and reproduced offline in CI.

The initial engineering build is retained as a blind mechanical abort, including
raw files and original source; no model/READY outcome was used to stop it. Its
reserved-connection retirement bug has an explicit regression test. It is not
pooled into the corrected endpoint or assigned an empirical performance claim.
The prior incomplete prediction trial and failed replication remain unchanged.
A favorable engineering score would still not qualify a host, establish market
alpha, unlock a financial holdout or promote recalibration to production.

Measured corrected endpoint: all eighteen sessions complete; fixed forecast MAE
11.955 slots versus 67.889 for zero, rank agreement 0.784, with MAE improvement
in every fixed batch. The descriptive predictive screen passes. Post READY is
3,644→4,838 across all 10,800 slots per arm. Deadline consistency still fails:
batch 0 misses 40→44, although pooled misses are 107→102. All 36 handshakes
succeed with no retries or live upgrade notices; handler recovery is evidenced
by regressions, not a live failure event. Keep adaptation experimental.


## V2 batch-0 deadline diagnosis and guarded recalibration

The [source-bound diagnosis and fresh safety trial](../reports/phase_deadline_v1/README.md)
accounts for every old decision and every new three-arm bucket. All 40 frozen
and 44 unconditional batch-0 misses started beyond the unchanged 5 ms deadline;
none was a service-only overrun or within one bucket of activation. The +4 net
excess concentrates in sessions 2 and 5, with offsets elsewhere. Measured wire
and validation overlap explains some exposure; remaining wait cannot distinguish
queue, loop, journal and OS scheduling. Phase retiming is not established as a
causal explanation.

A pre-capture commit freezes eighteen once-only fresh sessions with frozen,
unconditional and guarded arms. Guarded requires the unchanged prefix forecast
to be positive, then schedules one future-only rollback after the first observed
post-activation deadline miss. Original 50 ms buckets, 5/20 ms gates, 30 s metadata
expiry, original medoid fit and >=250 ms lead remain fixed. All gap and rollback
slots remain; all six launch/dispatch permutations balance three-worker load.

All eighteen sessions complete. Guarded activates and rolls back in five.
READY gains versus frozen are +6, +63 and +168 by batch, but miss counts are
55/38/42 versus frozen 57/35/38 and unconditional 24/51/55. The deadline
conjunction fails in every batch. One pre-cutover frame is computed by only two
workers; all 10,933 common computations match. That retained discrepancy blocks
the strict equivalence gate, so the screen is inconclusive, not a safer-policy
success. No resampling, replacement sessions, financial inference or promotion.

Next gate: resolve the shared-input cutover boundary in a separately frozen
engineering protocol, with an explicit receipt-versus-processing admission
rule and mandatory retirement tests before another finite fresh comparison.
Investigate measured control/loop wait without relaxing timing. Do not keep
adding adaptive heuristics or collecting until a favorable result appears.


## V2 FIFO stream cutover and guarded-policy retest

The [cutover retest](../reports/phase_cutover_v1/README.md) separates fixed-time
decision eligibility from shared FIFO physical-generation retirement. Scheduled
cutover clears the decision cache immediately, while queued stream frames drain
in their original order. A late old-generation computation is retained for
parity and cannot populate that cache. Post-boundary READY needs a physically
connected post-era generation and snapshot. Initial recovery controls use source
availability time for retirement classification, independent of worker lag.

The exact historical frame-321 regression now computes identically under all
three recorded schedules, with late computation barred from decisions. A local
pre-capture commit freezes eighteen new once-only sessions, the same three arms,
same predictor and guarded policy, same scoring conjunction and fixed timing.
All eighteen sessions complete: 10,912 common computed frames match exactly,
noncommon frames are zero, and each arm records one ineligible drain computation.
All 21,600 buckets / 64,800 decisions and every gap remain. No earlier endpoint
is rewritten or pooled with this retest.

The policy endpoint remains INCONCLUSIVE: batch 0 has no guarded activation;
batch 1 alone meets the observed conjunction, and batch 2 has more guarded
misses than either control. Pooled post READY is frozen 4,231 / unconditional
4,737 / guarded 4,475; misses are 84 / 75 / 81. Pooled improvement cannot replace
the frozen every-batch criteria. No additional sessions, gate changes, production
promotion or financial-alpha conclusion follow from this result.

Next gate: explain the unchanged forecast's zero/negative activation decisions
from causal prefix geometry, with all eighteen sessions included. Define any
new eligibility study prospectively; keep the repaired boundary, complete bucket
budget and existing controls fixed. Missing excitation is a research limitation,
not permission to collect until the policy activates or rename abstentions as
support.


## V2 retrospective prefix-eligibility diagnosis

The [source-bound diagnosis](../reports/phase_eligibility_v1/README.md) replays
the published FIFO endpoint and independently decomposes the unchanged receipt
forecast with integer hit masks and rational rate/horizon factors. It accepts
only the original causal proposal prefix and schedule; outcomes and actual
activation are attached afterwards as descriptive references. Every original
session, receipt selection and all 21,600 buckets / 64,800 decisions remain.

All eighteen prefixes are available and all proposed phase shifts are nonzero.
Fourteen zero forecasts have exactly identical old/new freshness masks: five
are saturated, nine are partial plateaus. There is no gain/loss cancellation in
these observed zeros. Sessions 3/11 lose two/one hits; sessions 6/12 gain net
ten/fourteen. All rate factors and activation horizons are positive; no rate cap
engages. Thus missing excitation comes from unchanged binary receipt geometry,
not absent quotes or a zero multiplier. The medoid-plus-headroom rule does not
optimize incremental hit count and can move along a plateau or lose outliers.

This is retrospective mechanism accounting, not independent replication,
statistical inference, financial alpha or a new eligibility rule. The original
policy endpoint stays INCONCLUSIVE. Keep the positive gate frozen; no replacement
sessions, lowered threshold or successful-subset score is introduced.

Next gate: before any replacement proxy is tested, define its decision target,
input availability, fixed attempt budget and complete-slot comparison
prospectively. Select windows independently of the forecast and observed READY;
an unexcited batch remains inconclusive. A replacement proxy must improve actual
execution decisions, not only receipt geometry. Stop phase-heuristic tuning when
these data cannot establish that value, and retain the repaired frozen observer
as the research control.


## V2 prospective execution-aware eligibility definition

The [prospective definition](../reports/execution_eligibility_protocol_v1/README.md)
freezes the question and a timing-aware proxy before any new collection. The
repaired frozen observer remains baseline; unconditional recalibration and the
unchanged receipt guard stay as controls. A fourth execution-aware arm uses its
own original two-second prefix's feature completion lags, required-depth state
and all forty scheduled poll costs. A fixed uniform cross-product tests completion
before projected start, 5 ms start/finish deadlines and 20 ms age at finish.
Unknown inputs are unavailable rather than zero, and known depth/miss failures
stay in the denominator. The phase-invariance and independence assumptions are
explicit; this is not an observed counterfactual or a proven execution model.

The future budget is 24 once-only attempts in three fixed batches of eight,
covering all four-worker launch permutations with within-batch position balance.
All 28,800 buckets / 115,200 decisions and 14,400 post slots per arm remain,
including every outage and unavailable attempt. Precommitted UTC attempt slots
are independent of forecast/READY observations. Original decision timing,
metadata expiry, two-second fits, medoid, headroom and activation/rollback lead
remain fixed; no new calibration window or late activation is allowed.

The primary requires complete/equivalent audited records, excitation in every
batch, READY above frozen in every batch, and misses no greater than each of
three controls separately. Missing excitation is inconclusive; mechanical errors
block comparisons. No pooled score, successful subset, p-value or secondary
metric rescues failure. No empirical sample, financial holdout or production
permission is created by this definition.

Next gate: implement a separately versioned four-arm collector, immutable
prefix-packet export and independent exact replay, including cutoff censorship,
all-slot failures, balanced dispatch and watchdog/restart behavior. Qualify that
adapter without selecting on model outcomes, then commit runtime methods plus
host/start manifest and bundle digest before a market request. The protocol is
explicitly NOT CAPTURE READY until those blockers are resolved. Do not reuse
inspected historical outcomes as prospective evidence.


## V2 four-arm capture adapter and cutoff-safe replay

The [adapter qualification](../reports/four_arm_adapter_v1/README.md) implements
frozen, unconditional recalibration, receipt-guarded and execution-guarded
workers on the shared FIFO stream. All arms export and score their own prefix;
only the fourth arm uses the execution score to gate activation. The original
calendars, decision limits, two-second fit, original activation deadline and
first-miss future-only rollback remain fixed. Launch and dispatch use all 24
permutations, with the original six-session dither repeated without tuning.

Export keeps every selected frame and all 40 expected frozen-phase prefix polls.
Any evidence incomplete at cutoff is censored to unavailable, even if completed
by export time. Actual assembly and assessment finish must precede activation.
Independent replay validates native events before rebuilding the packet and
score; edited packets, scores, source bytes and clocks fail. Synthetic actual
worker-loop replay retains all 4,800 decisions and proves identical native
features across four arms. Failure tests preserve every missing slot.

A network-disabled-by-default single-attempt qualification entry point writes
its method manifest before capture and owns a 120-second Linux process-group
watchdog. No prospective cohort has started. Parent network/process and watchdog
qualification on the intended host, cohort admission/cancellation, and a separate
host/runtime/start-manifest freeze remain outstanding. Synthetic evidence does
not establish READY gains, live safety, financial alpha or promotion.


## V2 fresh adapter qualification and runtime/start preparation

The [fresh qualification report](../reports/four_arm_live_qualification_v1/README.md)
retains four once-only UTC engineering attempts in a balanced Latin block,
including every missed/canceled attempt: 19,200 observer decisions and 2,400
post slots per arm. All four attempts completed; 2,430 common native feature
computations matched across all four workers with no noncommon computations,
and all 16 live prefix packets replayed exactly. Source methods, the boot-scoped
host/runtime and all starts are committed before collection. No model sign, READY gain or activation
determines engineering qualification, and no replacement attempt is permitted.

The parent bounds the whole owned process group by each original slot's
120-second deadline, including actual startup lateness. An exclusive admission
journal refuses request replay on restart; an unsafe stop cancels remaining
slots. A separate no-network stalled-child test exercises the real 120-second
watchdog, recording actual trigger overshoot and group quiescence. These controls
do not relax the original decision limits, calibration or activation gates.

The [runtime/start freeze](FOUR_ARM_RUNTIME_FREEZE.md) binds source-bundle,
protocol, interpreter, lock and host identities in a **PREPARED_NOT_ARMED**
artifact. It leaves future UTC start, all 24 future slots and merged runtime
commit unset. Even a valid engineering result is specific to this ephemeral
boot; persistence and UTC synchronization are not attested. No prospective
study or production permission is created, and these inspected observations
cannot become a holdout.

Next gate: use the report's actual result, qualify the full cohort's admission,
durable-state and stop/cancellation behavior on the intended host, then bind
the merged runtime and a genuinely future immutable UTC start manifest before
any prospective request. A failed qualification remains a blocker; never rescue
it by selecting successful sessions, omitting gaps or widening timing limits.
