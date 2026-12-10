# An unregistered predecision cost-gate proposal

The nominal 10 bps trigger can admit a forecast that does not imply positive net
utility even under a simple static-quote cost model. The new proposal checks that
arithmetic using **decision-time inputs only**, applying exactly the same rule to
local-only and cross-venue forecasts.

Read the [complete action audit](../reports/cost_gate_proposal_20261210/README.md)
or open `/cost-gate-proposal.html` in the workbench. The adjacent download returns
the exact [versioned specification](../research/bot/examples/predecision-cost-gate-v1.json).
Its SHA-256 is `358e35c4a60715d5ece23a961546507d8d0b8c478925de7964660dde44489d5d`.

**Status: UNREGISTERED — ACTION AUDIT ONLY.** This is a proposal motivated by
already-inspected losses. It is not a new holdout, a deployed policy, a prospective
registration or evidence of better performance. Original frozen files, policies
and campaign verdicts remain unchanged. A new empirical test plan is required.

## The economic consistency check

Let `D` be the decision midpoint, `H` its absolute half-spread, `p` the signed
forecast in bps, `s` its direction, and `r = fee_bps_per_fill / 10000`.
The illustrative quote model assumes:

```text
model entry price = current ask for a buy, current bid for a sell
model exit mid    = D * (1 + p / 10000)
model exit price  = model exit mid - s * H
implied net bps   = 10000 * [s * (model exit price - model entry price)
                           - r * (model entry price + model exit price)] / D
```

This assumes no entry-price drift and a future absolute half-spread equal to the
current one. A trade is considered only when implied net bps is **strictly greater
than zero**. A zero forecast abstains; unavailable information keeps an unknown
action. An implied exit book with a nonpositive price is unavailable, not an
invented profitable short.

The rule is an algebraic feasibility check on a point forecast. Its zero model
uncertainty reserve is explicit. It does not predict actual arrival prices,
spread widening, depth competition, fill probability, funding or market impact.
The 0.001 BTC quantity is a reference amount; quantity cancels from this linear
bps inequality. Venue filters, inventory and risk limits still need separate
validation.

For current full-spread bps `S`, per-fill commission `f`, and minimum implied
net hurdle `m`, the corresponding magnitude boundaries are:

```text
buy forecast hurdle  = (S + 2*f + m) / (1 - f/10000)
sell forecast hurdle = (S + 2*f + m) / (1 + f/10000)
```

The calculated cost hurdle takes the place of the nominal 10 bps cutoff. On other
books or directions it can permit previously excluded actions as well as veto
nominal ones; the complete comparison retains either type of change.

They differ because the forecast changes the exit commission notional. The code
compares exact rational net values, not rounded displayed hurdles; a break-even
forecast abstains. No threshold or fee grid is searched.

## Retained action mechanics

At the candidate's original `writer-414000` decision, the inputs were:

- Bid / ask: 52,332.9 / 52,333 USDT.
- Forecast: +10.004003 bps.
- Assumed commission: 5 bps per fill.
- Static-quote buy hurdle: approximately **10.024120 bps**.
- Quote-model implied net: approximately **-0.020107 bps**.

The proposal abstains there. Across all three original 130-second calendars:

| Window | Policy | Nominal reference actions | Proposal actions |
|---|---|---:|---:|
| December 2 | Local-only / cross-venue | 0 / 0 | 0 / 0 |
| December 3 | Local-only / cross-venue | 0 / 0 | 0 / 0 |
| December 4 | Local-only / cross-venue | 1 / 1 | 1 / 0 |

The shared gate leaves the baseline's original action unchanged. This is not a
repair of forecast calibration, a measured saving or a benchmark win. The module
does **not** compute new-policy P&L, markouts, avoided losses or rankings. It would
be misleading to sell this inspected action change as an out-of-sample gain.
All 390 original opportunities and the do-nothing control remain in a 1,170-row
action ledger, with unavailable states kept distinct from abstentions.

## Information boundary and limitations

The pure action calculator accepts only the forecast, its declared feature cutoff,
decision time, exact decision-book admission time, bid and ask. It rejects target,
arrival, exit, realized-fee, P&L and eligibility fields. Source projection ignores
future quote witnesses even when an entry or exit is missing. Tests change future
prices and labels while holding decision inputs fixed to verify that boundary.

The parent bundle is reverified for integrity, which includes recomputing its
**old** outcomes. This does not make the pipeline outcome-blind or the proposal
preregistered. Only the projected decision inputs enter the new calculator.

The archived forecast eligibility mask itself depends on future label
availability. Unavailable forecasts cannot be reconstructed by this audit.
Consequently, this retained projection does not establish a deployable online
opportunity set or authenticated model delivery. Original writer-clock and raw
source limitations remain. A clean future study must define its decision calendar
and feature availability before target labels arrive.

## Replay and handoff

```bash
uv run --frozen python -m research.bot.cost_gate_proposal \
  --verify --out reports/cost_gate_proposal_20261210
uv run --frozen python -m research.bot.cost_gate_proposal \
  --out data/raw/cost-gate-proposal-replayed --compare-published
```

Use a fresh output directory. The bundle contains the exact specification, all
actions and decision inputs, a structured summary, readable report and checksums.
Verification recomputes every output, rather than trusting rewritten hashes or a
changed outcome claim. It accepts the original parent bundle or a byte-identical
relocated replay, not a selected data subset or altered recipe.

The original-source CI chain also reruns this audit on its reconstructed archive
bundle with networking disabled after download. No private account credentials,
collector, order adapter, study enrollment or automatic promotion is invoked.

Before evaluating a new policy, declare a finite untouched data window, the full
opportunity set, shared execution and risk rules, local-only and no-trade
controls, comparison family and uncertainty procedure. Validate target-matched
fills and acquisition separately. This proposal supplies a testable economic
mechanism, not that missing evidence.
