# Paired maker policy scenario economics

**ASSUMPTION_SENSITIVE**

Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.

Evidence: synthetic; instrument: BTC-USDT-SWAP; declared opportunities: 3; unavailable valuations: 0.

| Joint scenario | Candidate − local (bps) | Candidate − always keep (bps) |
|---|---:|---:|
| fast | +3.833333 | +3.666667 |
| queue-uncertain | +1.833333 | +1.666667 |
| ineffective | -0.166667 | -0.333333 |

| Joint scenario / control | Avoided adverse fills | Missed profitable fills | Cancel request costs |
|---|---:|---:|---:|
| fast / local | +7.000000 | -3.000000 | -0.166667 |
| fast / always_keep | +7.000000 | -3.000000 | -0.333333 |
| queue-uncertain / local | +3.500000 | -1.500000 | -0.166667 |
| queue-uncertain / always_keep | +3.500000 | -1.500000 | -0.333333 |
| ineffective / local | +0.000000 | +0.000000 | -0.166667 |
| ineffective / always_keep | +0.000000 | +0.000000 | -0.333333 |

Attribution is signed candidate minus control in bps per requested notional; fill value includes the declared maker fee or rebate. Positive incremental utility alone does not establish positive absolute utility.

All scenarios and both controls are retained. Finite scenario envelopes are not identified bounds or statistical intervals. Missing valuation blocks all aggregate comparisons, not just the missing row. Fees apply to modeled filled notional; explicit cancel costs apply to requests even when ineffective.

```json
{
  "denominator": "Equal-opportunity mean; each utility divided by that opportunity's requested quote notional",
  "deployment_authorized": false,
  "economic_value_established": false,
  "evidence_kind": "synthetic",
  "formal_conclusion_authorized": false,
  "identified_bounds_established": false,
  "incremental_scenario_envelope_bps": {
    "always_keep": {
      "lower": -0.33333333333333454,
      "upper": 3.6666666666669507
    },
    "local": {
      "lower": -0.16666666666666755,
      "upper": 3.8333333333336177
    }
  },
  "instrument": "BTC-USDT-SWAP",
  "minimum_incremental_bps": 0.0,
  "missing_valuation_opportunities": 0,
  "models_fitted": false,
  "new_observations_acquired": 0,
  "orders_submitted": 0,
  "scenario_finding": "ASSUMPTION_SENSITIVE",
  "scenarios": [
    {
      "assumptions": {
        "cancel_request_cost_bps": "0.5",
        "cancellation_ahead_fraction": "0",
        "effective_cancel_delay_ms": 10,
        "id": "fast",
        "maker_fee_bps_charge": "1",
        "queue_ahead_fraction": "0",
        "trade_before_cancel": true
      },
      "comparisons": {
        "always_keep": {
          "attribution": {
            "avoided_adverse_bps": 7.000000000000095,
            "cancel_request_cost_bps": -0.3333333333333333,
            "missed_profitable_bps": -2.9999999999998104
          },
          "mean_incremental_bps": 3.6666666666669507
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 7.000000000000095,
            "cancel_request_cost_bps": -0.16666666666666666,
            "missed_profitable_bps": -2.9999999999998104
          },
          "mean_incremental_bps": 3.8333333333336177
        }
      },
      "covered_opportunities": 3,
      "id": "fast",
      "policy_mean_marked_utility_bps": {
        "always_keep": -5.833333333333523,
        "candidate": -2.1666666666665715,
        "local": -6.000000000000189
      }
    },
    {
      "assumptions": {
        "cancel_request_cost_bps": "0.5",
        "cancellation_ahead_fraction": "0",
        "effective_cancel_delay_ms": 10,
        "id": "queue-uncertain",
        "maker_fee_bps_charge": "1",
        "queue_ahead_fraction": "1",
        "trade_before_cancel": true
      },
      "comparisons": {
        "always_keep": {
          "attribution": {
            "avoided_adverse_bps": 3.5000000000000475,
            "cancel_request_cost_bps": -0.3333333333333333,
            "missed_profitable_bps": -1.4999999999999052
          },
          "mean_incremental_bps": 1.6666666666668088
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 3.5000000000000475,
            "cancel_request_cost_bps": -0.16666666666666666,
            "missed_profitable_bps": -1.4999999999999052
          },
          "mean_incremental_bps": 1.8333333333334754
        }
      },
      "covered_opportunities": 3,
      "id": "queue-uncertain",
      "policy_mean_marked_utility_bps": {
        "always_keep": -2.000000000000142,
        "candidate": -0.3333333333333333,
        "local": -2.1666666666668086
      }
    },
    {
      "assumptions": {
        "cancel_request_cost_bps": "0.5",
        "cancellation_ahead_fraction": "0",
        "effective_cancel_delay_ms": null,
        "id": "ineffective",
        "maker_fee_bps_charge": "1",
        "queue_ahead_fraction": "0",
        "trade_before_cancel": true
      },
      "comparisons": {
        "always_keep": {
          "attribution": {
            "avoided_adverse_bps": 0.0,
            "cancel_request_cost_bps": -0.3333333333333333,
            "missed_profitable_bps": 0.0
          },
          "mean_incremental_bps": -0.33333333333333454
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 0.0,
            "cancel_request_cost_bps": -0.16666666666666666,
            "missed_profitable_bps": 0.0
          },
          "mean_incremental_bps": -0.16666666666666755
        }
      },
      "covered_opportunities": 3,
      "id": "ineffective",
      "policy_mean_marked_utility_bps": {
        "always_keep": -5.833333333333523,
        "candidate": -6.166666666666857,
        "local": -6.000000000000189
      }
    }
  ],
  "scenarios_clearing_both_controls": 2,
  "scope": "Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.",
  "statistical_inference_performed": false,
  "status": "SYNTHETIC_MECHANICS_ONLY",
  "total_opportunities": 3
}
```
