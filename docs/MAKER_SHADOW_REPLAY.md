# What happens when the reference policy sees real quotes?

The [source-backed replay](../reports/maker_shadow_20261205/README.md) applies the
existing reference policy unchanged to all three released December 2–4 recordings.
It finds a concrete operational failure: **only 150 of 780 side-opportunities
(19.23%) meet the strict feature freshness rule**. The decision is
`BLOCKED_FEATURE_COVERAGE`. This recipe is not ready for forward evaluation.

The rule requires both endpoints of both venues' 100 ms return windows to have
quotes no more than 20 ms old, behind a 50 ms information guard. Those values come
from the previous reference fixture, not a new search on these recordings. We
retain every missing point and do not increase the age limit to obtain a pass.
An older quote is not itself proof of feed loss: unchanged quotes can be valid
while failing this particular policy's freshness requirement.

## What this delivers

- A strict adapter from complete original public archives to native-nanosecond
  causal policy traces, without fitting, future marks or timestamp repair.
- Both sides at every point in each original forecast evaluation calendar: 130
  timestamps per session, 260 side-opportunities. Both sides share features and
  are not independent statistical replications.
- Exact selected quote prices, BTC depth, original receipt/admission clocks,
  connection IDs and raw-line witnesses: compressed segment hash, one-based line
  and uncompressed byte offset. Counterfactual queue position is not inferred.
- Action/coverage counts for the unchanged local and augmented policies, plus
  boundary-age quantiles over **all selected timestamp-level quotes**, including
  stale ones. Nearest-rank p50/p90/p99 and maximum are descriptive, not intervals.
- A read-only workbench view, standalone report and automatic original-source CI
  replay. Existing forecast conclusions and maker economics remain unchanged.

The pipeline uses the recorded single-writer admission time, conservatively after
callback receipt and enqueue, as its information boundary. It retains integer
nanoseconds throughout: no floor/ceil conversion that could merge updates.
A quote admitted at or before the boundary can enter the feature; later admissions
cannot. Freshness is measured separately from the original callback receipt, so
a writer backlog cannot make old information look fresh. Both receipt age and
admission age are retained.
Feature selection does not extrapolate beyond a venue's observed quote extent.
The source reader audits the sealed capture, original order and contemporaneous
instrument metadata. Same-source price identity and recorded clock consistency
are checked; independent physical timing or venue attestation is not established.

The nanosecond implementation uses the same 80-digit Decimal reference formula.
A cross-implementation test checks it against the earlier millisecond fixture.
This avoids changing a source-bound method or disguising nanoseconds as milliseconds.
No BBO movement is counted as an execution. There are no fill, fee, inventory,
markout, savings, PnL or significance estimates in this diagnostic.

## Two verification levels

**Retained calculation verification** checks the complete calendar against exact
archived protocol bytes, all input/method bindings, quote-age gates, scores,
actions, summaries, rendered reports and original segment-reference membership:

```bash
uv run --frozen python -m research.bot.maker_shadow --published
```

This rechecks the published calculations from retained quote witnesses. It does
not independently prove that a witness's price or raw-line offset occurs inside
its referenced compressed segment, or that it is the last eligible quote.

**Full original-source reproduction** additionally verifies every archive and
member against the original published hashes, loads original packets, metadata
and ordering, recomputes every selected quote and compares **all output bytes**
with the retained run. Download the three public assets into this layout:

```text
/path/to/archives/2026-12-02/qualification.tar.gz
/path/to/archives/2026-12-03/qualification.tar.gz
/path/to/archives/2026-12-04/qualification.tar.gz
```

Their release tags are `qualification-cloud-forecast-replication-20261202`,
`qualification-cloud-forecast-replication-20261203` and
`qualification-cloud-forecast-replication-20261204` in this repository. Then:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.maker_shadow \
  --archives /path/to/archives --out data/raw/maker-shadow-reproduced \
  --compare-published
```

Use a fresh output directory. All dates are required. Wrong archive bytes, missing
members, invalid metadata, capture faults or a mismatched replay block completion;
incomplete output remains for investigation. The command makes no network calls
or orders. The dedicated CI workflow downloads public assets first, then denies
Python network access during reproduction. It needs no exchange credentials.
A completed diagnostic can legitimately report blocked feature coverage with exit
status zero; that is a research finding, not permission to proceed with a policy.

## Interpretation and next evidence gates

The 150 available side-decisions contain four candidate cancellations, seven local
cancellations and three disagreements. These small, selected available subsets
cannot establish a benefit. No discarded opportunity is silently removed from the
780-point coverage denominator. All three dates remain visible; there is no pooled
inference or new independent replication count.

These recordings were already inspected and the new analysis is explicitly
retrospective. A local plan hash proves retained bytes, not preregistration.
Further development should define justified missing-information and freshness
behavior, preserve every tried recipe, then freeze a prospective evaluation before
new observations. Do not reinterpret this coverage failure as evidence about
returns, market causes or the original forecast candidate's rejected advancement.

Maker value still needs target-matched execution and cancellation evidence,
justified counterfactual uncertainty and an untouched protocol. The observed demo
account is spot-only; the perpetual rehearsal remains blocked. This batch closes
the source-to-policy and reviewer-display gaps without changing the account,
retargeting the study, requiring a server or authorizing trading.
