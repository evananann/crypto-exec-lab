# Quant research bot MVP

The product goal is **economic hypothesis → explicit protocol → checked evidence → scoped conclusion**. This first local version supports two bounded study families, new CSV ledgers and the completed V1 evidence. It is not a universal question-answering system or an autonomous strategy optimizer.

## Start the interface

From the repository, with Python 3.11–3.13 and the locked environment installed:

```bash
uv sync --frozen
uv run --frozen python -m research.bot serve
```

Open **http://127.0.0.1:3000** on the computer running the command. Select a family and evidence source, set the structured parameters, then **Prepare protocol → inspect contract → Run frozen study**. The page shows a plain-language answer, limitations, full calculations and a saved report. In CSV mode, **Load synthetic example** exercises the pipeline with clearly labeled invented observations.

This is a working local application, not an internet-hosted dashboard. A remote shell's loopback address is not automatically accessible from another computer. Stop with **Ctrl+C**. Restart the same command and retain `data/raw/research-bot/`; checked result URLs remain readable, and repeated requests for the same job reuse completed reports. The interface does not list prior private jobs: retain the report URL/job ID. Interrupted runs are preserved for inspection, not silently retried or overwritten. A changed method or changed source requires a fresh protocol.

## Supported contracts

| Family | Required specification | Output | What it cannot establish |
| --- | --- | --- | --- |
| `forecast_information_value` | Primary loss `mae` or `mse`, decision-relative label horizon, common baseline/candidate calendar | Mean paired loss reduction, both MAE/MSE and zero-forecast control | Execution profitability; independently authenticated feature/training provenance; statistical significance |
| `execution_cost_feasibility` | Entry delay, decision-relative exit horizon, per-fill commissions, fixed base quantity, quote age, required mean surplus | Long/short quoted round trips, two-fill fees, per-opportunity ledger and mean entry-notional bps | Real fills, queue competition, extra slippage, funding/borrow, portfolio capacity or incremental Binance value |

The displayed structured contract defines the test. Intent recognition is deterministic keyword matching; it is not unrestricted language interpretation. Ambiguous forecast/profit questions and unsupported mechanisms return a specification or unsupported result. Check instrument, timestamps, units and estimand in the preview. Do not interpret a supported-family match as semantic verification of every claim in the question.

Published mode verifies and reuses the existing source-bound results. Forecasts retain all four fixed candidate lags on all valid dates, both metrics, controls and the blocked replication date. Cost mode retains all 24 original cells; it supports only the original delay/fee choices, 0.001 BTC, 1,000 ms horizon and 2,000 ms quote-age bound. It preserves original equal-day weighting. No new market observations, fitting or validation are claimed.

CSV mode computes a new **exploratory** descriptive study. Its forecast mean weights eligible opportunities equally; its cost mean weights independently evaluated quote opportunities equally. These differ from published cost equal-day weighting and must not be pooled. Thirty observations is an administrative reporting floor, not a power calculation. Optional exploratory clock-block intervals are available for supplied forecast ledgers only (below). No formal significance claim or automated deployment decision is produced.

## CLI and reproducible receipts

Preview a protocol before any outcome calculation:

```bash
uv run --frozen python -m research.bot prepare \
  --question 'Does Binance information improve an OKX forecast?' \
  --metric mae --horizon-ms 5000 --out data/raw/bot-contract
uv run --frozen python -m research.bot run \
  --protocol data/raw/bot-contract/protocol.json --out data/raw/bot-result
```

Or use `ask`, which writes the protocol before evaluating the evidence:

```bash
uv run --frozen python -m research.bot ask \
  --question 'Does taker execution survive commissions after a 50 ms entry delay?' \
  --horizon-ms 1000 --delay-ms 50 --fee-bps-per-fill 5 \
  --out data/raw/bot-cost
```

Every output directory must be fresh. A completed execution contains `protocol.json`, `started.json`, `result.json`, `report.md`, `report.html` and `checksums.json`. Checksums detect changed bytes; they are not signatures or independent preregistration. Preparing before evaluation does not prove that supplied data was unseen. CLI exits 2 for blocked, unsupported or missing-input requests; inconclusive completed research is a valid result, not an execution failure.

## Supply a new ledger

