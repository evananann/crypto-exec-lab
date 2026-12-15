# Native execution error attribution

**Exact accounting on retained demo orders; DO_NOT_DEPLOY.**

A raw fee difference is not automatically a fee-rate error. For the earlier 50 ms sell discrepancy, the observed fill price changes the commission base. The original raw mismatch count remains unchanged. All 12 orders and six fixed delays remain in JSON and CSV; this adds no observations.

Declared per-fill fee fractions: earlier 0.002, later 0.002. Buy fees use BTC quantity; sell fees use USDT notional. Negative fee amounts are outflows.

## Native cash differences at the original 50 ms cutoff

Positive means observed native cash flow exceeds the same-order replay, not trading profit. BTC and USDT are separate units.

| Batch | Currency | Quantity effect | Price effect | Total fee effect | Observed minus replay |
|---|---|---:|---:|---:|---:|
| earlier | BTC | 0 | 0 | 0 | 0 |
| earlier | USDT | 0 | 0.001268056 | 0.000000055888 | 0.001268111888 |
| later | BTC | 0 | 0 | 0 | 0 |
| later | USDT | 0 | -0.00008 | 0 | -0.00008 |

## Fee errors at 50 ms, in each modeled native fee currency

The four components sum exactly to the raw error. Both native-currency vectors remain in JSON; a currency mismatch does not become an estimated fee-rate change.

| Batch / order | Currency | Raw fee error | Prediction arithmetic | Quantity basis | Price basis | Observed-basis residual |
|---|---|---:|---:|---:|---:|---:|
| earlier / attempt-1-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| earlier / attempt-1-sell | USDT | 0 | 0 | 0 | 0 | 0 |
| earlier / attempt-2-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| earlier / attempt-2-sell | USDT | 0.000000055888 | 0 | 0 | 0.000000055888 | 0 |
| earlier / attempt-3-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| earlier / attempt-3-sell | USDT | 0 | 0 | 0 | 0 | 0 |
| later / attempt-1-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| later / attempt-1-sell | USDT | 0 | 0 | 0 | 0 | 0 |
| later / attempt-2-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| later / attempt-2-sell | USDT | 0 | 0 | 0 | 0 | 0 |
| later / attempt-3-buy | BTC | 0 | 0 | 0 | 0 | 0 |
| later / attempt-3-sell | USDT | 0 | 0 | 0 | 0 | 0 |

## Complete fixed-delay audit

| Batch | Delay (ms) | Attributed / total | Original raw fee mismatches | Observed-basis residual orders |
|---|---:|---|---:|---:|
| earlier | 0 | 6 / 6 | 1 | 0 |
| earlier | 25 | 6 / 6 | 1 | 0 |
| earlier | 50 | 6 / 6 | 1 | 0 |
| earlier | 100 | 6 / 6 | 1 | 0 |
| earlier | 250 | 6 / 6 | 1 | 0 |
| earlier | 500 | 6 / 6 | 1 | 0 |
| later | 0 | 6 / 6 | 0 | 0 |
| later | 25 | 6 / 6 | 0 | 0 |
| later | 50 | 6 / 6 | 0 | 0 |
| later | 100 | 6 / 6 | 0 | 0 |
| later | 250 | 6 / 6 | 0 | 0 |
| later | 500 | 6 / 6 | 0 | 0 |

The observed-basis check conditions on realized quantities and notionals. A zero residual is not an independent prediction, verified fee tier or execution validation. Raw source results remain intact.

- Post-inspection accounting attribution of the same twelve anonymous orders from two specified short demo cash-spot batches. The 72 trace rows reuse those orders at six fixed delays; they are not 72 trades, new observations or independent experiments.
- A raw fee prediction error can arise from a changed quantity or fill-price basis. The observed-basis residual additionally includes fee-rule, rounding, rebate or currency differences; it alone does not identify an incorrect commission rate. No rate or best delay is fitted.
- Native BTC and USDT vectors remain separate. There is no implicit currency conversion, mark-to-market wealth calculation or assumption that USDT equals USD.
- Exact identities explain accounting differences; they do not establish predictive accuracy, target-perpetual validation, a verified account fee tier, market alpha, calibrated latency or future execution quality.
- Same-order replay conditions on actual submitted orders and actual exit sizes after entry fees. REST quote cutoffs and client HTTP times do not identify the matching-engine book or one-way arrival time. Post-response cutoffs remain labelled.
- Missing or non-full predictions retain their rows and withhold the entire affected batch/delay component total. No unknown loss or fee is replaced by zero and no condition is selected away.
- Parent publications and historical mismatch counts remain unchanged. Public verification replays pinned redacted data and source bindings, not private native identities, balances, source authenticity or independently registered chronology.
