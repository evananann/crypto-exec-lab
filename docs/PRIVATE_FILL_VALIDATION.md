# Review and run private fill-forecast validation

The workbench now connects four existing execution-validation inputs into one
reviewed case: **hypothesis context → frozen files → lifecycle reconciliation →
development-only benchmark → conditional uncertainty → scoped finding**.
It evaluates supplied forecasts; it does not generate a strategy or arbitrary
hypothesis test.

The supported question is fixed: **do declared maker fill forecasts reduce
evaluation Brier error versus a development-only prior?** The target remains
whether an order eventually fills under its recorded submission/cancellation
behavior, not fill by a fixed horizon, cancellation effectiveness or trading PnL.

## Use the local interface

Start with a private store outside the checkout:

```bash
uv run --frozen python -m research.bot serve --store ../private-fill-store
```

Open `http://127.0.0.1:3000`, then **How accurate are maker fill predictions? →
Validate your own fill forecasts**.

1. Enter hypothesis context. It is retained as context for the fixed question;
   it does not change the metric or create a model.
2. Select all four supported JSON files, or **Use synthetic input set**:

   | Input | Contract | Limit |
   |---|---|---:|
   | Clock-block plan | [Conditional uncertainty](MAKER_FILL_UNCERTAINTY.md) | 16 KiB |
   | Development split | [Development-only prior](MAKER_DEVELOPMENT_BASELINE.md) | 16 KiB |
   | Evaluation forecasts | Same session, instrument and clock; evaluation orders only | 4 MB |
   | Demo lifecycle | [Normalized maker lifecycle](MAKER_LIFECYCLE_INTAKE.md) | 4 MB |

   All four use the same declared session and local monotonic clock. The supported
   instrument is BTC-USDT-SWAP in demo, with native contract metadata. Raw exchange
   exports require [normalization](OKX_NATIVE_MAKER_ADAPTER.md) first. Account or
   API credentials do not belong in these files.
3. Select **Freeze inputs for review**. Inspect the fixed question, evidence kind,
   order/forecast counts, split, block calendar and byte hashes. This is header
   review only: full lifecycle and label checks have not run. A review-ready status
   is not source qualification or proof that forecasts preceded outcomes.
4. Select **Run or verify reviewed validation**. The complete source is reconciled;
   the empirical prior sees only the reconciled pre-split prefix. All later orders,
   including rejections, remain in evaluation. The existing clock-block method
   preserves paired gains and order weights.
5. Read the controls, error difference, uncertainty status and required next
   evidence. Open the verified standalone report. No external service is contacted.
6. After reload or restart with the same store, select **Refresh retained
   validations → Verify and review inputs**, then run/verify the reviewed case.
   A matching completed result is recomputed for integrity checking and reopened
   without overwriting files or acquiring observations.

Selecting new files or editing context clears the current browser review. Inputs
already frozen on disk remain retained. Synthetic examples can use the default
store; `user_supplied` input is rejected before records are persisted if the
store resolves inside the repository. This guards accidental publication, not
malicious or incorrect caller evidence labels.

## Interpret the finding

| Finding | Meaning |
|---|---|
| `NOT_SCORABLE` | Lifecycle evidence or the development prefix is incomplete; no error comparison is available. |
| `DESCRIPTIVE_ONLY` | Errors are available, but the declared block design cannot support an interval. |
| `CONDITIONAL_EXPLORATORY` | An exploratory interval is available under the declared occupied-block assumptions and fixed training prior. |

Malformed content or an incompatible block plan fails execution rather than
silently dropping orders. A failure leaves an incomplete attempt visible. It is
not automatically retried or overwritten: preserve it and prepare a new request
for another attempt. A new ID does not make reused observations independent.
The list reports independent replication as unknown; it does not pool cases,
compare candidates or correct selection across separate cases or stores.
The [fill-history audit](FILL_VALIDATION_HISTORY.md) additionally checks verified
retained cases for repeated content and declared development/evaluation overlap;
these warnings do not prove chronology, physical identity or independent evidence.

The synthetic demonstration has six orders, three in evaluation, four forecast
controls/comparators and only three occupied blocks. It returns `DESCRIPTIVE_ONLY`,
with no interval or standard error. Missing evidence never becomes a zero-width
interval. Even a computed positive interval leaves model validation, formal
conclusions, economic value, promotion and deployment unauthorized.

Byte/method bindings establish reproducibility, not authentic forecast creation
time, untouched evaluation, source completeness or causal identification. Fresh,
target-matched, prospectively bound observations and a justified evaluation,
dependence and multiplicity design remain necessary. The qualified host and
compatible target-account evidence gates remain outstanding.

## Files, verification and privacy

The store contains `fill-validation-inputs/<id>/` and
`fill-validation-results/<id>/`. The first retains the exact four uploaded files,
request, review and checksums. The second retains its review binding, result,
Markdown/HTML reports and checksums. Directories are created with mode 0700.
Protect and back up this local store; keep the code revision with the records.
Changed methods invalidate verified reuse rather than silently accepting an old
summary under new code.

The loopback-only HTTP interface accepts bounded JSON/base64 and generated IDs,
never arbitrary source paths. Base64 preserves bytes; it is not encryption.
There are no raw private-input download routes. Report downloads revalidate the
entire source/method/result chain. Raw order/session IDs are omitted from generated
statistics; hypothesis context is caller-authored private text. Uploaded bodies
are not logged. The process submits no orders and changes no account settings.

## CLI equivalent

```bash
uv run --frozen python -m research.bot.maker_fill_case prepare \
  --hypothesis 'Supplied forecasts may improve terminal-fill prediction.' \
  --plan /path/to/clock-block-plan.json \
  --split /path/to/development-split.json \
  --predictions /path/to/evaluation-forecasts.json \
  --lifecycle /path/to/normalized-lifecycle.json \
  --out ../private-fill-inputs
uv run --frozen python -m research.bot.maker_fill_case review \
  --intake ../private-fill-inputs
uv run --frozen python -m research.bot.maker_fill_case run \
  --intake ../private-fill-inputs --out ../private-fill-result
uv run --frozen python -m research.bot.maker_fill_case verify \
  --intake ../private-fill-inputs --out ../private-fill-result
```

Preparation needs a fresh directory and cannot nest inside a checksummed source
archive. Repeating `run` verifies/reopens the matching result. An incomplete or
mismatched result is rejected. This milestone closes the private workflow gap in
roadmap stages 2/4/6; it does not complete their empirical evidence gates.
