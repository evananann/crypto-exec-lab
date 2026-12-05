# Training-window development after the maker coverage failure

The [reference rule's readiness failure](MAKER_SHADOW_REPLAY.md) remains unchanged.
This separate [development report](../reports/maker_development_20261206/README.md)
asks a narrower mechanical question: how old would the selected receipts have to
be allowed to become to cover different fractions of the original **training**
timestamps? It does not choose a new rule or score one on evaluation data.

The result is `TRAINING_TIMING_FRONTIER_ONLY` / `NO_RECIPE_SELECTED`. These sessions
were previously inspected, so the split discipline here cannot restore an unseen
holdout. No new statistical, economic or deployment conclusion is authorized.

## The observed trade-off

Each session has 180 original training timestamps. The existing 20 ms age gate
covers 11, 17 and 69 respectively. The minimum budgets for at least 95% mechanical
coverage are approximately 235.147 ms, 200.967 ms and 101.437 ms. All exceed the
reference rule's 100 ms lookback. These figures are not recommended thresholds,
exchange latency estimates or acceptance SLAs.

At those budgets, 20 / 6, 15 / 10 and 1 / 0 covered timestamps reuse the exact same
source quote at the local / leader feature endpoints. Reusing a quote makes that
venue's return feature zero by construction. The counts can overlap. A quiet,
unchanged quote can still be valid; these counts do not establish bad data or a
lack of predictive information. They expose a mechanical cost of increasing the
age budget. All six illustrative targets remain in the generated report.

## Computational boundary

1. Verify every complete original public archive/member and its contemporaneous
   instrument metadata using the existing source reader. Archive integrity checks
   necessarily read all original bytes, including evaluation-period packets.
2. Recover the exact original training and evaluation calendars from the original
   protocol bytes. Require the original embargo/non-overlap relation. No calendar
   is shortened or moved to improve coverage.
   All declared training timestamps are retained, including those excluded from
   the old forecast fit by its label-end embargo: this analysis constructs no labels.
3. Project normalized books into a **timing-only** schema: admission time, callback
   receipt time, connection/session ID and raw-record provenance. Prices, sizes,
   fees, labels, actions and outcomes are not accepted by the timing calculation.
4. Discard admissions at or after the training endpoint **before** accessing their
   other timing fields. Retain earlier pre-roll needed by the first feature.
   Future source changes may change archive hashes; they cannot change numerical
   training results when the retained training inputs are identical.
5. At every training timestamp, select the latest writer-admitted quote at or
   before each feature boundary. Keep exact nanoseconds and original order. The
   maximum callback-receipt age across both venues and both boundaries is the
   minimum budget required for that timestamp. Writer admission never refreshes
   an old receipt. Missing history, clipped-extent overrun or a connection boundary
   makes the case structurally unavailable regardless of age budget.
6. For each illustrative target (50%, 75%, 90%, 95%, 99%, 100%), use the nearest-rank
   budget required to cover **at least** `ceil(target × planned timestamps)`.
   The denominator includes missing points. If the required count is unreachable,
   report null rather than a percentile of only the usable subset. Ties can make
   achieved coverage exceed the target. Sessions are never pooled into a winner.

The old reference recipe is hashed and reported, not modified. The old failed
report is bound as context; its evaluation calculations are not called by this
frontier. A regression test blocks any such call. This computation performs no
policy scoring, price prediction, model fitting, profit calculation or promotion.

## Reproduce

Verify retained calculations without fetching market data:

```bash
uv run --frozen python -m research.bot.maker_development --published
```

For complete original-source verification, use the same three public Release
assets and directory layout documented in [source replay](MAKER_SHADOW_REPLAY.md):

```bash
uv run --frozen python -m research.bot.maker_development \
  --archives /path/to/archives --out data/raw/maker-development-reproduced \
  --compare-published
```

Use a fresh output directory. This restores all three exact archives, recomputes
the training traces and requires every output byte to match the retained run.
The existing source-replay CI workflow performs both analyses separately, with
Python networking denied during each calculation. No exchange token is required.

Retained verification rederives receipt ages, structural gaps, percentile ranks,
coverage and same-quote counts, verifies original protocol hashes and source
references, and checks rendered reports. Proving the last eligible source quote
and its membership in a compressed raw segment requires full archive replay.
Changing a checksum list cannot hide an altered calendar, age or frontier.

## How to use this for the next hypothesis

Define an information-quality and missing-state rule before selecting a new
freshness budget. Candidate ideas include modeling quote age or elapsed observed
quote span explicitly; neither is implemented or endorsed by this report. More
available features do not imply better forecasts or maker utility.

Any replacement needs a distinct version, the failed parent and all development
attempts retained, a declared comparison family, and an untouched forward protocol.
Counterfactual fills and cancellation effectiveness still require target-matched
execution evidence. The spot-only account and host requirements remain separate.
This module deliberately emits **no selected recipe** and grants no order or
collection authority.
