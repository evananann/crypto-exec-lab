# Economic questions to verified conclusions

The workbench starts with five bounded questions over retained evidence. It
recomputes the relevant reports before answering and displays the scope, controls,
comparison table, conclusion, next action and limitations. It does not interpret
arbitrary hypotheses or silently substitute an asset, date or execution model.

| Question ID | Example input | What the retained evidence says |
|---|---|---|
| `forecast_value` | Does Binance add forecast value? | Both original forecasts lose to zero on all three closed campaign dates. |
| `latency_economics` | Would faster entry help? | Removing 50 ms recovers about 0.328 bps but leaves about −9.412 bps net at 5 bps commission per fill. |
| `magnitude_scaling` | Can shrinking fix forecasts? | Exact sample convexity rules out beating zero with any positive constant candidate multiplier on each retained date. |
| `matured_calibration` | Does past-error calibration help? | The corrected candidate fails the zero and matched adaptive-control screen on all three dates. |
| `readiness_gates` | What readiness gates remain? | Dated receipts retain the spot-only account and unavailable clock diagnostics; no unattended host is qualified. |

These are separate experiments with different units and scopes. The interface
never pools them into one backtest or presents forecast error as trading profit.
The original V1 disposition remains inconclusive with DO NOT DEPLOY; the closed
forecast campaign separately records observed benchmark failure.

## Use the interface

```bash
uv sync --frozen
uv run --frozen python -m research.bot serve
```

Open `http://127.0.0.1:3000`. Choose a supported question or type a declared
example. The selector is collapsed initially. An ambiguous question such as
“Is it profitable?” requests an explicit scope. An unsupported asset, date or
question receives no answer. Choosing a scope replaces the input with its
canonical question so the interpretation remains visible.

Lookup does not create a protocol, modify a prepared experiment or submit orders.
For a new supported CSV experiment, continue to the separate study library and
freeze its inputs before running. See [the walkthrough](RESEARCH_WALKTHROUGH.md).

## Reproduce and export

```bash
uv run --frozen python -m research.bot.research_answers catalog
uv run --frozen python -m research.bot.research_answers ask --id forecast_value
uv run --frozen python -m research.bot.research_answers ask --question 'Does past-error calibration help?'
uv run --frozen python -m research.bot.research_answers book --out data/raw/my-research-answers
uv run --frozen python -m research.bot.research_answers verify --out data/raw/my-research-answers
uv run --frozen python -m research.bot.research_answers verify --out reports/research_answers_20261208
```

Output directories must be fresh. The book contains JSON, Markdown, printable
HTML and checksums. Single-question exports use `ask --id <id> --out <fresh-dir>`.
Verification checks inventory, hashes and recomputed content, rather than trusting
a caller-edited headline or updated checksum. Source failures block the answer;
all five answers must verify before a complete book is written.

The local API provides `GET /research-answers`, `POST /research-answer` with exactly
one `question` or `question_id`, and `GET /research-answers/<id>.html` for the five
allowlisted IDs. POST requests retain the workbench's local-origin and JSON guards
and have a 4096-byte limit. Raw question text is neither echoed nor saved by this
feature; exported content uses canonical IDs and declared scope only.

## Interpretation and completion boundary

Verification establishes retained report identity and reproduced calculations.
It does not independently authenticate market/account observations, establish UTC
accuracy, qualify a host or validate fills. Operational receipts are dated; opening
the workbench does not refresh account status. Calibration is an inspected-data
replay using nominal label maturity, not authenticated live learning or a holdout.

Every answer withholds deployment and research advancement, creates zero new
observations and performs zero account actions. A statistically useful negative
result is a research conclusion, not evidence that an untested replacement works.

This completes the bounded retained-evidence question-to-conclusion handoff.
New empirical execution conclusions still require target-matched out-of-time
order/fill evidence; unattended collection still requires a qualified host.
Those stages cannot be completed by exporting or replaying these same samples.
