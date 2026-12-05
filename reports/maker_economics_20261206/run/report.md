# Draft policy → conditional economics

**SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY**

Conditional marked utility from supplied quote histories and the same supplied trade tape/scenarios for every policy. Missing-state cancellation intents remain subject to cancel latency, queue uncertainty, maker charges and missed profitable fills. Not authenticated fills, identified savings, realized portfolio PnL, an unseen holdout or an approved trading study. Complete actions do not repair missing outcome coverage; positive incremental utility does not imply profitable absolute utility.

Defined actions: 5; jointly available feature opportunities: 3.

# Paired maker policy scenario economics

**ASSUMPTION_SENSITIVE**

Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.

Evidence: synthetic; instrument: BTC-USDT-SWAP; declared opportunities: 5; unavailable valuations: 0.

| Joint scenario | Candidate − local (bps) | Candidate − always keep (bps) |
|---|---:|---:|
| fast | +0.100000 | +4.400000 |
| late | -0.100000 | -0.400000 |
| queue-uncertain | +0.000000 | +2.000000 |

| Joint scenario / control | Avoided adverse fills | Missed profitable fills | Cancel request costs |
|---|---:|---:|---:|
| fast / local | +2.000000 | -1.800000 | -0.100000 |
| fast / always_keep | +8.400000 | -3.600000 | -0.400000 |
| late / local | +0.000000 | +0.000000 | -0.100000 |
| late / always_keep | +0.000000 | +0.000000 | -0.400000 |
| queue-uncertain / local | +1.000000 | -0.900000 | -0.100000 |
| queue-uncertain / always_keep | +4.200000 | -1.800000 | -0.400000 |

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
      "lower": -0.4000000000000014,
      "upper": 4.400000000000341
    },
    "local": {
      "lower": -0.10000000000000035,
      "upper": 0.10000000000028457
    }
  },
  "instrument": "BTC-USDT-SWAP",
  "minimum_incremental_bps": 0.01,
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
            "avoided_adverse_bps": 8.400000000000114,
            "cancel_request_cost_bps": -0.4,
            "missed_profitable_bps": -3.5999999999997727
          },
          "mean_incremental_bps": 4.400000000000341
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 2.000000000000171,
            "cancel_request_cost_bps": -0.1,
            "missed_profitable_bps": -1.7999999999998864
          },
          "mean_incremental_bps": 0.10000000000028457
        }
      },
      "covered_opportunities": 5,
      "id": "fast",
      "policy_mean_marked_utility_bps": {
        "always_keep": -7.000000000000227,
        "candidate": -2.599999999999886,
        "local": -2.7000000000001707
      }
    },
    {
      "assumptions": {
        "cancel_request_cost_bps": "0.5",
        "cancellation_ahead_fraction": "0",
        "effective_cancel_delay_ms": 120,
        "id": "late",
        "maker_fee_bps_charge": "1",
        "queue_ahead_fraction": "0",
        "trade_before_cancel": true
      },
      "comparisons": {
        "always_keep": {
          "attribution": {
            "avoided_adverse_bps": 0.0,
            "cancel_request_cost_bps": -0.4,
            "missed_profitable_bps": 0.0
          },
          "mean_incremental_bps": -0.4000000000000014
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 0.0,
            "cancel_request_cost_bps": -0.1,
            "missed_profitable_bps": 0.0
          },
          "mean_incremental_bps": -0.10000000000000035
        }
      },
      "covered_opportunities": 5,
      "id": "late",
      "policy_mean_marked_utility_bps": {
        "always_keep": -7.000000000000227,
        "candidate": -7.400000000000229,
        "local": -7.300000000000227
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
            "avoided_adverse_bps": 4.200000000000057,
            "cancel_request_cost_bps": -0.4,
            "missed_profitable_bps": -1.7999999999998864
          },
          "mean_incremental_bps": 2.0000000000001705
        },
        "local": {
          "attribution": {
            "avoided_adverse_bps": 1.0000000000000855,
            "cancel_request_cost_bps": -0.1,
            "missed_profitable_bps": -0.8999999999999432
          },
          "mean_incremental_bps": 1.4228618283596005e-13
        }
      },
      "covered_opportunities": 5,
      "id": "queue-uncertain",
      "policy_mean_marked_utility_bps": {
        "always_keep": -3.5000000000001137,
        "candidate": -1.499999999999943,
        "local": -1.5000000000000853
      }
    }
  ],
  "scenarios_clearing_both_controls": 1,
  "scope": "Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.",
  "statistical_inference_performed": false,
  "status": "SYNTHETIC_MECHANICS_ONLY",
  "total_opportunities": 5
}
```


Decision/source trace and evidence limits:

```json
{
  "actions_defined": 5,
  "candidate_selected_for_forward_evaluation": false,
  "clock_alignment_verified": false,
  "clock_id": "synthetic-bridge-clock",
  "decisions": [
    {
      "always_keep_action": "KEEP",
      "candidate_action": "CANCEL",
      "candidate_score_bps": null,
      "decision_time_ms": 1000000,
      "feature_cutoff_ms": 999950,
      "leader_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "0"
      },
      "local_action": "CANCEL",
      "local_feature": {
        "available": false,
        "reasons": [
          "local:MISSING_OR_STALE_BOUNDARY"
        ],
        "return_bps": null
      },
      "local_score_bps": null,
      "mode": "LOCAL_RISK_CANCEL",
      "opportunity_id": "case-0",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-0-end",
            "receive_time_ms": 999950,
            "segment_id": "synthetic-session",
            "sequence": 2
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-0-start",
            "receive_time_ms": 999850,
            "segment_id": "synthetic-session",
            "sequence": 1
          }
        },
        "local": {
          "end": null,
          "start": null
        }
      }
    },
    {
      "always_keep_action": "KEEP",
      "candidate_action": "CANCEL",
      "candidate_score_bps": "2.0000",
      "decision_time_ms": 1001000,
      "feature_cutoff_ms": 1000950,
      "leader_feature": {
        "available": false,
        "reasons": [
          "leader:MISSING_OR_STALE_BOUNDARY"
        ],
        "return_bps": null
      },
      "local_action": "CANCEL",
      "local_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "-2.0000"
      },
      "local_score_bps": "2.0000",
      "mode": "LEADER_FALLBACK_TO_LOCAL",
      "opportunity_id": "case-1",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": null,
          "start": null
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.980",
            "quote_id": "local-1-end",
            "receive_time_ms": 1000950,
            "segment_id": "synthetic-session",
            "sequence": 2
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-1-start",
            "receive_time_ms": 1000850,
            "segment_id": "synthetic-session",
            "sequence": 1
          }
        }
      }
    },
    {
      "always_keep_action": "KEEP",
      "candidate_action": "CANCEL",
      "candidate_score_bps": "2.00000",
      "decision_time_ms": 1002000,
      "feature_cutoff_ms": 1001950,
      "leader_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "-4.0000"
      },
      "local_action": "KEEP",
      "local_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "0"
      },
      "local_score_bps": "-0",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-2",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.960",
            "quote_id": "leader-2-end",
            "receive_time_ms": 1001950,
            "segment_id": "synthetic-session",
            "sequence": 4
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-2-start",
            "receive_time_ms": 1001850,
            "segment_id": "synthetic-session",
            "sequence": 3
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-2-end",
            "receive_time_ms": 1001950,
            "segment_id": "synthetic-session",
            "sequence": 4
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-2-start",
            "receive_time_ms": 1001850,
            "segment_id": "synthetic-session",
            "sequence": 3
          }
        }
      }
    },
    {
      "always_keep_action": "KEEP",
      "candidate_action": "CANCEL",
      "candidate_score_bps": "2.00000",
      "decision_time_ms": 1003000,
      "feature_cutoff_ms": 1002950,
      "leader_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "-4.0000"
      },
      "local_action": "KEEP",
      "local_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "0"
      },
      "local_score_bps": "-0",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-3",
      "side": "bid",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.960",
            "quote_id": "leader-3-end",
            "receive_time_ms": 1002950,
            "segment_id": "synthetic-session",
            "sequence": 6
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-3-start",
            "receive_time_ms": 1002850,
            "segment_id": "synthetic-session",
            "sequence": 5
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-3-end",
            "receive_time_ms": 1002950,
            "segment_id": "synthetic-session",
            "sequence": 6
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-3-start",
            "receive_time_ms": 1002850,
            "segment_id": "synthetic-session",
            "sequence": 5
          }
        }
      }
    },
    {
      "always_keep_action": "KEEP",
      "candidate_action": "KEEP",
      "candidate_score_bps": "0.00000",
      "decision_time_ms": 1004000,
      "feature_cutoff_ms": 1003950,
      "leader_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "-2.0000"
      },
      "local_action": "CANCEL",
      "local_feature": {
        "available": true,
        "reasons": [],
        "return_bps": "2.0000"
      },
      "local_score_bps": "2.0000",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-4",
      "side": "ask",
      "source_quotes": {
        "leader": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "99.980",
            "quote_id": "leader-4-end",
            "receive_time_ms": 1003950,
            "segment_id": "synthetic-session",
            "sequence": 8
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "leader-4-start",
            "receive_time_ms": 1003850,
            "segment_id": "synthetic-session",
            "sequence": 7
          }
        },
        "local": {
          "end": {
            "age_ms": 0,
            "mid_usdt": "100.020",
            "quote_id": "local-4-end",
            "receive_time_ms": 1003950,
            "segment_id": "synthetic-session",
            "sequence": 8
          },
          "start": {
            "age_ms": 0,
            "mid_usdt": "100.000",
            "quote_id": "local-4-start",
            "receive_time_ms": 1003850,
            "segment_id": "synthetic-session",
            "sequence": 7
          }
        }
      }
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
        "lower": -0.4000000000000014,
        "upper": 4.400000000000341
      },
      "local": {
        "lower": -0.10000000000000035,
        "upper": 0.10000000000028457
      }
    },
    "instrument": "BTC-USDT-SWAP",
    "minimum_incremental_bps": 0.01,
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
              "avoided_adverse_bps": 8.400000000000114,
              "cancel_request_cost_bps": -0.4,
              "missed_profitable_bps": -3.5999999999997727
            },
            "mean_incremental_bps": 4.400000000000341
          },
          "local": {
            "attribution": {
              "avoided_adverse_bps": 2.000000000000171,
              "cancel_request_cost_bps": -0.1,
              "missed_profitable_bps": -1.7999999999998864
            },
            "mean_incremental_bps": 0.10000000000028457
          }
        },
        "covered_opportunities": 5,
        "id": "fast",
        "policy_mean_marked_utility_bps": {
          "always_keep": -7.000000000000227,
          "candidate": -2.599999999999886,
          "local": -2.7000000000001707
        }
      },
      {
        "assumptions": {
          "cancel_request_cost_bps": "0.5",
          "cancellation_ahead_fraction": "0",
          "effective_cancel_delay_ms": 120,
          "id": "late",
          "maker_fee_bps_charge": "1",
          "queue_ahead_fraction": "0",
          "trade_before_cancel": true
        },
        "comparisons": {
          "always_keep": {
            "attribution": {
              "avoided_adverse_bps": 0.0,
              "cancel_request_cost_bps": -0.4,
              "missed_profitable_bps": 0.0
            },
            "mean_incremental_bps": -0.4000000000000014
          },
          "local": {
            "attribution": {
              "avoided_adverse_bps": 0.0,
              "cancel_request_cost_bps": -0.1,
              "missed_profitable_bps": 0.0
            },
            "mean_incremental_bps": -0.10000000000000035
          }
        },
        "covered_opportunities": 5,
        "id": "late",
        "policy_mean_marked_utility_bps": {
          "always_keep": -7.000000000000227,
          "candidate": -7.400000000000229,
          "local": -7.300000000000227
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
              "avoided_adverse_bps": 4.200000000000057,
              "cancel_request_cost_bps": -0.4,
              "missed_profitable_bps": -1.7999999999998864
            },
            "mean_incremental_bps": 2.0000000000001705
          },
          "local": {
            "attribution": {
              "avoided_adverse_bps": 1.0000000000000855,
              "cancel_request_cost_bps": -0.1,
              "missed_profitable_bps": -0.8999999999999432
            },
            "mean_incremental_bps": 1.4228618283596005e-13
          }
        },
        "covered_opportunities": 5,
        "id": "queue-uncertain",
        "policy_mean_marked_utility_bps": {
          "always_keep": -3.5000000000001137,
          "candidate": -1.499999999999943,
          "local": -1.5000000000000853
        }
      }
    ],
    "scenarios_clearing_both_controls": 1,
    "scope": "Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.",
    "statistical_inference_performed": false,
    "status": "SYNTHETIC_MECHANICS_ONLY",
    "total_opportunities": 5
  },
  "evidence_kind": "synthetic",
  "formal_conclusion_authorized": false,
  "independent_replication_increment": 0,
  "joint_feature_opportunities": 3,
  "mode_counts": {
    "CROSS_VENUE_AVAILABLE": 3,
    "LEADER_FALLBACK_TO_LOCAL": 1,
    "LOCAL_RISK_CANCEL": 1
  },
  "models_fitted": false,
  "new_observations_acquired": 0,
  "orders_submitted": 0,
  "proposal_id": "maker-local-fallback-v2",
  "proposal_sha256": "a310af91f66f85798d88603ce81093ba4ae34fdfc7979b2ea9295b89bbbf6439",
  "proposal_status": "DRAFT_NOT_REGISTERED",
  "scope": "Conditional marked utility from supplied quote histories and the same supplied trade tape/scenarios for every policy. Missing-state cancellation intents remain subject to cancel latency, queue uncertainty, maker charges and missed profitable fills. Not authenticated fills, identified savings, realized portfolio PnL, an unseen holdout or an approved trading study. Complete actions do not repair missing outcome coverage; positive incremental utility does not imply profitable absolute utility.",
  "source_authenticity_established": false,
  "statistical_inference_performed": false,
  "status": "SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY"
}
```
