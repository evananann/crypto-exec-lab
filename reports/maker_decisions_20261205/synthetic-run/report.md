# Causal maker policy replay

**SYNTHETIC_CAUSAL_POLICY_MECHANICS_ONLY**

Unfitted reference rules on supplied common-clock quote receipts. Stream identity, continuity and clock alignment are declarations, not authenticated capture. No automatic threshold search, registration, empirical maker savings or trading authorization. Future tape and endpoint marks enter economics only; queue and cancellation outcomes remain conditional scenarios.

| Opportunity | Receipt cutoff (ms) | Local action | Candidate action |
|---|---:|---|---|
| op-0 | 999950 | KEEP | CANCEL |
| op-1 | 1000950 | KEEP | CANCEL |
| op-2 | 1001950 | CANCEL | KEEP |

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

Complete feature/source trace:

```json
{
  "clock_alignment_verified": false,
  "clock_id": "synthetic-clock-1",
  "decisions": [
    {
      "candidate_action": "CANCEL",
      "candidate_adverse_score_bps": "1.500000",
      "decision_time_ms": 1000000,
      "feature_cutoff_ms": 999950,
      "leader_minus_local_return_bps": "-2.00000",
      "leader_return_bps": "-2.50000",
      "local_action": "KEEP",
      "local_adverse_score_bps": "0.50000",
      "local_return_bps": "-0.50000",
      "opportunity_id": "op-0",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.975",
            "quote_id": "leader-0-end",
            "receive_time_ms": 999950,
            "segment_id": "session-1",
            "sequence": 2
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-0-start",
            "receive_time_ms": 999850,
            "segment_id": "session-1",
            "sequence": 1
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.995",
            "quote_id": "local-0-end",
            "receive_time_ms": 999950,
            "segment_id": "session-1",
            "sequence": 2
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-0-start",
            "receive_time_ms": 999850,
            "segment_id": "session-1",
            "sequence": 1
          }
        }
      },
      "status": "AVAILABLE"
    },
    {
      "candidate_action": "CANCEL",
      "candidate_adverse_score_bps": "2.00000",
      "decision_time_ms": 1001000,
      "feature_cutoff_ms": 1000950,
      "leader_minus_local_return_bps": "-4.0000",
      "leader_return_bps": "-4.0000",
      "local_action": "KEEP",
      "local_adverse_score_bps": "-0",
      "local_return_bps": "0",
      "opportunity_id": "op-1",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.960",
            "quote_id": "leader-1-end",
            "receive_time_ms": 1000950,
            "segment_id": "session-1",
            "sequence": 4
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-1-start",
            "receive_time_ms": 1000850,
            "segment_id": "session-1",
            "sequence": 3
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-1-end",
            "receive_time_ms": 1000950,
            "segment_id": "session-1",
            "sequence": 4
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-1-start",
            "receive_time_ms": 1000850,
            "segment_id": "session-1",
            "sequence": 3
          }
        }
      },
      "status": "AVAILABLE"
    },
    {
      "candidate_action": "KEEP",
      "candidate_adverse_score_bps": "0.00000",
      "decision_time_ms": 1002000,
      "feature_cutoff_ms": 1001950,
      "leader_minus_local_return_bps": "-4.0000",
      "leader_return_bps": "-2.0000",
      "local_action": "CANCEL",
      "local_adverse_score_bps": "2.0000",
      "local_return_bps": "2.0000",
      "opportunity_id": "op-2",
      "side": "ask",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.980",
            "quote_id": "leader-2-end",
            "receive_time_ms": 1001950,
            "segment_id": "session-1",
            "sequence": 6
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-2-start",
            "receive_time_ms": 1001850,
            "segment_id": "session-1",
            "sequence": 5
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.020",
            "quote_id": "local-2-end",
            "receive_time_ms": 1001950,
            "segment_id": "session-1",
            "sequence": 6
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-2-start",
            "receive_time_ms": 1001850,
            "segment_id": "session-1",
            "sequence": 5
          }
        }
      },
      "status": "AVAILABLE"
    }
  ],
  "deployment_authorized": false,
  "economic_value_established": false,
  "economics": {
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
  },
  "evidence_kind": "synthetic",
  "formal_conclusion_authorized": false,
  "instrument": "BTC-USDT-SWAP",
  "models_fitted": false,
  "new_observations_acquired": 0,
  "orders_submitted": 0,
  "policy_status": "REFERENCE_RULE_NOT_REGISTERED",
  "recipe": {
    "cancel_threshold_bps": "1",
    "leader_gap_weight": "0.5",
    "max_quote_age_ms": 20,
    "receipt_guard_ms": 50,
    "status": "REFERENCE_RULE_NOT_REGISTERED",
    "window_ms": 100
  },
  "scope": "Unfitted reference rules on supplied common-clock quote receipts. Stream identity, continuity and clock alignment are declarations, not authenticated capture. No automatic threshold search, registration, empirical maker savings or trading authorization. Future tape and endpoint marks enter economics only; queue and cancellation outcomes remain conditional scenarios.",
  "source_authenticity_established": false,
  "statistical_inference_performed": false,
  "status": "SYNTHETIC_CAUSAL_POLICY_MECHANICS_ONLY",
  "total_opportunities": 3,
  "unavailable_decisions": 0
}
```
