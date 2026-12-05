# Maker decision-mode contribution report

Descriptive accounting within supplied joint scenarios, not a causal estimate of Binance information value. Mode membership is observational. Contributions use the full opportunity denominator and sum to each source comparison; within-mode means use their own count and must not be added. Maker charges are already embedded in avoided/missed marked value. Missing valuations are unknown, never zero. Shared fallback protection versus always-keep is not cross-venue alpha. No independent evidence, confidence intervals, candidate selection or trading permission is created.

Evidence: **synthetic**. Opportunities: **5**.

| Scenario | Mode | N | Missing valuations | Action differences | vs local (bps/all opportunities) | vs always-keep (bps/all opportunities) |
|---|---|---:|---:|---:|---:|---:|
| fast | LOCAL_RISK_CANCEL | 1 | 0 | 0 | +0.000000 | -1.900000 |
| fast | LEADER_FALLBACK_TO_LOCAL | 1 | 0 | 0 | +0.000000 | +4.100000 |
| fast | CROSS_VENUE_AVAILABLE | 3 | 0 | 3 | +0.100000 | +2.200000 |
| late | LOCAL_RISK_CANCEL | 1 | 0 | 0 | +0.000000 | -0.100000 |
| late | LEADER_FALLBACK_TO_LOCAL | 1 | 0 | 0 | +0.000000 | -0.100000 |
| late | CROSS_VENUE_AVAILABLE | 3 | 0 | 3 | -0.100000 | -0.200000 |
| queue-uncertain | LOCAL_RISK_CANCEL | 1 | 0 | 0 | +0.000000 | -1.000000 |
| queue-uncertain | LEADER_FALLBACK_TO_LOCAL | 1 | 0 | 0 | +0.000000 | +2.000000 |
| queue-uncertain | CROSS_VENUE_AVAILABLE | 3 | 0 | 3 | +0.000000 | +1.000000 |

Full per-opportunity replay, component decomposition and research screen:

