# Compare a design with its frozen forecast specification

The [design-budget planner](EXPERIMENT_DESIGN_BUDGET.md) accepts assumptions more
broadly than the current evaluator. For example, it can plan twenty candidates
or a different family alpha, while the challenger evaluator supports up to ten
candidates and fixes two-sided family confidence at 95%.

This review connects planning to roadmap stages 2/3/6/7. It checks a saved CSV
forecast benchmark or challenger specification against a design **before scoring
outcomes**. It never changes either artifact to force a match.

## Checks and interpretation

The review verifies frozen methods and input-byte bindings through the unchanged
protocol validators, then compares:

- Candidate count and the complete two-controls-per-candidate comparison family.
- Local-only and zero controls for every candidate.
- Primary loss, target horizon, block length and requested interval analysis.
- Minimum improvement hurdle and the two-sided family alpha.
- Exact declared evaluation span and complete planned block boundaries.

| Status | Meaning |
|---|---|
| `DESIGN_PROTOCOL_MISMATCH` | At least one declared setting differs. Every checked setting and mismatch remains visible. |
| `MATCHED_BUT_CONDITIONAL_BUDGET_SHORTFALL` | Settings match, but the proposed span does not meet every fixed noise scenario's conditional design. |
| `SPECIFICATION_MATCH_ONLY` | Settings and conditional budget agree. This is not a qualification or empirical research result. |

A valid mismatch is a completed review, not an execution failure. CLI review
returns zero for these three statuses. Invalid inputs, changed source bytes or
an unsupported frozen protocol block the review and return exit code 2.

Planning-assumption origin and source evidence class are displayed separately.
Caller-supplied assumptions can be applied to a synthetic study; that does not
turn its observations into real evidence. Neither declaration authenticates
provenance. Anticipated effect, power and development SD have no measured protocol
counterparts and are not validated by matching the other settings.

## Workbench

1. Prepare or reopen a CSV forecast protocol, or freeze a complete challenger set.
2. Calculate the proposed design in **Plan the next forecast experiment**.
3. Select **Review against the selected frozen study**.
4. Inspect the complete planned/frozen comparison and download its JSON if needed.

Editing design inputs or changing the selected study invalidates the displayed
review and download. Late responses cannot restore a stale review. The original
protocol remains intact, and no run button is enabled or disabled based on a
specification match. This is a separate diagnostic, not an enforced new gate on
historical studies.

`POST /design-review` accepts exactly a generated `job_id` and planning `request`,
with local-origin/JSON guards and a 4096-byte limit. It resolves only the saved job
inside the configured store, never a caller-supplied path, and writes no files.
Cost studies, market fitting and unsupported envelopes are rejected rather than
converted into a forecast study. Error responses do not expose source paths.

## Reproduce a synthetic match and mismatch

Freeze the existing synthetic challenger example without running it:

```bash
uv run --frozen python -m research.bot.challengers prepare \
  --bundle research/bot/examples/challengers_synthetic.json \
  --out data/raw/design-review-study
uv run --frozen python -m research.bot.design_review review \
  --request research/bot/examples/design-review-synthetic.json \
  --protocol data/raw/design-review-study/protocol.json \
  --out data/raw/design-review-match
uv run --frozen python -m research.bot.design_review verify \
  --protocol data/raw/design-review-study/protocol.json \
  --out data/raw/design-review-match
```

The matched example deliberately uses hypothetical assumptions that fit this
short synthetic calendar. It is a mechanical demonstration, not estimated power.
Reviewing the unchanged study against the original six-hour planning example
instead produces mismatches in calendar, block length and hurdle:

```bash
uv run --frozen python -m research.bot.design_review review \
  --request research/bot/examples/design-budget-synthetic.json \
  --protocol data/raw/design-review-study/protocol.json \
  --out data/raw/design-review-mismatch
```

Exports contain the exact planning request, review JSON, Markdown, printable HTML
and checksums. They bind the full protocol's content digest and method hashes,
without reproducing private source paths or raw rows in the review. Reverification
needs the original unchanged frozen protocol and its inputs. A changed headline
with rebuilt checksums is rejected. Keep the source store and matching code;
moving/rebinding a protocol is not independent replication.

Only requests and source evidence declared synthetic can be exported under
`data/raw/` in the checkout. Other reviews require an external private directory.
All exports need a fresh directory; no original attempt is overwritten.

## What remains unverified

The validators hash source bytes but this feature does not parse forecast rows,
calculate errors or test row alignment. Even malformed forecast rows can have a
matching declared specification. Actual eligible coverage, independent complete
blocks, variance provenance, bootstrap power, model/training identities, genuine
pre-outcome registration and untouched evaluation remain unestablished.

No study is executed, no holdout enrolled, no calendar extended and no candidate
removed. Host qualification, target-matched execution validation, research
advancement and deployment remain separate gates.
