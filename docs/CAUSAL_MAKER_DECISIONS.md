# From received quotes to keep/cancel decisions

The [conditional maker evaluator](MAKER_POLICY_ECONOMICS.md) takes actions as
inputs. This bridge derives those actions from supplied quote histories using one
explicit, unfitted reference rule. It joins decision provenance to the existing
paired economic calculation without adding a training loop or changing any
published study. [Retained synthetic example](../reports/maker_decisions_20261205/README.md).

## Reference economic hypothesis

A leader move not yet reflected by the follower may make a resting follower quote
unattractive. Compare a local-only adverse-move rule with the same rule augmented
by the leader-minus-local move. This is a testable proposal, not evidence that it
works. Weights and thresholds below are toy fixture choices, not optimized values,
registered parameters, an execution schedule or recommended settings.

For each declared opportunity at t:

1. Set the information cutoff to `t − receipt_guard_ms`. Select the latest received
   quote at or before this cutoff and at or before `cutoff − window_ms` for each
   venue. No interpolation, nearest future quote or venue event-time substitution.
2. Require both boundary quotes within the declared age limit and the same
   explicitly declared continuity segment. Quotes within a segment must have
   strictly increasing receipt times and sequence numbers. Sequence jumps are not
   proof of loss; source continuity itself remains a declaration. Reconnects or
   known gaps require a new, non-reused segment. Coarse-clock receipt ties within
   a stream are rejected rather than guessed into order.
3. Calculate each venue's return as `10,000 × (end_mid / start_mid − 1)` in bps,
   where mid is `(bid + ask) / 2`. This scales with price rather than a nominal
   dollar jump. Different boundary ages remain visible in the trace.
4. Define `gap = leader_return − local_return`. For a bid, adverse direction is
   negative; for an ask it is positive. The local score is signed local return.
   The candidate score is signed `(local_return + leader_gap_weight × gap)`.
5. CANCEL if the relevant adverse score is at least `cancel_threshold_bps`;
   otherwise KEEP. The same positive threshold applies to both rules. A zero gap
   weight reproduces the local policy exactly. Always keep remains a third
   economic control. This is a transparent rule comparison, not trained alpha.

The receipt guard is an **information embargo**, not measured one-way latency.
Effective cancellation timing is supplied separately in the economic scenarios;
no processing, network or matching-engine timing is estimated from the guard.
The initial quote is assumed already active, as in the underlying calculator.

## Causality and missingness

The decision function receives only decision time, quote side, quote streams and
the recipe. It has no tape, fills, endpoint marks, fee schedule or queue scenario
argument. Every decision retains the exact start/end quote IDs, receipt times,
sequence/segment IDs, ages, midpoints, returns, score and action.

Missing/stale history or a discontinuous window gives unavailable actions, never
an invented KEEP. One unavailable decision blocks the **entire economic
comparison** while retaining all declared opportunities. The economic schema is
still validated; feature missingness cannot conceal malformed quantities or costs.
Separately, missing future marks or execution coverage continue to block economic
aggregates even when all decisions are available.

The input binds exact OKX BTC-USDT-SWAP and Binance BTCUSDT perpetual identities
and one declared common receipt clock. Spot histories and a different clock are
rejected. Clock alignment, capture authenticity, continuity and the absence of
undeclared gaps are **not established** by a user-supplied label. Counterfactual
queue position, fills, fees and cancellation timing remain scenario assumptions.
A source hash proves retained bytes, not that a recipe preceded outcome inspection.

## Reproduce and verify

```bash
uv run --frozen python -m research.bot.maker_decisions \
  --bundle research/bot/examples/maker-decisions-synthetic.json \
  --out data/raw/causal-maker-example
uv run --frozen python -m research.bot.maker_decisions \
  --bundle research/bot/examples/maker-decisions-synthetic.json \
  --verify data/raw/causal-maker-example
```

Use a fresh output directory. The fixture is the complete schema example: two
normalized quote streams and an economic bundle with all action and feature-cutoff
fields removed. Supplying those fields is rejected. Receipt timestamps are integer
milliseconds on the declared common clock. Policy math uses a fixed 80-digit
Decimal context; bounded decimal strings prevent non-finite values. The existing
single-price FIFO economic mechanism remains unchanged and uses its own documented
float safeguards. Neither path submits orders or retrieves data.

Outputs include deterministic Markdown, standalone HTML and JSON plus the input
hash, transitive method hashes and checksums. Verification recomputes decisions,
economics and rendered reports. Reindexing changed results cannot hide tampering.
User-supplied counterfactual evidence must write outside the repository; label
changes do not authenticate data. Integrity failures exit nonzero; inspectable
missing-feature reports remain blocked regardless of CLI success.

## Current conclusion

The invented history generates the three original toy action pairs: KEEP/CANCEL,
KEEP/CANCEL and CANCEL/KEEP. It intentionally exercises useful cancellations,
missed gains and late-cancel losses. The paired economics are unchanged and remain
**assumption-sensitive**, not an empirical maker result.

The [maker study design](QUOTE_DEFENSE_STUDY.md) remains unregistered. Before an
empirical claim, freeze a development procedure and future evaluation protocol,
authenticate target-matched capture and clock/continuity evidence, justify queue
and cancel uncertainty, reconcile actual execution, and perform out-of-time
inference on the full opportunity calendar. This bridge closes the hand-entered
action gap; it does not establish those requirements or qualify an unattended host.
The observed spot-only account still blocks the target perpetual rehearsal.
