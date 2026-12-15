# One private case: conclusion, economics and next action

A completed case now has one source-verified decision memo. It combines the
original full-calendar comparison family, fixed-decision commission economics
and only the explicitly selected original uncertainty plan. It answers the
supported cost-gate question; context text does not generate a new strategy or
make arbitrary economic hypotheses testable.

## Workbench

Complete or reopen a [private model case](PRIVATE_MODEL_CASES.md), then select
**Build conclusion and next action**. The workbench shows the conclusion, next
action, absolute cross-policy utility, incremental value versus local information,
and the evidence requirements not established by that case. All five comparisons,
selected uncertainty and source pins remain available in the details and report.

To include [planned uncertainty](PLANNED_CASE_UNCERTAINTY.md), first select the
original saved plan. A plan retained during the same three-phase workflow remains
selected after scoring. After restart, use **Load original saved plan** explicitly.
A selected plan must verify; a missing, corrupted or mismatched selected plan
blocks the memo rather than silently falling back to an unplanned result.

If no plan is selected, the memo says **NOT_SUPPLIED**, which does not establish
whether another plan exists. It never creates a retrospective plan. The HTML and
JSON downloads reverify the same completion pin and selected plan. Changing the
case or plan selection clears the displayed memo; a late response cannot restore
a result for a different selection.

## Decision rules

Every rule uses the original fee, fixed policies and complete calendar. The
[fee-sensitivity grid](PRIVATE_CASE_ECONOMICS.md) remains visible in JSON but no
favorable fee is selected to change the conclusion.

| Case evidence | Descriptive conclusion and action |
| --- | --- |
| Any original contrast mean unknown | `INCOMPLETE_MEASUREMENTS`: preserve unknowns and investigate measurement gaps; do not drop rows or substitute zero utility. |
| Any of the five original contrast means nonpositive | `OBSERVED_BENCHMARK_NOT_CLEARED`: do not advance this case. Diagnose separately labelled development evidence; do not extend or replace the evaluation until it passes. |
| All five means positive, but no selected plan or incomplete interval support | `DESCRIPTIVE_POSITIVE_MEANS_INSUFFICIENT_SUPPORT`: preserve the result and justify a separate untouched evaluation before measurement intake. |
| All means positive, with supported planned intervals that do not all clear the hurdle | `EXPLORATORY_FAMILY_HURDLE_NOT_CLEARED`: withhold advancement; this is not proof of a nonpositive population effect. |
| All means and supported planned lower bounds clear their fixed hurdles | `EXPLORATORY_POSITIVE_SCREEN_ONLY`: independent evidence review is still required; no formal conclusion or deployment authority is granted. |

Synthetic input overrides the overall conclusion with
**SYNTHETIC_METHOD_CHECK_ONLY** and requests genuine qualified evidence. Its
underlying descriptive finding remains visible. Supplied input remains
unauthenticated and descriptive even if its observed means are positive.

Absolute cross-policy utility and the paired cross-minus-local difference are
reported separately. A less active candidate can improve relative to its local
control while still losing in absolute terms. One favorable pair cannot replace
the complete five-comparison screen. The original case is never rewritten.

## Formal requirements remain separate

The memo identifies requirements **not established by these case artifacts**:

- Independent registration and authenticated source, chronology and historical
  feature/forecast delivery.
- Untouched evaluation and complete selection/reuse history.
- Qualified acquisition and an empirically justified dependence, uncertainty and
  power design.
- Target-instrument fills, commissions, inventory and execution-error validation.

This is not a certification that a particular operator or host is unqualified.
It is a scoped statement of what the selected artifacts cannot establish. The
memo does not perform the separate [case-history audit](PRIVATE_MODEL_HISTORY.md).
Independent replications and effective sample size remain unknown. Repeated
reports are not new observations. Positive quoted means and exploratory
intervals never authorize advancement, orders or deployment.

## Private export and reproduction

From the checkout, use the original completion-stage pin:

```bash
uv run --frozen python -m research.bot.model_case_decision audit \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --out ../private-decision-memo
uv run --frozen python -m research.bot.model_case_decision verify \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --out ../private-decision-memo
```

To explicitly include planned uncertainty, supply both `--plan ORIGINAL_PLAN_DIR`
and `--expected-plan ORIGINAL_PLAN_SHA256` to both commands. Omitting one blocks
the operation. The report destination must be fresh, private, outside the
repository and outside the source case/plan directories.

The export contains `decision.json`, `MEMO.md`, `report.html` and `checksums.json`.
Verification needs the original case, caller completion pin and selected original
plan, if any. It recomputes the combined decision; reindexing invented outputs
does not validate them. Complete sources and exports can be relocated with the
same source checkout and, when a plan is selected, its bound numerical-library
version. Keep summaries private: raw prices, features, targets, hypothesis context
and absolute source paths are omitted, but source pins and aggregate economics
are still retained.

The local read-only endpoint is
`GET /model-cases/<id>/decision/<completion-pin>/<plan-id-or-unplanned>.json`
(or `.html`). It accepts no source paths, alternative outcomes, mutable fee
parameters or execution action. Existing origin and bounded-input checks remain.
