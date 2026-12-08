# Design the next forecast evaluation before observing outcomes

This planner addresses roadmap stages 3/6/7: define a meaningful improvement,
a declared comparison family and an evaluation budget before running another
experiment. It reads assumptions only. It does not read forecast outcomes, fit
models, enroll a holdout, create a campaign or establish formal power.

## What to supply

The fixed question is whether every declared forecast candidate can clear a
specified paired loss-reduction hurdle against **both local-only and zero**.
The anticipated reduction must apply separately to every comparison; an average
across easy and difficult controls does not satisfy the design.

| Input | Meaning |
|---|---|
| `metric` | `mae` (reduction in bps) or `mse` (reduction in bps squared). Neither is trading return. |
| `minimum_reduction` | Required improvement versus each control. |
| `anticipated_reduction` | Assumed true improvement versus every control; must exceed the hurdle. |
| `development_block_sd` | Assumed upper bound on the SD of paired **block-mean loss reductions**, for every comparison; not tick-return volatility or a block standard error. |
| `candidate_count` | All planned candidates, 1–20; family size is twice this count. |
| `label_horizon_ms`, `block_ms` | Original target horizon and proposed equal block length. Covering the horizon does not establish independence. |
| `evaluation_budget_ms` | Available evaluation span. Only complete blocks count. |
| `family_alpha`, `family_power` | Two-sided family error budget and desired lower bound for all comparisons clearing the hurdle. |
| `evidence_kind` | `synthetic` for hypothetical inputs; `user_supplied_assumptions` for caller inputs. Neither authenticates variance or untouched data. |

A separate sealed development pilot is needed to justify block length and a
conservative noise assumption. Do not estimate these from the evaluation outcomes
and then describe the resulting design as prospective.

## Calculation and assumptions

For `m = 2 × candidate_count`, allocate alpha across two-sided intervals with
`zα = Φ⁻¹(1 − alpha/(2m))`. Allocate failure probability across the same family
with `zβ = Φ⁻¹(1 − (1 − family_power)/m)`.

The normal-means approximation requires

```text
ceil(((zα + zβ) × block_SD / (anticipated_reduction − minimum_reduction))²)
```

complete independent equal-weight blocks. The separate 20-block reporting floor
matches the current exploratory evaluator. Both counts remain visible.

At a proposed budget, the planner reports a normal-model marginal detection
probability and `max(0, 1 − m × (1 − marginal_probability))` as the union-bound
lower bound for all comparisons. This does not assume independence between the
comparisons. It does assume independent stationary block means and an adequate
normal approximation with a known worst-comparison SD. A zero lower bound means
the bound is uninformative, not that actual joint power is zero.

The SD is stressed at fixed multipliers **1, 1.5 and 2**. All scenarios remain;
none is selected. Finite-sample variance-estimation error, model selection and
coverage of the actual percentile-bootstrap implementation are not calibrated.
This is a conditional planning approximation, not a validated power calculation
for the research bot's eventual empirical analysis.

## Hypothetical example

The [example request](../research/bot/examples/design-budget-synthetic.json)
assumes two candidates, both controls, a 0.05 bps MAE-reduction hurdle, a 0.15 bps
anticipated reduction, 0.5 bps paired block SD, one-minute blocks, 5% family alpha
and an 80% all-comparison power bound.

| Noise multiplier | Required blocks, including floor | Evaluation hours |
|---|---:|---:|
| 1 | 430 | 7.17 |
| 1.5 | 966 | 16.10 |
| 2 | 1,717 | 28.62 |

The illustrative six-hour budget has only 360 complete blocks and does not meet
any scenario's conditional design. The example is not estimated from this
repository's historical campaign and does not prescribe collection length.

Training, warm-up, final-label completion, outages and missing blocks require
additional acquisition time. The output is not a calendar completion estimate,
a host qualification, a guarantee of independence or a stopping rule. Do not
extend a frozen campaign until a desired result appears.

## Use and reproduce

In the local workbench, expand **Plan the next forecast experiment**, declare
assumptions and calculate. Hypothetical defaults are explicitly labeled. Editing
a numeric or metric field marks the inputs as supplied assumptions. Editing any
input clears the current result and download; a late response cannot restore a
stale design. The separate prepared-study contract remains untouched.

The download contains the exact request, conditional calculations, methods and
limits. It is an unsigned local record, not independent preregistration. The
read-only-in-effect POST `/design-budget` validates bounded JSON and local origin,
reads no outcomes, submits no orders and writes no store files.

```bash
uv run --frozen python -m research.bot.design_budget plan \
  --request research/bot/examples/design-budget-synthetic.json \
  --out data/raw/design-budget-example
uv run --frozen python -m research.bot.design_budget verify \
  --out data/raw/design-budget-example
uv run --frozen python -m research.bot.design_budget verify \
  --out reports/design_budget_example_20261208
```

Exports contain request/result JSON, Markdown, printable HTML and checksums.
Fresh directories are required. Verification recomputes calculations and methods;
reindexing a changed conclusion does not make it valid. Supplied assumptions must
be exported outside the repository; the writer uses a private directory. The
browser computes without persistence and lets the user choose whether to download.

A successful plan leaves formal power, independent evaluation, host qualification,
execution validation, research advancement and deployment unauthorized. The next
step is a justified development pilot and genuinely untouched evaluation design,
with acquisition and account gates reviewed separately.
