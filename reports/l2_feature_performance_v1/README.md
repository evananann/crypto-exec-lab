# Exact L2 feature computation benchmark

All 90 immutable observed views have identical exact outputs under both paths.
All seven alternating-order paired rounds remain. Median reference/candidate
batch-time ratio: **8.8041×** on the recorded runtime.

The optimized path validates every Decimal level's finiteness, positive quantity,
strict price order and uniqueness before converting only the needed top ten
levels to fractions. Non-native numeric values and custom views use the unchanged
reference path. Missing L5/L10 remains unavailable. No validation is bypassed.

These timings cover feature computation on preconstructed views, including full
validation and output-list allocation. They exclude source decoding, reconstruction,
serialization, journal writes, scheduling and the network. Batches run sequentially
in one non-isolated runtime; cache, allocator, GC and host effects remain. Alternating
order is not a guarantee of hardware or statistical independence. The first batch
also differs in prior-output lifetime; no significance or portable speed guarantee
is claimed. All raw per-round durations and runtime details remain under source/.

The plan and method bindings were written before measured rounds. Inputs were
already inspected engineering data. Timings were pinned after measurement; CI
recomputes exact outputs and summaries, not historical nanoseconds or speed thresholds.

This is a reusable optional component, not a change to the frozen live observer.
The prior 6/200 READY result remains unchanged. No live speedup, improved decision
coverage, new economic observation, host/clock qualification or deployment follows.