```bash
uv run --frozen python -m research.bot ask \
  --question 'Does the candidate improve a forecast over the local baseline?' \
  --source csv --metric mae --horizon-ms 5000 \
  --data research/bot/examples/synthetic_forecasts.csv \
  --metadata research/bot/examples/synthetic_forecasts.json \
  --out data/raw/bot-synthetic
```

Replace both files with your own compatible exports. Missing both produces `NEEDS_DATA`; supplying only one is rejected. Examples are **synthetic pipeline demonstrations, not empirical market findings**. Questions do not execute code, fetch URLs or fit models.

The exact ordered UTF-8 CSV headers are:

```text
opportunity_id,decision_time_ms,eligible,exclusion_reason,feature_cutoff_ms,baseline_prediction_bps,candidate_prediction_bps,target_bps
```

```text
opportunity_id,decision_time_ms,eligible,exclusion_reason,signal_time_ms,entry_quote_time_ms,entry_bid,entry_ask,entry_bid_size,entry_ask_size,exit_quote_time_ms,exit_bid,exit_ask,exit_bid_size,exit_ask_size,side
```

Each row must occur exactly once on the declared half-open calendar `[start_ms,end_ms)` with `grid_ms` spacing, in original order. No sorting, filling gaps or silently dropping unavailable rows. IDs must be unique. Use `eligible=0`, a reason and empty measurement cells to retain an unavailable opportunity. Any exclusion makes the overall conclusion coverage-inconclusive. Use `eligible=1` and an empty reason otherwise. All measurements must be finite. Quote prices are quote units per base asset; displayed sizes and requested quantity are base units. `side` is `buy` or `sell`.

Metadata uses the exact fields shown in the corresponding [forecast](../research/bot/examples/synthetic_forecasts.json) or [cost](../research/bot/examples/synthetic_quotes.json) example:

- `schema_version: 1`, matching `family`, explicit `instrument` and nonempty `limitations`.
- `evidence_kind`: `user_supplied` or `synthetic`. Clocks: `native_publisher_time_ms`, `declared_receive_time_ms` or `synthetic_time_ms`. Synthetic evidence and clocks must match.
- `calendar` with integer `start_ms`, `end_ms`, `grid_ms`; `data_end_ms` must cover every eligible target/exit.
- Forecasts: `model_training_end_ms` strictly before calendar start, matching `horizon_ms`; each feature cutoff must precede/equal its decision. Training/tuning purity remains a declaration, not independently audited raw provenance.
- Costs: `quantity_unit: "base_asset"`; no derivative contract-size conversion is inferred. Signal must be available by decision; entry quote must be available by decision+delay, exit quote by decision+horizon. Both quotes must satisfy age limits. Available sizes must cover the whole fixed quantity; otherwise that opportunity is unavailable, not a zero return or invented fill.

Spread is embedded by buying the ask/selling the bid. Commissions apply to both entry and exit notionals. They are not charged as an additional spread line item. Long and short cash arithmetic uses decimal calculations; summaries are floating-point bps. Opportunities are independent quote counterfactuals, not a portfolio with replenished inventory or depth.

## Privacy and operational scope

No credentials are needed. Uploads, questions and complete reports remain in the local run directory; protect that directory and do not commit private exports. The server binds loopback, rejects foreign browser origins, restricts served files and upload sizes, and serializes writes. It is not a multiuser hosting service. Maximum 100 prepared jobs per store; archive completed runs before choosing a fresh store. Never delete an interrupted run merely to force reuse.

The closed V1 study, its 184 frozen source bindings and scientific decision remain unchanged. MVP completion means two supported families work end to end with verifiable inputs and honest failure states. Broader economic questions require new study designs and independently validated adapters rather than increasingly confident wording.

## Optional paired uncertainty assessment

A positive point estimate alone does not establish a reliable improvement. In supplied-forecast mode, enable **Add an exploratory paired interval**, or freeze the following CLI settings before running:

```bash
uv run --frozen python -m research.bot ask \
  --question 'Does the candidate improve a forecast over the local baseline?' \
  --source csv --metric mae --horizon-ms 5000 \
  --data research/bot/examples/synthetic_forecasts.csv \
  --metadata research/bot/examples/synthetic_forecasts.json \
  --block-ms 5000 --replications 2000 --seed 42 --minimum-effect 0 \
  --out data/raw/bot-interval-demo
```

The short 40-row example deliberately returns `NOT_RUN_TOO_FEW_BLOCKS`: eight blocks cannot pass the 20-block administrative floor. It still produces descriptive metrics. Use your own complete, sufficiently long calendar to evaluate a real interval. Invented data never becomes market evidence by increasing its size.

