# OKX native books: offline admission and replay

This adapter translates captured **public `books` data frames for
`BTC-USDT-SWAP`** into the existing normalized L2 reconstruction contract.
It validates native sequencing and metadata-bound contract conversion before
exposing a book. It does not connect to an exchange, submit orders, qualify a
collector or establish economic value.

## Reviewed source contract

The [official OKX order-book specification](https://www.okx.com/docs-v5/en/#order-book-trading-market-data-ws-order-book-channel)
was retrieved for this implementation. The
[review receipt](../research/marketdata/examples/okx-books-spec-review.json)
records its URL, retrieval time and full HTML SHA-256. That receipt identifies
the fetched documentation, not an independently authenticated publication time
or every historical feed version.

A significant detail in the reviewed contract: the `books` **checksum is
deprecated and fixed to integer zero**. Continuity uses `seqId` and `prevSeqId`.
This adapter checks that contract; it does not compute an obsolete CRC or report
zero as proof of checksum integrity. Nonzero, missing, boolean or string checksum
values fail closed as unsupported versions. Other channels, including RPI,
VIP depth, snapshots-only books and spread books, are not silently reinterpreted.

## Run the synthetic demonstration

From the repository root:

```bash
uv run --frozen python -m research.marketdata.okx_books --demo
uv run --frozen python -m unittest tests.test_okx_books tests.test_l2_reconstruction -v
```

The twelve synthetic capture records retain six applied snapshots/updates, one
heartbeat, one duplicate and four failures: a native sequence gap, a subsequent
update without recovery, an unsupported checksum contract, and an update on a
new connection before its snapshot. Both recovery snapshots remain. The
maintenance reset is applied and explicitly flagged, with its original IDs.
These are test inputs, not observed market trades or measured live operation.

CI runs the demo with network access blocked on Python 3.11–3.13 and preserves
the JSON audit artifact. The native adapter has 29 focused tests. An independent
300-update reference book checks native resets, exact contract-to-BTC conversion
and reconstructed levels. Existing normalized reconstruction tests remain.

## Captured-input contract

A bounded replay bundle contains exactly:

| Field | Meaning |
|---|---|
| `schema_version` | `okx-books-replay-v1` |
| `evidence_kind` | `synthetic` or `supplied`; a supplied label is not source verification |
| `clock_id` | Declared common local receipt/admission clock for metadata and captures |
| `metadata_response` | Captured successful `/api/v5/public/instruments` response with exactly one instrument |
| `metadata_available_ns` | Original local metadata availability, supplied explicitly |
| `max_metadata_age_ns` | Explicit finite caller budget, not an inferred venue guarantee |
| `records` | 1–1,000 capture envelopes |

Each capture has `raw_json`, `event_id`, `connection_id`, `received_ns` and
`available_ns`. `raw_json` preserves the native UTF-8 JSON text; each receipt
contains the SHA-256 of those bytes. Duplicate JSON keys are rejected. Connection
IDs must identify transport generations, not just a reusable socket label.
The CLI bundle is limited to 2 MB; the in-memory adapter permits at most 100,000
capture attempts. Native level and normalized book bounds also apply.

```bash
uv run --frozen python -m research.marketdata.okx_books --input path/to/captured-bundle.json
```

Instrument metadata must declare a live linear `BTC-USDT-SWAP`, BTC contract
value currency, USDT settlement, positive contract value/tick/lot sizes and a
unit contract multiplier. Missing terms, other currencies, inverse contracts and
announced parameter changes are rejected. Native prices must align with `tickSz`;
contract quantities must align with `lotSz` **before** multiplication by `ctVal`.
The conversion is exact within the numeric budget and independent of the
caller's decimal precision. The metadata digest identifies its canonical JSON
object, not original HTTP transport bytes.

Metadata must already be available when each packet was received and within
the explicit age budget. Future metadata cannot repair an older packet. The
adapter freezes those terms for its lifetime; refreshing metadata requires a
new instance and a fresh snapshot. Captured metadata, its declared times and
these checks do not establish authentic or historically effective venue terms.

## Native continuity versus normalized tokens

A snapshot requires `prevSeqId = -1`. A normal update's `prevSeqId` must equal
the last accepted native `seqId`. The documented maintenance case may decrease
`seqId`; it is accepted only with that matching preceding link and is flagged
`sequence_reset = true`. Both native IDs remain in the receipt.

The reconstruction core receives separate increasing tokens within the adapter
instance. They never substitute for native continuity checks or erase a reset.
This allows a documented native reset without weakening the core's increasing
delta-token invariant. Recovery snapshots also receive new reconstruction tokens.

An empty unchanged-sequence update is `HEARTBEAT`. An empty message with a changed
but linked sequence is `SEQUENCE_ONLY`: the native link advances, while the book
state and age stay unchanged. Exact capture replays and repeated native frames
are `DUPLICATE`. None refreshes the last book receipt/admission. Nonempty messages
with an unchanged native sequence are rejected.

Gaps, malformed messages, invalid resulting books, wrong identities, clock
regressions and unsupported contract versions invalidate all current depth.
Subsequent updates cannot recreate it. Recovery needs an explicit valid snapshot;
a new connection also requires its own snapshot, and a retired connection cannot
resume. An unsolicited snapshot on a healthy connection is rejected. Explicit
upstream invalidation permits a deliberate same-connection resubscription.

Only data frames belong in this adapter. Route transport pongs and subscription
control traffic separately; invalidate on transport loss, overflow, subscription
failure or any upstream continuity uncertainty. The adapter is single-writer.
It keeps bounded state, not a durable journal; restart by replaying the original
captured prefix rather than manufacturing a new initial sequence.

## Audit interpretation and remaining gates

Each row retains its status/reason, native IDs, publisher timestamp, raw payload
hash, normalized token and any applied normalized event. Displayed book admission
continues to identify the last actual book update, including after a heartbeat.
Strict-before views and receipt-age guards come from the existing L2 core.
Publisher time is preserved, never subtracted from a local monotonic timestamp
to invent one-way latency. Display views use capture admission plus one nanosecond,
not an observed strategy decision.

Exit zero means the bounded audit ran, not that all frames passed. Inspect all
receipt rows and counts; rejected rows expose no book. Malformed bundle structure
aborts the replay. Errors do not print private paths. All qualification flags
remain false: source authenticity, clocks, sustained capture, feature delivery,
execution validation and deployment. No economic outcomes or orders are computed.

Remaining work includes the separate Binance USD-M snapshot bridge, original
L2 capture, independent snapshot comparisons, qualified receipt/processing clocks,
restart/overflow handling in a collector and target execution evidence. The
adapter supports software interoperability with the reviewed contract; it does
not close those empirical or operational gates.


The [observed original-spool diagnostic](OBSERVED_OKX_BOOKS.md) now tests this
adapter against three short public captures. It retains the deprecated-port
notice, migrated endpoint and every clock limitation, with no promotion or
financial inference.
