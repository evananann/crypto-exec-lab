# Economic research decision screen

The screen consumes a recomputed, verified [economic bridge](MAKER_ECONOMIC_BRIDGE.md)
result and answers three separate questions:

1. Does incremental marked utility clear the declared margin against **both**
   local-only and always-keep controls in every supplied joint scenario?
2. Is the candidate's absolute marked utility positive in those scenarios?
3. Does the evidence class support empirical advancement?

Negative absolute utility does **not** disprove incremental information value.
An execution policy can reduce losses while still losing money in the supplied
model. Conversely, positive absolute utility does not establish added value over
an already better control. Neither question identifies realized portfolio profit.

[Retained decision screen](../reports/maker_research_decision_20261206/README.md) ·
[Versioned screen policy](../research/bot/examples/maker-research-screen.json).

## Current example decision

**DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE.**

| Supplied scenario | Candidate absolute marked utility | Relative screen, both controls | Absolute screen |
|---|---:|---|---|
| Fast cancellation | −2.600000 bps | PASS | FAIL |
| Late cancellation | −7.400000 bps | FAIL | FAIL |
| Queue ahead uncertain | −1.500000 bps | FAIL | FAIL |

The incremental screen is **ASSUMPTION_SENSITIVE**. Absolute marked utility is
below zero in all supplied scenarios. Evidence is a **SYNTHETIC_DEMONSTRATION**.
This is a scoped software/research finding, not rejection of the cross-venue
information hypothesis or an empirical claim about maker profitability.

## Decision rules

The primary relative screen uses the verified input's incremental hurdle, retaining
both controls and all supplied scenarios. The secondary absolute screen uses zero
marked utility as its hurdle. It is reported separately, not made a necessary
condition for information value. The screen is not a preregistered study protocol,
population-level hypothesis test or admission validator for real executions.

A declared 1e−9 bps numerical band around each hurdle produces
`NUMERICAL_BOUNDARY`, never a confident pass or fail. This is a floating-point
precision guard, not statistical uncertainty or an economic effect-size margin.
Near-zero rounding cannot turn into clearance. Values, counts and structure must
reconcile to the verified source; empty scenario families cannot pass vacuously.

Missing execution/valuation estimates produce **NOT_ESTIMABLE**, preserving null
values. They do not become zero utility or a failed information hypothesis. Mixed
passing/failing worlds are **ASSUMPTION_SENSITIVE**; a finite scenario range is not
a confidence interval or an identified set of real-world savings.

The supported source classes are synthetic examples and user-supplied unverified
counterfactuals. Neither has an empirical admission path here. **Even all-positive
relative and absolute screens remain ineligible for advancement.** Claimed source
flags or edited checksum lists cannot authorize a candidate. A different evidence
class requires a separately implemented and validated protocol.

## Reproduce and verify

```bash
uv run --frozen python -m research.bot.maker_research_decision --published
uv run --frozen python -m research.bot.maker_research_decision \
  --out data/raw/maker-research-decision
uv run --frozen python -m research.bot.maker_research_decision \
  --verify data/raw/maker-research-decision
```

Use a fresh output directory. These defaults use the retained synthetic bridge.
For a separate private counterfactual run, supply **both** source arguments:

```bash
uv run --frozen python -m research.bot.maker_research_decision \
  --bridge-run /private/verified-bridge --bundle /private/source-bundle.json \
  --out /private/research-screen
```

The bridge input, method hashes, actions, economics and rendered source report are
recomputed before screening. The child receipt binds that verified run's inventory
and input bytes. Verification repeats the chain, then compares the screen and its
rendered reports. Pasted summary metrics are not a CLI input. Output cannot be
inside its verified source folder, and non-synthetic output must stay outside the
repository. Conflicting CLI modes cannot ignore an explicitly supplied source.

The workbench exposes the retained synthetic screen only. Its read-only view
separates relative value, absolute marked utility and evidence class, with reasons
for the disposition. No orders, registrations, model fits or new observations are
created by loading or verifying it.

## What advancement still needs

A separately registered prospective economic protocol, target-matched maker and
cancel/fill outcomes, fees/inventory reconciliation, justified counterfactual
identification and dependent-data inference remain necessary. The existing
spot-only demo setup and qualified-host requirements remain unresolved. More
favorable synthetic worlds or a cost-only comparison cannot satisfy those gates.