The frozen protocol includes block duration, number of replications, seed, minimum effect and a hash of the interval implementation. Changing any of these requires a fresh protocol; old runs remain preserved. The interval is **opt-in**. Published evidence and cost studies reject interval requests rather than changing their existing analyses. The local HTTP `/prepare` body accepts an optional `inference` object with exactly `block_ms`, `replications`, `seed`, `minimum_effect`; omit it or use `null` for the original descriptive mode.

For each decision, the paired quantity is baseline loss minus candidate loss in the selected primary metric. Preserve the pairing and original clock order. Partition the complete calendar into equal, nonoverlapping blocks anchored at calendar start, then resample whole block means with replacement using the frozen seed. The report gives the mean, bootstrap standard error, two-sided 95% percentile interval, fixed hurdle and assumptions. Equal-length complete blocks preserve the opportunity-weighted mean. This is a fixed-clock-block percentile bootstrap, not an IID row bootstrap, stationary bootstrap or automatic dependence-length estimator.

Required gates:

- Block duration must be at least the label horizon and an exact multiple of the calendar grid. The whole calendar must divide into complete blocks; no trimming a remainder or shrinking a block after seeing results.
- Every calendar opportunity must have an eligible paired outcome. Exclusions are retained and block inference instead of becoming zero returns or disappearing.
- At least 20 blocks are required. This is a minimum reporting rule, **not** proof of power, independence or interval coverage. Identical block means produce an explicit degenerate-data result, not a misleading zero-width interval.
- Replications must be 500–10,000; a two-million block-draw budget bounds runtime. No settings are chosen from evaluation losses.

If the entire interval exceeds the minimum effect, the result is `EXPLORATORY_POSITIVE_INCREMENT`. If it lies below the hurdle, it is `EXPLORATORY_BELOW_REQUIRED_INCREMENT`; an interval overlapping the hurdle is inconclusive. These concern **incremental forecast loss**, not absolute forecast quality or P&L. The zero forecast can still outperform both models. Required-effect units are **bps for MAE** and **bps² for MSE**, never a trading-return threshold.

Interpretation is conditional on approximate stationarity and a block long enough to capture dependence. Overlapping labels induce dependence; merely covering their horizon does not guarantee an adequate block. Choose duration using domain knowledge or separate training/pilot data, not whichever evaluation setting yields a positive result. Repeated questions, inspected data, model selection, multiple metrics and post-hoc threshold choices are not corrected by this interval. Declared training/feature timestamps remain unauthenticated. No result becomes a formal preregistered conclusion or deployment clearance; `formal_conclusion_authorized` and `deployment_authorized` stay false.

## Market data and the existing OKX connection

The demo API integration already exists. Its private order/fill accounting and the public cross-venue quote streams answer different questions. The bot now exposes both without submitting orders:

```bash
uv run --frozen python -m research.bot evidence
uv run --frozen python -m research.bot evidence --check-account --region eea
```

The first command verifies retained evidence, including the three-round-trip, six-fill cash-spot demo batch and the original historical forecast arithmetic. It makes no account request. The second additionally uses existing secure `OKX_DEMO_API_KEY`, `OKX_DEMO_API_SECRET`, `OKX_DEMO_PASSPHRASE` settings for a GET-only account-config authentication check; credentials and account identifiers are suppressed. This does not verify current trading permissions or submit/cancel orders. A successful connection does not establish a predictive edge. The local web interface has a **Check existing evidence** panel; that panel never authenticates to the account or exposes credentials.

### One-command historical market-data example

```bash
uv run --frozen python -m research.bot market-example --out data/raw/market-demo
uv run --frozen python -m research.bot market-verify --path data/raw/market-demo/run
```

This works offline from a fresh clone with the locked environment. The roughly 3 MB [checkpoint](../research/bot/examples/retained-native/README.md) contains sampled public quotes, timestamps, original line numbers and validity states. It contains no private account data. The sampling receipt must exactly match the original published source bindings; both NPZ file hashes and structured-array hashes are checked. The command reconstructs features and predictions using **all four original frozen models**, generates full-calendar CSVs plus metadata, passes them through the bot's ledger checks, and produces JSON/Markdown/HTML reports. `--samples-dir` can point to the exact original external checkpoint instead of the packaged copy.

