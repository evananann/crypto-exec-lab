# Conditional maker policy economics — December 5, 2026

**Synthetic mechanics only. Decision: assumption-sensitive; maker economic value
remains unestablished.** The toy price and quantities are invented arithmetic
fixtures, not current market observations or proposed order sizes.

| Shared scenario | Candidate − local (bps) | Candidate − always keep (bps) |
|---|---:|---:|
| Fast cancellation | +3.833333 | +3.666667 |
| Queue ahead uncertain | +1.833333 | +1.666667 |
| Cancellation ineffective through horizon | −0.166667 | −0.333333 |

The calculation counts both avoiding adverse fills and losing profitable fills,
including maker charges and explicit hypothetical cancel request costs. All three
joint scenarios apply to both policies, on the same three opportunities. These
are marked inventory utility differences, not realized strategy returns. No
statistical inference, empirical savings or deployment clearance is supplied.

[Generated report](synthetic-run/report.md) · [Standalone HTML](synthetic-run/report.html)
· [Input fixture](../../research/bot/examples/maker-policy-synthetic.json)
· [Method and reproduction](../../docs/MAKER_POLICY_ECONOMICS.md)

Reproduce into a fresh directory or verify this retained run using the CLI in the
method document. There are zero new market observations and zero submitted orders.
The existing forecast rejection and observed spot-only account blocker remain.
