# Causal L2 feature delivery

A validated book is insufficient if a feature cannot reach its consumer in time.
This bounded OKX BTC-USDT-SWAP engineering observer connects native reconstruction
to exact L1/L5/L10 imbalance and microprice, then records actual local computation
and no-order consumer selections. It changes no registered models or findings.

## Observed result

The retained ten-second run contains 91 public frames, 90 computed feature packets
and all 200 scheduled slots. Six slots were READY; 156 were stale, 27 missed the
timing limit and 11 had no valid feature yet. The complete denominator remains.
The 6/200 fraction is local observer coverage, not a fill rate or win rate.

The 50 ms calendar, 5 ms start/finish lateness limit and 20 ms feature-age limit
were set before this capture. They are engineering assumptions, not qualified
exchange guarantees or amendments to a financial protocol. No threshold was tuned
in response to these outcomes. The 100 ms native publication cadence, callback
receipt phase, reconstruction work, journal writes and local scheduling all affect
this run; the short observation cannot isolate their individual causal effects.

Two earlier preflight attempts remain in the publication. One has its original
generic blocked console; the diagnostic attempt has a clearly marked retrospective
HTTP 403 transcription, not its original response. Neither started a calendar.
The completed run uses the existing source collector's explicit public User-Agent.
Source bindings were created after inspection. This is not preregistered finance.

## Timing and fallback contract

- Record software receipt, processing start, the start of the view/feature phase,
  feature computation completion, and consumer selection start/finish on one local
  monotonic clock. `book_read_ns` marks the start of that view/feature phase.
- A feature must finish strictly before selection starts. Its receipt age must
  remain at most 20 ms through selection finish. Both selection start and finish
  must be within 5 ms of the scheduled slot.
- A late slot cannot become READY using the latest state after its deadline.
  Delayed loop iterations retain all missed slots and their actual execution times.
- Native heartbeats, duplicates and empty continuity messages never refresh the
  feature packet's age. Rejection clears the cached feature; reconnects require
  snapshot recovery. Unknown or malformed frames retain their raw bytes and reject.
- Missing L5/L10 depth is null, never padded or replaced by L1. Insufficient depth,
  missing, stale, not-ready or late input means NO_ORDER with no selected values.
- All slots perform NO_ORDER, including READY. A transport failure preserves an
  unobserved calendar suffix. An incomplete/oversized artifact blocks verification;
  it cannot become a successful report by dropping rows.

Computation completion excludes later serialization and journal persistence.
The single-thread consumer observes the result only after the producer returns;
its measured selection times include the effects of intervening work. Receipt is
WebSocket-library receipt, not a hardware NIC timestamp or exchange send time.

## Arithmetic and reproduction

At each valid snapshot, imbalance at depth N is `(sum bid BTC - sum ask BTC) /
(sum bid BTC + sum ask BTC)`. Microprice is `(ask * bid BTC + bid * ask BTC) /
(bid BTC + ask BTC)`. Midpoint, spread in bps and microprice offset in bps accompany
these values. Exact fractions are exported as `[numerator, denominator]`; quantities
are converted from contracts using captured instrument terms. This measures
snapshot pressure, not trade flow, individual cancellations or queue position.

```bash
uv run --frozen python -m research.marketdata.okx_shadow_report verify --out reports/okx_feature_delivery_v1
uv run --frozen python -m research.marketdata.okx_shadow inspect --source reports/okx_feature_delivery_v1/source/probe
uv run --frozen python -m unittest tests.test_okx_feature_delivery -q
```

Verification works with network access disabled. It replays original payloads,
recalculates feature values, checks recorded phase ordering, reapplies every slot's
freshness/deadline rule and compares all outputs. Generic supplied timing fields
remain declarations; checksums and code bindings do not independently authenticate
a receiver or prove that timestamps could not have been fabricated.

For an optional new ten-second public-data engineering run, choose a fresh path:

```bash
uv run --frozen python -m research.marketdata.okx_shadow capture --source /tmp/okx-shadow-fresh
```

The command uses public metadata and one public books subscription, with no keys,
orders, retries or reconnects. Existing output paths are rejected. Failed metadata
preflight is retained separately with zero started opportunities. Frame, row and
file budgets are bounded. Restarting is a distinct attempt, not gap-free recovery.

## Research consequence

Only six slots supplied timely local features under this configuration. That is
insufficient operational evidence for a fast cross-venue policy. NTP diagnostics
were available in zero of two samples. No UTC accuracy, one-way latency, sustained
host, cross-venue synchronization, queue/fill calibration, independent holdout or
statistical inference is qualified. No financial outcomes were computed.

The useful next gate is an admitted Binance L2 source and measured delivery for
both venues, followed by fresh qualified data and paired execution research.
Do not train or promote an L5/L10 strategy on this short inspected probe.

[Retained evidence](../reports/okx_feature_delivery_v1/README.md) ·
[Native source admission](OKX_BOOKS_ADAPTER.md) ·
[Exact-state reference check](OKX_REFERENCE_VALIDATION.md)