This is **already-inspected historical evidence**. No fitting, new observations, inference upgrade, winner selection or fresh holdout claim is allowed in this mode. Its original finding remains: all four candidates worsen MAE and improve MSE relative to the local model, conditional on native clock alignment and retained common support. Missing opportunities remain in each ledger with compact mask indices; `native-features.npz` contains the full rejection-mask names and values. Original multi-gigabyte archives are not downloaded/replayed by this convenience command; use the original study procedure for that reconstruction. The checkpoint does not certify local receive-time causality.

### Train and evaluate directly from a sealed recording

```bash
uv run --frozen python -m research.bot market-prepare \
  --config /path/to/declared-market-config.json --out data/raw/market-contract
uv run --frozen python -m research.bot market-run \
  --protocol data/raw/market-contract/protocol.json --out data/raw/market-result
uv run --frozen python -m research.bot market-verify --path data/raw/market-result
```

Or use `market-study --config ... --out ...` to save the contract and run in one command. Start with the [configuration template](../research/bot/examples/market-spool-template.json); its paths and illustrative times must be replaced with the actual recording's declared clock calendars before evaluation. Times are **recorded writer monotonic milliseconds**, not UTC. For synthetic captures set `evidence_kind` to `synthetic`; synthetic source checksums do not make data empirical.

This adapter consumes the existing `research.continuous_capture` sealed spool format and original public before/after instrument responses. It reuses the existing source-linked `empirical_pipeline.load_session` reader and unit/identity checks. It requires one sealed fault-free session, no connection replacement, no per-connection receive/sequence regression, valid writer availability order, and metadata that brackets the capture. It never sorts timestamps, merges capture attempts, substitutes current contract specs or places trades. Decompression is bounded at two million records / 512 MB; raw-line and inventory sizes are bounded as well. Missing data, invalid metadata and insufficient training return a blocked report.

The training recipe is fixed: ridge λ=1 with an unpenalized intercept and training-only means/scales. The baseline uses local OKX lookback return and quoted spread; the candidate adds the declared lagged Binance return. Both use the same eligible training/test opportunities. No sweep, validation selection or outcome-based lag changes occur. A separate training-mean prediction control and the bot's zero-return control are retained.

At least 100 eligible training points are required as an administrative fitting floor, not a power claim. Training labels plus the declared embargo must end strictly before training end; evaluation starts after a further declared separation. Historical quotes before the evaluation start can legitimately supply past-looking features, but evaluation labels never enter fitting or normalization. Feature sampling is strictly before the query on the conservative recorded writer clock. Stale/missing quotes and target gaps become explicit unavailable calendar rows. Repeated inspections or an already-seen recording do not become a prospective holdout because a new contract was saved.

Outputs include models and training counts/rejections, source-line/byte-offset traces for features and targets, a generated evaluation ledger, source/method inventories and the bot report. `market-verify` checks saved bytes and current input/method bindings without fitting or placing orders; checksums are not signatures or independent authentication. Keep the complete run and original inputs at their recorded paths. Source or method changes require a fresh contract; interrupted output directories are preserved and never overwritten.

The optional `inference` object uses the paired clock-block settings documented above. Covering a label horizon alone does not prove an adequate block. Independent UTC accuracy, physical propagation latency, execution profitability, formal enrollment and deployment remain unestablished. A mechanically readable capture is not automatically eligible for the separate registered study. The closed V1 files and conclusions remain unchanged.

## Diagnose recording failures and prepare a declared study

A connected demo account does not imply that a recording is complete or usable. Diagnose the actual retained bytes before fitting:

```bash
uv run --frozen python -m research.bot recording-audit \
  --spool /path/to/original/spool --metadata /path/to/original/metadata \
  --out data/raw/recording-readiness
uv run --frozen python -m research.bot recording-verify --path data/raw/recording-readiness
```

The audit computes **no forecast returns, target labels, models, strategy outcomes or hypothesis conclusion**. It reports original-order clock and connection checks, safe counts, source/method hashes and strict-reader readiness. Read and decompression budgets apply before inherited verification. It does not sort, drop errors, repair timestamps, fetch replacement instrument metadata or retry a connection.

Blocking codes have explicit actions and an original file/line witness where available:

