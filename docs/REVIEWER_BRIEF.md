# Reviewer decision brief

The reviewer brief is the roadmap's portfolio handoff: one readable decision,
its measured evidence, and the conditions that still prevent advancement.
It consolidates **separate experiments** without presenting them as one backtest.

Read the [completed-campaign example](../reports/reviewer_brief_20261204/brief.md)
([earlier 2/3 snapshot](../reports/reviewer_brief_20261203/brief.md))
or use **Build decision brief** near the top of the local workbench. After source
verification, download the ZIP or open the printable HTML. Both links reverify
the sources at request time; a failed source check returns an error instead of
an unverified brief. A previously displayed preview is not authorization.

## Export and verify offline

From the matching repository revision with the locked environment installed:

```bash
uv run --frozen python -m research.bot.brief export \
  --out data/raw/reviewer-brief
uv run --frozen python -m research.bot.brief verify \
  --path data/raw/reviewer-brief
```

Open `data/raw/reviewer-brief/index.html` in a browser; it needs no running server
or JavaScript. It is printable, including readable headings, tables and links.
The matching Markdown renders directly on GitHub. These commands need no exchange
credentials or network access once dependencies and the repository are present.

A package has exactly four allowlisted files:

| File | Purpose |
|---|---|
| `index.html` | Readable and printable decision brief |
| `brief.md` | Same narrative, values and evidence gates in Markdown |
| `evidence.json` | Exact values, adjusted forecast intervals, dated dispositions, source and implementation hashes |
| `checksums.json` | SHA-256 of the three content files |

Output directories must be fresh. Verification compares the complete export with
newly verified publications and the current implementation. Editing a conclusion
and rewriting the package checksums does not make it pass. If publications or
code have changed, use the matching historical checkout; a stale brief must not
silently become current. Publication changes during assembly block the export.

## What it establishes

- **Forecast information:** each completed session's local, candidate and zero
  MAE; eligible/declared coverage; original adjusted paired intervals and family;
  every slot's disposition. No pooling or invented missing-session values.
- **Economic feasibility:** the original book replay's entry-notional fee budget
  and mean at the explicit 5 bps-per-fill assumption, with incomplete coverage,
  date weighting, overlapping signals and ex-post eligibility visible.
- **Execution validation:** the separate spot-demo accounting result and counts,
  plus the absence of target-matched, out-of-time perpetual execution validation.
- **Research action:** withhold advancement on current evidence; any later
  complete positive forecast screen permits further independent research only.
  It never authorizes deployment or overrides execution/economic evidence.
- **Remaining work:** retain the completed frozen campaign and validate
  execution on the target instrument and unseen period, qualify an unattended
  host, and obtain untouched data for any new candidate family.

The current example retains all three completed December forecast sessions and
the final OBSERVED_BENCHMARK_FAILURE verdict. The earlier dated example preserves
its original pending slot as historical context. Its older cost supplement and demo batch have different periods,
units and mechanisms. They do not combine into a Sharpe ratio, realized strategy
P&L, independently replicated sample or general proof that the signal is useless.
The original scientific disposition remains inconclusive; the trading decision
remains DO NOT DEPLOY.

## Scope of the export

The builder reads only the allowlisted public campaign, book-replay and redacted
execution publications. It does not read runtime credentials, private exchange
journals, account balances, uploaded studies or local request history. It performs
no account authentication, collection, model fitting, resampling or orders.

Source verifiers reaggregate saved book outputs, recompute selected arithmetic
traces and reproduce public demo diagnostics. The export does **not** replay all
raw market tapes or bundle them. Use the individual source reports and their
archive/replay commands for that separate check. File hashes and checksum
verification preserve bytes; they do not independently authenticate exchange
responses, attest unseen data or establish immutable storage.

This completes a reviewer-facing software deliverable. It does not complete the
execution-validation and host gates, create new evidence or finish the broader
unattended-research roadmap.
