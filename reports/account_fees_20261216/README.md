# Observed demo account fee quotes

**Point-in-time cost inputs. DO_NOT_DEPLOY.**

Local capture timestamp: 2026-12-16T01:56:00.196155+00:00. Account mode: 1. Swap account-mode compatibility: False. A returned rate does not establish tradability.

| Instrument | Fee group | Status | Signed maker fraction | Signed taker fraction | Maker cost (bps/fill) | Taker cost (bps/fill) |
|---|---|---|---:|---:|---:|---:|
| BTC-USDT | 12 | INSTRUMENT_GROUP_RATE_REPORTED | -0.001 | -0.002 | 10 | 20 |
| BTC-USDT-SWAP | 4 | INSTRUMENT_GROUP_RATE_REPORTED | -0.0002 | -0.0005 | 2 | 5 |

Negative provider rates are commissions; positive provider rates are rebates. The cost columns reverse that sign. Values are matched through the instrument metadata groupId, without legacy-field substitution.

## Equal-notional, same-venue two-fill fee stencil

Fees only: spreads, arrival effects, funding, borrow and other-venue hedge fees are excluded. Maker classification is assumed for maker rows.

| Instrument | Taker + taker (bps) | Maker + taker (bps) | Maker + maker (bps) |
|---|---:|---:|---:|
| BTC-USDT | 40 | 30 | 20 |
| BTC-USDT-SWAP | 10 | 7 | 4 |

These rates support scoped planning for a future experiment. The snapshot does not reprice historical results, change any case or validate target fills. Refresh and bind the relevant quote before a future study.

- One recorded demo account snapshot. Quoted profile rates are not historical fee validation, guaranteed future charges, production fee tiers or proof of a zero-fee promotion. The official API explicitly does not reflect zero-fee trading programs.
- The primary match uses instrument type and the instrument metadata groupId. Deprecated makerU/takerU and unscoped headline fields are not substituted for a missing or ambiguous matching fee group. Ordinary maker rates are distinct from RPI maker programs.
- Provider maker/taker signs are preserved: negative is commission and positive is rebate. Cost bps reverses that sign. Negative quoted maker cost does not prove a profitable maker policy or that an order will earn maker classification.
- Two-fill fee sums assume equal notionals and the stated liquidity roles on the same venue and market. Exit-notional changes, bid/ask spread, market impact, slippage, funding, borrow and the other venue of a hedge are excluded. This is a planning stencil, not realized round-trip friction or strategy P&L.
- A derivative fee response does not establish account-mode compatibility, instrument trading permissions, wallet readiness or target-instrument fill validation. No account mode is changed and no order is placed.
- Original parsed client data and local timing were checked privately during redaction. The capture is not a raw HTTP/wire journal. Public hashes and replay do not independently authenticate the account, venue or UTC chronology; credentials, native account identifiers and arbitrary response fields are omitted.
- All five declared lookups remain, including errors and unsupported identity. Unknown rates withhold the complete affected fee stencil; another market or legacy field is not used as a fallback. Snapshot refresh is required before a separately planned future experiment. Existing cases and historical costs are not changed.
