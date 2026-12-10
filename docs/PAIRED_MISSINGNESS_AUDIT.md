# What missing measurements leave unresolved

The [decision journal](COST_GATE_TRIAL_JOURNAL.md) correctly withholds a strict
comparison mean when either utility is unknown. This separate diagnostic asks a
narrower question: **what can cancel algebraically, and what missing differences
could change the descriptive comparison?** It never edits the original report.

For a fixed contrast on an N-opportunity calendar, write:

```text
full-calendar mean difference = (K + sum of unresolved differences) / N
```

`K` is the sum of observed paired differences plus explicitly conditional zeros.
It is not a survivor average. Every opportunity and all five original contrasts
remain in the audit and the downloadable row-level CSV.

## Shared actions can cancel conditionally

In this sandbox, policies share quantity, timing, fees, quotes and the same
deterministic execution utility rule. If both chose the same **known** action at
the same opportunity, a finite common utility completion `u` gives `u - u = 0`.
The audit can therefore recover a conditional relative comparison even when both
absolute means remain unknown. It does **not** replace either absolute utility
with zero, fill a missing measurement or change the source's strict mean.

This is a **shared-utility completion assumption**, not evidence of matching real
fills. Equal order intents can experience different fills in reality. Insufficient
depth can make full-size utility undefined; cancellation does not make that fill
feasible. Such a zero remains conditional on the hypothetical common finite
completion, even when the source reports insufficient depth. The original
execution limitation and unknown absolute outcome remain visible.

Two unknown actions (`None`) never cancel. Different known actions with an
unknown member utility remain unresolved. Known abstentions retain their original
zero utility. Contradictory shared-action records fail validation rather than being
hidden behind cancellation. The diagnostic first verifies the complete original
result and its explicitly supplied journal ID.

## Unresolved-average tipping value

If M paired differences remain unresolved, the average needed to reach a zero
full-calendar comparison is:

```text
unresolved average for zero = -K / M
```

Their actual average must exceed this value for a strictly positive descriptive
comparison, conditional on any cancellations. This is an algebraic threshold,
**not an estimate, imputation, confidence interval, plausible bound or missing-at-
random assumption**. No mean is supplied while unresolved pairs remain. When
M is zero, the threshold is not applicable. Absolute profitability remains a
separate question even if every paired difference cancels or is observed.

## Reproduce the invented example

```bash
uv run python -m research.bot.paired_missingness demonstration \
  --out /tmp/paired-missingness-example
uv run python -m research.bot.paired_missingness verify-demonstration \
  --out reports/paired_missingness_synthetic_20261210
```

The [published cases](../reports/paired_missingness_synthetic_20261210/README.md)
reuse the exact synthetic complete/missing trial from the prior release. In the
missing case, all four active policies chose buy at the missing opportunity:

| Comparison family | What remains available |
|---|---|
| Three contrasts between active policies | One conditional shared-action cancellation each; conditional means match the complete invented example |
| Two contrasts against doing nothing | The active missing utility does not cancel; means stay withheld and tipping values are shown |
| Four active policies' absolute means | Still unknown; no utility has been imputed |

The match to the complete invented case checks the method. It supplies no market
finding, inference, validated cancellation assumption or permission to advance.

For a supplied **verified trial result**, retain the independently preserved
`TRIAL_JOURNAL_ID` from decision recording, then use fresh private output paths:

```bash
uv run python -m research.bot.paired_missingness audit \
  --source /private/trial-result \
  --expected-journal-id "$TRIAL_JOURNAL_ID" \
  --out /private/missingness-audit
uv run python -m research.bot.paired_missingness verify \
  --out /private/missingness-audit \
  --expected-journal-id "$TRIAL_JOURNAL_ID"
```

The output embeds the original result for relocation and replay, its original
absolute means and coverage flags, all per-opportunity paired rows, method/source
hashes, JSON, Markdown and HTML. It includes private raw inputs. Supplied-data
outputs must stay outside the checkout; do not recover the supposed original pin
from an untrusted bundle and call that an independent commitment check.

The workbench's `/paired-missingness.html` route verifies only the fixed synthetic
publication. It accepts no private source path and creates no studies or orders.

All results remain descriptive. No confidence interval, hypothesis rejection,
automatic selection, model change or deployment is produced. Source freshness,
authenticated chronology, qualified collection, target execution validation and
dependence-aware prospective design remain separate unmet evidence gates.
