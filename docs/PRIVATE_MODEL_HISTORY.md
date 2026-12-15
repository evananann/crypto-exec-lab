# Check reuse across private model cases

The workbench can now answer a second question about a saved experiment:
**does this result reuse measurements or training labels from another retained case?**
A different case name, fitted model or forecast is not a new observation.

Start the [local workbench](START_WORKBENCH.md), expand **Fit models and evaluate a
private research case**, then **Have these private cases reused measurements?**.
Select **Audit saved case history**. This explicitly verifies completed cases;
listing cases alone does not verify their contents. The view is a snapshot,
invalidated by subsequent case operations. A report or JSON download verifies a
new snapshot, so it can differ if the store changed in the meantime.

## What the audit checks

- It reads one selected private `model-cases` directory, with at most 20 entries.
  A larger directory blocks the audit; do not delete attempts to pass the limit.
- Unfinished attempts stay visible without opening numerical input bodies.
  A completed attempt must pass the original case verifier, model derivation,
  decision journal, measurement arithmetic and full completion seal before any
  fingerprint is admitted. A damaged case is retained as unverified.
- Measurement fingerprints preserve the whole declared calendar, availability,
  entry/exit quote times, bid/ask prices and depth. Exact rational normalization
  makes `1`, `1.0` and `1e0` equivalent without rounding distinct values together.
  Case names, opportunity names, forecasts and eligibility masks are excluded.
- Training-label fingerprints separately preserve declared observation/target
  endpoints and labels, excluding model settings and feature values. Distinct
  model IDs and forecast fingerprints are reported separately from reused data.
- Cropped or changed measurement sets expose overlap counts on shared declared
  coordinates: jointly available, matching, differing and availability-disagreeing
  points. Missing values remain missing. An exact all-missing match is a matching
  layout, not evidence of shared observed prices; available-point counts remain
  visible in the JSON and browser summary.

Declared instrument, clock type, evidence kind and horizon scope every comparison.
Relative clocks can reset, and identical quotes can arise on separate flat-market
captures. Matches therefore warn about possible reuse; they do not authenticate
source identity or physical-time alignment. Different fingerprints do not prove
independence. These private cases are separate from the [published-source index](RESEARCH_SOURCE_REUSE.md).

## Reproduce and verify a private snapshot

From the checkout, using the same environment as the workbench:

```bash
uv run --frozen python -m research.bot.model_case_history audit \
  --cases ../private-model-store/model-cases --out ../private-history-snapshot
uv run --frozen python -m research.bot.model_case_history verify \
  --cases ../private-model-store/model-cases --out ../private-history-snapshot
```

The output must be fresh, outside both the repository and the inspected case
store. It contains `audit.json`, `README.md`, `report.html` and `checksums.json`.
Verification requires the original case store and recomputes the snapshot;
checksums alone cannot validate a fabricated result. Moving the entire store
while preserving IDs and contents is supported. Changed methods or cases require
a new snapshot; old exports are not automatically repaired.

The audit does not write to cases, resume incomplete phases, refit a new candidate,
score new measurements, collect data or contact an exchange. Original derivation
and result arithmetic are recomputed to verify completed cases. Exported IDs,
hashes and counts omit raw prices, targets, forecasts, context text and absolute
source paths. Keep exports private: fingerprints are not anonymization guarantees.

## What remains unresolved

`PARTIAL_HISTORY` means at least one retained attempt was unfinished or could not
verify, even if matches among the verified subset were found. `REUSE_WARNINGS`
means all selected cases verified and at least one match/overlap was detected.
`NO_MATCH_DETECTED_WITHIN_SELECTED_STORE` is a bounded search result, not a clean
bill of health. An empty store reports `NO_CASES`.

Deleted attempts, other stores, external trials and unpublished work are outside
coverage. This is not a train/evaluation contamination detector across different
label representations, a count of independent model trials, a multiplicity
correction or a ranking/promotion mechanism. Independent replications and effective
sample size remain unknown. No untouched evaluation, formal trading conclusion,
execution validation or deployment permission follows from this audit.
