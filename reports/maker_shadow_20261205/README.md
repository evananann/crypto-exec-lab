# Real-source reference-policy diagnostic — December 5, 2026

**Finding: BLOCKED_FEATURE_COVERAGE.** The unchanged reference rule can decide on
only **150 / 780 side-opportunities (19.23%)** in the three original released
recordings. Its 20 ms quote-age requirement fails at the remaining 630 points.
An older unchanged quote is not proof of packet loss or bad recording quality.

| Original session | Planned side-opportunities | Available | Missing | Local cancels | Candidate cancels | Different actions |
|---|---:|---:|---:|---:|---:|---:|
| December 2 | 260 | 20 | 240 | 0 | 0 | 0 |
| December 3 | 260 | 26 | 234 | 1 | 0 | 1 |
| December 4 | 260 | 104 | 156 | 6 | 4 | 2 |

Both bid and ask are retained at every one of the 130 original evaluation times
per session. They share features and are not independent replications. Counts of
cancellations and differences describe available decisions only; no economics is
estimated on that selected subset. No parameter was tuned to improve these counts.

[Generated report](run/report.md) · [Standalone HTML](run/report.html) ·
[Full scope and reproduction](../../docs/MAKER_SHADOW_REPLAY.md) ·
[Retrospective plan](../../research/bot/examples/maker-shadow-plan.json)

The trace files retain native-nanosecond availability, quote prices and references
to the original public raw records. Retained-calculation verification and full
original-source replay are separate checks. The latter rechecks all source bytes
and reproduces the complete output using the three public Release archives.

**Decision:** this reference recipe needs development before forward evaluation.
There is no estimate of fill probability, cancellation savings or profit. The
closed forecast campaign's rejection is unchanged. New observations, model fits,
orders and added independent replications: **zero**.
