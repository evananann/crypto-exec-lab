# Draft fallback policy action audit

**DRAFT_NOT_REGISTERED — NO ECONOMIC RESULT**

Retrospective draft-policy action audit on the same inspected public quotes. Missing local features produce a shared hypothetical cancellation; missing leader features copy the local decision. Defined actions do not repair missing information, prove effective cancellations or establish maker savings. Always keep remains a control. No candidate selection, future registration, economic inference or execution is authorized.

| Session | Planned / defined action pairs | Both features available | Shared local-risk cancellations | Leader fallback | Cross-venue branch | Local cancels | Candidate cancels | Different actions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-12-02 | 260 / 260 | 20 | 218 | 22 | 20 | 218 | 218 | 0 |
| 2026-12-03 | 260 / 260 | 26 | 210 | 24 | 26 | 213 | 212 | 1 |
| 2026-12-04 | 260 / 260 | 104 | 116 | 40 | 104 | 126 | 124 | 2 |

Feature coverage stays separate from action completeness. Cancellation can lose profitable fills; no request acknowledgment or source quote identifies a counterfactual fill. All source opportunities remain in the denominator.

```json
{
  "candidate_selected_for_forward_evaluation": false,
  "deployment_authorized": false,
  "economic_result": null,
  "economic_value_established": false,
  "formal_conclusion_authorized": false,
  "independent_replication_increment": 0,
  "information_quality_improved": false,
  "jointly_available_features": 150,
  "models_fitted": false,
  "new_observations_acquired": 0,
  "orders_submitted": 0,
  "parent_readiness_decision": "BLOCKED_FEATURE_COVERAGE",
  "proposal": {
    "behavior": {
      "both_available": "PARENT_CROSS_VENUE_FORMULA",
      "leader_unavailable": "COPY_LOCAL_ACTION",
      "local_unavailable": "CANCEL_BOTH"
    },
    "collection_authorized": false,
    "controls": [
      "LOCAL_ONLY_WITH_SAME_LOCAL_RISK_CANCEL",
      "ALWAYS_KEEP"
    ],
    "instrument": "BTC-USDT-SWAP",
    "orders_authorized": false,
    "parameter_changes": {},
    "parent_failure_sha256": "307e6f61110312c5187bd22176ea0fa29b751f25ce6dd88f78f7fd49cce767fc",
    "parent_recipe_sha256": "6dd0f24f132a1a2310406446357954f7cde7691981093bdf249b3ca6d85aa535",
    "proposal_id": "maker-local-fallback-v2",
    "question": "Does adding available Binance information improve a fully defined keep/cancel policy relative to a local-only policy, including missing-state cancellations and missed fills?",
    "registration_requirements": [
      "Future untouched UTC interval and complete opportunity calendar",
      "Target-matched quote intents, maker fills, cancel races, fees and inventory",
      "Execution environment, quantities and independent risk limits",
      "Counterfactual identification assumptions and uncertainty method",
      "Economic hurdle, dependence blocks, comparison family and power justification"
    ],
    "schema_version": 1,
    "status": "DRAFT_NOT_REGISTERED",
    "version": 2
  },
  "reference_recipe": {
    "cancel_threshold_bps": "1",
    "leader_gap_weight": "0.5",
    "max_quote_age_ms": 20,
    "receipt_guard_ms": 50,
    "status": "REFERENCE_RULE_NOT_REGISTERED",
    "window_ms": 100
  },
  "registration_status": "DRAFT_NOT_REGISTERED",
  "scope": "Retrospective draft-policy action audit on the same inspected public quotes. Missing local features produce a shared hypothetical cancellation; missing leader features copy the local decision. Defined actions do not repair missing information, prove effective cancellations or establish maker savings. Always keep remains a control. No candidate selection, future registration, economic inference or execution is authorized.",
  "sessions": {
    "2026-12-02": {
      "always_keep_cancels": 0,
      "candidate_cancels": 218,
      "defined_action_pairs": 260,
      "disagreements": 0,
      "jointly_available_features": 20,
      "local_cancels": 218,
      "modes": {
        "CROSS_VENUE_AVAILABLE": 20,
        "LEADER_FALLBACK_TO_LOCAL": 22,
        "LOCAL_RISK_CANCEL": 218
      },
      "total_opportunities": 260
    },
    "2026-12-03": {
      "always_keep_cancels": 0,
      "candidate_cancels": 212,
      "defined_action_pairs": 260,
      "disagreements": 1,
      "jointly_available_features": 26,
      "local_cancels": 213,
      "modes": {
        "CROSS_VENUE_AVAILABLE": 26,
        "LEADER_FALLBACK_TO_LOCAL": 24,
        "LOCAL_RISK_CANCEL": 210
      },
      "total_opportunities": 260
    },
    "2026-12-04": {
      "always_keep_cancels": 0,
      "candidate_cancels": 124,
      "defined_action_pairs": 260,
      "disagreements": 2,
      "jointly_available_features": 104,
      "local_cancels": 126,
      "modes": {
        "CROSS_VENUE_AVAILABLE": 104,
        "LEADER_FALLBACK_TO_LOCAL": 40,
        "LOCAL_RISK_CANCEL": 116
      },
      "total_opportunities": 260
    }
  },
  "status": "PROPOSED_POLICY_ACTION_AUDIT_ONLY",
  "total_opportunities": 780
}
```
