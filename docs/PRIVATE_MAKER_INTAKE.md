# Review and run your own maker evidence

The local workbench accepts a supported normalized maker-economics JSON bundle.
It preserves the submitted bytes, creates the matching hypothesis request for
you, and separates **header review** from **full economic execution**. You do not
need to write a request file or compute a checksum manually.

The tested question remains fixed: does the draft cross-venue keep/cancel policy
improve mean marked utility versus both local-only and always-keep controls across
every supplied joint scenario? Hypothesis text provides context; it does not
create another model. The [economic bridge contract](MAKER_ECONOMIC_BRIDGE.md)
defines the input. Native exchange exports require normalization and are not
accepted directly. No exchange credentials belong in this bundle.

## Local workflow

Start the workbench with a private store **outside the repository**:

```bash
uv run --frozen python -m research.bot serve --store ../private-maker-store
```

1. Open `http://127.0.0.1:3000` and expand **Run a maker hypothesis case**.
2. Enter hypothesis context, then expand **Use your own supported evidence bundle**.
3. Choose a JSON file up to 4 MB. The downloadable example is explicitly synthetic. Optionally
   select **Check input problems** for [safe field diagnostics](MAKER_INPUT_DIAGNOSTICS.md)
   before preparation; this computes no policy or economic results.
4. Select **Prepare uploaded evidence for review**. Inspect the supported question,
   instrument, units, declared clock/calendar, opportunity count, hurdle, controls,
   scenario assumptions and SHA-256 binding.
5. Select **Run or verify reviewed evidence**. Full quote/tape/content validation,
   causal policy replay, economic comparison, research screen and attribution now
   run from the frozen upload. Current form changes do not alter that request.
6. Read the case and its audit trail. The cancellation-cost frontier also works for
   the resulting saved case, retaining its evidence class and disposition.

Preparation inspects declared headers and the complete opportunity calendar. It
**does not evaluate features, fills, endpoint labels or economic outcomes**. A
review-ready status therefore does not mean the full dataset is valid. Execution
may reject malformed content and preserve an incomplete attempt. Preparation is
not preregistration, clock qualification, source authentication or evidence that
outcomes were previously unseen.

The transport uses base64 to preserve exact file bytes, including whitespace;
base64 is not encryption. The server remains local, with bounded JSON requests,
local-origin checks and no upload URL or arbitrary path input. It does not log
uploaded bodies. Private source bundles are not exposed by download routes.
Counterfactual uploads are rejected before source files are written if their
output would be inside the repository. Synthetic examples can still use the
existing default store.

## What conclusions can uploaded data support?

The two supported declared evidence kinds remain `synthetic` and
`user_supplied_counterfactual`. An uploaded counterfactual yields
**UNVERIFIED_COUNTERFACTUAL**, even if supplied observations came from an exchange
or every conditional screen passes. Hashes bind bytes; they do not authenticate
where those bytes came from, identify unobserved fills, establish causal savings
or authorize a formal empirical conclusion. No orders or account-mode changes
are made by this workflow.

## Recovery and retained attempts

Use **Refresh prepared uploads → Verify and review upload** after a page reload or
server restart with the same store. Review receipts bind exact request/evidence
bytes and transitive method versions. Edited summaries or changed assumptions do
not pass verification merely because their checksum file was updated.

Repeated execution of the same intake ID verifies and reopens a matching completed
case; it does not rerun or overwrite it. A case that belongs to another request or
is incomplete is rejected. Prepared inputs remain immutable and retained; failed
case folders remain visible under saved cases. Inspect and preserve failures,
then prepare a new intake if a new attempt is needed. Distinct IDs are not new
independent evidence. The [maker history audit](MAKER_RESEARCH_HISTORY.md)
shows retained attempts and declared observation reuse without pooling results. All versions of code, inputs and outputs should be retained.

## CLI equivalent

```bash
uv run --frozen python -m research.bot.maker_intake prepare \
  --hypothesis 'Available Binance information may improve maker decisions.' \
  --bundle /path/to/normalized-bundle.json --out ../private-maker-intake
uv run --frozen python -m research.bot.maker_intake verify \
  --intake ../private-maker-intake
uv run --frozen python -m research.bot.maker_intake run \
  --intake ../private-maker-intake --out ../private-maker-case
```

Use fresh preparation/output folders. The same `run` command safely reopens a
completed matching case. Both header review and full source-chain verification
remain local; there is no qualified collection host or new market observation
implied by this milestone.
