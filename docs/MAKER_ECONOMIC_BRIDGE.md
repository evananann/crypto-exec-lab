# Draft policy to conditional economic evaluation

This bridge joins the [versioned fallback proposal](MAKER_FALLBACK_PROPOSAL.md) to
the [shared-scenario economic evaluator](MAKER_POLICY_ECONOMICS.md). It derives
actions from prior quotes and evaluates them on a complete common opportunity
calendar. It does not add empirical maker evidence or approve the draft.

The [retained example](../reports/maker_economics_20261206/README.md) is entirely
synthetic. Its five cases exercise local-risk cancellation, leader fallback,
avoided adverse fills, missed profitable fills and candidate/local disagreement.
All prices, quantities and trade flow are invented arithmetic fixtures, not
current market conditions or proposed order sizes.

## End-to-end contract

The complete example schema is
[research/bot/examples/maker-economics-synthetic.json](../research/bot/examples/maker-economics-synthetic.json).
It supplies a proposal SHA-256, declared common quote clock, exact local/leader
instrument identities, normalized quote histories and an economic scenario bundle.
The proposal's feature parameters are fixed; the bundle cannot supply actions or
feature cutoffs. A different proposal hash is rejected.

At each timestamp, the decision function receives only time, quote side, quote
streams and the bound recipe. Receipt cutoffs, boundary ages and continuity follow
the existing causal adapter. Each venue's feature is evaluated separately, so a
missing leader does not remove a valid local-policy opportunity. The proposal's
missing-state branches determine explicit actions without substituting zero for
an unavailable feature.

Only after deriving actions does the economic evaluator read the supplied future
execution tape, horizon mid, queue and cancellation assumptions, fees and request
costs. Every policy uses the same tape, joint scenario and initial quote intent.
Both local-only and always-keep controls are retained. Utilities use the entire
requested-notional opportunity population, including fallback decisions.

A complete action is not a complete outcome. Missing endpoint marks, stale
endpoint quotes or insufficient declared tape coverage block **all** aggregate
comparisons. A covered tape with no fills is a different state and can have zero
fill utility, while still incurring explicit modeled cancellation costs.

## Example finding

The fast-cancel world yields candidate marked utility of **−2.600000 bps**, compared
with −2.700000 for local and −7.000000 for always keep. Incremental differences are
positive (+0.100000 and +4.400000 bps), while absolute utility is negative.

With a 120 ms effective cancel delay, candidate-minus-local becomes **−0.100000
bps**. The queue-uncertain world is also retained. The conditional finding is
**ASSUMPTION_SENSITIVE**; it is not an estimate of actual exchange savings.

The 0.01 bps incremental hurdle, 1 bps maker charge and 0.5 bps cancellation cost
are illustrative fixture assumptions, not a registered economic margin or a claim
that the venue bills those cancellation costs. Quote-to-mid marked utility is not
closed-trade profit. Initial quote placement, passive-order feasibility, impact,
portfolio financing, liquidation and real fill calibration remain unestablished.
The model assumes the supplied quote intent is already active at decision time.

## Run and verify

```bash
uv run --frozen python -m research.bot.maker_economics --published
uv run --frozen python -m research.bot.maker_economics \
  --bundle research/bot/examples/maker-economics-synthetic.json \
  --out data/raw/maker-economic-example
uv run --frozen python -m research.bot.maker_economics \
  --bundle research/bot/examples/maker-economics-synthetic.json \
  --verify data/raw/maker-economic-example
```

Use a fresh output directory. Verification recomputes decisions, economic results
and rendered reports against the exact input and method bindings; reindexing a
changed checksum list cannot conceal altered actions or results. Invalid inputs
produce a blocked artifact or nonzero exit, not partial economic estimates. CLI
verification modes reject conflicting source arguments rather than ignoring them.

The quote schema uses explicitly declared integer millisecond receipt timestamps.
It is not an adapter for native nanosecond captures. Rounding or deduplicating a
native tape to fit this schema is unsupported; existing native-clock diagnostics
remain separate. Quote identity and clock alignment in supplied bundles are not
authenticated by their labels.

User-supplied counterfactual bundles must write outside the repository. Their
results remain conditional and unauthenticated, even if all supplied scenarios
show positive incremental utility. This tool has no deployment or promotion mode.

## Relation to the real-source findings

The synthetic result must not be attributed to the real 780-opportunity action
audit. Those recordings contain quotes, not the target-maker execution tape and
identified counterfactual fills required by this calculation. They cannot be
scored by inventing zero fills or dropping unavailable observations.

The real source reports, failed feature-readiness gate and unregistered proposal
remain unchanged. A future empirical study still needs a complete prospective
protocol, target-matched lifecycle/fee/inventory evidence, justified counterfactual
uncertainty and appropriate out-of-time inference. All current economic-value,
formal-conclusion, source-authenticity and deployment flags remain false.
