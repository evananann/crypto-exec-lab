# Observed OKX book interoperability

Three bounded public-feed probes retained **230 original records**, including
**223 native book frames**. Every book frame replayed through the reviewed OKX
adapter without a native rejection. Clock synchronization diagnostics were
unavailable in every sample (**0/6 available**).
This establishes a narrow software-interoperability result, not qualified
collection, independent financial evidence or executable edge.

The [generated source report](../reports/okx_books_interoperability_v1/README.md)
retains the original compressed spools, metadata bodies, metadata receipt
envelopes, connection/control messages, manifests, session statuses and clock
telemetry. Its numeric table and complete normalized receipts are recomputed
from those bytes, with no manual numeric entry.

## Concrete operational finding

The first ten-second probe on port 8443 received OKX notice `64010`: migrate to
443 because 8443 will be retired. That source remains in full. A second ten-second
probe on 443 completed without that notice. A five-second run of the new finite
capture CLI is also retained, so its actual operation is distinct from generated
code or mocked tests. All three attempts are in this diagnostic; they are not
three independent hypothesis replications or an unattended-host qualification.

The new profile uses **`wss://ws.okx.com:443/ws/v5/public`**, public `books`, and
`BTC-USDT-SWAP`. It reuses the existing continuous collector's bounded queue,
raw-byte spooling, clock telemetry, exclusive ownership and clean-stop handling.
No frozen collector profile or historical source file is rewritten.

## Reproduce from original inputs, offline

Run from the repository root:

```bash
uv run --frozen python -m research.marketdata.okx_source verify --out reports/okx_books_interoperability_v1
uv run --frozen python -m research.marketdata.okx_source inspect --source reports/okx_books_interoperability_v1/sources/current-port443
uv run --frozen python -m unittest tests.test_okx_source -v
```

The verifier checks compressed manifests and session dispositions, bounds
inflation, retains controls, checks monotonic receive/enqueue/writer order, binds
captured metadata and replays every admitted book frame. Unknown controls,
missing subscription acknowledgments, transport faults, interrupted source,
clock-envelope inconsistencies and changed identities block admission. Decoded
native failures remain explicit rejections, with no usable book.

Source IDs point to original session/record positions. Input and output hashes
are independently rechecked. The observed-publication classification requires
the exact post-capture source bindings; reindexing altered sources is insufficient.
Those bindings were recorded after inspection. They are not preregistration,
venue authentication, WORM storage or proof of independent chronology.
A generically supplied spool is not automatically labeled observed evidence.

## Run one finite engineering probe

```bash
uv run --frozen python -m research.marketdata.okx_source capture --source data/raw/my-okx-books-probe --seconds 10
```

Choose a new directory each time. The command fetches only public instrument
terms and subscribes only to the fixed public book. It reads no account keys,
sends no orders and installs no service. The requested window must be 1–20 seconds;
connection and writer shutdown add their bounded cleanup time. Ctrl+C also stops
the collector. Failed or incomplete source remains on disk for inspection.

The metadata body is saved before validation, and local receipt/availability
observations remain separate from publisher time. The finite metadata-age budget
is 30 seconds, an engineering admission rule for these short probes, not a
measured exchange guarantee. Future metadata cannot repair earlier packets.

The replay uses original **writer-start admission**, when source bytes reached
the collector's writer. This is not an observed historical feature-computation
completion or a strategy decision. Relative monotonic intervals do not establish
absolute UTC accuracy or one-way exchange latency. NTP probe availability is
reported even when unavailable; a daemon estimate alone would not qualify a host.

A successful CLI exit means the bounded audit ran. Inspect native rejection
counts, retained controls and qualification flags. Source integrity, native
protocol compatibility, clock qualification and research eligibility are separate
checks. The supplied/observed scope is explicit and no incomplete source is
quietly converted into a successful study.

## Limits and next evidence

No models were fitted, economic labels evaluated, trades simulated or registered
study sessions added. The three source windows are already inspected engineering
data. Existing V1/V2 financial findings and no-deploy decisions remain unchanged.

The Binance USD-M bridge still requires its own verified source contract.
Independent reference-book comparisons, qualified clocks, sustained/restart
capture and target execution evidence remain unestablished. These short probes
are useful for exercising a real L2 data path, not for estimating trading edge,
capacity, fill probability or market-data uptime.
