# Find input problems before running a maker case

The read-only checker reports safe field paths and static corrective actions for
supported maker-economics bundles. It helps explain generic execution rejection
without changing the dataset, selecting outcomes or computing policy performance.

In **Run a maker hypothesis case → Use your own supported evidence bundle**, choose
a file and select **Check input problems**. Then use the existing preparation,
review and execution flow. Checking does not prepare an intake or create a case.

```bash
uv run --frozen python -m research.bot.maker_diagnostics \
  --bundle /path/to/normalized-bundle.json
```

The CLI returns 2 for invalid/unavailable inputs and 0 for completed clean checks
or nonblocking coverage warnings. Read the status and counts, not only the exit
code. The JSON output can be retained privately; it is a diagnostic snapshot, not
a registered research result.

## What the checker reports

| Status | Meaning |
|---|---|
| `INPUT_ERRORS` | A checked structural rule failed; correct the underlying source/normalization issue rather than trusting a run. |
| `NEEDS_VALUATION_COVERAGE` | No checked structural errors, but one or more opportunity valuations are missing or stale. The economic result may remain not estimable. |
| `CHECKS_PASSED_NOT_QUALIFIED` | Implemented checks passed. Original execution validation is still required; this does not qualify evidence or establish profit. |

Examples include:

- Missing fields such as `$.economics.opportunities[0].endpoint_mid_usdt`.
- Unsupported instrument or native contract quantities instead of normalized BTC.
- Non-finite, malformed or unsupported decimal/integer encodings.
- Crossed/nonpositive quotes, duplicate quote IDs, tied/backward receipt times,
  sequence regression within a segment, and reopening a closed segment.
- Malformed trade/queue-cancel events, wrong side/unit labels, out-of-order events,
  or events beyond declared captured coverage.
- Null endpoint marks, insufficient horizon coverage or stale endpoint quotes.

A missing required field is an error; an explicit supported null valuation is a
warning. Missing marks never become zero returns or fictional fills. A correction
must preserve source faults and provenance: the checker does not sort, deduplicate,
rename units, invent timestamps or repair prices automatically.

## Limits and scientific scope

The checker reuses the original header/calendar and quote-stream validators, plus
bounded opportunity/event checks. It is **not an exhaustive admission validator**:
the original execution pipeline remains authoritative and can still reject the
input. Header rejection can produce a global `HEADER_NOT_ACCEPTED` action rather
than a precise subfield. Failed prerequisites can stop descendant checks, reflected
in `checks_completed: false`.

The byte, quote, event and scenario budgets follow the supported source contract.
At most 50 issues are displayed. Total error/warning counts and the omitted issue
count remain visible; reaching a display cap cannot turn a failure into a pass.
An exceeded scan budget is a blocking error, not a truncated clean check.

No policy decisions, fill simulation, PnL, fitting or statistical tests run.
Structural inspection still reads supplied data and cannot establish that data is
unseen. Successful checking does not authenticate receipts, qualify clocks, identify
counterfactual savings, authorize a formal conclusion or create independent
observations. Uploaded counterfactuals retain their existing unverified status.

## Privacy and operation

The browser sends exact bytes through the same bounded base64 transport used by
[private intake](PRIVATE_MAKER_INTAKE.md). The checker creates no files, intake IDs
or case folders, so it can inspect counterfactual bytes without writing them into
the default repository-local store. Preparing/running private counterfactuals still
requires a store outside the repository.

Reports include only controlled paths, issue codes and static corrective actions;
received values and unknown key names are not echoed. The original byte hash binds
the checked input without authenticating its origin. No account credentials,
exchange calls, orders or external uploads are involved. Existing local-origin and
request-size checks apply. Diagnostic results are not added as independent studies
to the maker history audit.
