# Normalized maker lifecycle: synthetic intake and replay

**Mechanical example only. No observed maker order or economic edge is claimed.**

The [offline intake](../../docs/MAKER_LIFECYCLE_INTAKE.md) checks a complete invented
single-session demo export for OKX BTC-USDT-SWAP. It handles a partial cancellation,
a full fill, a rejection and a repeated execution notification without dropping
failed orders or double-counting fills.

| Check | Retained result |
|---|---|
| Declared orders | 3 |
| Terminal states | 1 canceled, 1 filled, 1 rejected |
| Unique fills / duplicate notifications | 2 / 1 |
| Partially filled orders | 1 |
| Fill notifications received after a cancel response | 1 |
| Contract conversion | 2 contracts × 0.01 BTC × 1 = 0.02 BTC gross |
| Signed native USDT fee change | −0.005 USDT, including a fee credit |
| Mechanical result | LIFECYCLE_RECONCILED |
| Independent source authentication, wallet reconciliation or economic value | Not established |

The late notification is **not proof of a fill after venue cancellation**. Local
receipt and venue execution clocks have different origins. The terminal snapshot
and unique fills reconcile across the entire export without sorting it. Maker
price limits, declared tick/lot sizes and native fee units are checked.

The report's gross fill notional is not a perpetual-wallet cash debit. Zero net
trade-exposure change does not establish a flat account or realized round-trip
profit. There is no order-book counterfactual, avoided-fill estimate, fitted model,
new scientific inference or deployment approval.

The [normalized input](../../research/bot/examples/maker-lifecycle-synthetic.json)
is explicitly synthetic. The [saved output](synthetic-run/report.md) omits its
order/trade/request IDs and is bound to the exact input and implementation.
`--verify` re-evaluates the source and checks the result and both rendered reports,
so reindexing fabricated results or HTML does not make them valid.

```bash
uv run --frozen python -m research.bot.maker_lifecycle \
  --bundle research/bot/examples/maker-lifecycle-synthetic.json \
  --verify reports/maker_lifecycle_20261205/synthetic-run
```

Use a fresh private output directory for new inputs. The intake accepts normalized
demo exports, not arbitrary native OKX CSV files, production logs or credentials.
Native normalization/provenance, independent metadata/clock checks, public-book
joins, wallet accounting and counterfactual identification remain open components.
The [quote-defense evidence gate](../quote_defense_readiness_20261204/report.md)
remains unchanged: actual target-maker evidence and economic value are not established.
