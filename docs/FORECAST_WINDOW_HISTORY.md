# Audit shared forecast label windows

A new evaluation timestamp is not necessarily a new observation. Two five-second
return labels evaluated 500 ms apart can share most of their price path. Changing
the horizon can also create overlap that an exact-timestamp comparison misses.
This read-only audit extends the controlled-improvement stage with that warning.

It checks retained, verified forecast cohorts using declared decision coordinates
and horizons. It leaves the existing exact-target history audit and every study's
conclusion unchanged. **Window overlap is not proof of leakage or a measure of
independent sample size.**

## Use it

In the local workbench, open **Do forecast return windows overlap?** and select
**Audit declared forecast windows**. The read-only view uses the configured local
run store, reports unresolved requests, shows both within-cohort and cross-study
contact, and can open a printable snapshot. It sends no exchange requests.

```bash
uv run --frozen python -m research.bot.label_windows \
  --store /path/to/local-run-store --out data/raw/window-review
```

Use a fresh output directory. JSON, Markdown, escaped HTML and checksums are
written without modifying the source store. Each admitted study is bound to its
prepared protocol and verified run inventory. A saved report is a scoped snapshot,
not an independent attestation; replay requires the original retained store.

For a reproducible invented example, no server or credentials are required:

```bash
uv run --frozen python -m research.bot.label_windows \
  --demo --out data/raw/window-demo
```

The demo retains its source studies under `data/raw/window-demo/studies` and
its report under `data/raw/window-demo/audit`. Reopen the same retained source
store after restart, or inspect it in the workbench:

```bash
uv run --frozen python -m research.bot serve --store data/raw/window-demo/studies
```

The example verifies two 40-point synthetic cohorts: one uses a five-second
horizon, the other a ten-second horizon with starts shifted by 500 ms. It keeps a
third request prepared and unscored. There are **zero aligned starts**, yet
**535 eligible positive-duration window intersections** between the two completed
cohorts. These are 535 interval pairs, not 535 observations, trades or independent
replications. Shifting invented metadata does not create new price data or a
realistic market experiment.

## Counting convention

A declared window is `[decision_ms, decision_ms + horizon_ms)`. The audit reports:

| Count | Meaning |
|---|---|
| Positive-duration pairs | The two declared windows intersect for a nonzero duration |
| Aligned-start pairs | The intersecting windows have the same declared start |
| Identical-window pairs | Both their starts and horizons match |
| Shifted-start pairs | Positive-duration intersections with different starts |
| Boundary-only pairs | One window ends exactly where the other begins |

Boundary contact is separate because return labels may share a price endpoint
even without a positive-duration intersection. Within-cohort counts exclude
self-pairs and count each unordered pair once. Across studies, each cohort pair
is retained, including exact duplicate windows. Candidate members sharing one
outcome cohort inside a challenger family are collapsed first.

The audit separately counts all declared calendar positions and jointly eligible
targets. Exclusions remain visible; missing targets do not become observed zero
returns. Comparisons require the same declared instrument, clock and evidence
kind, while allowing different horizons. Only sorted verified source calendars
are admitted; the audit does not repair or sort malformed inputs.

Binary searches count pairs without constructing a quadratic list of row pairs.
The scan admits at most 100 retained requests, 1,000 cohorts, 250,000 retained
calendar points and 5,000,000 window-start queries. Exceeding a budget fails the
audit rather than returning a truncated clean result. Prepared, incomplete,
unverifiable and unscorable requests stay visible and contribute no invented
outcome cohort. Detected changes to the store membership, completed protocols/inventories or
writer locks block a stable snapshot.

## What remains unestablished

Clock origins and instrument identity are declarations. Overlap can indicate
shared time exposure without proving that the same physical observations were
used. Different instruments, transformed labels, renamed sources, shifted clock
origins, training-label intervals and omitted/deleted studies are not resolved.
Absence of a detected intersection does not prove independence.

This diagnostic does not pool results, purge evaluation data, choose a block
length, estimate effective sample size, correct cross-study multiplicity, infer
leakage or authorize advancement. The original uncertainty procedure and research
verdicts remain unchanged. Prospective provenance and execution/host qualification
remain separate requirements.
