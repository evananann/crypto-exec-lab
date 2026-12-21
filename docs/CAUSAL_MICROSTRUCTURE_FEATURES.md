# Causal L1 OFI and microprice adapter

This V2 feature milestone connects **every observed normalized quote update** in
a declared window to OFI, microprice, momentum and L1 imbalance. It reuses the
existing source reader, instrument normalization, archive identities and exact
rounding. Frozen V1 features, models, thresholds and verdicts are unchanged.

The [retained development report](../reports/causal_microstructure_v1/README.md)
contains all 390 original opportunities. Both feature groups are available for
both venues at all 390 points under this development contract. The 255,130 quote
witnesses are reused observations from three short recordings, not fresh
independent evidence. This is a coverage/arithmetic finding, not predictive skill,
maker savings, profitability or validated inference.

## Timing contract

For decision time `t` in writer-clock milliseconds:

- `C = (t - 1 ms)` is the exclusive information cutoff.
- `L = C - 1 second` is the inclusive OFI window start.
- The anchor is the last quote admitted **strictly before L**.
- Include **every** normalized update with admission time in `[L, C)`.
- The current quote is the last quote admitted **strictly before C**.
- Equal admission timestamps retain their original normalized-position order.

This is a distinct adapter. It does not change the inclusive-time helper in
`research/microstructure.py`. In particular, an update at L enters OFI but cannot
be its boundary predecessor; an update at C cannot enter either feature group.
There is no future-extent eligibility gate and no sorting repair.

Both receipt and writer-admission times remain. An old receipt cannot become
fresh through a recent queue admission. Current quote age is checked at C;
boundary age is checked at L. Interior admission delay and consecutive observed
receipt/admission gaps are checked. The two-second ceilings inherit the existing
development feature path; they do not qualify the separate 20 ms maker gate.
A one-millisecond information guard is not a measured processing delay or an
order-arrival model. Feature and forecast delivery timestamps remain null.

## Definitions and units

Let bid/ask prices be `b, a`, and their normalized BTC quantities be `qb, qa`.

| Feature | Definition | Units |
|---|---|---|
| Midpoint | `(b + a) / 2` | USDT/BTC |
| Relative spread | `10000 × (a - b) / mid` | bps |
| L1 imbalance | `(qb - qa) / (qb + qa)` | dimensionless |
| Microprice proxy | `(a × qb + b × qa) / (qb + qa)` | USDT/BTC |
| Microprice offset | `10000 × (microprice / mid - 1)` | bps |
| Momentum | `10000 × (current mid / boundary mid - 1)` | bps |
| OFI | Sum of the signed transitions below | BTC |
| Normalized OFI | `OFI / mean((qb + qa) / 2)` over anchor and all updates | dimensionless |

For each transition from quote p to quote n:

```text
e_n = 1[b_n >= b_p] qb_n - 1[b_n <= b_p] qb_p
      - 1[a_n <= a_p] qa_n + 1[a_n >= a_p] qa_p
OFI = sum(e_n)
```

Unchanged-price bid additions increase OFI; unchanged-price ask additions decrease
it. Price changes use the appropriate old/new top quantity. The denominator is
**update-weighted**, including the anchor; it is not a time-weighted liquidity
measure. Exact rational arithmetic precedes six-decimal HALF_EVEN export, without
clipping. The microprice is a proxy, not a fitted fair-value estimate.

Quote OFI does not identify aggressor trades, individual cancellations or exact
queue position. These L1 tapes do not provide L5/L10 imbalance or trade imbalance.
No missing depth or trade event is synthesized.

## Availability and failures

Every scheduled opportunity remains, with independent `snapshot_status/reason`
and `window_status/reason` for each venue. A current microprice can remain valid
when OFI lacks boundary history. Missing numeric fields are empty, never zero.
A supported, observed zero OFI remains the numeric string `0.000000`.

Explicit reasons cover unknown BTC units, absent/stale current or boundary
quotes, no window updates, zero top depth, connection changes anywhere inside
the window (including A→B→A), known normalized-position gaps, observed update gaps,
and interior queue delay. Position gaps concern the supplied normalized stream;
sequence jumps are not automatically interpreted as dropped exchange messages.
Undetected source omissions remain possible.

Malformed schemas, mixed clocks/instruments/markets, regressing admissions or
positions, invalid numbers and impossible receipt ordering block calculation.
Budgets are explicit: at most 1,000 opportunities, 500,000 supplied quotes per
venue, 10,000 quotes per window and 1,000,000 aggregate quote-window visits.
An oversized window has an explicit limit reason; exceeding the global budget
blocks the request. Data are never silently truncated to fit a budget.

## Reusable adapter and retained-source path

`research.bot.causal_microstructure.extract(streams, calendar)` accepts exactly
`okx` and `binance` stream entries. Each supplies `venue`, `instrument`,
`market="perpetual"`, `quantity_unit="BTC"` or `"UNKNOWN"`, a shared declared
`clock_id`, and ordered `quotes`. Instrument identities are `BTC-USDT-SWAP` and
`BTCUSDT`. A quote uses the existing `source_model_features.QUOTE_FIELDS` contract:
prices, BTC sizes, receipt/admission nanoseconds, connection ID, original
normalized position, segment hash, line and uncompressed offset. It accepts no
target, forecast or fill fields. See the known-truth fixtures in
[the adapter tests](../tests/test_causal_microstructure.py).

A supplied BTC/clock declaration is not authenticated by the reusable API.
`research.bot.source_microstructure` obtains those declarations from the existing
pinned archive and contemporaneous instrument-metadata normalization path. It
stores one compressed shared witness tape per recording, avoiding repeated
copies of interior quotes, plus full-calendar CSV and audit rows.

```bash
uv run --frozen python -m research.bot.source_microstructure verify --out reports/causal_microstructure_v1
uv run --frozen python -m research.bot.source_microstructure replay --archives PATH_TO_ORIGINAL_ARCHIVES --out data/raw/causal-microstructure-replay
uv run --frozen --extra dev python -m unittest tests.test_causal_microstructure tests.test_source_microstructure -q
```

Original archives use `YYYY-MM-DD/qualification.tar.gz` under the archive root.
Use a new output directory. The replay validates original archive/member hashes,
normalizes raw quote records, reconstructs selections and compares the results
with the publication. CI performs this phase with network access disabled after
fetching the three existing public release assets.

Derived verification checks inventory, transport checksums, bounded decompression,
canonical quote witnesses, metadata bindings, strict selection, arithmetic and
every CSV/audit/report output. It does not independently prove raw-line membership
or source completeness. The separate original-archive replay supplies that
comparison. Compression bytes are transport checksums; raw replay compares
canonical decompressed tapes so a zlib version cannot change the feature verdict.

The local workbench links `/causal-microstructure.html`, a read-only verified
report. Its rows deliberately are not the existing model runner's ready-feature
CSV: computation and forecast delivery were not observed.

## Next research decision

A separately designed feature ablation can propose whether local OFI/microprice
or additional leader OFI improves a specified forecast or keep/cancel decision.
Freeze controls, horizon, effect size, costs and evaluation before new outcomes.
Do not select a favorable feature from this coverage report. Qualified fresh
data, target-perpetual execution calibration and justified dependence treatment
remain open requirements. This adapter grants no advancement or order authority.