```json
{
  "evidence_kind": "synthetic",
  "inference_performed": false,
  "modes": [
    "LOCAL_RISK_CANCEL",
    "LEADER_FALLBACK_TO_LOCAL",
    "CROSS_VENUE_AVAILABLE"
  ],
  "new_observations_acquired": 0,
  "opportunity_trace": [
    {
      "candidate_action": "CANCEL",
      "decision_time_ms": 1000000,
      "local_action": "CANCEL",
      "mode": "LOCAL_RISK_CANCEL",
      "opportunity_id": "case-0",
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -8.999999999999432
              },
              "mean_incremental_bps": -9.499999999999432
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "fast",
          "policy_mean_marked_utility_bps": {
            "always_keep": 8.999999999999432,
            "candidate": -0.5,
            "local": -0.5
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
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "late",
          "policy_mean_marked_utility_bps": {
            "always_keep": 8.999999999999432,
            "candidate": 8.499999999999432,
            "local": 8.499999999999432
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -4.499999999999716
              },
              "mean_incremental_bps": -4.999999999999716
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "queue-uncertain",
          "policy_mean_marked_utility_bps": {
            "always_keep": 4.499999999999716,
            "candidate": -0.5,
            "local": -0.5
          }
        }
      ],
      "side": "bid",
      "valuation_available": true
    },
    {
      "candidate_action": "CANCEL",
      "decision_time_ms": 1001000,
      "local_action": "CANCEL",
      "mode": "LEADER_FALLBACK_TO_LOCAL",
      "opportunity_id": "case-1",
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
                "avoided_adverse_bps": 21.000000000000284,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 20.500000000000284
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "fast",
          "policy_mean_marked_utility_bps": {
            "always_keep": -21.000000000000284,
            "candidate": -0.5,
            "local": -0.5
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
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5000000000000036
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "late",
          "policy_mean_marked_utility_bps": {
            "always_keep": -21.000000000000284,
            "candidate": -21.500000000000288,
            "local": -21.500000000000288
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
                "avoided_adverse_bps": 10.500000000000142,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 10.000000000000142
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            }
          },
          "covered_opportunities": 1,
          "id": "queue-uncertain",
          "policy_mean_marked_utility_bps": {
            "always_keep": -10.500000000000142,
            "candidate": -0.5,
            "local": -0.5
          }
        }
      ],
      "side": "bid",
      "valuation_available": true
    },
    {
      "candidate_action": "CANCEL",
      "decision_time_ms": 1002000,
      "local_action": "KEEP",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-2",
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
                "avoided_adverse_bps": 21.000000000000284,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 20.500000000000284
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 21.000000000000284,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 20.500000000000284
            }
          },
          "covered_opportunities": 1,
          "id": "fast",
          "policy_mean_marked_utility_bps": {
            "always_keep": -21.000000000000284,
            "candidate": -0.5,
            "local": -21.000000000000284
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
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5000000000000036
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5000000000000036
            }
          },
          "covered_opportunities": 1,
          "id": "late",
          "policy_mean_marked_utility_bps": {
            "always_keep": -21.000000000000284,
            "candidate": -21.500000000000288,
            "local": -21.000000000000284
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
                "avoided_adverse_bps": 10.500000000000142,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 10.000000000000142
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 10.500000000000142,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 10.000000000000142
            }
          },
          "covered_opportunities": 1,
          "id": "queue-uncertain",
          "policy_mean_marked_utility_bps": {
            "always_keep": -10.500000000000142,
            "candidate": -0.5,
            "local": -10.500000000000142
          }
        }
      ],
      "side": "bid",
      "valuation_available": true
    },
    {
      "candidate_action": "CANCEL",
      "decision_time_ms": 1003000,
      "local_action": "KEEP",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-3",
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -8.999999999999432
              },
              "mean_incremental_bps": -9.499999999999432
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -8.999999999999432
              },
              "mean_incremental_bps": -9.499999999999432
            }
          },
          "covered_opportunities": 1,
          "id": "fast",
          "policy_mean_marked_utility_bps": {
            "always_keep": 8.999999999999432,
            "candidate": -0.5,
            "local": 8.999999999999432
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
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -0.5
            }
          },
          "covered_opportunities": 1,
          "id": "late",
          "policy_mean_marked_utility_bps": {
            "always_keep": 8.999999999999432,
            "candidate": 8.499999999999432,
            "local": 8.999999999999432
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -4.499999999999716
              },
              "mean_incremental_bps": -4.999999999999716
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.5,
                "missed_profitable_bps": -4.499999999999716
              },
              "mean_incremental_bps": -4.999999999999716
            }
          },
          "covered_opportunities": 1,
          "id": "queue-uncertain",
          "policy_mean_marked_utility_bps": {
            "always_keep": 4.499999999999716,
            "candidate": -0.5,
            "local": 4.499999999999716
          }
        }
      ],
      "side": "bid",
      "valuation_available": true
    },
    {
      "candidate_action": "KEEP",
      "decision_time_ms": 1004000,
      "local_action": "CANCEL",
      "mode": "CROSS_VENUE_AVAILABLE",
      "opportunity_id": "case-4",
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": -10.99999999999943,
                "cancel_request_cost_bps": 0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -10.49999999999943
            }
          },
          "covered_opportunities": 1,
          "id": "fast",
          "policy_mean_marked_utility_bps": {
            "always_keep": -10.99999999999943,
            "candidate": -10.99999999999943,
            "local": -0.5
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
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.5000000000000018
            }
          },
          "covered_opportunities": 1,
          "id": "late",
          "policy_mean_marked_utility_bps": {
            "always_keep": -10.99999999999943,
            "candidate": -10.99999999999943,
            "local": -11.499999999999432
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
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": 0.0
            },
            "local": {
              "attribution": {
                "avoided_adverse_bps": -5.499999999999715,
                "cancel_request_cost_bps": 0.5,
                "missed_profitable_bps": 0.0
              },
              "mean_incremental_bps": -4.999999999999715
            }
          },
          "covered_opportunities": 1,
          "id": "queue-uncertain",
          "policy_mean_marked_utility_bps": {
            "always_keep": -5.499999999999715,
            "candidate": -5.499999999999715,
            "local": -0.5
          }
        }
      ],
      "side": "ask",
      "valuation_available": true
    }
  ],
  "orders_submitted": 0,
  "research_screen": {
    "absolute_marked_utility_screen": "ALL_SUPPLIED_SCENARIOS_FAIL",
    "actions_defined": 5,
    "candidate_selected_for_forward_evaluation": false,
    "deployment_authorized": false,
    "economic_value_established": false,
    "evidence_class": "SYNTHETIC_DEMONSTRATION",
    "evidence_kind": "synthetic",
    "formal_conclusion_authorized": false,
    "incremental_hurdle_bps": 0.01,
    "incremental_screen": "ASSUMPTION_SENSITIVE",
    "joint_feature_opportunities": 3,
    "new_observations_acquired": 0,
    "next_evidence": [
      "A separately registered prospective economic protocol and complete opportunity calendar",
      "Target-matched maker orders, effective cancel/fill outcomes, fees and inventory",
      "Justified counterfactual identification and appropriate dependent-data inference"
    ],
    "numerical_boundary_bps": 1e-09,
    "orders_submitted": 0,
    "policy": {
      "absolute_hurdle_bps": "0",
      "controls": [
        "local",
        "always_keep"
      ],
      "empirical_admission_enabled": false,
      "incremental_hurdle": "verified_input_minimum_incremental_bps",
      "numeric_boundary_bps": "0.000000001",
      "policy_id": "maker-economic-research-screen-v1",
      "primary_question": "Incremental marked utility versus both declared controls",
      "require_all_supplied_scenarios": true,
      "schema_version": 1,
      "secondary_question": "Positive standalone marked utility, not realized portfolio profit",
      "status": "RESEARCH_SCREEN_NOT_REGISTRATION"
    },
    "proposal_id": "maker-local-fallback-v2",
    "reason_codes": [
      "NONEMPIRICAL_EVIDENCE_CLASS",
      "PROPOSAL_NOT_REGISTERED",
      "NO_OUT_OF_TIME_ECONOMIC_INFERENCE",
      "INCREMENTAL_CLEARANCE_DEPENDS_ON_SUPPLIED_ASSUMPTIONS",
      "NEGATIVE_ABSOLUTE_MARKED_UTILITY_IN_ALL_SUPPLIED_SCENARIOS"
    ],
    "research_disposition": "DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE",
    "scenarios": [
      {
        "absolute_screen": "FAIL",
        "candidate_utility_bps": -2.599999999999886,
        "id": "fast",
        "incremental_bps": {
          "always_keep": 4.400000000000341,
          "local": 0.10000000000028457
        },
        "incremental_screen": "PASS",
        "relative_control_screens": {
          "always_keep": "PASS",
          "local": "PASS"
        }
      },
      {
        "absolute_screen": "FAIL",
        "candidate_utility_bps": -7.400000000000229,
        "id": "late",
        "incremental_bps": {
          "always_keep": -0.4000000000000014,
          "local": -0.10000000000000035
        },
        "incremental_screen": "FAIL",
        "relative_control_screens": {
          "always_keep": "FAIL",
          "local": "FAIL"
        }
      },
      {
        "absolute_screen": "FAIL",
        "candidate_utility_bps": -1.499999999999943,
        "id": "queue-uncertain",
        "incremental_bps": {
          "always_keep": 2.0000000000001705,
          "local": 1.4228618283596005e-13
        },
        "incremental_screen": "FAIL",
        "relative_control_screens": {
          "always_keep": "PASS",
          "local": "FAIL"
        }
      }
    ],
    "scope": "Two separate conditional questions: incremental marked utility versus both controls, and positive absolute marked utility. Negative absolute utility does not disprove incremental information value. Finite supplied worlds are not confidence intervals, identified bounds or an unseen holdout. Neither supported evidence class has an empirical admission path; even all-positive screens cannot select a candidate or authorize trading.",
    "source_scenario_finding": "ASSUMPTION_SENSITIVE",
    "statistical_inference_performed": false,
    "status": "RESEARCH_SCREEN_ONLY"
  },
  "scenarios": [
    {
      "groups": [
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": -1.7999999999998864
              },
              "contribution_bps_per_all_opportunities": -1.8999999999998862,
              "within_mode_mean_bps": -9.499999999999432
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LOCAL_RISK_CANCEL",
          "opportunities": 1
        },
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 4.200000000000057,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 4.1000000000000565,
              "within_mode_mean_bps": 20.500000000000284
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LEADER_FALLBACK_TO_LOCAL",
          "opportunities": 1
        },
        {
          "action_disagreements": 3,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 4.200000000000057,
                "cancel_request_cost_bps": -0.2,
                "missed_profitable_bps": -1.7999999999998864
              },
              "contribution_bps_per_all_opportunities": 2.2000000000001707,
              "within_mode_mean_bps": 3.6666666666669507
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 2.000000000000171,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": -1.7999999999998864
              },
              "contribution_bps_per_all_opportunities": 0.10000000000028457,
              "within_mode_mean_bps": 0.16666666666714094
            }
          },
          "missing_valuations": 0,
          "mode": "CROSS_VENUE_AVAILABLE",
          "opportunities": 3
        }
      ],
      "id": "fast",
      "reconciled_incremental_bps": {
        "always_keep": 4.400000000000341,
        "local": 0.10000000000028457
      }
    },
    {
      "groups": [
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": -0.1,
              "within_mode_mean_bps": -0.5
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LOCAL_RISK_CANCEL",
          "opportunities": 1
        },
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": -0.10000000000000071,
              "within_mode_mean_bps": -0.5000000000000036
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LEADER_FALLBACK_TO_LOCAL",
          "opportunities": 1
        },
        {
          "action_disagreements": 3,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.2,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": -0.2000000000000007,
              "within_mode_mean_bps": -0.33333333333333454
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": -0.10000000000000035,
              "within_mode_mean_bps": -0.16666666666666727
            }
          },
          "missing_valuations": 0,
          "mode": "CROSS_VENUE_AVAILABLE",
          "opportunities": 3
        }
      ],
      "id": "late",
      "reconciled_incremental_bps": {
        "always_keep": -0.4000000000000014,
        "local": -0.10000000000000035
      }
    },
    {
      "groups": [
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": -0.8999999999999432
              },
              "contribution_bps_per_all_opportunities": -0.9999999999999432,
              "within_mode_mean_bps": -4.999999999999716
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LOCAL_RISK_CANCEL",
          "opportunities": 1
        },
        {
          "action_disagreements": 0,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 2.1000000000000285,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 2.0000000000000284,
              "within_mode_mean_bps": 10.000000000000142
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 0.0,
                "cancel_request_cost_bps": 0.0,
                "missed_profitable_bps": 0.0
              },
              "contribution_bps_per_all_opportunities": 0.0,
              "within_mode_mean_bps": 0.0
            }
          },
          "missing_valuations": 0,
          "mode": "LEADER_FALLBACK_TO_LOCAL",
          "opportunities": 1
        },
        {
          "action_disagreements": 3,
          "controls": {
            "always_keep": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 2.1000000000000285,
                "cancel_request_cost_bps": -0.2,
                "missed_profitable_bps": -0.8999999999999432
              },
              "contribution_bps_per_all_opportunities": 1.0000000000000853,
              "within_mode_mean_bps": 1.6666666666668088
            },
            "local": {
              "component_contributions_bps": {
                "avoided_adverse_bps": 1.0000000000000855,
                "cancel_request_cost_bps": -0.1,
                "missed_profitable_bps": -0.8999999999999432
              },
              "contribution_bps_per_all_opportunities": 1.4228618283596005e-13,
              "within_mode_mean_bps": 2.3714363805993344e-13
            }
          },
          "missing_valuations": 0,
          "mode": "CROSS_VENUE_AVAILABLE",
          "opportunities": 3
        }
      ],
      "id": "queue-uncertain",
      "reconciled_incremental_bps": {
        "always_keep": 2.0000000000001705,
        "local": 1.4228618283596005e-13
      }
    }
  ],
  "scope": "Descriptive accounting within supplied joint scenarios, not a causal estimate of Binance information value. Mode membership is observational. Contributions use the full opportunity denominator and sum to each source comparison; within-mode means use their own count and must not be added. Maker charges are already embedded in avoided/missed marked value. Missing valuations are unknown, never zero. Shared fallback protection versus always-keep is not cross-venue alpha. No independent evidence, confidence intervals, candidate selection or trading permission is created.",
  "status": "CONDITIONAL_MODE_ATTRIBUTION",
  "total_opportunities": 5
}
```
