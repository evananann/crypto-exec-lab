# Commit decisions before admitting measurements

The economic question is: **does a shared predecision cost hurdle improve quoted
decision value?** This local sandbox separates intended actions from subsequent
arrival/exit measurements. It does not enroll a campaign or certify that inputs
were unseen. The [published demonstration](../reports/cost_gate_trial_synthetic_20261210/README.md)
uses eight entirely invented opportunities, including a missed positive outcome
after a gate veto. It is a method check, not a trading finding.

The retained-market diagnostic used a future-dependent eligibility mask. This
extension does not repair that historical experiment. Instead, a declared full
calendar is committed with actions before this scorer opens a measurement file.
Missing later outcomes remain in that calendar; affected means are withheld.

## Fixed comparison

| Policy | Inputs and action rule |
|---|---|
| `local_nominal` | Local forecast; buy at >=10 bps, sell at <=-10 bps, otherwise abstain |
| `cross_nominal` | Cross-venue forecast; same nominal rule |
| `local_cost_gate` | Local forecast; the exact-rational [predecision cost gate](PREDECISION_COST_GATE.md) |
| `cross_cost_gate` | Cross-venue forecast; identical cost gate |
| `do_nothing` | Always zero action and utility |

All five contrasts remain: each gated policy against its corresponding nominal
policy; cross gated against local gated; each gated policy against do-nothing.
No contrast is selected or ranked. The asymmetric own-notional fee calculation
means the gate is an alternative rule, not necessarily a subset of nominal trades.

Quantity is 0.001 BTC, fee is 5 bps **per fill**, arrival is decision +50 ms,
and exit is **decision +5 seconds**, not arrival +5 seconds. Both quote crossings
are embedded in fill prices, and commissions use each leg's own notional. Net bps
use quantity times decision midpoint. Displayed size must cover both legs; no
book walk, partial unwind, maker fill or guaranteed execution is invented.

The gate's static-book forecast and constant absolute exit half-spread remain
optimistic modeling assumptions. Positive forecast-implied utility does not
establish calibrated expected utility. The comparison holds supplied forecasts
fixed; it does not train or authenticate them.

## Three separate steps

The CLI accepts a reviewed contract, then decision records, then measurements.
It never enrolls a scheduler or submits orders. From the repository root:

```bash
uv run python -m research.bot.cost_gate_trial prepare \
  --request research/bot/examples/cost-gate-trial/request.json \
  --out /tmp/cost-gate-example/contract.json

TRIAL_JOURNAL_ID=$(uv run python -m research.bot.cost_gate_trial record \
  --contract /tmp/cost-gate-example/contract.json \
  --decisions research/bot/examples/cost-gate-trial/decisions.csv \
  --out /tmp/cost-gate-example/journal)

# Preserve the original ID independently before admitting measurements.
uv run python -m research.bot.cost_gate_trial score \
  --journal /tmp/cost-gate-example/journal \
  --labels research/bot/examples/cost-gate-trial/labels-complete.csv \
  --expected-journal-id "$TRIAL_JOURNAL_ID" \
  --out /tmp/cost-gate-example/complete

uv run python -m research.bot.cost_gate_trial score \
  --journal /tmp/cost-gate-example/journal \
  --labels research/bot/examples/cost-gate-trial/labels-missing.csv \
  --expected-journal-id "$TRIAL_JOURNAL_ID" \
  --out /tmp/cost-gate-example/missing

uv run python -m research.bot.cost_gate_trial verify \
  --out /tmp/cost-gate-example/complete \
  --expected-journal-id "$TRIAL_JOURNAL_ID"
```

Use fresh output paths; existing outputs are not overwritten. The two scores
refer to the same original journal. The missing case withholds comparisons
instead of changing actions or calculating survivor-only averages. A result
contains the full original journal, exact measurement CSV, methods, row-level
utilities and readable reports. It can be moved and verified without the original
machine paths. Verification recomputes actions and utilities, not just checksums.

For the complete fixed demonstration and byte-for-byte replay:

```bash
uv run python -m research.bot.cost_gate_trial demonstration \
  --out /tmp/cost-gate-demonstration
uv run python -m research.bot.cost_gate_trial verify-demonstration \
  --out reports/cost_gate_trial_synthetic_20261210
```

