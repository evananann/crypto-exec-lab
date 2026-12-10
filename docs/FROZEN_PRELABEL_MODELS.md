# Frozen models to decision journals

The economic question remains whether cross-venue information improves an OKX
execution decision relative to local information and doing nothing. The
[policy journal](COST_GATE_TRIAL_JOURNAL.md) previously accepted declared point
forecasts. This separate workflow adds a reproducible derivation:

**training rows → pinned model artifact → evaluation features → pinned forecast
origin and policy journal → later measurements → descriptive comparison**.

This is an offline batch workflow, not authenticated online prediction. It does
not change any original study, trained model or registered hypothesis.

## Fixed model comparison

| Component | Baseline | Candidate |
|---|---|---|
| Target | Five-second follower midpoint return, bps | Same training targets |
| Features | Intercept, OKX momentum / 10 bps, OKX imbalance | Same local features plus Binance momentum / 10 bps |
| Fit | Ridge penalty 1, unpenalized intercept | Identical fitting rule |
| Scaling | Fixed physical units | Same physical units |
| Search / refit at evaluation | None | None |

Coefficients solve `(X'X + diag(0,1,...)) beta = X'y` using exact rational
arithmetic. The small positive-definite system also handles constant features.
There is no evaluation normalization, validation-driven tuning or winner
selection. Both models use every admitted training row and the same target.
Forecasts are exported at **12 decimal places, HALF_EVEN**. That rounding defines
the point forecast supplied to the existing exact-rational policy rule; it is not
merely display rounding. Integer quotient/remainder arithmetic implements ties
without a decimal working-precision boundary. Fixed scaling and penalty are modeling assumptions,
not empirically selected or validated choices.

## Training contract

The request has exactly:

```json
{
  "schema_version": 1,
  "evidence_kind": "synthetic",
  "clock": "synthetic_time_ms",
  "training_cutoff_ms": 700000,
  "model_available_ms": 710000
}
```

Supplied data require `"user_supplied"` and `"declared_writer_time_ms"`. These are
bounded local writer clocks, **not Unix timestamps or a UTC registration**. Times
are integers in 0–9,000,000,000 ms and model availability must follow the training
cutoff. The instrument is fixed to `BTC-USDT-SWAP`.

The training CSV has exactly these ordered columns:

```text
observation_time_ms,feature_cutoff_ns,feature_available_ns,target_end_ms,label_available_ns,local_momentum_bps,local_imbalance,leader_momentum_bps,target_bps
```

Supply 100–1000 strictly ordered, unique observation times. Feature cutoff must
precede or equal feature availability, which must be strictly before observation.
The target endpoint must equal observation +5000 ms. Label availability must be
at or after that endpoint and no later than the declared training cutoff.
Momentum and targets are finite decimal strings within ±1000 bps, imbalance is
within [-1,1], and input precision is at most six decimal places. Extra fields,
non-finite values and incomplete rows are rejected. There is no silent row filter.

The model JSON contains exact raw training CSV bytes represented as text, the
request, recipe, rational coefficients and method hashes. Its model ID binds that
payload. Verification **refits from the embedded training rows**, so changing
coefficients and recomputing a self-hash is insufficient.
Both input CSV and complete serialized model must fit the 2 MB reader budget;
JSON expansion is checked before a model file is written.

## Decision-only feature input

Prediction accepts a reviewed trial contract and this exact ordered CSV schema:

```text
opportunity_id,decision_time_ms,decision_status,missing_reason,feature_cutoff_ns,feature_available_ns,forecast_available_ns,quote_available_ns,bid,ask,local_momentum_bps,local_imbalance,leader_momentum_bps
```

It accepts **no evaluation targets or later quotes**. Every calendar point must
remain, in order. `MISSING` rows require a reason and blank subsequent fields;
they become unknown decisions rather than invented abstentions. Available rows
require feature cutoff <= feature availability <= forecast availability < decision.
The declared model must be available by forecast availability, and before the
first decision. The first decision must follow the declared training cutoff by
at least the fixed 5000 ms embargo. Existing quote causality and age rules apply.

The original model pin is verified before the feature file is admitted. The
resulting origin bundle contains the complete model, exact feature CSV and the
existing five-policy decision journal. Its separate origin ID binds model bytes,
features, methods and journal ID. Verification re-derives every forecast, then
checks the original journal. A journal alone binds forecasts, not their training
derivation; retain and verify the origin bundle as well.

## Reproduce the invented example

```bash
uv run python -m research.bot.prelabel_models demonstration \
  --out /tmp/prelabel-model-example
uv run python -m research.bot.prelabel_models verify-demonstration \
  --out reports/prelabel_models_synthetic_20261210
```

The [published example](../reports/prelabel_models_synthetic_20261210/README.md)
uses 128 invented training rows and eight decision opportunities. Its report
shows both models' exact coefficients and all five policies/contrasts for complete
and missing measurement cases. Both cases use the **same** model and origin;
later measurements never trigger refitting. This is a method check, not a market
finding or a reason to prefer either model.

The full CLI path, using fresh outputs and the supplied synthetic fixtures:

```bash
MODEL_ID=$(uv run python -m research.bot.prelabel_models fit \
  --request research/bot/examples/prelabel-models/request.json \
  --training research/bot/examples/prelabel-models/training.csv \
  --out /tmp/model-workflow/model.json)

uv run python -m research.bot.cost_gate_trial prepare \
  --request research/bot/examples/cost-gate-trial/request.json \
  --out /tmp/model-workflow/contract.json

ORIGIN_ID=$(uv run python -m research.bot.prelabel_models predict \
  --model /tmp/model-workflow/model.json --expected-model-id "$MODEL_ID" \
  --contract /tmp/model-workflow/contract.json \
  --features research/bot/examples/prelabel-models/features.csv \
  --out /tmp/model-workflow/origin)

uv run python -m research.bot.prelabel_models score \
  --origin /tmp/model-workflow/origin --expected-origin-id "$ORIGIN_ID" \
  --labels research/bot/examples/cost-gate-trial/labels-complete.csv \
  --out /tmp/model-workflow/scored

uv run python -m research.bot.prelabel_models verify-score \
  --origin /tmp/model-workflow/origin --expected-origin-id "$ORIGIN_ID" \
  --result /tmp/model-workflow/scored
```

Preserve model and origin IDs independently before proceeding to their next
input stage. `verify-origin` checks an origin without labels. A scored result
alone remains an ordinary trial report; `verify-score` is the model-lineage check
and needs both bundles. They can move together to another checkout of the same
code version without original training-file paths. Model and origin files
include **private raw data**; supplied-data outputs are rejected inside the
checkout. Existing outputs are never overwritten.

The workbench's `/prelabel-models.html` verifies only the fixed synthetic report;
it does not accept private training uploads, collect ticks or create studies.

## Remaining evidence requirements

All availability times, target definitions and feature names are declarations.
No source adapter authenticates how those values were extracted or when a model
was really fitted. A local batch can be constructed after inspecting outcomes.
Hashes do not prove unseen data, complete acquisition, compute latency or source
truth. This workflow supplies reproducible model lineage, **not authenticated
chronology, independent validation or a newly enrolled experiment**.

A qualified original-source feature adapter, independently witnessed model and
per-event availability, an externally reviewable future window, execution
calibration and a justified dependence/uncertainty design remain necessary.
There are no p-values, automatic promotions, account actions or deployment
permissions. Existing full-calendar unknown utilities and study verdicts remain.
