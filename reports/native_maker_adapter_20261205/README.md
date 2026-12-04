# Native REST maker capture: synthetic conversion and replay

**Synthetic mapping example. No actual maker fill or economic value is claimed.**

The [adapter](../../docs/OKX_NATIVE_MAKER_ADAPTER.md) converts retained native OKX
REST bodies and their original local capture times into the normalized maker
lifecycle contract. It does not download account data, submit orders, parse
arbitrary CSVs or reconstruct missing local clocks from history.

| Retained mechanical check | Result |
|---|---|
| Original native capture records | 11 |
| Declared maker orders | 2 |
| Normalized linked events | 11 |
| Unique fills / repeated execution reports | 2 / 1 |
| Terminal states | One partially filled cancellation, one full fill |
| Source/native ID mapping | Stable aliases plus 1-based source-event/item links |
| Local timestamps | Original capture values retained without sorting |
| Trade timestamp | Native `fillTime`, never data-generation `ts` |
| Result | NATIVE_FIELDS_NORMALIZED; nested LIFECYCLE_RECONCILED |
| Source authenticity, wallet accounting or economic savings | Not established |

The [native fixture](../../research/bot/examples/okx-maker-native-synthetic.json)
is invented. Venue/client IDs, amounts and timestamps are not observations of
an account or market. The [conversion report](synthetic-run/report.md) and
[nested lifecycle report](synthetic-run/lifecycle/report.md) retain the result
without exporting native IDs. Generated session tokens distinguish source
captures mechanically; they do not prove clock continuity or independence.

```bash
uv run --frozen python -m research.bot.okx_maker_adapter \
  --source research/bot/examples/okx-maker-native-synthetic.json \
  --verify reports/native_maker_adapter_20261205/synthetic-run
```

Replay checks the source and both implementations, redoes selected-field mapping
and event provenance, recomputes the lifecycle audit and compares rendered reports.
Reindexing a fabricated bundle, source link or displayed conclusion cannot make
it verify.

The tests also retain uncertain responses, missing terminal states, conflicting
IDs/duplicates and metadata failures. Global success does not override per-item
failure. Non-success/timeout codes are conservatively unresolved; this version
has no definitive rejection-code catalog. Cancel acceptance never fabricates a
terminal cancellation. Any such gap remains visible and cannot advance research.

For real use, a capturing client must retain native bodies with original local
receipt/send times. Historical CSVs and older journals without those bodies cannot
be upgraded by assigning venue timestamps or download time to missing local events.
Native-source authenticity, complete coverage, wallet reconciliation, clock
qualification, counterfactual identification and untouched evaluation remain open.
The quote-defense design and its economic evidence gate are unchanged.