The local workbench links `/cost-gate-trial.html`, a read-only verification of
this fixed synthetic publication. It creates no studies or account actions.

## Exact input contracts

The request has exactly `schema_version: 1`, `evidence_kind`, `clock`,
`instrument: "BTC-USDT-SWAP"`, and `calendar`. For invented data use
`evidence_kind: "synthetic"` and `clock: "synthetic_time_ms"`. Supplied observations
require `"user_supplied"` and `"declared_writer_time_ms"`. The calendar has integer
`start_ms`, exclusive `end_ms` and positive `grid_ms`, a divisible span, and
1–1000 points. These bounded local writer clocks are limited to 0–9,000,000,000 ms;
**they are not a future UTC enrollment**. Do not substitute Unix timestamps or
backdate forecast delivery to satisfy a gate.

The decision CSV has exactly these ordered columns:

```text
opportunity_id,decision_time_ms,decision_status,missing_reason,feature_cutoff_ns,forecast_available_ns,quote_available_ns,bid,ask,baseline_prediction_bps,candidate_prediction_bps
```

One ordered row per calendar point is mandatory, with unique opportunity IDs.
`decision_status` is `AVAILABLE` or `MISSING`. For missing decisions, explain why
in `missing_reason` and leave all subsequent fields blank. For available decisions,
the reason is blank and every measurement is finite. Positive, noncrossed books
are required. Feature cutoff must precede or equal forecast availability; forecast
availability must be **strictly before the decision**, as must quote availability.
Quote age is at most 2000 ms. Exact nanoseconds are retained. A declared future
forecast is rejected even if its features are old enough. Missing or stale
decision information produces unknown actions, not invented abstentions.
No target, arrival, exit or outcome columns are accepted in this schema.

The later measurement CSV has exactly these ordered columns:

```text
opportunity_id,decision_time_ms,label_status,missing_reason,entry_quote_available_ns,entry_bid,entry_ask,entry_bid_size,entry_ask_size,exit_quote_available_ns,exit_bid,exit_ask,exit_bid_size,exit_ask_size
```

Every original calendar point and ID must still be present, in order. An explicit
`MISSING` row has a reason and blank measurement fields. `AVAILABLE` rows require
all fields and no reason. Quote availability must be strictly before the relevant
arrival/exit deadline; future quotes are rejected and stale quotes become unknown
measurement utility. Depth is nonnegative **BTC**, not exchange contract counts.
The same timestamp cannot claim conflicting books across decisions or labels.
Original source extraction and the correctness of as-of quote selection are not
authenticated by these declarations.

Every policy and contrast uses the complete calendar. Active decisions with
missing/stale measurements or insufficient depth have unknown utility. Known
abstentions still have zero utility. A mean is withheld if any constituent
utility or paired difference is unknown. Coverage remains visible even when all
affected policies abstain. Overlapping round trips are not a funded portfolio.

## What the commitment proves

The pinned ID binds the contract, exact decision CSV, derived actions and method
hashes. The scorer checks it **before reading measurements** and again after
evaluation. Rewriting data and regenerating local checksums cannot pass against
the original ID. The result verifier also checks the pin before reading labels.

This is an **offline batch journal**. “Prelabel” means before admission to this
scorer, not proof each real-world action was recorded before its outcome matured.
Hashes do not authenticate creation time, exchange origin, feature/model delivery,
absence of prior inspection or completeness of all attempted commitments. An
operator can generate another ID. Preserve the original externally, disclose all
attempts, and do not describe this as authenticated preregistration.

User-supplied bundles contain private raw inputs and must be written outside the
checkout. Synthetic CLI outputs inside the checkout are restricted to `data/raw/`;
the fixed publication builder exports only its built-in invented example.
Existing method changes invalidate a journal; replay against its original commit.

## Remaining evidence gates

All scores remain descriptive, even if favorable. No confidence interval,
p-value, power claim, portfolio return or advancement decision is generated.
The required next evidence includes an independently witnessed per-event journal,
an externally reviewable finite future UTC window, frozen forecast models and
training cutoff, source/timing lineage, qualified acquisition, target-matched
execution calibration and a justified dependence/uncertainty plan for the whole
comparison family. These requirements remain explicit in the compiled contract.
No host is qualified, no new observations are collected, and existing frozen
studies and their conclusions remain unchanged.
