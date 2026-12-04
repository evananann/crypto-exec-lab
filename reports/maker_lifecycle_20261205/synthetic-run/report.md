# Maker lifecycle intake

LIFECYCLE_RECONCILED

Mechanical consistency of the supplied normalized single-session demo export only. Completeness and native-source authenticity are not independently verified. Late receipt is not late venue execution; terminal snapshots and unique fills are reconciled across the whole export. No balances, funding, realized PnL, queue counterfactual, signal edge or production calibration is established.

This report omits session, order, trade and cancel-request IDs. Retain the original private export and its native sources separately.

```json
{
  "accepted_cancel_responses": 1,
  "actual_cancel_race_identified": false,
  "aggregates": {
    "filled_btc": "0.02",
    "filled_contracts": "2",
    "gross_fill_notional_usdt": "1200.011",
    "signed_fee_change_usdt": "-0.005",
    "signed_inventory_change_btc": "0.00"
  },
  "cancel_requests": 1,
  "cancel_responses": 1,
  "cash_balance_reconciled": false,
  "declared_orders": 3,
  "deployment_authorized": false,
  "duplicate_fill_reports": 1,
  "economic_value_established": false,
  "environment": "demo",
  "evidence_kind": "synthetic",
  "fill_notifications_after_cancel_request": 1,
  "fill_notifications_after_cancel_response": 1,
  "fill_notifications_tied_to_cancel_request": 0,
  "input_sha256": "aea338a9c3861cdf6612d8f4e4307a7b8b7eb629ade3146e22891bff781f52a8",
  "instrument": "BTC-USDT-SWAP",
  "metadata_independently_verified": false,
  "missing_evidence": {
    "missing_ack_orders": 0,
    "missing_intent_orders": 0,
    "missing_terminal_orders": 0,
    "unresolved_cancel_requests": 0
  },
  "new_observations_acquired": 0,
  "order_acknowledgments": {
    "accepted": 2,
    "rejected": 1
  },
  "orders_submitted": 0,
  "orders_with_fills": 2,
  "orders_with_partial_quantity": 1,
  "raw_export_authentication_verified": false,
  "rejected_cancel_responses": 0,
  "scope": "Mechanical consistency of the supplied normalized single-session demo export only. Completeness and native-source authenticity are not independently verified. Late receipt is not late venue execution; terminal snapshots and unique fills are reconciled across the whole export. No balances, funding, realized PnL, queue counterfactual, signal edge or production calibration is established.",
  "status": "LIFECYCLE_RECONCILED",
  "terminal_states": {
    "canceled": 1,
    "filled": 1,
    "rejected": 1
  },
  "unique_fills": 2,
  "unit_conversion": "BTC = fill contracts * declared ctVal * declared ctMult; native fees already USDT"
}
```
