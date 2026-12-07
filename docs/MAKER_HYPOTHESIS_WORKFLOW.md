# Maker hypothesis → evidence → decision

One command now turns a structured maker hypothesis request and a complete input
bundle into a portable exploratory case: derived policy decisions, conditional
economics, two separate research screens, mode contributions, per-opportunity
traces and an explanatory conclusion.

This is **one supported template**, `maker_fallback_increment_v1`. The actual test is:

> Does the draft cross-venue keep/cancel policy improve mean marked utility over
> both local-only and always-keep controls across every supplied joint scenario?

The user's hypothesis text supplies context. It is not interpreted as code,
converted into a model, or accepted as a different tested question. The request
binds the exact input bytes and the same incremental hurdle already declared in
the bundle. Controls, policy formula, accounting and scenarios are not changed by
running the case. This is exploratory execution of an existing draft, not a new
preregistration or a general economic research agent.

## Run without a server

```bash
uv run --frozen python -m research.bot.maker_case \
  --request research/bot/examples/maker-hypothesis.json \
  --bundle research/bot/examples/maker-economics-synthetic.json \
  --out data/raw/my-maker-case

uv run --frozen python -m research.bot.maker_case \
  --verify data/raw/my-maker-case
```

Open `data/raw/my-maker-case/report.html`. Links lead to the complete economics,
decision rules and per-opportunity contribution reports. These are standalone
files; verification does not require starting a web server or retaining the
original input paths. Preserve the entire case folder and the matching codebase.

The supplied example is **synthetic**. Its result is assumption-sensitive
incremental value, negative absolute marked utility in every supplied scenario,
and **DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE**. A completed workflow does not mean a
positive hypothesis, an empirical finding, or deployment permission.

## Use the workbench

```bash
uv run --frozen python -m research.bot serve --store data/raw/research-bot
```

Open `http://127.0.0.1:3000`, expand **Run a maker hypothesis case**, enter your
hypothesis context, and select **Run complete synthetic case**. The displayed
question, fixed 0.01 bps hurdle and synthetic evidence notice define the run.
The default browser action runs the retained synthetic bundle. The separate
[private evidence intake](PRIVATE_MAKER_INTAKE.md) can freeze, review and run a
supported uploaded bundle. Neither flow accepts a path, contacts OKX, generates
strategy code or submits an order.
After running or reopening a case, inspect its [cancellation-cost frontier](MAKER_CANCEL_COST_FRONTIER.md)
to distinguish a charge budget from an execution-world failure. The saved case is unchanged.

Use **Refresh saved cases → Verify and reopen case** after a page reload or server
restart. Keep the same store. Listing a case is not verification; reopening and
serving any report recomputes its full source chain. Case IDs identify separate
retrospective runs, not independent replications. Local-origin checks and the
existing bounded request/storage limits apply. Stop the local server with Ctrl+C.

## Private counterfactual inputs

Use the CLI with the [economic bridge input contract](MAKER_ECONOMIC_BRIDGE.md).
Create a request with exactly these fields:

```json
{
  "schema_version": 1,
  "template_id": "maker_fallback_increment_v1",
  "hypothesis": "Your explanation of why the supported policy might help.",
  "minimum_incremental_bps": "0.01",
  "evidence_sha256": "SHA256_OF_THE_EXACT_BUNDLE_FILE"
}
```

The hurdle must match the bundle; changing either without updating the request
fails. `evidence_sha256` binds bytes, not source authenticity. For
`user_supplied_counterfactual` evidence, write the output outside the repository.
Such cases retain **UNVERIFIED_COUNTERFACTUAL** status and cannot establish
empirical information value, even when every conditional screen is positive.
Do not put credentials or account identifiers into hypothesis text or public data.

## Integrity and recovery

The case freezes input copies, their hashes, and transitive method bindings before
running the economic replay. Completed cases retain three independently verified
child outputs and a parent receipt. Verification recomputes the source, results,
contribution identities and rendered reports; editing a summary and its checksum
cannot create a different accepted conclusion. Nested source reports are checked
before the web server serves them.

Partial cases retain their inputs and are listed as **INCOMPLETE_RETAINED**. They
are never reused automatically. Inspect and preserve an interrupted case, then
choose a fresh output directory for any new attempt. There is no automatic
retry, collection, order execution or production promotion. Missing valuations
remain unknown, not zero; negative absolute utility alone does not falsify the
incremental information question. Prospective target-matched evidence and a
separately validated inference protocol are still needed for a formal conclusion.
