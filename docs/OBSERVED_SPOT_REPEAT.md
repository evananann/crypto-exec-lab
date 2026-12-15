# Later observed cash-spot execution check

This milestone adds actual demo execution observations: three new round trips,
six orders, and 55 concurrent REST BBO snapshots under the unchanged
[spot validation protocol](../research/decision_study/spot_validation_protocol.json).
The protocol and helper sources were copied into a private enrollment journal
before capture. All three attempts completed and reconciled. Original account
records remain outside the repository.

[Read the full comparison](../reports/spot_repeat_20261215/README.md) or start the
local workbench and select **Compare the later observed cash-spot demo batch**
in the execution-validation section. The HTML and JSON endpoints verify the
published observations, source bindings and arithmetic before returning a result.
The workbench and the new verification module submit no orders.

## Measured finding

At the protocol's unchanged 50 ms comparison cutoff:

| Metric | Earlier retained batch | Later observed batch |
|---|---:|---:|
| Completed round trips | 3 | 3 |
| Observed orders | 6 | 6 |
| Price comparisons available | 6 | 6 |
| Mean signed price error, bps | -0.816845 | +0.074142 |
| Maximum absolute price error, bps | 5.009338 | 0.444850 |
| Quantity mismatch orders | 0 | 0 |
| Native-fee mismatch orders | 1 | 0 |
| Local HTTP round-trip range, ms | 313.464–331.109 | 317.952–336.691 |

Positive signed error means an adverse price difference relative to the replay.
Five later fills matched their replay price; one buy was approximately 0.445 bps
worse. All three later native cash/inventory audits reconciled and final trial
BTC residuals were zero. The later aggregate opening filled notional was
5.395924 USDT; net cash change was -0.022777237184 USDT. This is execution-
rehearsal cash flow, not a strategy return or USD valuation.

The two batches stay separate; this is not evidence that execution improved.
They cover different short conditions and no acceptance tolerance or trend test
was preregistered. Both batches' errors and all six fixed delay assumptions remain
in the machine-readable result. At 250 ms the later price errors happen to be
zero; that delay is not selected or fitted. At 500 ms all six hypothetical quote
cutoffs occur after observed HTTP responses, so those rows cannot represent
pre-fill forecasts. Local HTTP round trips do not measure one-way wire delay or
matching-engine arrival.

## What the audit establishes

The private export rechecks every original journal hash, accounting audit,
comparison result and frozen source copy. It also checks:

- All three declared attempts, without replacing a failure or dropping an order.
- Unique client, native order, bill and trade identities across the later batch.
- Continuity of the native account balances between attempts.
- Local journal order and a freeze before the quote capture and order records.
- Native BTC/USDT fee handling and cash/inventory conservation.

Only allowlisted fields are exported. Credentials, native order/client/fill IDs,
absolute account balances and raw private response bodies are omitted. Original
private records are required to repeat that identity and balance audit. Public
verification checks the fixed redacted data and arithmetic only; it never claims
to repeat private authentication or independently authenticate the venue.

The observation digest is pinned in the verifier. Replacing file checksums,
changing timestamps, altering a reconciled result or substituting an invented
batch cannot reproduce this publication with the unchanged source. Hashes and
local journal ordering still do not prove independently authenticated enrollment,
UTC chronology or venue-source authenticity.

## Reproduce without credentials or transactions

```bash
uv run --frozen python -m research.bot.spot_repeat verify \
  --out reports/spot_repeat_20261215
uv run --frozen python -m unittest tests.test_spot_repeat -v
```

The fixed report is an offline reproduction interface, not a generic ingestion or
trading command. Original private-source export and re-audit are available only
with the matching private batch and its original summary:

```bash
uv run --frozen python -m research.bot.spot_repeat audit-private \
  --private-root /private/original-batch \
  --summary /private/original-summary \
  --out reports/spot_repeat_20261215
```

The separate existing demo runner requires demo credentials and an explicit
`--execute-demo` flag. Repeating it creates a different batch requiring separate
review and publication; it does not overwrite this report or expand its sample.

## Research decision

**DO_NOT_DEPLOY.** The later batch extends the observed cash-spot engineering
check and exposes a nonzero fill-price approximation error. Successful fills do
not identify rejection, cancel-race, partial-fill or timeout probabilities.
Actual exit sizes depend on actual entry fills and base fees, so replay conditions
on submitted orders rather than independently reproducing a policy lifecycle.

Cash-spot results cannot validate BTC perpetual execution. Target-instrument
execution, prospective policy evaluation, acquisition qualification and justified
inference remain open. The account's separate read-only capability check is not
part of this public fill receipt. No account-mode change or swap submission was
performed for this batch, and no historical campaign decision is altered.
