# Clean-checkout replay of the public forecast archives

This check asks whether a reviewer can recompute the published December 2–4
results from repository source and public Release assets, without an existing
workspace's raw/run data or exchange access during archived replay.
It is a **reproduction of the same observations**, not an independent scientific
replication, another capture attempt or new model-selection evidence.

## Verification contract

- The source checkout is pinned to a complete Git commit SHA and has no tracked
  changes or pre-existing `data/raw` directory.
- Dependencies come from that source revision's frozen lock. The Actions job
  tests Python 3.11, 3.12 and 3.13 in separate fresh runners.
- The three `qualification.tar.gz` inputs come only from the dated public GitHub
  Releases. Exact compressed size/SHA, every member, metadata and the fixed recipe
  are checked by the original replay adapter before fitting/evaluation.
- All critical research imports must resolve inside the isolated checkout.
  Known exchange credential variables must be absent. No private journal,
  account authentication, original workspace spool or live feed is required.
- During Python replay, audit hooks reject socket connections and DNS resolution.
  This is **not OS-level network isolation**. GitHub downloads and artifact uploads
  happen in separate steps; the pinned trusted replay code is what is exercised.
- The same frozen training recipe is refitted on each archive's original training
  partition. Features, labels, embargo, controls, seed, family and policy are not
  changed, searched or selected. Tracked source must remain unchanged afterward.

## Numerical precision, declared before the remote check

Archive identities, field inventories, JSON types, integer counts, list order,
strings and categorical decisions must match **exactly**. Floating-point fields
must be finite and differ by at most **1e-12 absolute**, with **zero relative
tolerance**, in their original reported units. Larger differences fail.

Strict selected-field equality and the maximum absolute float difference are
reported separately for every date. The frozen replay CLI still defaults to its
original strict comparison. Only a failure at that helper's final numeric
comparison can proceed to the external precision check; any source, audit,
calendar, fit or policy failure remains fatal. In particular, the comparator
cannot accept a changed benchmark verdict, eligibility count or control family.
This does not relax the frozen study's advancement or uncertainty rules.

## Run the check

The **released forecast portability** workflow runs on changes to its verifier,
tests or workflow. It has no cron schedule and does not collect data. To rerun an
existing publication later, use its `workflow_dispatch` input `source_revision`
with the full source commit from the recorded portability receipt. The input
must be a complete 40-character commit SHA, never a mutable branch name.

The workflow checks out that source separately, installs its locked runtime,
downloads the three public assets and runs the standalone verifier. The verifier
is separate from the frozen fitter and supports choosing the source revision
without editing the historical evaluation code.

For a local check, first prepare a fresh checkout and install its locked runtime.
Place each downloaded asset at `public-archives/YYYY-MM-DD/qualification.tar.gz`,
then run the verifier **as a script in a fresh process**, using that checkout's
Python interpreter:

```bash
published-source/.venv/bin/python research/verification/public_forecast_replay.py \
  --checkout published-source --revision FULL_40_CHARACTER_SOURCE_COMMIT \
  --archives public-archives --out published-source/data/raw/portable-replay
```

Remove known exchange credential variables from that replay process; do not paste
values into commands or chat. `public-archives` must be outside the fresh source
checkout's initially absent `data/raw`. Use a new checkout/output for each run;
never erase old failed output merely to retry as if it were new evidence.

## Receipt and interpretation

`data/raw/portable-replay/portability.json` records the source revision, verifier
hash, Python version, import/network/data checks, exact archive hashes, compared
fields, actual loss metrics, strict-equality flags and maximum numeric differences.
It explicitly sets new market observations and the independent-replication-count
increment to zero. A reproducible negative result remains a negative result.
The CI log prints the same receipt and retains it as an artifact; the public
Release assets, not expiring Actions artifacts, remain the raw source archive.

Successful replay establishes numerical reproducibility under these stated
conditions. It does not authenticate an exchange feed, make the original local
freeze independent preregistration, fix missing scientific coverage, validate
execution, qualify an always-on host or authorize trading. See the separate
[completed campaign finding](../reports/forecast_replication_20261204/report.md).

## Completed verification

The [December 4 verification receipts](../reports/forecast_portability_20261204/README.md)
record successful replay of all three archives locally and on fresh Actions
runners using Python 3.11, 3.12 and 3.13. All selected fields matched exactly on
every date: maximum absolute float difference **0.0**. The pinned source revision,
workflow link and individual machine-readable receipts are retained in that report.
