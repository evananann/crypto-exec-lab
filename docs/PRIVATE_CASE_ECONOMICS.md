# What could a completed case afford to pay?

A completed private model case can now answer two distinct economic questions:

1. Does the fixed cross-venue cost-gate policy have positive absolute quoted utility?
2. Does it improve on the local cost-gate policy on the same complete calendar?

The fee audit reconciles the original case and computes a conditional commission
frontier for **all five policies and all five paired contrasts**. A relative
improvement is not necessarily positive absolute value. Neither is verified
profitability or an execution recommendation.

## Use the workbench

[Launch the workbench](START_WORKBENCH.md), complete or reopen a
[private model case](PRIVATE_MODEL_CASES.md), then select **Audit fixed-decision fee
economics**. The action is available only for completed cases. It checks the
case's completion pin before numerical admission, verifies the original model,
journal, measurements and full completion seal, and reconciles every policy and
contrast at the original fee.

The browser displays the curves and the fixed **0, 1, 2.5, 5 and 10 bps per fill**
scenarios. The report separates the cross policy's absolute utility from its
paired difference versus local. HTML and JSON links reverify the selected case
and completion pin. A case change or failed operation clears the displayed audit;
late responses cannot restore a result for a different selected case.

This is a read-only calculation. It writes no case files, changes no decisions,
fits no candidates and submits no orders. A synthetic case stays
`SYNTHETIC_METHOD_CHECK_ONLY`; caller-supplied data stay unauthenticated and
descriptive. All scenarios retain **DO_NOT_DEPLOY**.

In the existing invented training/features/measurement example, the cross
cost-gate policy acts on five of eight calendar opportunities. Its mean curve is
`5.743750 − 1.250450 × f` bps per opportunity: positive before commissions,
`−0.508500` at 5 bps per fill, with an algebraic equality boundary near
4.593346 bps per fill. This is a reproducible **synthetic accounting example**,
not a measured market edge or an available fee arrangement.

## Accounting, weights and boundaries

For direction `s`, entry fill `Pe`, exit fill `Px`, decision midpoint `D`, and
commission `f` bps per fill:

```text
price_only_bps = 10000 × s × (Px − Pe) / D
commission_exposure = (Pe + Px) / D
net_bps(f) = price_only_bps − commission_exposure × f
```

Entry and exit fills cross the recorded book on their respective sides. Both
spread costs are already embedded: no extra spread deduction is added. Commission
is charged on each fill's own notional. The denominator is the **decision
midpoint**, matching the parent trial, not the entry price used in the separate
[published fee frontier](FEE_FRONTIER.md). Quantities cancel in normalized bps;
this does not establish position capacity or inventory feasibility.

Every original calendar opportunity receives equal weight, including abstentions.
An abstention contributes zero price utility and zero commission exposure. Missing,
stale or insufficient-depth active outcomes remain unknown, withholding the
entire affected policy or paired curve at every fee. There is no complete-case
selection. Coverage is reported separately because abstentions can have known
zero utility even when market measurements are missing.

Exact rational coefficients are retained in JSON; displayed values are rounded.
For a mean curve `a − b×f`, the equality boundary is `a/b` when `b != 0`. Strictly
positive value requires:

| Exposure coefficient | Condition, restricted to nonnegative fees |
| --- | --- |
| `b > 0` | `f < a/b` |
| `b < 0` | `f > a/b` |
| `b = 0` | Every fee if `a > 0`; no strictly positive mean otherwise |

An individual policy's fee exposure cannot be negative, but a **paired exposure
difference** can be. A candidate that trades less may improve relative to its
control as fees rise while both lose money. The audit preserves the inequality
direction and signed negative boundaries instead of reporting every boundary as
a maximum fee budget. Negative boundaries do not identify obtainable maker rebates.

Decisions remain those frozen under the original fee assumption. Lowering the
scenario fee does **not** admit new trades; raising it does **not** filter old ones.
A policy that retunes its cost hurdle at another fee requires a distinct,
prospectively declared experiment. No scenario or policy is selected as optimal.

## Private export and verification

From the checkout, use the original completed case and its independently retained
completion-stage pin. Replace the paths and pin below:

```bash
uv run --frozen python -m research.bot.model_case_economics audit \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --out ../private-case-economics
uv run --frozen python -m research.bot.model_case_economics verify \
  --case ../private-model-store/model-cases/CASE_ID \
  --expected-stage ORIGINAL_COMPLETION_STAGE_SHA256 \
  --out ../private-case-economics
```

The destination must be fresh, outside the repository and outside the case.
The four-file export contains `economics.json`, `README.md`, `report.html` and
`checksums.json`. Verification recomputes the audit from the original case and pin;
reindexing fabricated exports does not validate them. Cases can be relocated while
preserving their contents and IDs. Raw prices, features, targets, context text and
absolute source paths are omitted from the export; keep these summaries private.

The local read-only endpoint is
`GET /model-cases/<id>/economics/<completion-stage-pin>.json` (or `.html`).
It uses the existing loopback-origin guards and accepts no source paths or
mutable fee parameters. There is no POST execution action.

## What this result cannot establish

These are conditional quoted means, not confidence intervals, p-values, Sharpe
ratios, compounded returns or independent replications. Hypothetical commission
changes exclude impact, competition, funding, borrow, partial fills, margin and
liquidation. Neither book depth nor local hashes authenticate actual fills,
historical delivery, registration chronology or untouched evaluation. Use the
[case-history audit](PRIVATE_MODEL_HISTORY.md) to inspect retained reuse separately.
Qualified collection, target-instrument execution calibration and genuinely new
evaluation data remain open requirements.
