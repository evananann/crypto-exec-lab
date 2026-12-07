# Conditional uncertainty of fill-forecast improvement

The [development benchmark](MAKER_DEVELOPMENT_BASELINE.md) compares later-order
candidate Brier errors with an empirical any-fill prior learned exclusively from
an earlier reconciled prefix. A positive difference alone says nothing about its
uncertainty. This companion reports a conditional paired clock-cluster bootstrap
without changing that benchmark or admitting its data as untouched evidence.

## Estimand and resampling

For every evaluation order, calculate
`gain = (development_prior - outcome)^2 - (candidate_probability - outcome)^2`.
Positive mean gain means smaller candidate Brier error; it is not profit.
The development prior stays fixed in every draw. The method does not include
training-estimation uncertainty or refit either model.

The declared local-monotonic calendar is divided into fixed, nonoverlapping clock
blocks. Pre-intent prediction receipt times assign orders to blocks. All later
orders must fall inside the calendar; none may be dropped. Each bootstrap draw
samples the occupied blocks with replacement, retaining all paired gains in each
chosen block. The draw statistic is **sum of gains / sum of order counts**, not the
unweighted mean of block averages. Candidate and prior errors are never sampled
separately. The random seed, replicate count, calendar and method hashes are saved.

Empty calendar blocks are counted and reported but not resampled. This conditions
on observed order arrivals; it cannot measure intensity, empty-time uncertainty,
per-time profit or changes in order-selection behavior. The method is a paired
occupied-clock-cluster bootstrap, not an IID order bootstrap, stationary bootstrap
or proof that adjacent blocks are independent. A block boundary can still separate
related orders. Choosing a longer block after seeing results is additional analysis,
not fresh validation.

## Refusing unsupported precision

- Missing or unreconciled parent evidence yields neither a point nor an interval.
- Every block must be at least as long as the largest evaluation prediction-to-last
  recorded receipt span, including duplicate notifications. This conservative
  design check does not establish the physical fill horizon or independence.
- Fewer than **20 occupied blocks** yields only the paired point estimate. Twenty
  is a technical minimum, not an empirical power calculation or sufficiency claim.
- Constant block means yield no interval, rather than a misleading zero-width CI.
- A seeded percentile interval and bootstrap standard error are produced only when
  these gates pass. Resource limits bound replicates, calendar size and draw cells.

The shipped six-order example has three development orders and three evaluation
orders in three occupied 100ms blocks. Its paired reduction is approximately
**0.085556 Brier units**; its status is
`POINT_ESTIMATE_ONLY_INSUFFICIENT_BLOCKS`. **No interval or standard error is
estimated.** The example is synthetic, not a completed execution validation.

A computed 95% interval is explicitly exploratory and conditional on the supplied
split, forecasts, fixed prior, arrivals and block assumptions. Even excluding zero
cannot establish population significance, authentic pre-intent forecasts, a
prospective untouched holdout, calibrated execution or profitable trading.
All promotion, formal-conclusion and deployment flags remain false.

## Reproduce and verify

```bash
uv run --frozen python -m research.bot.maker_fill_uncertainty \
  --plan research/bot/examples/maker-fill-uncertainty-plan.json \
  --split research/bot/examples/maker-development-split.json \
  --predictions research/bot/examples/maker-development-predictions-synthetic.json \
  --lifecycle research/bot/examples/maker-development-lifecycle-synthetic.json \
  --out data/raw/fill-uncertainty-example
```

Repeat with `--verify data/raw/fill-uncertainty-example` instead of `--out`.
Verification replays all four byte-bound inputs and method bindings, compares
rendered reports, and rejects modified artifacts even if their checksums were
reindexed. Use a fresh output directory. User-supplied records must be written
outside the checkout, to private storage; no raw order IDs are exported.

The local workbench exposes this synthetic example beneath **How accurate are
maker fill predictions? → Does it beat a prior learned from earlier orders? → How
uncertain is the improvement?** JSON and HTML routes are read-only, loopback-only
and accept no source paths. Private inputs use the CLI; the browser example neither
acquires new observations nor submits orders.

## Remaining research gate

Target-matched, prospectively timestamped forecasts and complete source-native
lifecycle evidence are still required. A frozen independent evaluation design must
justify sampling units, dependence handling, block choice, power and multiplicity.
This tool adds an uncertainty component to roadmap stages 4/6; it does not complete
their empirical validation gates or replace the closed campaign's failed verdict.
