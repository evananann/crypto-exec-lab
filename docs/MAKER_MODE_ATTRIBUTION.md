# What drives maker policy value?

The mode contribution report explains the [economic bridge](MAKER_ECONOMIC_BRIDGE.md)
without selecting a policy or changing its assumptions. It replays every original
opportunity under every supplied scenario and decomposes candidate utility versus
both local-only and always-keep controls into:

- `LOCAL_RISK_CANCEL`: missing local features; both policies cancel.
- `LEADER_FALLBACK_TO_LOCAL`: missing leader features; candidate copies local.
- `CROSS_VENUE_AVAILABLE`: both features available; candidate uses the draft rule.

The first two modes have **zero incremental utility versus local by construction**.
Their value versus always-keep is shared protection or shared cost, not evidence of
Binance information value. Available cross-venue features do not necessarily imply
an action disagreement; the report counts those separately.

## Retained synthetic example

| Fast-cancel scenario | Count | Action disagreements | Contribution vs local | Contribution vs always-keep |
|---|---:|---:|---:|---:|
| Local risk cancellation | 1 | 0 | 0 bps | −1.9 bps |
| Leader fallback to local | 1 | 0 | 0 bps | +4.1 bps |
| Cross-venue available | 3 | 3 | +0.1 bps | +2.2 bps |
| Total | 5 | 3 | +0.1 bps | +4.4 bps |

Thus half of this scenario's gain versus always-keep comes from behavior shared
with the local policy. The cross-venue increment versus local turns negative in
the late-cancel scenario and is numerically zero in the uncertain-queue scenario.
These are supplied synthetic examples, not measured savings or an empirical
causal decomposition. Mode membership is not randomized; conditioning on it is
not an identification strategy. The [research disposition](MAKER_RESEARCH_DECISION.md)
remains **DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE**.

## Accounting and missingness

Every group contribution is the sum of its paired opportunity differences divided
by the **full experiment opportunity count**. Contributions add to the original
comparison. The separate within-mode mean divides by the mode count; these means
must not be added. Empty groups contribute zero and have no within-mode mean.

Avoided adverse marked value, missed profitable marked value and cancellation
request cost contributions reconcile separately to each group. Maker charges are
already inside the replay's marked values; do not subtract them again. The report
uses equal opportunity weighting, not aggregate dollar profit or a Sharpe ratio.
It does not model capital competition among overlapping opportunities.

If a group contains a missing valuation, its value is unknown. Other complete
groups can retain descriptive contributions, but the full experiment comparison
remains unknown. The report never silently drops missing opportunities, imputes
zero or extrapolates complete groups into a full result.

## Reproduce

```bash
uv run --frozen python -m research.bot.maker_attribution --published
uv run --frozen python -m research.bot.maker_attribution --out data/raw/maker-attribution
uv run --frozen python -m research.bot.maker_attribution --verify data/raw/maker-attribution
```

Use a fresh output directory. To inspect a private counterfactual, supply both
`--bridge-run /private/bridge` and `--bundle /private/input.json`; non-synthetic
output must be outside the repository. The source bridge is fully verified before
replay. Saved source/method receipts, totals, component identities and rendered
outputs are checked again on verification. Edited summaries are not accepted.
The workbench exposes only the retained synthetic case through a read-only view.
No observations, orders, model fits, statistical tests or advancement are created.
