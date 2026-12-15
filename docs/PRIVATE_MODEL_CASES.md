# Private model case: training to an audited conclusion

This workflow connects the existing fixed-model and policy engines into one
saved research case:

**training rows → pinned models → decision-only features → pinned forecasts and
policy decisions → later measurements → audited descriptive conclusion**.

It supports the fixed BTC-USDT-SWAP local/cross ridge comparison and shared
cost-gate question. Hypothesis text is context; it does not generate a strategy,
change the recipe or turn arbitrary questions into valid experiments.

## Start privately, without account credentials

From the repository folder (the directory containing `workbench.py`):

```bash
uv sync --frozen
python workbench.py
```

The launcher selects the project environment and the private sibling store
`../private-model-store`. It can also be run by full path from another directory;
see [startup and existing stores](START_WORKBENCH.md).

Open the workbench and expand **Fit models and evaluate a private research
case**. All cases must be outside the repository, including synthetic examples.
The model artifact embeds raw training rows; the origin embeds features; scoring
retains supplied measurements. A repository store is rejected before persistence.
No API credentials, cloud server or order permissions are needed.

For a method demonstration, use **Load synthetic training example**, then the
three numbered actions. Features become available as a separate explicit step
after model pinning; measurements are another explicit step after decisions.
The fixture is invented and its result is always `SYNTHETIC_METHOD_CHECK_ONLY`.
It supplies no empirical evidence or authenticated chronology.

## Three admission boundaries

| Phase | Accepted inputs | What is frozen before the next phase |
| --- | --- | --- |
| Fit and pin | Context, training request, future trial request, training CSV | Raw training and requests, fixed model pair, model ID and training-stage pin |
| Pin decisions | Caller-retained training-stage pin, feature CSV | Exact model, forecasts, all five policies, original decision origin/journal and decision-stage pin |
| Audit and conclude | Caller-retained decision-stage pin, later measurement CSV | All quoted utilities and contrasts, unknown outcomes and a completion-stage receipt |

The future trial request fixes the complete calendar; its derived contract binds
the existing fixed policy assumptions. Training and trial kinds/clocks must match; declared training-label
availability, model availability and the 5-second embargo are enforced by the
existing engine. No evaluation outcomes are accepted by the training endpoint.
Evaluation target columns are forbidden in the feature schema.

At each transition the preceding caller pin is checked **before numerical parsing
or persistence of the next input**. HTTP transport may already hold the uploaded
CSV string in memory; that is not numerical admission or proof of unseen data.
The CLI checks the pin before opening the next file. A wrong pin leaves the
previous valid stage unchanged.

The raw schemas are documented in
[Frozen models to decision journals](FROZEN_PRELABEL_MODELS.md) and
[Commit-then-measure policy trials](COST_GATE_TRIAL_JOURNAL.md). Training has
100–1000 rows; evaluation has the full declared calendar of at most 1000 points.
Each CSV is bounded at 2 MB and must be valid UTF-8. Both models use common
training targets, ridge=1, an unpenalized intercept and fixed physical scaling;
only the cross-venue model adds Binance momentum. No tuning or evaluation refit
is introduced by this wrapper.

For supplied data, declare `user_supplied` and `declared_writer_time_ms` in both
requests. Those are declarations on a local writer clock, not UTC registration
or authenticated feature/forecast delivery. The retained source-feature packet
has unknown historical delivery times and is deliberately not ready for this
feature intake: do not fabricate timestamps to convert it.

## Conclusion and unknown measurements

All five existing policies and all five fixed contrasts remain. The frozen
descriptive screen requires every contrast mean to be strictly positive on the
complete opportunity calendar. An affected unknown contrast withholds that
screen; missing active utilities never become invented zero-P&L trades.

A completed case can report:

- `DESCRIPTIVE_ALL_CONTRASTS_POSITIVE`: observed supplied means clear the screen;
  this is not statistical inference, authenticated economics or clearance.
- `DESCRIPTIVE_BENCHMARK_NOT_CLEARED`: at least one complete contrast fails it.
- `INCOMPLETE_MEASUREMENTS`: an affected contrast remains unknown.

Synthetic inputs retain their method-check finding regardless of the numerical
screen. All cases retain **DO_NOT_DEPLOY**, zero account actions, zero observations
collected by this workflow, and no advancement or formal-conclusion authority.
Quoted utility remains conditional on the existing latency, depth and fee model;
it is not verified fills, a portfolio return or calibrated live execution.
`complete_measurement_coverage` remains visible separately from whether contrast
utilities are known: abstention can have known zero utility even with a missing
market measurement.

## Restart, interruption and independent pins

Use **List saved cases**, then explicitly verify the selected case. Listing shows
identifiers only and never resumes work. Reopening rechecks the model derivation,
original contract, origin/journal, measurement arithmetic and completion receipt.
A finished case cannot be rescored with replacement inputs. Draft edits create a
new case rather than changing an existing one.

Keep original stage, model and origin pins independently. A reopened case without
an external reference proves local coherence, not that the record is the original
one or that its creation preceded evaluation. All phases explicitly withhold
creation-time, source and historical-delivery authentication.

If a write is interrupted or malformed data leave a partial transition, preserve
the attempt. A complete child result without the wrapper completion receipt stays
blocked. There is no automatic retry, repair, missing receipt reconstruction or
producer resume. Verify uncertain outcomes before choosing any next action; a
blocked attempt requires a separately preserved new case for changed inputs.

The browser clears the active case after an error. It never automatically repeats
a scoring request. After a response is lost, explicitly reopen the saved case to
reconcile whether it completed. Original attempts remain listed, including those
whose integrity cannot be verified.

## CLI and API

A finite synthetic demonstration and read-only verification:

```bash
uv run python -m research.bot.model_case demo --case /tmp/new-model-case
uv run python -m research.bot.model_case verify --case /tmp/new-model-case
```

The `prepare`, `decide` and `score` commands expose the same separate phases.
`decide` and `score` require `--expected-stage`; input and request paths must refer
to the documented schemas. Each phase and the report remain portable to another
private directory with the same source checkout. Method changes block old receipts
instead of silently migrating them.

The local API provides `POST /model-cases/prepare`, `/model-cases/decide` and
`/model-cases/score`; `GET /model-cases` lists identifiers, and
`GET /model-cases/<id>` or `.../<id>/report.html` verifies one saved case. All use
the existing local-origin, JSON and upload-budget guards. Known synthetic examples
are available separately at `/model-cases/example/training`, `/features` and
`/measurements`; no source paths are accepted as HTTP input.

This closes the private training-to-conclusion handoff gap. Qualified acquisition,
untouched evaluation, complete source history and target-matched execution
validation remain separate requirements. Existing studies and verdicts are unchanged.
