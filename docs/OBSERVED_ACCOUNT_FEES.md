# Recorded account fees for future cost planning

The lab now has a bounded, GET-only snapshot of the configured OKX demo account's
fee quotes for BTC-USDT spot and BTC-USDT-SWAP. All five declared lookups completed:
account configuration, both instrument metadata records, and both fee profiles.
The capture submits no orders and makes no account changes.

[Read the saved report](../reports/account_fees_20261216/README.md), or open
**Inspect the captured account fee quotes** in the workbench's execution-validation
section. The workbench verifies the saved snapshot offline; viewing it does not
refresh rates or use account credentials.

## Observed planning inputs

| Demo instrument | Matched fee group | Ordinary maker cost, bps/fill | Taker cost, bps/fill |
|---|---:|---:|---:|
| BTC-USDT spot | 12 | 10 | 20 |
| BTC-USDT-SWAP, linear USDT settlement | 4 | 2 | 5 |

These are reported profile quotes at the recorded local capture time. They do
not establish charges in a past experiment or a production account. In
particular, the snapshot does not retrospectively validate the original study's
5 bps assumption. The spot quote agrees numerically with the 0.002 fraction used
in the retained spot rehearsal; the past fills retain their separate evidence.

For **two equal-notional fills on the same venue and market**, the fee-only
planning sums are:

| Instrument | Taker + taker | Maker + taker | Maker + maker |
|---|---:|---:|---:|
| Spot | 40 bps | 30 bps | 20 bps |
| USDT perpetual | 10 bps | 7 bps | 4 bps |

A maker role is an assumption, not a guarantee that a limit order will receive
maker classification. These sums exclude changing exit notional, spreads,
slippage, impact, funding, borrow and a hedge on another venue. They are not total
round-trip friction, a lower cost bound or expected strategy returns. The
reported ordinary maker quotes are commissions, not maker rebates.

The captured account mode is **1, spot-only**. The API returned a derivative fee
profile despite that mode. Consequently profile availability cannot establish
perpetual trading permission, wallet readiness or target execution capability.
The report keeps target tradability and execution validation unestablished.

## Match the contract and preserve the provider's sign

Official references:

- [OKX account fee-rate API](https://my.okx.com/docs-v5/en/#trading-account-rest-api-get-fee-rates).
- [Official SDK get_fee_rates implementation](https://github.com/okxapi/python-okx/blob/main/okx/Account.py).

The requests specify `instId=BTC-USDT` for SPOT and `instFamily=BTC-USDT` for SWAP.
The returned `feeGroup` must contain exactly one group matching the instrument's
metadata `groupId`, under the matching instrument type. Spot additionally checks
BTC base and USDT quote. The swap checks its family, linear contract type, BTC
contract-value currency and USDT settlement. Missing groups, duplicate group IDs,
ambiguous responses, unsupported rates or identity mismatches withhold the whole
affected fee stencil. Deprecated `makerU`/`takerU` and unscoped headline fields
are not substituted. RPI maker quotes are separate from ordinary maker quotes.

The provider contract states that positive maker/taker rates represent rebates
and negative rates represent commissions. Thus `cost_bps = -signed_rate * 10000`.
A positive maker quote is retained as a negative cost, not changed with `abs()`.
Delivery/exercise conventions are outside this spot/perpetual calculation.

The official contract also states: **“The Open API will not reflect zero-fee
trading.”** Promotions need separate confirmation. This snapshot therefore
reports the available profile without claiming a verified all-in fee schedule,
production fee tier or historical fee tier.

## Capture, privacy and recovery

`fee_profile_capture` freezes the five lookup definitions and implementation
hashes, stores source copies, and fsyncs each request intent before calling the
existing redirect-disabled demo client. Each parsed result or sanitized client
error is retained before the next lookup. API errors remain in the transcript;
there is no retry or substitution. An interrupted capture remains an invalid
prefix and cannot be resumed or overwritten under the same path.

The private capture is owner-only and stays outside the repository. It contains
**parsed client response arrays**, not original HTTP bodies, authentication
headers or wire timings. The underlying client also makes public time requests
for signing; the five transcript lookups are not a measured transport-request
count. Local clocks and hashes do not independently authenticate UTC enrollment,
account identity or venue messages.

Public fields are allowlisted. Native account IDs, arbitrary response fields and
credentials are excluded. The fixed public packet is digest-pinned, while source,
query identity, fee-group matching, arithmetic and rendered outputs are rechecked.
Public verification does not repeat the private API call.

```bash
uv run --frozen python -m research.bot.account_fees verify \
  --out reports/account_fees_20261216
uv run --frozen python -m unittest tests.test_fee_profile_capture \
  tests.test_account_fees -v
```

A separately requested refresh can capture a new private snapshot with the
existing demo credentials in secure runtime variables:

```bash
uv run --frozen python -m research.bot.fee_profile_capture capture \
  --region eea --private-out /private/fresh-fee-capture
```

Use a fresh directory. A refresh does not overwrite this fixed publication,
change a case or authorize orders. The original private capture can be re-audited
against this public packet with `account_fees audit-private --private-root PATH
--out reports/account_fees_20261216`.

**Decision: DO_NOT_DEPLOY.** The snapshot supplies scoped cost-planning metadata.
A future experiment must refresh and bind relevant cost inputs, satisfy account
and collection requirements, and validate execution on its intended instrument.