| Code | Meaning / required action |
| --- | --- |
| `TRANSPORT_ERROR`, `CAPTURE_FAULTS` | Preserve the failed attempt; investigate connectivity and collect a new separately declared session. Removing the error or selecting a convenient prefix is not a fix. |
| `METADATA_MISSING`, `METADATA_NOT_BRACKETING` | Recover the exact original before/after responses; if unavailable, recapture with contemporaneous metadata. Current specifications cannot qualify an old recording. |
| `RECEIVE_REGRESSION`, `WRITER_REGRESSION`, `INVALID_CLOCK` | Investigate recorder ordering/clock fields. Never sort or impute the original times. |
| `CONNECTION_REPLACED`, `WIRE_AFTER_CLOSE`, `SEQUENCE_REGRESSION` | Investigate connection lifecycle; this adapter does not stitch/reset streams. |
| `INTEGRITY_FAILURE`, `UNSEALED_RECORDING` | Restore original completed segment/manifest/status files if available; do not relabel an interrupted attempt as complete. |
| `READ_BUDGET_EXCEEDED` | Review the declared scope or bound; do not trim observations to obtain a passing result. |

A report can list several blockers. It does not promise an exhaustive diagnosis after corruption or a budget failure prevents further safe inspection. A successful diagnostic is only `READY_FOR_EXPLORATORY_PLANNING`, not scientific eligibility or independent source authentication. Unsealed/changing captures cannot produce a usable saved audit. `recording-audit` exits 2 for blockers; this is an expected diagnostic outcome and is tested without turning CI red. `recording-verify` checks saved bytes, unchanged inputs and method bindings, not the truth of venue observations.

After a successful audit, supply an explicit relative-window recipe:

```bash
uv run --frozen python -m research.bot recording-plan \
  --audit data/raw/recording-readiness \
  --recipe research/bot/examples/recording-recipe.json --out data/raw/recording-plan
uv run --frozen python -m research.bot market-prepare \
  --config data/raw/recording-plan/market-config.json --out data/raw/recording-study-contract
uv run --frozen python -m research.bot market-run \
  --protocol data/raw/recording-study-contract/protocol.json --out data/raw/recording-study
```

The [example recipe](../research/bot/examples/recording-recipe.json) fixes one-second opportunities, five-second labels, a 100 ms leader lag, training offsets 10–190 seconds, evaluation offsets 200–330 seconds, a five-second embargo, MAE and optional fixed five-second bootstrap blocks. It requires a recording extending past the final target. **These are illustrative exploratory settings, not calibrated research defaults or a power calculation.** Declare your recipe before viewing evaluation outcomes. Change `evidence_kind` to `synthetic` for invented captures.

The anchor is the first original writer timestamp rounded up to the declared grid, preserving its monotonic clock rather than inventing UTC. `recording-plan` converts the supplied offsets exactly; it never searches for an active window, adjusts a threshold, selects a winner or shortens the evaluation. It rejects coverage beyond the original common quote interval, impossible training floors, overlapping windows, stale/tampered audits and incompatible recipes. The planning receipt binds the source audit, recipe and resulting config with zero outcomes computed. Existing `market-prepare`/`market-run` still perform their full independent source and ledger checks.

A local recipe/hash is not independent preregistration, proof of unseen data, formal power, a qualified always-on host or a profitable trading decision. An ephemeral supervised capture can demonstrate the exploratory pipeline, but cannot certify long-term collection reliability or replace registered study requirements.

## Completed supervised pilot and archived replay

The [December 1 pilot memo](../reports/supervised_forecast_20261201/MEMO.md) demonstrates the complete path on one new six-minute public-feed recording. It used the fixed numeric windows and estimator source hashes saved before collection, one capture attempt, 170 eligible training points and all 130 declared evaluation points. The candidate reduced MAE relative to the local model, but the zero-return control beat both fitted models. **The decision is DO NOT DEPLOY.** The short conditional block interval does not establish a population advantage, and no trading P&L or execution edge was measured.

