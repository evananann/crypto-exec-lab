# Maker development timing frontier — December 6, 2026

**NO_RECIPE_SELECTED.** This is a training-calendar mechanical analysis of the
three already-inspected public recordings. The original 20 ms recipe and its
readiness failure remain unchanged. There is no new holdout or economic result.

| Original session (UTC) | Planned training timestamps | Pass existing 20 ms gate | Budget for at least 50% (ms) | Budget for at least 95% (ms) | Same source quote at both boundaries, local / leader, at 95% budget |
|---|---:|---:|---:|---:|---:|
| December 2 | 180 | 11 | 55.155 | 235.147 | 20 / 6 |
| December 3 | 180 | 17 | 51.292 | 200.967 | 15 / 10 |
| December 4 | 180 | 69 | 28.479 | 101.437 | 1 / 0 |

The targets illustrate a trade-off, not acceptance SLAs or suggested settings.
All six targets and exact nanosecond budgets remain in the generated report.
The denominator is training timestamps, without duplicating bid/ask features;
it must not be compared directly with the earlier 780 side-opportunities.

Reusing a quote makes that venue's return feature zero by construction. The local
and leader counts can overlap; an unchanged quote can still be valid. Increased
coverage alone does not justify increasing the age limit or establish an edge.

[Generated report](run/report.md) · [Standalone HTML](run/report.html) ·
[Training-only method and reproduction](../../docs/MAKER_POLICY_DEVELOPMENT.md) ·
[Retrospective plan](../../research/bot/examples/maker-development-plan.json)

The numerical engine accepts timing/provenance fields only and excludes admissions
at or after training end. Original archive integrity verification still reads all
source bytes. Full source replay and retained-calculation checks are distinct.
New observations, fitted models, selected policies and orders: **zero**.
