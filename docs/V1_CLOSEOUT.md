# V1 closeout and reproduction

**Project lifecycle: V1 closed with limitations, December 1, 2026.**
**Scientific disposition: inconclusive. Decision: do not deploy.**

V1 is a completed BTC cross-venue research case study. It asks whether Binance
information improves an OKX execution decision after costs, compared with OKX
information alone. The evidence does not establish economically useful incremental
execution value. This closes the project scope without pretending the original
coverage, clock or execution limitations have been resolved.

## The finished deliverables

- [Final research memo](../reports/v1_closeout_20261201/README.md) and
  [two-page PDF](../reports/v1_closeout_20261201/final-memo.pdf).
- [Portfolio page](https://evananann.github.io/crypto-exec-lab/) presenting the
  question, evidence, decision and limitations together.
- [Structured decision and source inventory](../reports/v1_closeout_20261201/v1-decision.json).
- One supported command that verifies and reproduces the package.

“V1” here names the portfolio case-study lifecycle. It does not rename registered
study protocols or change their scientific dispositions.

## Reproduce the case study

Use Python 3.11–3.13 and the committed dependency lock:

```bash
python -m pip install uv==0.12.23
uv sync --frozen
uv run --frozen python -m research.v1_closeout --out data/raw/v1-demo
```

In a managed workspace with a read-only home cache, prefix the final command
with `UV_CACHE_DIR=/tmp/crypto-exec-lab-uv`. This changes uv's cache location only;
it does not change the analysis or its inputs.

Choose a new output directory for each run. After dependency installation, the
command works offline. It verifies all 184 frozen source bindings, existing
report inventories and the previously implemented arithmetic audits before
rebuilding the memo, PDF, HTML page, chart copy and decision JSON. The final
checksum inventory is checked before success is reported.

Expected disposition:

```text
Project: V1_CLOSED_WITH_LIMITATIONS
Science: inconclusive_missing_coverage_or_precision
Decision: DO_NOT_DEPLOY
```

This is reproduction from committed compact evidence. It is not a fresh replay
of every raw archive, a new observation, model fitting or trading. Original archive
reconstruction commands remain in the individual source reports. The presentation
builder uses no exchange credentials and does not connect to a venue.

The scientific decision, numerical fields and source hashes must reproduce.
PDF bytes can depend on the installed rendering stack; each generated package
has its own checksums. The PDF must remain exactly two pages. Checksums establish
integrity, not independent authorship or verification of exchange clocks.

## What the final conclusion means

The original registered primary observed −4.6954 bps entry-net markout across
23/56 eligible sessions. Coverage and precision requirements failed, so its
formal conclusion remains inconclusive. A separate cost replay is negative after
the declared commissions. Separate historical forecasts show lower MSE but higher
MAE, with a source-blocked replication date. Their post-hoc move-size attribution
cannot serve as a trading filter because it uses realized future targets.

These findings justify withholding deployment. They do not prove that all forms
of cross-venue information are worthless or that maker quote defense is profitable.
The source studies, their different denominators and their limitations stay separate.

## Maintenance and the V2 boundary

The daily lab maintains source integrity, reproduced calculations and restartable
receipts. Its deferred proposal list is V2 work, not unfinished V1 acceptance work.
It does not acquire a new dataset, refit a model or enroll another experiment by
itself. Scientific data readiness and project lifecycle are separate fields.

V1 is complete when the memo, reproducible demonstration and portfolio are
consistent with the evidence and their checks pass. Those are the acceptance
criteria; a profitable trading strategy is not required to close this case study.

New indicators, models, hypothesis families, source-admission rules, evaluation
dates and collectors require a separate V2 scope and protocol. No such work is
part of this closeout.