The exact source tape, original public instrument responses, capture plan, declared recipe, models, source-linked ledgers and reports are archived in the [GitHub Release](https://github.com/evananann/crypto-exec-lab/releases/tag/supervised-forecast-20261201-v1). This archive contains public market-data observations and no account credentials or private fill exports. It is separate from the already-published historical native-clock checkpoint and from the closed V1 registered study.

```bash
gh release download supervised-forecast-20261201-v1 \
  --repo evananann/crypto-exec-lab \
  --pattern supervised-public-capture-20261201.zip --dir data/raw/pilot-download
uv run --frozen python -m research.bot recording-reproduce \
  --archive data/raw/pilot-download/supervised-public-capture-20261201.zip \
  --out data/raw/pilot-reproduction
```

Replay verifies the published ZIP hash and exact member inventory, rejects traversal/symlinks/duplicates/oversized members, restores original bytes into a fresh directory, checks the captured estimator implementation hashes, reruns readiness and the unchanged timing recipe, refits on the original training split, and compares reproduced forecast metrics and the exploratory interval with published values. Numerical tolerance is the existing `1e-10` cross-platform publication tolerance; raw source hashes must match exactly. Use the publication's source revision if later estimator changes intentionally invalidate the freeze. No archive driver script is executed and no network or account request occurs during replay. It reproduces the same inspected pilot, not new observations or a fresh holdout.

Archive publishing uses the existing repository-worker pattern when a managed cloud connection authenticates to `api.github.com` but cannot authenticate to `uploads.github.com`. `research.bot.pilot_archive` stages the **exact already-published ZIP hash** as bounded unreferenced Git API blobs; these raw bytes never enter commit history. The manually dispatched `supervised-pilot-preservation.yml` worker uses its own repository-scoped token, verifies every part and archive member, uploads to the fixed existing pilot release without replacement, and downloads/read-checks the asset. The worker accepts no arbitrary release tag, destination or archive hash. No credentials are moved out of the worker. Its receipt establishes remote readback, not WORM storage or independent scientific validity.

## Benchmark decisions and finite daily replication

New forecast CLI and web runs require improvement against **both** the local
baseline and predicting zero. A weak local model cannot make a worse-than-zero
candidate look successful. The required improvement is frozen in the primary
metric's units: MAE bps or MSE bps². Complete coverage and observation floors apply
before interpreting a benchmark difference.

With intervals requested, both paired loss differences use the same fixed-clock
block resamples. Bonferroni-adjusted two-sided percentile intervals cover the
declared comparison family conditionally on the bootstrap approximation. For one
window, each interval has nominal 97.5% coverage (95% familywise for two). This is
exploratory inference: stationarity and sufficient block duration remain
assumptions. No setting or observed result authorizes deployment.

| Verdict | Meaning |
|---|---|
| `OBSERVED_BENCHMARK_FAILURE` | At least one observed primary-loss improvement fails the declared hurdle. |
| `INCONCLUSIVE_UNCERTAINTY` | Observed gains do not clear both adjusted intervals, or valid intervals are unavailable. |
| `FURTHER_RESEARCH_ONLY` | Both observed gains and adjusted lower bounds clear the hurdle on this window. |
| `INCONCLUSIVE_DATA_SCOPE` | Published/retained evidence remains retrospective; the new dual-control gate has not evaluated a new attached ledger. |

These new reports retain the original evaluation and its conclusion under
`evaluation/`; the top-level report makes the benchmark decision explicit. Legacy
protocols still use their original evaluators. The December 1 archive, its fitter,
source bindings, reproduction command and published results are unchanged.

A separate bounded runner freezes the unchanged six-minute acquisition and
train/test recipe before collecting new sessions on 2–10 different UTC dates:

```bash
uv run --frozen python -m research.bot.replication freeze \
  --recipe research/bot/examples/recording-recipe.json \
  --days 2026-12-02 2026-12-03 2026-12-04 \
  --out data/raw/daily-replication/plan.json
uv run --frozen python -m research.bot.replication capture \
  --plan data/raw/daily-replication/plan.json --root data/raw/daily-replication/sessions
uv run --frozen python -m research.bot.replication summarize \
  --plan data/raw/daily-replication/plan.json --root data/raw/daily-replication/sessions \
  --out data/raw/daily-replication/summary-01
```

The dates above illustrate this bounded campaign; choose future dates for a new
campaign. Capture accepts today's declared UTC day only. There is **one attempt
per slot**, reserved before network access. Restarting an interrupted slot does
not replace it. Use one process and one shared durable root per campaign; copies
of state on separate hosts do not coordinate reservations. Preserve the full plan,
sessions, raw spool and metadata. Summaries use fresh output directories and
verify original sources, recipe, methods, attempt dates and unique session IDs.
Original capture wall-clock witnesses must fall within their reserved attempt;
software clocks do not independently authenticate UTC or unseen observations.

For three days the frozen family contains six comparisons. Every declared day
must clear both adjusted intervals to produce
`CONSISTENT_FURTHER_RESEARCH_ONLY`. Missing, failed or interrupted days yield
`INCONCLUSIVE_INCOMPLETE_REPLICATION`. Outcomes are never filled with zeros,
sessions are never selected for favorable results, and points from separate days
are never pooled into an IID significance claim. Three short windows still do
not establish stability across market regimes or a trading edge. The December 1
pilot is development evidence and cannot fill a prospective slot.

This CLI is a bounded process, **not an installed scheduler or always-on service**.
A connected host must run it on each planned date. CI publishes an outcome-free
official-source metadata capability receipt; a successful receipt alone does not
qualify WebSockets, host continuity or market evidence. Unreachable sources are
reported as an operational state, not disguised as passing research evidence.

The [first December 2 session report](../reports/forecast_replication_20261202/report.md)
is preserved with its source archive and a verified reproduction receipt. Replay
that exact published asset with `python -m research.bot.replication_replay --archive
/path/to/qualification.tar.gz --out fresh/output`. This command checks the pinned
archive and every original member before extraction, reruns recording audits,
refits only the declared training window and requires exact equality of metrics,
benchmark decisions, intervals and coverage. Relocated replay is retrospective;
it never counts as a new session. The default command continues to reproduce December 2.

The [December 3 publication](../reports/forecast_replication_20261203/report.md)
adds the second fresh capture. Download its separately linked Release archive and
select it explicitly with `--session-day 2026-12-03`. Archive hashes are bound to
each date; the helper rejects a mismatched archive. This historical snapshot was 2/3 complete. The [December 4 closeout](../reports/forecast_replication_20261204/report.md) now retains all three original dispositions and the final frozen verdict. Every completed session is shown separately; no pooled significance result or live collection status is inferred.

## Guided workbench

The local interface now shows the verified, dated campaign publication and saved
request history. It distinguishes incomplete campaign evidence from a completed
first-session benchmark decision. The snapshot is not live collection status.

To prepare original recordings in the same interface:

```bash
uv run --frozen python -m research.bot serve \
  --recordings-dir /path/to/local-recording-parent
```

Each direct child recording directory needs `spool/`, `metadata/` and `recipe.json`.
Choose **Local sealed recording + fixed recipe**, select the recording, prepare,
review the frozen contract and run. Preparation audits sources without fitting.
The recording recipe supplies the question and timing/settings; the ordinary CSV
form fields are not substituted for it. Invalid recordings retain diagnostic
witnesses and never reach training. This standalone comparison uses a two-control
family; it is separate from the frozen daily campaign's six-comparison family.

**Saved studies** reads the retained disk store. Prepared contracts can be reviewed
before running. Completed reports must pass source/method/inventory verification
before reopening; incomplete runs are retained for inspection. The browser accepts
recording IDs from the configured inbox, never arbitrary server paths.

See the [delivery roadmap and real-data walkthrough](RESEARCH_BOT_ROADMAP.md) for
the remaining research, execution-validation and hosting gates.

## Execution-validation evidence

The **Check execution validation** button recomputes the public redacted demo
observations, verifies the published reference and shows delay-assumption
sensitivity. It performs no broker I/O. Accounting reconciliation is separate
from model validation: the retained cash-spot batch cannot establish perpetual
execution quality, one-way latency or failure probabilities.

Reproduce the diagnostics offline with:

```bash
uv run --frozen python -m research.bot.execution run \
  --bundle reports/execution_readiness_20261202/observations.json \
  --out data/raw/execution-readiness-replay
```

Read the [execution decision and next evidence gate](../reports/execution_readiness_20261202/README.md).
The fixed delay grid is a post-hoc diagnostic, not observed alternate-delay fills,
a fitted latency model or an optimal parameter recommendation. Quotes selected
after observed HTTP responses are explicitly counted. Missing quotes remain
unavailable, and broken cash/quantity identities block aggregate analysis.

## Frozen challenger sets

The workbench can prepare and run one declared set of 1–10 forecast candidates,
with shared targets/baseline and a correction family spanning every candidate
and both controls. Upload a complete bundle or load the labeled synthetic example.
The bundle's own question and settings define the test; the single-study form
does not override them. Saved-study verification supports these sets after restart.

The [challenger guide](CHALLENGER_STUDIES.md) describes the CLI and schema.
A [retrospective four-model demonstration](../reports/challenger_comparison_20261202/README.md)
retains the original full calendar, excluded rows and descriptive-only scope.
No model is ranked or deployed, and repeated unplanned studies remain outside
this declared comparison family's correction.

## Explain an observed forecast failure

The [closed-campaign forecast diagnosis](../reports/forecast_diagnostics_20261204/README.md)
checks exact original Release members and reproduces every loss and coverage value.
In the workbench, **Explain forecast errors** now shows all three sessions, the
squared-error identity and an exact partition of primary MAE excess versus zero
into wrong-direction, overshoot, zero-target and other contributions. This is
post-outcome description, not a new hypothesis test or fitted correction. No
market cause or economic profitability is inferred.

```bash
uv run --frozen python -m research.bot.campaign_diagnostics \
  --published --out data/raw/closed-campaign-attribution
```

The historical two-date `research.bot.forecast_diagnostics --published` command
and publication remain unchanged. That module also supports `--data predictions.csv
--metadata metadata.json` for generic ledgers. Supplied data do not inherit public
archive provenance. Both commands retain all eligibility and causal-feature gates.

The [quote-defense design](QUOTE_DEFENSE_STUDY.md) defines a separate economic
question and required event evidence. Check the existing public sources with:

```bash
uv run --frozen python -m research.bot.next_study --out data/raw/quote-defense-readiness
```

This does not ingest future execution exports, register a trial, access exchange
credentials or authorize orders. Its current result is that quote-defense value
is not established. Counterfactual fills and missed profitable fills must be
identified before a savings claim; forecasting loss is not a substitute.

## Review local evidence reuse

Select **Audit local research history** in the workbench, or run
`python -m research.bot.history --store /path/to/existing/store --out fresh/audit`.
The [local history audit](RESEARCH_HISTORY.md) verifies completed reports, flags
exact declared-outcome matches across requests and keeps failed or unfinished
attempts visible. It never reads prepared targets, refits models or reruns
intervals. Within-family pairing is shown separately from cross-request reuse.
Independent replication count stays unknown; complete selection history and
cross-study multiplicity correction are not claimed.

## Inspect the conditional execution fee frontier

Expand **Could the recorded move pay the trading costs?** in the workbench and
verify the source. The [fee-frontier guide](FEE_FRONTIER.md) explains the original
common set, entry-notional denominator, both commission legs and the hypothetical
additional-cost budget. All fixed delays stay visible; positive arithmetic never
overrides missing coverage or changes DO NOT DEPLOY.

```bash
uv run --frozen python -m research.bot.fee_frontier \
  --fee-bps-per-fill 5 --additional-cost-bps 0 \
  --out data/raw/fee-frontier
```

This reaggregates saved session outputs and checks selected trace arithmetic; it
does not acquire data, refit a forecast or replay all raw messages. Forecast loss
metrics are not trading returns and are never used as inputs to this calculator.

## Export the reviewer decision brief

Use **Build decision brief**, then download the verified ZIP or open its printable
HTML. The [reviewer guide](REVIEWER_BRIEF.md) explains the four-file package, offline
verification and evidence boundaries. It reads only public source-backed reports;
no uploaded study, local history, private journal or runtime credential is bundled.

```bash
uv run --frozen python -m research.bot.brief export --out data/raw/reviewer-brief
uv run --frozen python -m research.bot.brief verify --path data/raw/reviewer-brief
```

The brief is a dated research handoff. Separate forecast, recorded-book and spot
demo experiments never become a combined P&L backtest or deployment clearance.

## Completed December 2–4 campaign

The [closeout](../reports/forecast_replication_20261204/report.md) completed all
three sole attempts, with 130/130 evaluation points per day. Each candidate loses
to the zero-return control on observed primary MAE. The frozen campaign concludes
OBSERVED_BENCHMARK_FAILURE: withhold advancement and deployment. This scoped
negative finding does not establish a general population-level absence of edge.

Download the December 4 Release asset and select `--session-day 2026-12-04` in
`research.bot.replication_replay`. The maximum compressed archive size is 32 MB,
with exact published size, SHA and every member verified before use. The original
December 2 default and December 3 selector remain supported. A larger preserved
market tape does not change the fitting recipe or original decompression bounds.

The [public archive portability check](PUBLIC_FORECAST_REPLAY.md) refits the same
frozen training recipe from clean source and archives, with Python socket
networking denied during replay. It adds no observations or independent trials.
