# Would faster entry repair the taker economics?

**On the retained recorded-book sample, no: removing the modeled 50 ms entry
delay recovers 0.327555 bps, while zero-delay net markout remains −9.412084 bps
at 5 bps commission per fill.** This is a conditional replay diagnosis, not a
new statistical test or a claim about the best achievable live execution.

| Full retained sample | Signal-mid notional bps |
|---|---:|
| Net markout at 50 ms | −9.739638 |
| Net markout at 0 ms | −9.412084 |
| Paired improvement | +0.327555 |
| Fraction of original conditional shortfall recovered | 3.3631% |

The exact additive bridge separates unchanged gross endpoints, latency drag,
entry/exit half-spreads and entry/exit commissions. Fee costs use each fill's
notional and are converted to the common signal-mid denominator. Entry-notional
return measures are retained separately and never mixed into the bridge. The
zero-delay algebraic break-even commission is approximately **0.293966 bps per
fill**, before unmodeled costs. It is a conditional budget, not an available fee
tier or an execution recommendation.

[Numeric report](../reports/latency_value_20261207/result.json) ·
[Readable report](../reports/latency_value_20261207/report.md) ·
[Printable HTML](../reports/latency_value_20261207/report.html)

## Reproduce

```bash
uv run --frozen python -m research.bot.latency_value export --out data/raw/latency-value
uv run --frozen python -m research.bot.latency_value verify --out data/raw/latency-value
```

The producer first verifies and reaggregates the original November 24 replay.
All **72 phase/delay/fee cells** remain: development, inspected historical holdout,
and full sample; delays 0/25/50/100/250/500 ms; fees 0/1/3/5 bps per fill.
The 0-versus-50 ms contrast is fixed; it selects no winning delay or model.

The full sample covers **22 of 56 planned slots across 21 observed dates**, with
11,441 common-set signals. Aggregation gives equal weight to observed days, then
equal weight to available sessions within each day. It does not invent the missing
slots, convert them to zero returns, restore an unseen holdout, or establish a
population effect. Zero delay is a replay scenario, not a realizable latency
promise or a universal economic upper bound. Quote depth, actual fills and live
execution remain unvalidated. The original scientific disposition remains
`inconclusive_missing_coverage_or_precision`; **DO NOT DEPLOY** remains appropriate.

In the workbench, open “Could the recorded move pay the trading costs?” and then
“Would faster entry solve the observed cost gap?”. The fee selector changes only
the displayed retained scenario; the primary contrast stays fixed at 5 bps.
