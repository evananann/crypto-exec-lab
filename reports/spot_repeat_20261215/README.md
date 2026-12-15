# Later observed cash-spot execution check

**Three new demo round trips; perpetual validation remains unestablished. DO_NOT_DEPLOY.**

The unchanged protocol was locally frozen before capture. The later batch completed all three attempts and reconciled fills, fees and native inventory/cash changes. Earlier and later batches remain separate.

| Batch | Orders | Quotes | 50 ms evaluable errors | Mean signed price error (bps) | Max absolute error (bps) | Quantity / fee mismatches | HTTP RTT range (ms) |
|---|---:|---:|---:|---:|---:|---|---|
| Earlier retained | 6 | 55 | 6 | -0.816845 | 5.009338 | 0 / 1 | 313.464–331.109 |
| Later observed | 6 | 55 | 6 | 0.074142 | 0.444850 | 0 / 0 | 317.952–336.691 |

Later batch opening filled notional: **5.395924 USDT**. Net cash change: **-0.022777237184 USDT**; residual inventory: **0E-8 BTC**. Signed native fee changes: BTC -2.4E-7, USDT -0.010767829184. These are execution-rehearsal cash flows, not strategy returns.


## All fixed delay sensitivities for the later batch

| Assumed delay (ms) | Evaluable / submitted | Mean signed error (bps) | Max absolute error (bps) | Cutoffs after HTTP response |
|---|---|---:|---:|---:|
| 0 | 6 / 6 | 0.385507 | 1.868194 | 0 |
| 25 | 6 / 6 | 0.385507 | 1.868194 | 0 |
| 50 | 6 / 6 | 0.074142 | 0.444850 | 0 |
| 100 | 6 / 6 | 0.074142 | 0.444850 | 0 |
| 250 | 6 / 6 | 0.000000 | 0.000000 | 0 |
| 500 | 6 / 6 | -0.022239 | 0.133434 | 6 |

## Interpretation

A reconciled ledger is not exact fill prediction. Any price discrepancy remains an observed error; no acceptance tolerance was preregistered and none is fitted afterward. Zero quantity/fee errors do not establish market calibration. Preserve both batches and require target-matched, separately planned execution evidence.

- Two specified short cash-spot demo batches, not a complete account history or independent market replications. All three later attempts and all six delay assumptions are retained; no best delay or price-error threshold is selected.
- The protocol was copied and locally journaled before the later capture. Local clocks, source hashes and supplied journals do not independently authenticate enrollment, exchange messages or UTC chronology.
- Private original fill identities and starting/ending balances were checked during export. Public replay verifies only the pinned redacted observations, arithmetic and source bindings; it does not repeat private account authentication.
- Cash-spot agreement does not validate perpetual fills or establish swap account capability. This batch makes no account-mode change or swap submission.
- Same-submitted-order replay conditions on actual orders, including exit quantities after actual entry fees. It is not a replay of an independent trading policy, expected profit, market alpha or production fill calibration.
- REST BBO snapshots leave the book between observations unknown. A 50 ms quote cutoff is an assumed comparison time; local HTTP round trips include client/proxy/server work and do not identify matching-engine arrival.
- Successful round trips cannot establish rejection, partial-fill, cancel-race or timeout probabilities. No significance, confidence interval, pooling, formal advancement or deployment is authorized.
