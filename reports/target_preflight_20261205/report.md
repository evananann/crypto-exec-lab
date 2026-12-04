# Target demo capability preflight

**BLOCKED_SPOT_ONLY_MODE**

Fresh GET-only account-mode and public-instrument observations, redacted to an explicit allowlist. This does not establish order acceptance, funding/margin reconciliation, maker fills, counterfactual savings, host qualification or an approved experiment. Public hashes do not independently authenticate the private originals or venue.

No account-mode changes or orders were attempted. A spot-only account cannot supply swap-maker validation. Even compatible flags require an approved bounded plan, fresh position/order checks and recorder qualification before any rehearsal.

```json
{
  "account_and_position_modes_compatible": false,
  "account_mode_changed": false,
  "api_origin": "https://eea.okx.com",
  "deployment_authorized": false,
  "economic_value_established": false,
  "native_maker_capture_available": false,
  "orders_submitted": 0,
  "read_trade_permission_profile": true,
  "recorded_authenticated_get_succeeded": true,
  "requests_forwarded": 3,
  "scope": "Fresh GET-only account-mode and public-instrument observations, redacted to an explicit allowlist. This does not establish order acceptance, funding/margin reconciliation, maker fills, counterfactual savings, host qualification or an approved experiment. Public hashes do not independently authenticate the private originals or venue.",
  "spot_only_mode": true,
  "status": "BLOCKED_SPOT_ONLY_MODE",
  "target_execution_validated": false,
  "target_instrument": "BTC-USDT-SWAP",
  "target_public_unit_metadata_compatible": true
}
```
