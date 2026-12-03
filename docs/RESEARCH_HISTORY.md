# Local research-history audit

A finite challenger family accounts for the candidates declared **inside that
study**. Repeating studies on the same evaluation targets does not create new
independent evidence. The local history audit makes this reuse visible without
changing any frozen model, comparison family or result.

## Use the workbench

Start the workbench with its existing private store, then select **Audit local
research history**. It is an explicit read-only action. Prepared or unfinished
requests remain visible and their targets are never parsed. Run the audit again
after requests change; it is a snapshot, not a background registry.

Completed reports must pass their existing source, method and saved-inventory
checks. Supported supplied forecast ledgers and single recording-based forecast
runs are then reconciled to their retained losses and coverage without fitting
models or recomputing intervals. A source or result mismatch makes the request
unverifiable. A legitimately blocked family retains its failure and supplies no
partial candidate fingerprints. Cost studies, multi-case legacy reports and
other unsupported forms remain visible without forecast fingerprints.

The view reports:

- Every retained request's state, including blocked, incomplete and unverifiable
  attempts; no failed request is deleted or replaced.
- Matching declared outcome groups, separately within one paired family and
  across retained request folders. Multiple candidates sharing outcomes within
  one family are expected and do not by themselves trigger cross-study reuse.
- Distinct candidate prediction vectors in each matching group, the primary
  metric and each candidate's original correction-family size.
- **Independent replications: unknown.** Neither a request count nor a fingerprint
  count establishes independent observations.

## Export an audit

```bash
uv run --frozen python -m research.bot.history \
  --store data/raw/research-bot \
  --out data/raw/research-history-audit
```

Use the same store supplied to `python -m research.bot serve --store ...`; the
actual directory must already exist. Only the workbench’s 32-character hexadecimal
request entries are recognized; arbitrary CLI run folders are not enrolled by
placing their parent in this command. Output must be fresh. The command writes
JSON, Markdown, HTML and checksums containing method hashes and scoped findings.
It does not write to the inspected store, fit a model, score prepared data, start
collection, contact an exchange or submit an order. Exports contain local request
IDs and fingerprints, not source paths or raw prediction/target values; review
local audit exports before sharing them.

An empty store reports `NO_COMPLETED_FORECASTS`. Incomplete, unsupported or
unverifiable history cannot produce a clean-history finding. More than 100
request entries blocks the audit rather than silently truncating it. Deleting
requests to get under that bound would make the history less complete; preserve
and review all stores separately.

## What a match means

The outcome fingerprint covers instrument, declared clock, horizon, full
calendar, evidence kind, eligibility and eligible target returns. It intentionally
excludes row IDs, forecast values, primary loss and training cutoff, so renaming
opportunities, changing models or switching MAE to MSE cannot create apparently
new outcomes. Decimal numeric formatting is normalized without rounding.
A separate fingerprint includes candidate predictions to expose equivalent
forecast vectors. Fingerprints are not a count of trials or independent samples.

An exact declared-target match is a **reuse warning**, not proof that two files
came from the same authenticated market recording. Different recordings can
produce identical values, particularly on flat markets or relative clocks.
Conversely, changing eligibility, rounding targets, shifting calendars or using
only overlapping windows can evade this exact-match check. Distinct fingerprints
therefore do not prove distinct or independent source data. Partial overlap and
clock-origin reconciliation are not implemented.

## Decision boundary

This audit exposes local selection history; it does **not** correct multiplicity
across studies. Original within-family intervals and verdicts remain unchanged.
A positive saved verdict remains scoped to its original experiment and does not
override reuse warnings or authorize promotion. Deleted, omitted and external
studies, data inspected outside the workbench, and earlier research choices are
unknown. `selection_history_complete` and `cross_study_multiplicity_corrected`
remain false. No formal-conclusion or deployment authorization is produced.

For improvement work, preserve earlier failures, use inspected data only for
development, declare the complete new candidate family and evaluation rule, and
collect untouched validation evidence. The ongoing December 2–4 campaign stays
frozen; this audit neither adds sessions nor changes its verdict.
