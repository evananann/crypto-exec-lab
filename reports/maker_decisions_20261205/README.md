# Causal reference policy replay — December 5, 2026

**Synthetic mechanics only. Economic result: assumption-sensitive. No empirical
maker edge or trading authorization.** All prices, quantities and history are
invented arithmetic fixtures, not current markets or proposed order sizes.

| Opportunity | Quote side | Receipt cutoff | Local action | Augmented action |
|---|---|---:|---|---|
| op-0 | bid | 999950 ms | KEEP | CANCEL |
| op-1 | bid | 1000950 ms | KEEP | CANCEL |
| op-2 | ask | 1001950 ms | CANCEL | KEEP |

The same reference formula derives every action from quote receipts preceding the
cutoff. No outcome, queue scenario or future endpoint enters that calculation.
The resulting paired economics reproduce the earlier synthetic example exactly:
fast cancellation is positive against both controls, ineffective cancellation is
negative, and all scenarios remain visible. Canceling profitable fills counts as
a loss. The result cannot establish real-world savings or validated fill behavior.

[Generated decision and economic report](synthetic-run/report.md) ·
[Standalone HTML](synthetic-run/report.html) ·
[Complete synthetic input](../../research/bot/examples/maker-decisions-synthetic.json) ·
[Recipe, scope and reproduction](../../docs/CAUSAL_MAKER_DECISIONS.md)

Both identities are perpetual instruments, with a declared common receipt clock.
Authenticity and alignment are not independently verified. There are zero new
market observations, fitted models or orders. The original closed campaign,
quote-defense registration status and account-mode blocker remain unchanged.
