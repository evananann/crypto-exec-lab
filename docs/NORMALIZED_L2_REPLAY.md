# Normalized L2 reconstruction

This V2 foundation reconstructs a multi-level book from an explicit normalized
snapshot/delta stream. It supports offline known-truth tests before native-feed
integration. The existing L1 collector, OFI/microprice experiments, fitted models
and registered conclusions remain unchanged.

**Completed:** deterministic reconstruction, exact top-N imbalance, bounded
state, invalidation/recovery and fault-injection tests. A separate
[OKX books adapter](OKX_BOOKS_ADAPTER.md) now supplies reviewed native sequencing
and metadata-bound contract conversion. **Still missing:** the Binance native
bridge, original L2 capture, independent book comparisons and clock/host
qualification. This is not
a live collector, execution simulator, qualified dataset or empirical finding.

## Run the synthetic demonstration

From the repository root:

```bash
uv run --frozen python -m research.marketdata.replay --demo
uv run --frozen python -m unittest tests.test_l2_reconstruction -v
```

The eight explicitly synthetic records contain four accepted snapshots/deltas,
one exact adjacent retransmission, and three retained failures: a sequence gap,
a delta awaiting recovery, and a new connection arriving without its snapshot.
A later snapshot recovers the state. Rejected records expose no book. The demo
reports **zero new market observations and zero account actions**.

CI runs this demonstration with network operations blocked and saves its JSON
beside the existing fixture artifacts. It also runs the reconstruction tests on
Python 3.11, 3.12 and 3.13. The 500-update seeded reference test independently
maintains price/quantity dictionaries and checks every reconstructed level and
available top-1/3/5/10 imbalance against exact rational arithmetic.

## Normalized event contract

Every JSONL object has exactly these fields; examples are in
[l2-synthetic.jsonl](../research/marketdata/examples/l2-synthetic.jsonl).

| Field | Meaning |
|---|---|
| `schema_version` | Exactly `normalized-l2-v1` |
| `event_id` | Unique normalized record ID; exact adjacent replay is idempotent |
| `venue`, `instrument` | Must match the book's explicit configuration |
| `quantity_unit` | Exactly `BTC`; native contracts must be converted and verified upstream |
| `clock_id` | One declared local monotonic clock shared by receipt and availability |
| `connection_id` | Transport generation; retired generations cannot resume |
| `kind` | `snapshot` or `delta` |
| `sequence` | Nonnegative integer normalized sequence token |
| `previous_sequence` | Null for a snapshot; exact preceding token for a delta |
| `received_ns`, `available_ns` | Local receipt and processing admission; receipt must precede or equal admission |
| `bids`, `asks` | Lists of `[price_USDT, quantity_BTC]` decimal strings |

Deltas contain **absolute replacement quantities**. Zero deletes a level,
including an already absent price. Snapshots cannot contain zero-size levels.
Duplicate numeric prices within one side, crossed/locked books, empty sides,
non-finite/negative values, binary floats, exponent strings and changed identities
are rejected. Prices and quantities use exact decimal storage; top-N imbalance
uses rational sums. No rounding, clipping or inferred tick/lot conversion occurs.
Instrument metadata must independently establish those rules before admission.

```bash
uv run --frozen python -m research.marketdata.replay \
  --input path/to/normalized.jsonl \
  --venue YOUR_DECLARED_VENUE --instrument BTC-USDT-SWAP --clock-id YOUR_LOCAL_CLOCK
```

A supplied normalized file is not independently verified market evidence. The
CLI requires explicit identities and refuses symlinks, empty input, oversized
lines, duplicate JSON keys, malformed JSON and record-budget overruns. Invalid
JSON aborts the whole replay; structurally decoded invalid book events remain as
rejected receipt rows. It never overwrites the input or prints private paths in
error messages. Exit zero means a complete reconstruction audit ran, **not** that
all records passed: inspect `counts`, each receipt and the qualification flags.

## State transitions and causal access

A new book has no usable state. A snapshot initializes both sides. Each subsequent
delta must name the currently accepted previous sequence and have a larger next
sequence. Gaps, regressions, resets, malformed events or invalid resulting books
clear both sides. A new connection requires a snapshot. An unsolicited snapshot
on a healthy connection is rejected: explicitly invalidate before resynchronizing.
After invalidation, a valid snapshot replaces the entire state; it never merges
old levels. The caller must invalidate immediately on transport loss, queue
overflow, failed native checksum or any upstream continuity uncertainty.

Only an exact adjacent **normalized record** retransmission is idempotent. A
repeated event ID with changed payload, receipt envelope or a nonadjacent position
is rejected. Retransmission does not refresh quote age. The bounded set of record
IDs detects earlier reuse; original raw logs remain the durable audit source.

`L2Book.view(cutoff_ns=..., max_age_ns=...)` returns an immutable current view only
when its admission is **strictly before** the cutoff and its local receipt age
is within the supplied budget. Equal timestamps are unavailable. A later state
is never backfilled into an earlier query. Historical as-of reconstruction requires
replaying only the eligible prefix; this object is not a historical state store.
No exchange timestamp or cross-clock latency is inferred. CLI demonstration views
use each admission plus one nanosecond, not measured strategy decisions.

`view.imbalance(N)` returns `(sum_bid - sum_ask)/(sum_bid + sum_ask)` for the top N
levels on each side. If either side has fewer than N retained levels, the result
is `None`, not zero or an imbalance from unequal depth. Frozen view objects remain
unchanged by later updates. The book is single-writer, not thread-safe.

Bounds: 5,000 retained levels per side, 10,000 changed levels per side per event,
100,000 unique decoded event IDs per book, 2 MB per JSONL record and 1,000 records
per CLI invocation. Limits fail closed rather than silently dropping levels.
The in-memory API can be integrated into a separately bounded source replayer;
none of these limits establishes production throughput or capacity.

## Next admission gate

The [OKX books adapter](OKX_BOOKS_ADAPTER.md) implements the reviewed public data
contract separately from this normalized core. Its native IDs, documented resets,
heartbeats and metadata conversion remain in the audit. The reviewed OKX books
checksum is deprecated and fixed to zero; the adapter does not claim CRC validation
and rejects other checksum contracts.

The Binance USD-M native snapshot bridge remains required. Before using either
path for research, preserve original payloads, local receipt/admission times,
metadata and transport generations. Compare reconstruction with independent
exchange snapshots and qualify acquisition coverage/clocks before generating an
L5/L10 feature dataset. L2 alone cannot identify exact queue position, every
cancellation or counterfactual fills.
