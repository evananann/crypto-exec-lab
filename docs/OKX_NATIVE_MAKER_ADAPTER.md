# Native OKX maker capture adapter

This offline adapter translates selected **native REST request/response bodies**
and their original local capture times into the
[normalized lifecycle contract](MAKER_LIFECYCLE_INTAKE.md). It submits no orders,
reads no credentials and never connects to OKX. The current fixture is synthetic;
no empirical maker evidence is created by adding a field mapper.

## Run and replay

```bash
uv run --frozen python -m research.bot.okx_maker_adapter \
  --source research/bot/examples/okx-maker-native-synthetic.json \
  --out data/raw/native-maker-example
uv run --frozen python -m research.bot.okx_maker_adapter \
  --source research/bot/examples/okx-maker-native-synthetic.json \
  --verify data/raw/native-maker-example
```

The [complete fixture](../research/bot/examples/okx-maker-native-synthetic.json)
uses native fields such as `clOrdId`, `ordId`, `sCode`, `accFillSz`, `fillSz`,
`fillTime` and `execType`. Field selection, ID correlation and unit translation
are automatic once the capture envelope exists; do not manually invent missing
observations. The [retained conversion](../reports/native_maker_adapter_20261205/README.md)
is an explicit mechanical example.

For observed captures, keep source and output private, outside the public
repository. `evidence_kind: user_supplied` outputs inside this checkout are refused.
The source is not copied. Normalized IDs become stable local aliases and the session receives a source-derived
token. That token avoids a shared generic session name; it does not authenticate
clock continuity or independent observations. Financial
amounts, local timings and source hashes remain potentially sensitive. This is
not an anonymization or independent venue-authentication guarantee.

## Why order-history downloads are insufficient

REST history and CSV timestamps describe venue records. They cannot reconstruct
the original local submission, acknowledgment, cancel request or receive times.
The existing history exporter expressly preserves that limitation. History alone
therefore cannot be converted into a supposedly complete timed lifecycle.

A capturing client must retain the envelope below **when the events occur**, with
original request/response bodies and one uninterrupted monotonic clock session.
This module does not install such a recorder or upgrade older journals that lack
native bodies. Existing journals cannot be repaired by substituting `cTime`,
`uTime`, gateway `inTime/outTime`, history download time or an assumed 50 ms delay.

## Capture envelope

One bounded JSON file has exactly `schema_version` (integer 1), `evidence_kind`
(`synthetic`/`user_supplied`), `environment` (`demo`), `api_origin`
(`https://www.okx.com`/`https://eea.okx.com`), `session_id`, `clock`
(`local_monotonic_ns`), `declared_client_ids`, `instrument_received_ns`,
`instrument_response` and `events`. Declared client IDs must be unique 1–32
alphanumeric strings and include unsuccessful or uncertain attempts.

`instrument_response` is the retained native envelope from the public instruments
endpoint: `code: "0"`, one `data` item, linear `SWAP`, and the explicit BTC/USDT
contract fields required by the normalized schema. Its local receipt must precede
the first captured event. An empty `ctMult` is unsupported, never guessed to be 1.
The timestamp and response are still caller supplied, not authenticated by this
adapter.

Each event contains `kind`, integer `local_ns`, and the exact `path` below. Send
records also contain a unique local `request_id` and the native request `data`.
Receive records contain the matching `request_id`, integer `http_status`, and
native `response`. Snapshot records contain `http_status` and `response` only in
addition to the common fields. Do not include authentication headers or credentials.

| Kind | REST path | Translation |
|---|---|---|
| `order_send` | `/api/v5/trade/order` | Original POST body defines intent. Requires explicit target instrument, client ID, cross/isolated mode and `post_only`. A snapshot never creates an intent. |
| `order_receive` | `/api/v5/trade/order` | Only HTTP 200, envelope `code: "0"` and item `sCode: "0"` establish acceptance. The returned client ID must match the original operation. |
| `cancel_send` | `/api/v5/trade/cancel-order` | Original request defines cancel attempt. If both IDs are present, they must agree with the witnessed mapping; an unknown venue ID is not trusted merely because it appeared in a cancel request. |
| `cancel_receive` | `/api/v5/trade/cancel-order` | Successful native request acceptance becomes a cancel response, never a terminal canceled state. |
| `order_snapshot` | `/api/v5/trade/order` | Native terminal `filled`/`canceled` maps to a reconciled terminal snapshot. Live/partial snapshots remain counted; conflicting or regressing terminal evidence blocks conversion. |
| `fills_snapshot` | `/api/v5/trade/fills` or `/api/v5/trade/fills-history` | Each native fill becomes an execution notification at the original response's local receipt time. Preserve repeated executions for the downstream deduplication check. |

