# Economic research decision screen

**DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE**

Two separate conditional questions: incremental marked utility versus both controls, and positive absolute marked utility. Negative absolute utility does not disprove incremental information value. Finite supplied worlds are not confidence intervals, identified bounds or an unseen holdout. Neither supported evidence class has an empirical admission path; even all-positive screens cannot select a candidate or authorize trading.

Evidence: SYNTHETIC_DEMONSTRATION. Incremental screen: **ASSUMPTION_SENSITIVE**. Absolute marked utility: **ALL_SUPPLIED_SCENARIOS_FAIL**.

| Supplied scenario | Candidate marked utility (bps) | Both relative hurdles | Absolute utility hurdle |
|---|---:|---|---|
| fast | -2.600000 | PASS | FAIL |
| late | -7.400000 | FAIL | FAIL |
| queue-uncertain | -1.500000 | FAIL | FAIL |

The absolute screen answers a different question from incremental decision value. No statistical or deployment approval follows from either.

Reasons:
- NONEMPIRICAL_EVIDENCE_CLASS
- PROPOSAL_NOT_REGISTERED
- NO_OUT_OF_TIME_ECONOMIC_INFERENCE
- INCREMENTAL_CLEARANCE_DEPENDS_ON_SUPPLIED_ASSUMPTIONS
- NEGATIVE_ABSOLUTE_MARKED_UTILITY_IN_ALL_SUPPLIED_SCENARIOS

```json
{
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
}
```
