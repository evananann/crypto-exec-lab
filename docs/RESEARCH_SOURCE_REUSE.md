# More answers do not mean more independent observations

The [eight-question library](SCOPED_RESEARCH_LIBRARY.md) contains distinct
research questions, including several later analyses of the same recordings.
This read-only source index makes that reuse visible before a reviewer treats
report counts as replication counts.

## Verified bounded census

| Quantity | Indexed result |
| --- | ---: |
| Library answer scopes | 8 |
| Scopes with an evaluation-target archive adapter | 6 |
| Explicitly unmapped scopes | 2 |
| Unique indexed archive identities | 3 |
| Unique source-local target-row identities | 390 |
| Answer-to-dataset links | 18 |
| Target-row references including repetition | 2,340 |
| Original evaluation rows in later batch-training dependencies | 130 |
| New observations supplied by the index | 0 |
| Independent replications / effective sample size | Unknown |

These are provenance counts. Each recording contributes its original 130-second
calendar with overlapping five-second targets on a one-second grid. The index
neither estimates effective sample size nor treats three archives as three
independent replications or full trading days.

## Roles matter as well as hashes

| Answer scope | December 2 | December 3–4 |
| --- | --- | --- |
| Original forecast comparison | Evaluation | Evaluation |
| Magnitude-scaling diagnosis | Diagnostic input | Diagnostic input |
| Matured calibration | Adaptive evaluation | Adaptive evaluation |
| Source-derived development models | Training | Evaluation |
| Training-only constants | Training | Evaluation |
| Development loss-metric explanation | Derived training dependency | Derived evaluation |

December 2's original 130 evaluation labels became training inputs in the later
explicit development recipe. The metric explanation also depends on those fitted
models and controls, but does not fit another model. That is disclosed reuse,
not an assertion of misconduct or a restored holdout. The JSON field
`unique_original_evaluation_rows_reused_as_training` counts the explicit batch-training
and derived batch-training dependency roles shown here. It is not an exhaustive
count of labels used by every adaptive estimator. The matured-calibration replay
also learns from prior matured labels within each evaluation stream; that
separate mechanism remains labeled `ADAPTIVE_EVALUATION`. December 3–4 had already
been inspected before the new development recipe too.

All six mapped answers share the same three indexed target datasets in some
role. The pair table in the JSON says **shared target inputs**, including training
and diagnostics; it does not label every shared row as common evaluation data.
Counting a derived explanation, copied forecast or new model name cannot create
fresh outcomes.

## Identity and verification

For each original evaluation calendar, the adapter verifies archive/member
bindings, original prediction and metadata bytes, the original campaign-derived
labels, and their equality with the later development target inputs. Dataset
identity binds archive SHA-256, instrument, declared clock, horizon, calendar and
an exact target fingerprint.

The fingerprint normalizes target decimal values as rational numbers and keeps
the declared timestamps. It excludes opportunity names, forecasts and derived
report names. Renaming rows, changing a prediction or changing decimal formatting
does not create a new target identity; a real value change is never rounded away.
The index exports fingerprints and counts, not raw target values.

The archive namespace prevents equal relative clocks on different recordings
from being silently merged. Matching target fingerprints under different archive
hashes are retained as unresolved source aliases. Different hashes or fingerprints
still do not prove physical-time separation or independence. Repackaged archives,
shifted calendars and other aliases require additional provenance work.

The adapter verifies the published question book and relevant source reports,
then rechecks receipts after building the index. Saved-index verification rebuilds
the complete calculation; reindexing edited counts, roles, independence claims,
receipts or headlines does not make them valid. Original raw-line selection is
verified separately by the existing original-archive CI job, not by this derived
index alone.

## Explicit completion boundary

`latency_economics` uses a different quoted-cost evidence domain, while
`readiness_gates` concerns dated operational/account receipts. Both are shown as
**unmapped by this adapter**, not source-free, unverifiable or independent. A new
catalog scope must be explicitly mapped or declared unmapped; it cannot silently
disappear from coverage.

This is a partial catalog index. It does not cover all original base-model
training data, other repository campaigns, private stores, unpublished attempts
or external studies. It is not a complete selection-history registry or a
cross-study multiplicity correction. Independent replication counts remain
unknown, global history completeness remains false, and no fresh holdout,
advancement or deployment is established. Existing findings stay unchanged.

## Use and reproduce

From the main question box, open **Where do these answers reuse evidence?**
The HTML view and JSON download verify the committed index without creating a
study or writing to the workbench store. Invalid evidence returns a sanitized
HTTP 409.

```bash
uv run python -m research.bot.source_reuse verify \
  --out reports/source_reuse_20261214
uv run python -m research.bot.source_reuse write \
  --out /tmp/new-source-reuse-index
uv run python -m unittest tests.test_source_reuse -v
```

Use a fresh output directory and the same source checkout with its retained
parents. [The generated census](../reports/source_reuse_20261214/README.md)
includes the complete role matrix and limitations. No account credentials or
collection host are required; no account or hosting settings are changed.
