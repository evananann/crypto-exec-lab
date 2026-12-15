# Freeze an uncertainty plan before admitting measurements

Private model cases can optionally plan exploratory uncertainty **after decisions
are pinned and before measurement intake starts**. The plan lives separately from
the case. It fixes the complete original comparison family, clock blocks, bootstrap
replications, seed and common improvement hurdle. Existing studies, case engines
and completed-case conclusions are unchanged.

The plan does not authenticate chronology or unseen data. A local operator can
have inspected other files, deleted attempts or created different commitments.
Neither stage order nor hashes constitute independent preregistration.

## Workbench sequence

1. Fit and pin models; admit decision-only features and pin the decisions.
2. Expand **Optional: freeze an uncertainty plan before measurements**.
3. Review the settings JSON, then select **Freeze analysis plan**. Keep the
   returned plan ID independently. Defaults are illustrative, not recommendations.
4. Admit later measurements using the existing scoring action.
5. Select **Audit planned uncertainty after completion**. Reopen a saved case
   and select **Load original saved plan** after restart.

A case may have only one saved plan in the selected workbench store. Editing the
settings draft clears the active plan selection; it cannot replace the saved
plan. Reload the original or preserve a separately identified new experiment.
Completed cases and partially admitted measurement files cannot receive a new
plan. Cases without a plan retain their existing descriptive results.

The result, HTML report and JSON download retain all five contrasts at the
**original fee and original actions**. This analysis is separate from the
[fixed-decision fee scenarios](PRIVATE_CASE_ECONOMICS.md); it does not compute
intervals for a selected favorable fee or optimize any policy.

## Analysis settings and assumptions

| Setting | Constraint |
| --- | --- |
| `block_ms` | Covers the five-second label horizon, is a multiple of the opportunity grid and exactly divides the declared calendar; at most one day. |
| `replications` | Integer from 1,000 to 10,000. Complete block count times replications must not exceed 2,000,000 shared draws. |
| `seed` | Integer from 0 through 2³²−1. |
| `minimum_effect_bps` | Finite common quoted-net improvement hurdle, 0–1,000 bps per calendar opportunity; not a forecast-loss threshold. |

The plan binds the original decision-stage, model and journal IDs, complete trial
request, fixed five-contrast family, methods and NumPy version. It accepts no
outcomes. Interrupted planning preserves its draft but has no valid final receipt;
there is no automatic repair, overwrite or resume. Serialize CLI producers and
planning on the same case. The workbench uses its existing mutation lock.

At evaluation, every original opportunity contributes its original paired net
utility difference. Equal-duration blocks contain equal numbers of opportunities,
so averaging sampled block means preserves full-calendar weighting. One seeded
index matrix is shared across the five comparisons, preserving their pairing and
empirical dependence. Blocks do not wrap, shrink or drop partial endpoints.

Two-sided percentile intervals use tails 0.005 and 0.995: **99% marginal intervals**
with Bonferroni nominal family alpha 0.05 across the fixed five comparisons. This
is conditional allocation, not validated finite-sample family coverage. It does
not correct other cases, deleted trials, adaptive tuning or repeated inspections.

The analysis assumes approximate stationarity and blocks long enough to capture
dependence. Covering the horizon is only a design constraint. Twenty complete
blocks is an administrative floor, not effective sample size, a power guarantee,
independence or evidence of adequate coverage. No block length is inferred from
the evaluation outcomes.

## Withheld results are explicit

- Any unknown contrast on any opportunity withholds **all family resampling**.
  Known full-calendar means remain visible; unknown means stay unknown. No
  complete-case sample or invented zero utility is substituted.
- Fewer than 20 blocks withholds all intervals. The existing eight-opportunity
  synthetic demonstration therefore reports `NOT_RUN_TOO_FEW_BLOCKS`.
- Constant block series withhold their own intervals rather than presenting
  zero-width population-confidence claims. Degenerate resampled quantiles are
  also withheld. Other nondegenerate comparisons can retain exploratory intervals,
  but an unsupported comparison prevents a full-family positive screen.
- A fully supported family can report whether every lower endpoint exceeds the
  frozen hurdle. That is an **exploratory screen only**, including for synthetic
  inputs. It never grants formal-conclusion, advancement or deployment authority.

Quoted utility is conditional on the parent latency, depth and fee assumptions.
It is not actual fills, a portfolio return, or a calibrated estimate of live
execution. Fresh data, authenticated timing, source completeness, target-matched
execution validation and a justified inferential design remain required.

## CLI reproduction and private verification

Create a JSON settings file containing the four fields above. From the checkout,
with a decided case that has not admitted measurements:

```bash
uv run --frozen python -m research.bot.model_case_uncertainty prepare \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_DECISION_STAGE_SHA256 \
  --settings settings.json --plan ../private-uncertainty-plan
```

After completing that original case, retain the original plan ID and run:

```bash
uv run --frozen python -m research.bot.model_case_uncertainty audit \
  --case ../private-model-store/model-cases/CASE_ID \
  --plan ../private-uncertainty-plan --expected-plan ORIGINAL_PLAN_SHA256 \
  --out ../private-uncertainty-report
uv run --frozen python -m research.bot.model_case_uncertainty verify \
  --case ../private-model-store/model-cases/CASE_ID \
  --plan ../private-uncertainty-plan --expected-plan ORIGINAL_PLAN_SHA256 \
  --out ../private-uncertainty-report
```

Plans and exports must be fresh, outside the repository and outside their source
case. The report destination must also be outside the plan. Keep all original
artifacts. Export verification needs the original case, plan and caller pin;
reindexing invented report bytes does not validate them. Complete artifacts can
be relocated together with the same source checkout and numerical-library version.
Raw prices, targets, features, hypothesis context and absolute source paths are
omitted from result exports; keep the summaries private.

The local API adds `POST /model-cases/uncertainty-plan` (case ID, original decision
pin and settings), `GET /model-cases/<id>/uncertainty-plan.json`, and read-only
`GET /model-cases/<id>/uncertainty/<plan-id>.json` or `.html`. It accepts no source
paths, outcome-driven tuning or execution action. All use existing origin and
bounded-JSON guards. A saved plan is not created by reopening or analyzing a case.

## Known-truth stress results for this engine

The [five-comparison operating-characteristics experiment](FIVE_CONTRAST_BOOTSTRAP_DIAGNOSTIC.md)
now tests this unchanged resampler and the decision-memo screen, separately from
the older two-control engine. Under a fixed persistent zero-edge process, the
longest tested block meets the 20-block floor yet has only 55/100 joint interval
coverage; the shortest has 60/100 trials with at least one false positive claim.
All 18 cells and every seeded trial remain. These synthetic findings do not
qualify a block length or establish market behavior. They reinforce the existing
exploratory status and the requirement for a justified dependence/coverage design.
