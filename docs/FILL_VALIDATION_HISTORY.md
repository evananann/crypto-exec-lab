# Fill-validation history and declared role overlap

The [private fill workflow](PRIVATE_FILL_VALIDATION.md) can retain several candidate
forecasts, boundaries and hypothesis contexts over the same order records. This
read-only audit makes that reuse visible before any future model comparison or
advancement. It does not select a candidate or statistically correct a search.

Start the workbench with its existing private store:

```bash
uv run --frozen python -m research.bot serve --store ../private-fill-store
```

Open **How accurate are maker fill predictions? → Validate your own fill forecasts
→ Have these fill observations already been reused? → Audit fill-validation
history**. Refresh the audit after adding or changing retained cases. The JSON and
HTML endpoints inspect only this configured store; they accept no source paths.

For the same read-only audit from the command line:

```bash
uv run --frozen python -m research.bot.maker_fill_history \
  --store ../private-fill-store
```

## What the audit checks

Every recognized generated case ID in `fill-validation-inputs/` or
`fill-validation-results/` remains visible, including orphaned, prepared,
incomplete and unverifiable attempts. Verified results are recomputed through the
original source/method/report chain before they can contribute fingerprints.
Prepared header reviews are not scored. A verified but unreconciled result
contributes no observation fingerprints.

Two whole-cohort checks are reported:

- **Exact lifecycle groups** match the original uploaded lifecycle bytes. Changed
  forecasts, hypothesis context, split or clock-block plan cannot make those bytes
  fresh observations.
- **Normalized content groups** match the declared order coordinates, side,
  normalized contract metadata, terminal state/filled quantity and unique fill
  payloads, retaining fill multiplicity. They ignore arbitrary order/trade/request
  IDs, evidence labels, declared session names, numeric formatting and duplicate
  fill notifications. Forecasts, split, intent price/quantity and receipt timing
  are excluded. Changing intended sizing does not create new realized fill events.

The normalized identity is a content warning, **not authenticated physical order
identity**. Independently generated records can coincide, especially on coarse
clocks or zero-fill outcomes. Different content does not imply independence.

For cases sharing the same declared session, local clock and normalized contract
metadata, the audit also compares `(intent local time, side)` coordinates. This
finds cropped/subset reuse even when whole-cohort fingerprints differ. Multiple
orders at one coordinate are retained as outcome multisets: matching counts use
the multiset intersection, avoiding dictionary overwrites or double-counting.
Different outcome multisets are shown separately, without diagnosing their cause.

Each matching observation is assigned its caller-declared role using its case's
split. **Cross-role matching records** means it appears in development in one case
and evaluation in another. The report does not infer chronology or claim that a
label actually trained a model. It shows whether a development prior was fitted,
the verified finding and the number of scored evaluation orders separately.
A fully reconciled but unscorable case can still have declared roles; this does
not imply that its evaluation was scored. Shared labels across a paired candidate
family can be intentional.

A representative synthetic check retains two completed cases over the same six
orders, with a changed split moving one order from evaluation to development, plus
a prepared third case. Expected audit: two verified results, one prepared-only
attempt, one normalized-content group and one pair with one cross-role matching
record. This is a software fixture, not additional market evidence or proof of
real research leakage.

## Guarantees and limits

The audit makes no writes, deletes no attempts and starts no evaluations for
prepared requests. It does recompute completed results to verify their original
bindings; that recomputation adds no observations. Unexpected changes to used
files, store membership or method bindings during the audit block the whole
snapshot. Symlinks are not followed. Incomplete and unverifiable cases remain
inspection items, without contributing supposedly verified outcomes.

Technical bounds are explicit: at most 200 retained IDs, 100 result folders,
64 MB of recognized source/report bytes, 16 members per folder, 100,000 order
records and 5,000,000 candidate coordinate comparisons. Exceeding a budget blocks
the audit rather than silently dropping cases. Preserve the store and inspect it;
creating another store does not erase prior research or make repeated data fresh.

The report omits raw order IDs, session IDs, source paths, payload values and
hypothesis text. It includes generated case IDs, fingerprints, counts and method
hashes. Standalone reports remain private. The local-origin guard and sanitized
errors apply to both HTTP endpoints.

Only recognized retained IDs in this store and the current method version are
inspected. Deleted, omitted, external and code-incompatible attempts remain
unknown. Matching coordinates across changed session/clock origins or contract
metadata are unresolved. A whole-content match can flag a renamed session, but a
renamed-and-cropped or shifted-clock cohort may evade these implemented checks.
No complete search chronology, true independence, causal leakage identification,
pooled uncertainty or cross-study multiplicity correction is established.
**Independent replication remains unknown**, and all advancement, formal-conclusion
and deployment flags remain false.

This closes a history-visibility gap in roadmap stage 6. It does not supply new
target-instrument forecasts, qualify the collection host or complete prospective
execution validation.
