# Versioned fallback policy proposal

The [timing frontier](MAKER_POLICY_DEVELOPMENT.md) did not select a larger age
limit. This proposal instead keeps every feature parameter unchanged and defines
what an offline policy does when one venue's feature is unavailable.

**Draft ID: `maker-local-fallback-v2`. Not registered, selected or authorized for
execution.** [Manifest](../research/bot/examples/maker-fallback-v2.json) ·
[Retrospective action audit](../reports/maker_proposal_20261206/README.md).

## Explicit behavior and controls

| Information state | Local-only policy | Augmented candidate |
|---|---|---|
| Local feature unavailable, regardless of leader state | Request cancellation | Same cancellation |
| Local available, leader unavailable | Original local threshold decision | Copy the local decision exactly |
| Both available | Original local threshold decision | Original local-plus-leader-gap formula |

Always keep remains a third control. A cancellation here is a **hypothetical
intent**, not proof that a venue accepted or effected it. The opportunity assumes
an existing resting quote. Actual order identity, connectivity, cancellation races
and remaining inventory require execution reconciliation before any actuation.

The 100 ms lookback, 50 ms information guard, 20 ms receipt-age gate, 1 bps threshold
and 0.5 gap weight stay fixed. The change is missing-state behavior. The original
recipe, feature-coverage failure and training report remain untouched.

Unavailable features retain null values and their reasons; they are never imputed
to zero. Local unavailability produces the same action for both policies, so the
candidate cannot claim incremental information from that default. Leader
unavailability copies the actual local action and score. A positive or negative
leader value cannot change the local-only policy. On every jointly available
source case, both policies' actions and scores must match the parent formula.

This cancellation default is a design proposal, not a proven improvement. Quiet,
unchanged quotes can fail the chosen freshness rule while remaining valid. The
proposal may cancel profitable quotes unnecessarily. Future evaluation must count
those missed fills and cancellation costs alongside adverse fills avoided.

## What the real-source audit shows

All three previously inspected sessions and their complete original bid/ask
opportunity calendars remain in the report:

- **780 action pairs are defined**, but only **150 have both features available**.
- **544** use the shared local-risk cancellation branch.
- **86** copy the local decision because leader information is unavailable.
- The same **150** fully observed cases use the original augmented formula.

Thus action completeness is not increased feature coverage, evidence of useful
information or economic readiness. Only three actions differ between candidate
and local across the complete source set. These are descriptive, post-hoc counts;
there is no significance, profit, fill-probability or savings estimate. Shared
bid/ask features do not create independent replications.

## Lineage and validation boundary

The manifest binds the exact failed parent report and canonical reference recipe
hashes. Controls, version, missing-state rules and empty parameter changes are
validated; editing permissions or registration status cannot activate this module.
Every derived row records its parent line and feature availability. The source
receipt binds the parent trace hashes and implementation. These hashes identify
bytes, not preregistration, unseen data or complete external trial history.

The input must be the verified parent diagnostic or a byte-equivalent restored
copy. Corrupt or unknown input blocks the audit; it is not interpreted as market
unavailability and cannot trigger a clean default-action report. Reindexed child
actions or summaries fail recomputation. No exchange API or order submission is
implemented here.

## Reproduce

```bash
uv run --frozen python -m research.bot.maker_proposal --published
uv run --frozen python -m research.bot.maker_proposal \
  --out data/raw/maker-fallback-v2 --compare-published
```

Use a fresh output directory. The first command verifies retained calculations;
the second rebuilds every proposal action and checks all output bytes. Both use
the same already-inspected quote witnesses and add no independent observations.

For full raw-source verification, first reproduce the parent using the three
public archives as documented in [source replay](MAKER_SHADOW_REPLAY.md). Then:

```bash
uv run --frozen python -m research.bot.maker_proposal \
  --shadow-run data/raw/maker-shadow-reproduced \
  --out data/raw/maker-fallback-from-original-source --compare-published
```

The independent CI workflow performs that chain with networking denied during
each calculation. A retained report alone cannot establish a quote's raw-segment
membership; the original archive replay supplies that separate check.

## What still blocks registration

The manifest lists unresolved future dates/calendar, target-matched maker and
cancellation evidence, instrument execution/quantity/risk rules, counterfactual
identification, economic hurdle, dependence controls and power justification.
That list is guidance, not an implemented admission validator. There is no
registration, collection, order or promotion command in this module.

A prospective study needs a separate complete protocol and untouched evaluation.
The observed spot-only demo mode and qualified-host requirement remain unresolved.
Fully specified fallback actions do not satisfy those evidence requirements.
