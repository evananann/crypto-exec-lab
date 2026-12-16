# Current research decision

Start with the [two-page memo](../reports/current_decision_20261216/research-memo.pdf),
[readable report](../reports/current_decision_20261216/README.md) or
[machine-readable evidence](../reports/current_decision_20261216/result.json).
This dated synthesis covers seven specified packages through December 16, 2026.
It preserves the [original V1 closeout](V1_CLOSEOUT.md) and every source verdict.

The economic question is whether Binance information improves an OKX decision
beyond local information alone, after execution costs. The decision remains
**DO_NOT_DEPLOY / WITHHOLD_ADVANCEMENT**. The later fixed ridge ablation improves
pooled MAE by 0.004538498800 bps but fails its per-session control screen.
Forecast error reduction cannot be treated as trading profit. Synthetic inference
failures, actual spot-accounting checks and instrument-matched fee quotes remain
separate kinds of evidence.

From the repository root, with the locked Python 3.12 environment:

```bash
.venv/bin/python -m research.bot.current_decision verify --out reports/current_decision_20261216
.venv/bin/python -m research.bot.current_decision export --out /tmp/current-research-decision
```

Export requires a new destination. Verification replays the parent package
checks and derived arithmetic, checks source receipts before and after the
replay, and regenerates all four outputs, including the deterministic PDF.
Reindexing a changed memo, result or PDF does not bypass recomputation.
The synthetic diagnostic requires the recorded NumPy version; an incompatible
environment blocks verification. Original raw-archive selection has its own CI
replay. Neither process independently authenticates venues or historical timing.

The local workbench links to `/current-decision.html`, `/current-decision.json`
and `/current-decision.pdf`. Each GET verifies the complete package before
serving it, with no cache; any required-source failure withholds the result.
Viewing these routes does not refresh an account, place orders or start capture.
The static `report.html` and PDF can also be shared without running a server.

## A finite end goal

The software goal is a supported, structured economic hypothesis producing a
source-linked report with matched controls, costs, uncertainty and an explicit
decision. Unsupported questions and missing evidence must produce an honest
limitation or blocked result. Arbitrary text cannot establish profitable trading.

This synthesis completes the reviewer handoff for the specified evidence.
Advancing the market hypothesis still requires qualified collection, target
perpetual execution validation, a justified inferential design and independently
frozen fresh evaluation. Those are empirical completion gates, not a reason to
keep adding indicators. Hosting remains deferred. A passive maker policy would
require its own evidence and is not validated by a failed taker model.
