# Observed demo target preflight: spot-only account blocks swap rehearsal

**BLOCKED_SPOT_ONLY_MODE**

A fresh, bounded GET-only check authenticated on `https://eea.okx.com` and
retrieved valid public metadata for BTC-USDT-SWAP. The account configuration
reported `acctLv: 1` (spot mode), `posMode: net_mode`, and Read + Trade permissions.
Spot mode does not support the target perpetual rehearsal. No mode change or order
was attempted, and no spot fills are substituted as swap execution evidence.

| Observation | Retained result |
|---|---|
| Recorded authenticated GET | Succeeded |
| Target public contract metadata | Compatible linear BTC/USDT swap units |
| Account mode compatible with target | No: spot-only mode |
| Requests forwarded | 3 GETs: public time, account configuration, public instruments |
| Orders / account-mode changes | 0 / 0 |
| Maker lifecycle observations produced | None |
| Execution, economic value or host qualification | Not established |

The [allowlisted observations](observations.json) and [derived result](result.json)
reproduce offline. The private originals retain full native bodies and method/file
hashes outside the public checkout. Only three non-identifying account fields and
public instrument metadata are exported here; account IDs, IPs, balances,
authentication headers and credentials are absent. Public hashes do not independently
authenticate the private originals, redaction mapping or the venue.

```bash
uv run --frozen python -m research.bot.target_preflight \
  --published --out data/raw/reproduced-target-preflight
```

This is a configuration snapshot, not a frozen economic experiment or proof of
continued settings. A later compatible snapshot would still need a separately
approved bounded plan, fresh position/order checks, recovery rules and an untouched
research protocol. This report does not change account settings or the failed
forecast campaign's verdict, and it does not qualify a replacement host.

The [new recorder](../../docs/NATIVE_CAPTURE_RECORDER.md) now preserves raw body
bytes and original local capture points for future native-adapter handoff. Its
request records are durable before dispatch; authentication headers are omitted.
Its mutation guard is disabled for this check and has only synthetic tests.
Actual target-maker data, wallet reconciliation and counterfactual identification
remain open. The useful outcome here is an exact operational blocker, rather
than an unsupported order attempt or another simulated alpha claim.