Paths and kinds are fixed; arbitrary endpoints, batch-order payloads, production
mode, WebSocket envelopes and bulk CSVs are not supported by this version.
Native bodies may contain additional venue fields; only the documented selection
is translated. Those other fields are retained by the private original's hash,
not certified as audited accounting.

## Native semantics and uncertainty

The mapping follows the official [OKX V5 documentation](https://my.okx.com/docs-v5/en/),
reviewed for order placement, cancel order, fills history, instruments and error
codes. The retained source review records the fetched documentation's byte hash.

- Both envelope `code` and per-item `sCode` matter. A top-level success cannot
  override a failed item. This version has **no definitive rejection-code catalog**:
  all non-success order/cancel responses remain unresolved, including errors that
  may later admit a separately reviewed classification. No rejection or zero-fill
  terminal state is fabricated from an arbitrary error code.
- OKX error `50004` explicitly leaves success/failure uncertain. Such a timeout,
  non-200 response or unavailable snapshot is retained in counters; missing
  acceptance evidence remains missing in the normalized lifecycle.
- A successful cancel response acknowledges the request. Completion requires
  the order channel or a subsequent native terminal query. A fill can race the
  request or arrive as a delayed notification after the response.
- `fillTime` is trade time. `ts` is data-generation time and cannot substitute
  for a missing `fillTime`. Neither is a local receipt timestamp or one-way latency.
- `execType: M` maps to maker, with signed native fee values preserved: negative
  expenses and positive rebates. The existing lifecycle validator rejects taker
  reports, unknown fee units, wrong prices/sizes and conflicting duplicates.

Venue IDs are bound to declared client IDs using received native records. A fill
with an empty client ID requires an already witnessed venue-ID mapping. Missing
mapping is blocked, not silently filtered or backfilled from a later event.
Original receipt order is preserved; no sort repairs regressions. Metadata, event,
order and normalized-output budgets inherit the bounded lifecycle limits.

## Outputs and interpretation

The fresh output contains `bundle.json`, event-index `links.json`, a source/method
receipt, a conversion report, and the complete nested lifecycle audit. Each link
names its normalized event, its **1-based source-array index**, and the response
item index where applicable. Instrument fields come from
`instrument_response.data[0]`. Raw native IDs are not exported in these files.

`--verify` redoes translation from the original source, checks every selected
value and event link, replays the nested lifecycle audit, and compares JSON and
rendered reports. It rejects changed inputs, method bindings, symlinks, extra
files and reindexed fabrications. Completed but incomplete-lifecycle conversions
can reproduce while still exiting with code 2; replay is not advancement.

`NATIVE_FIELDS_NORMALIZED` exits zero only when the resulting mechanical lifecycle
reconciles. `NORMALIZED_INCOMPLETE_LIFECYCLE` and `BLOCKED_INTEGRITY` exit 2. Logical
conversion failures retain a failure receipt and no successful financial claim;
malformed/unreadable source files are rejected before conversion. Failed output
directories are preserved and never overwritten. Verification expects the full
completed-conversion layout; a partial or failed layout cannot verify as complete.

This is selected-field normalization and mechanical reconciliation, **not** complete
account history, independent source authentication, swap-wallet cash accounting,
clock calibration, counterfactual fill identification or a maker policy backtest.
The quote-defense design stays unregistered and its economic evidence gaps remain.

Documentation review: 63a6c009c6c85fb44926a846dadbcad4e3c4457cd3e3168c763a3f67748d33c7 (full HTML bytes fetched from the official page; a byte hash does not guarantee future API behavior).

## Recorder now available

The [bounded transport recorder](NATIVE_CAPTURE_RECORDER.md) now produces the
required native envelope at source. It is separate from this adapter and defaults
to read-only operation. The observed capability check found a spot-only account,
so it made no target orders and produced no maker lifecycle evidence.
