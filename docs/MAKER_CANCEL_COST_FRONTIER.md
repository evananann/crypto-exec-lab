# Would lower cancellation costs change the result?

The cancellation-cost frontier answers a bounded economic question for a verified
[maker hypothesis case](MAKER_HYPOTHESIS_WORKFLOW.md): with policy actions and
execution worlds unchanged, what common cancellation request charge clears both
controls in every supplied scenario? Positive absolute marked utility is evaluated
separately. Neither interval establishes empirical information value.

This is a sensitivity calculation, not model tuning. It replaces only the
hypothetical cancellation request cost with a common nonnegative value between
0 and 1,000 bps. Maker fees, missed profitable fills, quantities, quote histories,
queue assumptions, effective-cancel delays and the full opportunity calendar stay
fixed. The range is a declared calculation domain, not plausible exchange pricing.

## What the retained synthetic case teaches

At **zero cancellation request cost**, incremental marked utility is:

| Supplied scenario | Candidate vs local | Candidate vs always-keep | Candidate absolute utility |
|---|---:|---:|---:|
| Fast cancellation | +0.2 bps | +4.8 bps | −2.2 bps |
| Late cancellation | 0.0 bps | 0.0 bps | −7.0 bps |
| Uncertain queue | +0.1 bps | +2.4 bps | −1.1 bps |

The late scenario cannot clear the existing 0.01 bps incremental hurdle even when
cancellation request charges are removed. Its effective-cancel delay and fill
outcomes remain unchanged. Consequently **no common nonnegative cost in the
declared domain clears both controls across all three supplied worlds**. Positive
absolute marked utility also has no feasible cost interval in this example.

In the fast scenario alone, the local comparison reaches its economic hurdle
at approximately 0.95 bps per cancellation request. That scenario-specific budget
cannot replace the all-world result or select a preferred world. The strict
screen threshold includes an additional 1e−9 bps numerical guard; a rounded
boundary is not passing evidence. These are synthetic mechanisms, not measured
savings or falsification of every possible maker information hypothesis.

## Accounting

For each policy, the equal-opportunity mean utility is affine in cancellation
request cost `c`:

`mean_utility(c) = mean_utility(0) − (cancel_intents / all_opportunities) × c`.

For the paired candidate-minus-control increment, the slope is:

`(control_cancel_intents − candidate_cancel_intents) / all_opportunities`.

The example has four candidate and three local cancellation intents across five
opportunities: the local-comparison slope is −0.2 and the absolute candidate
slope is −0.8. Costs apply once per CANCEL intent, including unsuccessful requests,
as in the source evaluator. Each opportunity's charge is on its own requested
notional; these are equal-opportunity bps means, not aggregate dollar profit.
The derivation is checked against the original source costs and complete replay.
Maker charges remain embedded in the source marked values and are not subtracted
again.

The solver intersects strict affine inequalities against both controls for every
world, restricted to `[0, 1000]`. It handles upper limits, lower limits when the
candidate cancels less, cost-independent constraints and empty intersections.
There is no assumption that lower cancellation charges always improve a paired
comparison. Missing valuations make the frontier **NOT_ESTIMABLE**, not free
fills or zero profit. The 1e−9 bps guard is numerical, not statistical uncertainty.

## Use

In the workbench, run or reopen a maker case, expand **Would lower cancellation
costs change the result?**, then select **Verify cancellation-cost frontier**.
Change the hypothetical cost to inspect both-control increments and absolute
utility for each supplied world. Calculations do not change the saved case or its
disposition. Switching cases clears the previous frontier.

For an existing case on disk:

```bash
uv run --frozen python -m research.bot.maker_cancel_frontier \
  --case /path/to/verified-case --out /path/to/fresh-frontier
uv run --frozen python -m research.bot.maker_cancel_frontier \
  --case /path/to/verified-case --verify /path/to/fresh-frontier
```

The output contains a report, result and checksums. Verification recomputes the
complete case and frontier, binds source inventory and transitive methods, and
checks the rendered reports. Output cannot be inside the source case; private
counterfactual output must stay outside the repository. The browser route serves
only cases in its configured local store and rejects failed source verification.

No models are fitted, observations acquired, scenarios selected, statistical tests
performed or orders submitted. Inspecting a more favorable cost does not create an
untouched holdout, calibrate maker execution or authorize advancement. Real
execution evidence and justified counterfactual identification remain necessary.
