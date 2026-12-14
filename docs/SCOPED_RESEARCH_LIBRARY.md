# One question workflow, explicit experiment scopes

The workbench question box now covers eight retained-research questions. It
connects the original five answers with the later source-derived model ablation,
constant controls and loss-metric diagnostic. Every answer verifies its source
report before showing a conclusion, controls, table, limitations and next action.

This is a retained-evidence lookup. It does not turn arbitrary text into a new
experiment, fit a new candidate or authorize trading.

## Choose the experiment before interpreting the result

“Does Binance add forecast value?” is ambiguous in the current library. It now
requests a choice between the **original closed campaign** and the **later
retrospective development study**. It does not silently choose the newest or
most favorable result.

The original campaign's forecasts lose to zero on all three recorded dates. The
later development models use a different recipe: fit on December 2, evaluate on
December 3–4, with a small pooled cross-venue MAE improvement but a local-only win
on December 3. Both statements can be true because these are different models
and studies. All later dates were already inspected; they are not a new holdout.

| ID | Supported question and evidence scope |
| --- | --- |
| `forecast_value` | Original closed-campaign forecast comparison, December 2–4 |
| `latency_economics` | Original retained quoted-cost contrast, including the 50 ms assumption |
| `magnitude_scaling` | Exact constant-scaling diagnosis of the original forecasts |
| `matured_calibration` | Retrospective matured-error replay and its matched controls |
| `readiness_gates` | Dated operational receipts; opening the page does not check live status |
| `development_models` | Source-derived December 2 fitting and December 3–4 development evaluation |
| `training_constants` | Supplemental training-only mean/median controls added after inspection |
| `development_loss_metrics` | MAE/MSE disagreement on the same development windows; primary MAE stays fixed |

The interface shows the canonical question, evidence window and scope. Changing
scope hides the previous answer while verification runs. A source failure blocks
the selected answer; it never falls back to a different experiment. New-model
constant-control gains or favorable MSE do not reverse the original primary MAE
failure or the deployment decision.

Free text matches declared examples after case/punctuation normalization. Extra
assets, dates, fee assumptions, model parameters and future-price requests remain
unresolved. Canonical questions and exact IDs provide explicit scope. Unknown raw
text is not echoed into a result or saved as a research artifact.

## Export and reproduce

```bash
uv run python -m research.bot.research_library catalog
uv run python -m research.bot.research_library ask \
  --question 'Does Binance add forecast value?'
uv run python -m research.bot.research_library ask \
  --id development_models --out /tmp/development-answer
uv run python -m research.bot.research_library book \
  --out /tmp/scoped-research-book
uv run python -m research.bot.research_library verify \
  --out /tmp/scoped-research-book
uv run python -m research.bot.research_library verify \
  --out reports/research_library_20261214
```

Use fresh output directories. Bundles contain canonical JSON, Markdown, printable
HTML and checksums. Verification re-resolves the saved selection, recomputes the
answers, rechecks shared source receipts and methods, and compares rendered
content. Reindexing a changed headline, scope, receipt or decision does not make
it valid. A complete eight-answer book requires all eight sources to verify.

The browser provides printable HTML and a JSON download for the selected scope.
These GET requests create no stored study. The JSON includes source identities,
method hashes and the selected canonical question, rather than unverified prose.
The committed [answer book](../reports/research_library_20261214/README.md) contains
all eight scopes separately, without pooling their metrics.

## API and compatibility

The new workflow uses:

- `GET /research-library`: eight-question catalog; no outcomes read.
- `POST /research-library/answer`: exactly one `question` or `question_id`, with
  the existing local-origin/JSON guards and a 4096-byte request limit.
- `GET /research-library/<id>.html`: one verified printable answer.
- `GET /research-library/<id>.json`: one verified canonical answer bundle.

Only allowlisted IDs and suffixes are served. Invalid source evidence blocks the
response with a sanitized error. Private source paths are not returned.

The original `research_answers` module, its five-question `/research-answers`
and `/research-answer` API, and its published book remain unchanged. They retain
their original declared scopes; the new library composes them with later work.
No original study, model, source binding or verdict is rewritten.

These are scoped retained conclusions, not fresh causal or profitability claims.
Every answer withholds advancement and deployment, reports zero new observations
and account actions, and leaves live status unchecked. Qualified collection,
target-matched execution evidence and untouched evaluation remain separate gates.
