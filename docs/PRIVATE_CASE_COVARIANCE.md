# Conditional bounds for a private research case

The [private case workflow](PRIVATE_MODEL_CASES.md) can now freeze a separate
covariance-bound plan before measurement intake and apply the existing
[finite-sample method](CONDITIONAL_COVARIANCE_BOUNDS.md) after scoring. This
connects a planned hypothesis to a conditional result without treating the
failed bootstrap diagnostic as a calibrated uncertainty procedure.

This does not repair or replace original bootstrap plans, source studies or
descriptive verdicts. It provides a separate analysis of all five original
paired quoted-utility differences at the original fee and fixed calendar.
**Population bounds and independent plan selection remain unqualified. No
formal conclusion, research advancement or deployment is authorized.**

## Use the workbench

1. Fit a supported private case and pin its decision features using the existing
   three-phase workflow. Do not admit measurements yet.
2. Open **Optional: freeze conditional covariance bounds before measurements**.
   Review the six assumptions. Defaults are illustrative, not fitted or calibrated.
3. Select **Freeze covariance assumptions** once and keep the returned original
   plan ID independently. The response binds the model, journal, decision-stage
   pin, complete calendar, original five contrasts and method hashes.
4. Admit and score the original measurements. Then select **Check conditional
   bounds after scoring**. The table retains every comparison and all three
   variance stresses. JSON preserves exact paired means and outward-rounded
   interval endpoints; displayed numbers are rounded.
5. After restart, reopen the case and explicitly **Load original covariance plan**
   before analysis. A missing or invalid selected plan blocks the operation.

Changing the draft cannot overwrite an existing plan. A completed case or one
with even a partial measurement-intake file cannot receive a retrospective plan.
Plans live separately under the private store; original case files are unchanged.
The original **Build conclusion and next action** report keeps its existing
bootstrap-selection semantics. This new conditional report is separate and does
not silently become the old memo's selected method.

## Assumptions and interpretation

```json
{
  "variance_upper_bps2": 0.5,
  "correlation_decay_upper": 0.8,
  "minimum_effect_bps": 0,
  "anticipated_effect_bps": 0.25,
  "family_alpha": 0.05,
  "family_power": 0.8
}
```

The calendar grid and opportunity count come from the original case, not this
settings file. For each of the five contrast series, assume uniform population
variance at most `v` and absolute lag-k covariance at most `v*rho**k`. Rho is per
original grid step. These are not sample variance/autocorrelation estimates.
The target is each fixed-calendar average expectation, not future portfolio
return. Contrast pairing and the complete calendar remain intact.

The unchanged theorem engine combines a mean-variance upper bound, Chebyshev's
inequality and a five-comparison union bound. It does not require independence
between comparisons, a bootstrap approximation or empirically nonconstant data.
A constant observed sample still gets a nonzero radius from the population
assumption. Exact rational differences of serialized parent utilities define the
paired means; endpoints include outward rounding and conversion allowances.

One unknown paired utility withholds all intervals. Known abstention remains
zero; missing utility is never zero-filled or deleted. The base variance is the
predeclared primary calculation. Variance multipliers 1, 2 and 4 all remain, with
their interval families and planning budgets. A primary positive screen can
coexist with a wider-stress failure; no favorable stress is selected.

The power calculation uses the **anticipated** improvement fixed in the plan,
not the observed improvement. An observed conditional interval can clear its
hurdle even when the original design had low guaranteed power; that outcome does
not retrospectively qualify the design. With the illustrative assumptions the
base requirement remains 16,200 opportunities. The existing 1,000-row case cap
is unchanged, and an unmet budget grants no permission to extend the evaluation.

Local hashes and stage order do not authenticate prior inspection, source or
feature delivery, untouched evaluation, original creation time or preregistration.
Only the selected plan is checked; other plans, prior looks and searches remain
outside this audit. The conditional theorem requires a fixed plan chosen
independently of evaluation as well as valid population bounds. Both conditions
remain unestablished by these artifacts. Supplied cases remain unauthenticated;
synthetic inputs remain method checks, even with positive lower bounds.

## CLI and private reproduction

Save the six fields above in a private `covariance-settings.json`. From the
repository root, before measurements:

```bash
uv run --frozen python -m research.bot.case_covariance prepare \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_DECISION_STAGE_SHA256 \
  --settings ../covariance-settings.json \
  --plan ../original-covariance-plan
```

After the original case completes, use its completion pin and the saved plan ID:

```bash
uv run --frozen python -m research.bot.case_covariance audit \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --plan ../original-covariance-plan --expected-plan ORIGINAL_PLAN_SHA256 \
  --out ../private-covariance-report
uv run --frozen python -m research.bot.case_covariance verify \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --plan ../original-covariance-plan --expected-plan ORIGINAL_PLAN_SHA256 \
  --out ../private-covariance-report
```

Exports contain `covariance.json`, `README.md`, `report.html` and `checksums.json`.
Keep the source case, selected plan, external pins and matching source revision.
Verification recomputes the original case, plan, conditional math and presentation;
reindexing edited results does not validate them. Case/plan/report paths must be
private, outside the repository and separate. No raw inputs, hypothesis context
or absolute source paths are exported, but aggregate economics and source pins
still remain private. The report is not an independent registration receipt.
