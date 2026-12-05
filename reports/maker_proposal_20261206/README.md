# Draft fallback policy action audit — December 6, 2026

**DRAFT_NOT_REGISTERED. No economic result or forward advancement.**

The new proposal retains the original 20 ms freshness gate and both original score
formulas. It defines actions explicitly when local or leader information is
unavailable, without rewriting the failed parent.

| Original session (UTC) | Defined action pairs | Both features available | Shared local-risk cancel branch | Leader fallback to local | Local / candidate cancel intents |
|---|---:|---:|---:|---:|---:|
| December 2 | 260 / 260 | 20 | 218 | 22 | 218 / 218 |
| December 3 | 260 / 260 | 26 | 210 | 24 | 213 / 212 |
| December 4 | 260 / 260 | 104 | 116 | 40 | 126 / 124 |

Action completeness is **780/780**; joint feature availability remains **150/780**.
The 544 shared risk-cancel cases and 86 leader fallbacks are not new information
or estimated savings. Always keep remains a control. Bid/ask opportunities share
features and do not supply independent replications.

Cancellation can miss profitable fills, fail or arrive late. There are no maker
fills or counterfactual utilities in these quote-only recordings. All counts are
retrospective; no policy is selected for future evaluation or execution.

[Generated audit](run/report.md) · [Standalone HTML](run/report.html) ·
[Versioned manifest](../../research/bot/examples/maker-fallback-v2.json) ·
[Behavior, limitations and reproduction](../../docs/MAKER_FALLBACK_PROPOSAL.md)

Every derived action is recomputed from the same verified parent quote traces.
Full original-source reproduction first replays the exact public archives, then
requires byte-equivalent parent and proposal outputs. New observations, model
fits, added independent replications and submitted orders: **zero**.
