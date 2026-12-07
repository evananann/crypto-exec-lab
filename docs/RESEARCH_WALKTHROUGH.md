# Question-first library and offline research walkthrough

This milestone advances roadmap stages **2 (one interface), 3 (supported hypothesis
library) and 7 (portfolio demonstration)**. It makes the project's two executable
study contracts discoverable and provides a finite, reproducible walkthrough of
both, alongside the separate public research decision.

## Start with a question

Run the local workbench as usual:

```bash
uv run --frozen python -m research.bot serve
```

The first section now asks **What decision do you want to test?**

| Template | Primary units | Controls | Scope |
|---|---|---|---|
| External information improves a forecast | MAE in bps, or MSE in bps² | Local-only model and predicting zero | Predictive information, not execution profit |
| Quoted execution clears its fee hurdle | Round-trip bps on entry notional; quantity in base units | No trade: zero quoted surplus | Quoted full-fill counterfactual, not a portfolio or calibrated live fills |

Each entry exposes its data requirements, exact CSV fields, settings and limits.
Defaults are checked against the existing engine; the forecast entry retains both
benchmark controls. This registry does not expand the engine into an arbitrary
hypothesis interpreter or generate models.

Selecting a template fills its question and structured defaults, switches to
supplied CSV mode, clears previously selected files and disables stale protocol
reuse. It **does not evaluate outcomes, save a study or submit orders**. Supply
both compatible files, or deliberately load the synthetic example, then prepare
and review the contract before running. Optional uncertainty remains an explicit
choice. The small synthetic forecast is intentionally inadequate for an interval.

The navigation links take you directly to the study form, public decision brief,
maker diagnostics or saved studies. Maker/fill diagnostics remain separate from
the two core hypothesis families. The original published forecast adapter retains
its historical incomplete scope; the December closed campaign in the public brief
is a separate experiment. Do not merge their dispositions.

The read-only `/study-library` endpoint exposes the same contract used by the
walkthrough. It accepts no file paths and reads no private run store.

## Reproduce the complete walkthrough

From a matching checkout with dependencies installed:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.walkthrough run \
  --out data/raw/research-walkthrough
uv run --frozen python -m research.bot.walkthrough verify \
  --out data/raw/research-walkthrough
```

Open `data/raw/research-walkthrough/index.html`. It needs no running server or
JavaScript. The page is printable and links to the complete underlying reports.
For a loopback HTTP preview, use `python -m http.server 3039 --bind 127.0.0.1 --directory data/raw/research-walkthrough`. Stop that preview with Ctrl+C.

Once the checkout and dependencies are present, these commands need no network,
exchange account, credential or acquisition host.

The fixed task list is:

1. Prepare **both** synthetic study protocols and save the complete manifest
   before any evaluator runs.
2. Execute the synthetic forecast-information workflow, retaining local and zero
   controls and its uncertainty limitations.
3. Execute the synthetic quoted-cost workflow, retaining the specified delay,
   available depth, bid/ask crosses and two-fill commissions.
4. Build the existing source-verified public decision brief.
5. Verify all parts, then assemble the index, Markdown report and summary.

Both executable examples are explicitly **synthetic software demonstrations**.
Their numerical values cannot establish an empirical edge or alter the public
trading decision. The separate public brief retains the three completed December
sessions, their `OBSERVED_BENCHMARK_FAILURE` disposition, execution-validation
limits and **DO NOT DEPLOY** decision. The walkthrough does not pool forecast
errors, counterfactual economics and spot-demo fills into returns or a Sharpe ratio.
It adds no independent observations and authorizes no formal empirical conclusion.

## Files and verification

The output contains:

- `manifest.json` and the two frozen protocol files, including the library,
  settings, example-source bindings, public inventory anchors and method hashes.
- `forecast-example/` and `cost-example/`, containing the original evaluators'
  complete result and provenance files.
- `public-brief/`, containing the existing public evidence export.
- `summary.json`, `report.md`, `index.html` and the complete file checksum inventory.

Verification compares the current plan and original source bindings, replays each
small synthetic example in a temporary directory, and compares its entire artifact
tree. It re-verifies the public brief against the underlying publications and
regenerates the summary and rendered index. Editing an outcome and reindexing its
checksums cannot make it valid. Source or method changes during assembly block
completion; extra files, empty directories, symlinks and exceeded budgets fail.

The source bindings include paths to the public fixtures in the originating
checkout. Keep that checkout/revision for verification. HTML can be copied for
reading, but verification after moving to a different checkout path requires a
fresh walkthrough built there. This is not a self-contained raw-market archive.
Outputs inside the repository are restricted to child directories of `data/raw/`
to protect source and published evidence folders.

## Recovery and stopping

The process executes this finite list and exits. It installs **no daemon, cron,
live collector, research-search loop or trading service**. Stop an active run with
Ctrl+C and preserve its output directory.

If interrupted between completed steps:

```bash
uv run --frozen python -m research.bot.walkthrough run \
  --resume --out data/raw/research-walkthrough
```

Completed steps are verified by deterministic replay in temporary scratch space;
their retained artifacts are not overwritten. Only absent steps are executed into
the output. A partial step, incomplete manifest or partially written final summary
blocks automatic recovery. Inspect and retain it, then use a fresh output directory
for another attempt. Do not delete a partial directory to force an apparent clean
continuation. A completed `run --resume` verifies and reopens the same result; it
creates no observations or new candidate evaluation family.

This gives a reviewer a bounded question → contract → evaluation → report path.
It does **not** qualify stage 5's unattended collection host or complete stages 4/6's
prospective, target-matched execution and independent-evaluation gates. Those
remain evidence requirements rather than software-completion claims.
