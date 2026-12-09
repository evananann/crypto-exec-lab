# What explains the retained execution losses?

The [cost attribution report](../reports/execution_attribution_20261209/README.md)
separates **forecast error**, recorded entry-mid movement, spread crossing and
commissions. The [standalone waterfall](../reports/execution_attribution_20261209/waterfall.svg)
shows every active policy group. Open `/execution-attribution.html` from the local
workbench for a recomputed report and inline chart.

This is deterministic accounting on the unchanged
[retained execution diagnostic](RELEASED_FORECAST_EXECUTION.md), not a new test or
strategy. All three original 130-second calendars, all 390 opportunities and all
three controls remain. Baseline and candidate each act once, at different
timestamps on December 4; both abstain on the first two dates.

## Observed active decisions

These values are **per active opportunity**, not full-calendar means:

| Component (bps) | Local-only baseline | Cross-venue candidate |
|---|---:|---:|
| Signed forecast | +10.198593 | +10.004003 |
| Realized decision-mid markout | -6.620337 | +0.496819 |
| Forecast minus realized mid markout | +16.818930 | +9.507184 |
| Recorded entry-mid change cost | 0 | 0 |
| Both spread crossings | 0.019079 | 0.019108 |
| Commissions | 9.996690 | 10.000248 |
| Quoted net utility | -16.636106 | -9.522538 |

The baseline already loses before commissions. The candidate's small positive
mid markout becomes a loss after spread and fees. Its forecast of approximately
10 bps substantially exceeds the approximately 0.497 bps realized mid move on
that one decision. Forecast error and trading costs are distinct problems.

The recorded entry midpoint equals the decision midpoint for both actions. The
entry-mid-change term is therefore zero on these snapshots. This does not
identify physical network latency, imply instant execution is attainable, or
estimate what a faster trader would have filled. An upgrade's causal value cannot
be inferred from this two-action accounting exercise.

**Decision: retain DO_NOT_DEPLOY and withhold advancement.** These two policy
actions are not enough to establish expectancy, rank models, fit a repair, or
support a fee or infrastructure investment decision. The full original campaign
verdict is unchanged. The JSON emits descriptive accounting states for no actions,
unknown utility, nonpositive gross, positive gross erased by fees, and positive
quoted net only. These classify the recorded arithmetic; they are not promotion
or population-inference decisions.

## Reconciled accounting

For side `s` in `{+1, -1}`, base quantity `q`, decision midpoint `D`, entry
midpoint `A`, exit midpoint `E`, and fee rate `f` bps on each fill:

```text
mid markout    = 10000 * s * (E - D) / D
entry-mid cost = 10000 * s * (A - D) / D
spread cost   = 10000 * (entry half-spread + exit half-spread) / D
commission    = f * (actual entry price + actual exit price) / D
quoted net    = mid markout - entry-mid cost - spread cost - commission
forecast gap  = s * prediction_bps - mid markout
```

Actual entry/exit prices use the same original bid/ask sides as the parent
replay. All bps share its `q × D` notional denominator. Entry and exit commissions
use their own notionals; their combined exposure need not be exactly two.
The module checks this identity against independent cashflow arithmetic and the
parent's recomputed gross, commission and net utilities.
Per-event ratios use a 50-digit Decimal context and a 1e-35 bps reconciliation
tolerance. Parent floating-point outputs are checked within 1e-11 bps absolute
and 1e-12 relative tolerance; displayed summaries are rounded.

Spread is already in the quoted fills. Decomposing it does not charge it again.
The forecast gap is ex-post prediction error, **not a cash cost**, and is excluded
from the realized P&L waterfall. Entry-mid change may be negative when the recorded
price movement helps the intended side; it is not clipped to an adverse cost.

The main report table averages across each full 130-opportunity calendar,
including abstentions. Active-only forecasts and the waterfall have separately
labelled denominators. The opportunity CSV retains 1,170 rows: three policy
controls for every calendar opportunity. Unknown active utilities would withhold
component means and fee frontiers rather than silently remove losses.

## Conditional commission boundary

For fixed actions and unchanged quotes, the commission exposure on opportunity
`i` is `(entry_i + exit_i) / decision_mid_i`. The per-fill rate at which the
equal-opportunity mean quoted utility reaches zero is:

```text
break-even fee = sum(gross_bps_i) / sum(commission_exposure_i)
```

This weighting matches the original equal-opportunity bps estimand. Pooling dollar
gains first would implicitly weight opportunities by their differing notionals.
Abstentions contribute zero to both sums. A policy that never acts has no fee
frontier; it is not assigned a zero fee budget. Unknown utility also withholds the
boundary, with a different explicit status.

The candidate's single recorded action has a conditional break-even commission
of **0.238849 bps per fill**, far below the assumed 5 bps. Strictly positive
quoted utility would require a rate below that boundary, with everything else
fixed. This is not an offered account tier, a fee recommendation or evidence of
a viable strategy. The original 10 bps action threshold remains fixed in this
algebra; changing fees does not rerun selection or predict new trade frequency.

The baseline has a signed boundary of **-3.320807 bps per fill**: no nonnegative
taker fee makes those recorded actions profitable. That negative number does not
estimate a maker rebate opportunity. Passive fills, queue position, cancellation
races and maker adverse selection need a different model and evidence.

## Reproduction and provenance

The accepted parent is the exact published retained execution bundle or a
byte-identical relocated replay. The module verifies its forecast and quote
arithmetic, original calendar and source hashes before computing attribution.
No public price feed, private credential or account connection is used.

```bash
uv run --frozen python -m research.bot.execution_attribution \
  --verify --out reports/execution_attribution_20261209
uv run --frozen python -m research.bot.execution_attribution \
  --out data/raw/execution-attribution-replayed --compare-published
```

Use a fresh output directory. The output includes component metrics, the complete
opportunity CSV, a deterministic standalone SVG, readable Markdown/HTML and
checksums. Verification recomputes all outputs, including the chart, and rejects
altered metrics or plots even when their checksums are rewritten.

For raw-line verification, first run the original archive replay in
[the parent reproduction instructions](RELEASED_FORECAST_EXECUTION.md), then pass
that reconstructed bundle as `--source`. Original-source CI executes this chain
offline after its existing public downloads. Attribution alone verifies derived
arithmetic; it does not reopen source tapes or authenticate market-message origin.

No threshold, model, date, fee tier or block size is selected. Original writer
clock, BBO fill, funding/borrowing, additional impact, execution-validation and
host-qualification limitations remain. Fresh target-matched observations are
needed before advancing a new candidate or drawing a population conclusion.
